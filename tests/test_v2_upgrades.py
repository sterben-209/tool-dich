# File: tests/test_v2_upgrades.py
from __future__ import annotations

import asyncio
import os
import sqlite3
import tempfile
import time
import unittest

from app.core.async_worker import (
    PreemptiveTranslationWorker,
    SQLiteConnectionManager,
    TaskPriority,
)
from app.engine.cleaner.knowledge_graph import LightweightKnowledgeGraph
from app.engine.cleaner.literary_auditor import (
    LiteraryQualityAuditor,
    SafeVietnamesePostEditor,
)


class TestNovelTranslateV2Upgrades(unittest.IsolatedAsyncioTestCase):
    """Bộ kiểm thử tự động xác nhận toàn bộ 4 trụ cột nâng cấp kiến trúc v2.0."""

    async def test_18_single_writer_daemon_zero_lock_contention(self) -> None:
        """Kiểm chứng 50 luồng ghi đồng thời qua SQLiteConnectionManager đạt 0 lỗi khóa DB."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "studio_v2.db")
            mgr = SQLiteConnectionManager(db_path)
            init_conn = mgr.create_connection(readonly=False)
            init_conn.execute(
                "CREATE TABLE chapters (id INTEGER PRIMARY KEY, text TEXT);"
            )
            init_conn.close()

            await mgr.start_writer_daemon(batch_window_ms=20.0, max_batch_ops=25)
            await asyncio.gather(
                *(
                    mgr.execute_write(
                        "INSERT INTO chapters (id, text) VALUES (?, ?)",
                        (i, f"Nội dung chương {i}"),
                    )
                    for i in range(1, 51)
                )
            )
            await mgr.stop_writer_daemon()

            self.assertEqual(mgr.stats["ops_executed"], 50)
            self.assertEqual(mgr.stats["lock_errors"], 0)
            self.assertLess(mgr.stats["commits"], 25)

    async def test_19_preemptive_priority_worker_and_batch_commits(self) -> None:
        """Kiểm chứng tác vụ Reader Studio chiếm quyền ưu tiên của luồng Batch và gom commit."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "preempt_v2.db")
            mgr = SQLiteConnectionManager(db_path)
            conn = mgr.create_connection(readonly=False)
            conn.execute(
                """
                CREATE TABLE chapters (
                    id INTEGER PRIMARY KEY,
                    translated_title TEXT DEFAULT '',
                    translated_text TEXT DEFAULT '',
                    literary_score REAL DEFAULT 0.0,
                    status TEXT DEFAULT 'pending',
                    updated_at TEXT DEFAULT ''
                );
                """
            )
            conn.executemany(
                "INSERT INTO chapters (id) VALUES (?);", [(i,) for i in range(1, 30)]
            )
            conn.close()

            await mgr.start_writer_daemon(batch_window_ms=15.0)
            execution_log: list[tuple[str, int]] = []

            async def mock_pipeline(job):
                await asyncio.sleep(0.008)
                tag = "BATCH" if job.is_batch else "INTERACTIVE"
                execution_log.append((tag, job.chapter_id))
                return {
                    "integrity_passed": True,
                    "translated_title": f"Tiêu đề {job.chapter_id}",
                    "translated_text": f"Bản dịch chương {job.chapter_id}",
                    "literary_score": 92.5,
                    "extracted_events": [],
                }

            worker = PreemptiveTranslationWorker(mgr, mock_pipeline, batch_commit_size=5)
            await worker.start()

            batch_tasks = [
                asyncio.create_task(
                    worker.submit_chapter(
                        1, cid, cid, f"T.{cid}", f"Raw {cid}", TaskPriority.BATCH_BACKGROUND
                    )
                )
                for cid in range(1, 11)
            ]
            await asyncio.sleep(0.015)
            await worker.submit_chapter(
                1,
                25,
                25,
                "Chương Ưu Tiên",
                "Raw 25",
                TaskPriority.INTERACTIVE_SINGLE,
                preempt_pause_sec=0.04,
            )
            await asyncio.gather(*batch_tasks)
            await worker.stop()
            await mgr.stop_writer_daemon()

            interactive_pos = execution_log.index(("INTERACTIVE", 25))
            self.assertLess(interactive_pos, 5)

    def test_20_knowledge_graph_fts5_submillisecond_and_footprint(self) -> None:
        """Kiểm chứng truy vấn CTE FTS5 xuyên 1.000 chương đạt < 5ms và dung lượng < 600KB."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "kg_1000.db")
            conn = sqlite3.connect(db_path)
            kg = LightweightKnowledgeGraph(conn)
            kg.ensure_schema()

            conn.execute(
                """
                INSERT INTO character_relations
                (novel_id, char_a, char_b, relation_type, affinity_score, pronoun_a_to_b, pronoun_b_to_a, context_note)
                VALUES (1, 'Lâm Động', 'Thanh Đàn', 'huynh muội ruột thịt', 98, 'ca ca - muội', 'muội - ca ca', 'Huyết thệ chương 20')
                """
            )
            for ch in range(1, 1001):
                if ch == 20:
                    conn.execute(
                        """
                        INSERT INTO chapter_events (novel_id, chapter_number, event_type, entities_mentioned, keywords, event_summary, raw_excerpt)
                        VALUES (1, 20, 'vow', 'Lâm Động, Thanh Đàn', 'huyết thệ, Âm Dương Chu, hàn độc',
                                'Lâm Động lập huyết thệ tìm Âm Dương Chu trị hàn độc cho Thanh Đàn.',
                                'Ca ca nhất định lấy được Âm Dương Chu cho muội!')
                        """
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO chapter_events (novel_id, chapter_number, event_type, entities_mentioned, keywords, event_summary, raw_excerpt)
                        VALUES (1, ?, 'milestone', ?, ?, ?, ?)
                        """,
                        (ch, f"Nhân vật {ch % 40}", f"linh dược {ch}", f"Sự kiện chương {ch}.", f"Trích đoạn {ch}."),
                    )
            conn.commit()

            t0 = time.perf_counter()
            bundle = kg.query_long_range_context(
                novel_id=1,
                current_chapter_number=950,
                active_character_names=["Lâm Động", "Thanh Đàn"],
                extra_keywords=["Âm Dương Chu", "hàn độc"],
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            conn.close()
            size_kb = os.path.getsize(db_path) / 1024.0

            self.assertIn("Âm Dương Chu", bundle.historical_events_block)
            self.assertIn("ca ca - muội", bundle.relations_block)
            self.assertLess(elapsed_ms, 5.0)
            self.assertLess(size_kb, 600.0)

    def test_21_safe_post_editor_preserves_compounds_and_inversions(self) -> None:
        """Kiểm chứng bảo vệ từ ghép ('kết bạn', 'anh hùng', 'cô độc') và câu đảo ngữ."""
        editor = SafeVietnamesePostEditor()
        auditor = LiteraryQualityAuditor()
        raw = (
            "Vào thời điểm này, đối với tôi mà nói, cảnh tượng đó được tôi nhìn thấy một cách nhanh chóng. "
            "Anh cảm thấy mặt đất rung chuyển dữ dội dù tinh thần anh hùng vẫn bất khuất. "
            "Dưới ánh trăng lạnh lẽo, là bóng dáng cô độc của một kiếm khách áo đen. "
            "“Anh cảm thấy mặt đất rung không? Tôi muốn kết bạn với bạn vì tình bạn của chúng ta!” Horikita hỏi."
        )
        polished = editor.post_edit(raw, dominant_pov="first_person")

        self.assertIn("Tôi cảm thấy mặt đất rung chuyển", polished)
        self.assertIn("tinh thần anh hùng", polished)
        self.assertIn("Dưới ánh trăng lạnh lẽo, là bóng dáng cô độc", polished)
        self.assertIn(
            "“Anh cảm thấy mặt đất rung không? Tôi muốn kết bạn với cậu vì tình bạn của chúng ta!”",
            polished,
        )

        raw_report = auditor.evaluate_chapter(raw, scene_type="action_fast")
        polished_report = auditor.evaluate_chapter(polished, scene_type="action_fast")
        self.assertGreater(polished_report.overall_score, raw_report.overall_score + 25.0)
        self.assertFalse(polished_report.needs_repolish)

    async def test_22_end_to_end_knowledge_graph_and_narrative_synergy(self) -> None:
        """Kiểm chứng tính ăn khớp: Tóm tắt chương tự động nạp sự kiện FTS5 và hồi chuyển ngữ cảnh."""
        from app.engine.cleaner.narrative_memory import (
            generate_and_save_chapter_summary,
            get_rolling_narrative_context,
        )
        from app.core.database import get_db_connection

        novel_id = "nov_synergy_test"
        async with await get_db_connection() as conn:
            await conn.execute(
                "INSERT OR REPLACE INTO novels (id, title, source_lang) VALUES (?, ?, ?)",
                (novel_id, "Truyện Thử Nghiệm", "ja")
            )
            await conn.execute(
                "INSERT OR REPLACE INTO novel_characters (id, novel_id, name, gender) VALUES (?, ?, ?, ?)",
                ("char_syn_1", novel_id, "Ayanokouji", "male")
            )
            await conn.execute(
                "INSERT OR REPLACE INTO novel_characters (id, novel_id, name, gender) VALUES (?, ?, ?, ?)",
                ("char_syn_2", novel_id, "Horikita", "female")
            )
            # Insert vow/relation into plot_threads
            await conn.execute(
                """
                INSERT OR REPLACE INTO plot_threads 
                (novel_id, thread_code, thread_name, summary, origin_chapter, last_mentioned_chapter)
                VALUES (?, ?, ?, ?, 1, 1)
                """,
                (novel_id, "thoa_thuan_lop_d", "Thỏa thuận lên lớp A", "Horikita và Ayanokouji cam đoan cùng tiến lên lớp A.")
            )
            await conn.commit()

        # Generate summary for chapter 1 with a vow
        sample_ch1 = "Ayanokouji nhìn Horikita. Horikita cam đoan nhất định sẽ vươn lên lớp A. Thỏa thuận giữa hai người bắt đầu từ đây."
        sum_text = await generate_and_save_chapter_summary(
            novel_id=novel_id,
            chapter_idx=1,
            chapter_title="Chương 1",
            translated_text=sample_ch1
        )
        self.assertTrue(len(sum_text) > 0)

        # Verify chapter 3 retrieving rolling narrative context (including FTS5 & plot_threads)
        context = await get_rolling_narrative_context(novel_id=novel_id, current_chapter_idx=3)
        self.assertIsNotNone(context)
        self.assertIn("ROLLING NARRATIVE MEMORY", context)
        self.assertIn("MẠCH TRUYỆN & LỜI THỀ ĐANG MỞ", context)
        self.assertIn("Thỏa thuận lên lớp A", context)

    def test_23_light_novel_hakase_and_pronoun_refinements(self) -> None:
        """Kiểm chứng xử lý triệt để 4 lỗi: Hakase ('Tiến Sĩ'), 'cậu của cậu', 'chán nản' và đại từ Horikita."""
        from app.engine.cleaner.post_editor import post_edit_translation

        raw_samples = [
            # 1. Hakase (Sotomura Hideo) không bị dịch thành Bác sĩ
            ("“Chào bác sĩ. Xin vui lòng vào đây một lát.”", "“Này Tiến Sĩ. Xin vui lòng vào đây một lát.”"),
            ("Một sinh viên mũm mĩm gọi tôi là “Bác sĩ”, có lẽ bằng biệt danh.", "Một sinh viên mũm mĩm gọi tôi là “Tiến Sĩ”, có lẽ bằng biệt danh."),
            ("“Ý anh là sao!? Bác sĩ!”", "“Ý cậu là sao!? Tiến Sĩ!”"),
            ("Bác sĩ lắc đầu từ bên này sang bên kia.", "Tiến Sĩ lắc đầu từ bên này sang bên kia."),
            ("Yamauchi ôm lấy vai bác sĩ và Ike.", "Yamauchi ôm lấy vai Tiến Sĩ và Ike."),
            # 2. Khử lỗi 'cậu của cậu' (you're your friend)
            ("“Đừng coi tôi là cậu của cậu nhé, được chứ?”", "“Đừng coi tôi là bạn của cậu nhé, được chứ?”"),
            ("“Suzune, cậu bé này là cậu của cậu à?”", "“Suzune, cậu bé này là bạn của cậu à?”"),
            # 3. Thay 'chán nản' bằng sắc thái tâm lý tự nhiên
            ("“Đây không phải là lúc để chán nản.”", "“đây không phải lúc để ủ rũ đâu.”"),
            ("“Đây không phải là lúc để chán nản đâu!”", "“đây không phải lúc để ủ rũ đâu!”"),
            ("Ike và Yamauchi vui vẻ, một số cô gái cảm thấy chán nản.", "Ike và Yamauchi vui vẻ, một số cô gái cảm thấy ngán ngẩm."),
            # 4. Chuẩn hóa đại từ & khử tiền tố thô cứng với nhân vật nữ Horikita
            ("“Tôi không biết tính cách của cậu Horikita là thế nào. Anh ấy có nói chuyện không?”", "“Tôi không biết tính cách của Horikita là thế nào. Cô ấy có nói chuyện không?”"),
            ("“cô bạn Horikita. Tôi định đi uống cà phê với bạn.”", "“Horikita. Tôi định đi uống cà phê với cậu.”"),
            ("Mặc dù bạn nói rằng bạn không thích anh ấy, nhưng có lẽ Horikita hiện tại là một chàng trai tốt?", "Mặc dù bạn nói rằng bạn không thích cô ấy, nhưng có lẽ Horikita hiện tại là một cô gái tốt?"),
            # 5. Khử bẫy dịch máy mở đầu câu bằng 'Bởi vì...'
            ("“Bởi vì tôi không có hứng thú.”", "“Tôi không có hứng thú.”"),
            ("“Bởi vì cậu không thể làm được điều đó.”", "“Chính vì cậu không thể làm được điều đó.”"),
            # 6. Khử lỗi dịch tên Kushida bị biến thành Den / Ta
            ("Den từ chối người bạn nữ của mình và đến gặp Horikita.", "Kushida từ chối người bạn nữ của mình và đến gặp Horikita."),
            ("“Tôi chỉ là bạn cùng lớp của Den thôi.”", "“Tôi chỉ là bạn cùng lớp của Kushida thôi.”"),
            ("Nhưng Ta không mất đi nụ cười.", "Nhưng Kushida không hề mất đi nụ cười."),
            # 7. Bảo tồn nguyên vẹn lời gọi có tên & hậu tố kính ngữ tiếng Nhật (-san, -kun, -chan, ~)
            ("“Horikitasan~, cậu có muốn đi cafe không?”", "“Horikita-san~, cậu có muốn đi cafe không?”"),
            ("“Ayanokoujikun, đợi tớ với!”", "“Ayanokouji-kun, đợi tớ với!”"),
            ("“Kushidachan~~, chào buổi sáng!”", "“Kushida-chan~~, chào buổi sáng!”"),
            ("“Horikita - san ~”", "“Horikita-san~”")
        ]

        for raw_in, expected_sub in raw_samples:
            out = post_edit_translation(raw_in)
            self.assertEqual(out, expected_sub, f"Failed on raw input: {raw_in}")
            # Ensure no double quote defects or degraded compounds
            self.assertNotIn("””", out)
            self.assertNotIn("cô bạn Horikita", out)
            self.assertNotIn("cô cậu Horikita", out)
            self.assertNotIn("đâu đâu", out)

    async def test_24_character_relations_and_matrix_prompt_injection(self) -> None:
        """Kiểm chứng Bảng Quan Hệ Nhân Vật giải quyết gốc rễ biệt danh, vai vế xưng hô và nạp vào Prompt."""
        from app.engine.cleaner.story_bible import (
            add_or_update_character_relation,
            get_character_relations,
            get_novel_context
        )
        from app.engine.prompts.templates import build_system_prompt
        from app.engine.cleaner.post_editor import post_edit_translation

        test_nid = "nov_rel_test"
        # 1. Thêm quan hệ nhân vật anh-em và bạn bè
        await add_or_update_character_relation(
            novel_id=test_nid,
            char_a="Horikita Manabu",
            char_b="Horikita Suzune",
            relation_type="anh_em_ruột",
            pronoun_a_to_b="anh",
            pronoun_b_to_a="em",
            context_note="Manabu là anh ruột Suzune"
        )
        rels = await get_character_relations(test_nid)
        self.assertEqual(len(rels), 1)
        self.assertEqual(rels[0]["relation_type"], "anh_em_ruột")

        # 2. Kiểm chứng build_system_prompt nạp ma trận quan hệ xưng hô
        prompt = build_system_prompt(
            genre="lightnovel",
            source_lang="ja",
            character_relations=rels
        )
        self.assertIn("MA TRẬN QUAN HỆ & ĐẠI TỪ XƯNG HÔ", prompt)
        self.assertIn("Horikita Manabu <-> Horikita Suzune", prompt)
        self.assertIn("Horikita Manabu xưng 'anh', gọi Horikita Suzune là 'em'", prompt)

        # 3. Kiểm chứng post_edit_translation tự động dùng quan hệ để sửa lỗi vai vế
        raw_line = "Suzune nhìn cậu Manabu và nói chuyện."
        fixed = post_edit_translation(raw_line, character_relations=rels)
        self.assertIn("anh Manabu", fixed)
        self.assertNotIn("cậu Manabu", fixed)


if __name__ == "__main__":
    unittest.main()
