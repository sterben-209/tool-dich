import asyncio
import os
import unittest
from pathlib import Path

from app.engine.parser.txt_parser import detect_and_decode, split_into_chapters
from app.engine.parser.epub_parser import parse_epub_file
from app.engine.prompts.templates import build_system_prompt
from app.engine.router.llm_router import KeyPool
from app.engine.exporter.epub_exporter import export_novel_to_epub, export_novel_to_txt


class TestToolDichCore(unittest.IsolatedAsyncioTestCase):

    def test_txt_parser_chinese(self):
        sample_raw = b"\xe7\xac\xac\x31\xe7\xab\xa0 \xe5\x88\x9d\xe5\x87\xba\xe8\x8c\x85\xe5\xba\x90\n\xe8\xbf\x99\xe6\x98\xaf\xe7\xac\xac\xe4\xb8\x80\xe6\xae\xb5\xe8\xaf\x9d\xe3\x80\x82\n\xe7\xac\xac\x32\xe7\xab\xa0 \xe5\xa4\xa7\xe6\x98\xbe\xe8\xba\xab\xe6\x89\x8b\n\xe8\xbf\x99\xe6\x98\xaf\xe7\xac\xac\xe4\xba\x8c\xe6\xae\xb5\xe8\xaf\x9d\xe3\x80\x82"
        text, enc = detect_and_decode(sample_raw)
        self.assertEqual(enc, "utf-8")
        
        chapters = split_into_chapters(text)
        self.assertEqual(len(chapters), 2)
        self.assertIn("第1章", chapters[0]["title"])
        self.assertIn("第2章", chapters[1]["title"])

    def test_key_pool_rotation(self):
        pool = KeyPool("TestPool")
        pool.set_keys(["key1", "key2", "key3"])
        
        async def run_rotation():
            k1 = await pool.get_next_available_key()
            k2 = await pool.get_next_available_key()
            k3 = await pool.get_next_available_key()
            k4 = await pool.get_next_available_key()
            self.assertEqual(k1, "key1")
            self.assertEqual(k2, "key2")
            self.assertEqual(k3, "key3")
            self.assertEqual(k4, "key1")

        asyncio.run(run_rotation())

    def test_prompt_genre_and_glossary(self):
        glossary = [
            {"original_term": "叶修", "translated_term": "Diệp Tu", "notes": "nam chính"}
        ]
        prompt = build_system_prompt("xianxia", "zh", glossary_items=glossary)
        self.assertIn("TIÊN HIỆP", prompt)
        self.assertIn("Diệp Tu", prompt)
        self.assertIn("叶修", prompt)

    def test_epub_and_txt_export(self):
        sample_chapters = [
            {"title": "Chương 1", "translated_title": "Chương 1: Mở Đầu", "translated_text": "Nội dung chương một."},
            {"title": "Chương 2", "translated_title": "Chương 2: Tiến Bộ", "translated_text": "Nội dung chương hai."}
        ]
        epub_path = export_novel_to_epub("Test Novel", "Tac Gia A", sample_chapters)
        self.assertTrue(os.path.exists(epub_path))
        self.assertTrue(epub_path.suffix == ".epub")

        txt_path = export_novel_to_txt("Test Novel", sample_chapters)
        self.assertTrue(os.path.exists(txt_path))
        self.assertTrue(txt_path.suffix == ".txt")

    def test_epub_parser(self):
        epub_file = Path("/home/agnis/tool-dich/cote_1.epub")
        if epub_file.exists():
            chapters, meta = parse_epub_file(epub_file)
            self.assertGreater(len(chapters), 5)
            self.assertIn("content", chapters[0])
            self.assertIn("title", chapters[0])

    def test_entity_annotator(self):
        from app.engine.cleaner.entity_annotator import annotate_text_sync
        sample = "Trong tác phẩm kinh điển Gakumon no Susume, tác giả đã viết về sự bình đẳng."
        annotated = annotate_text_sync(sample)
        self.assertIn("Khuyến Học", annotated)
        self.assertIn("Fukuzawa Yukichi", annotated)
        self.assertIn("Chú thích:", annotated)

    def test_post_editor_dynamic_story_bible(self):
        from app.engine.cleaner.post_editor import post_edit_translation
        sample = 'Horikita trừng mắt: "Anh đâm tôi bằng thước xoay toán học, bạn có biết là đau lắm không? Tôi sợ làm anh tức giận và phải ngả mũ chào anh ấy."'
        chars = [{"name": "Horikita", "gender": "female"}]
        refined = post_edit_translation(sample, novel_characters=chars, pronoun_pair="tôi - cậu")
        self.assertIn("compa", refined)
        self.assertNotIn("thước xoay", refined)
        self.assertIn("Cậu đâm tôi", refined)
        self.assertNotIn("Anh đâm tôi", refined)
        self.assertIn("cậu có biết", refined)
        self.assertNotIn("bạn có biết", refined)
        self.assertIn("sợ làm cậu tức giận", refined)
        self.assertNotIn("sợ làm anh tức giận", refined)
        self.assertIn("thầm khâm phục cậu ấy", refined)
        self.assertNotIn("phải phải", refined)

    async def test_narrative_memory_and_optimization(self):
        from app.engine.cleaner.narrative_memory import (
            extract_heuristic_summary,
            generate_and_save_chapter_summary,
            get_rolling_narrative_context
        )
        from app.core.database import optimize_database, get_db_connection

        # Test Heuristic summarizer
        sample_text = "Học sinh lớp D bắt đầu ngày học đầu tiên. Sudou ngủ gật trong lớp. Horikita khuyên Ayanokouji tập trung học bài."
        summary = extract_heuristic_summary(sample_text, "Chương Test", ["Horikita", "Sudou"])
        self.assertIn("Học sinh lớp D", summary)
        self.assertIn("Horikita", summary)

        # Đảm bảo novel test tồn tại độc lập kể cả trên DB trống khi mới clone repo
        test_nid = "nov_narrative_test"
        async with await get_db_connection() as conn:
            await conn.execute(
                "INSERT OR IGNORE INTO novels (id, title, author, source_lang, genre) VALUES (?, ?, ?, ?, ?)",
                (test_nid, "Narrative Test", "Tester", "ja", "lightnovel")
            )
            await conn.commit()

        # Test Save & Get rolling context
        await generate_and_save_chapter_summary(
            novel_id=test_nid,
            chapter_idx=999,
            chapter_title="Chương 999: Thử Nghiệm",
            translated_text=sample_text
        )
        ctx = await get_rolling_narrative_context(test_nid, 1000)
        self.assertIsNotNone(ctx)
        self.assertIn("Chương 999", ctx)

        async with await get_db_connection() as conn:
            await conn.execute("DELETE FROM chapter_summaries WHERE novel_id = ?", (test_nid,))
            await conn.execute("DELETE FROM novels WHERE id = ?", (test_nid,))
            await conn.commit()

        # Test DB optimization
        opt = await optimize_database()
        self.assertTrue(opt["success"])
        self.assertGreater(opt["db_size_mb"], 0)

    async def test_xianxia_story_bible_and_genre_detection(self):
        from pathlib import Path
        from app.engine.parser.txt_parser import split_into_chapters
        from app.engine.cleaner.story_bible import scan_and_enrich_story_bible, get_novel_characters
        from app.core.database import get_db_connection

        test_novel_id = "nov_xianxia_test"
        sample_path = Path("storage/samples/pham_nhan_tu_tien_sample.txt")
        if sample_path.exists():
            raw_text = sample_path.read_text(encoding="utf-8")
        else:
            raw_text = (
                "Chương 1: Sơn thôn thiếu niên và Thất Huyền Môn\n\n"
                "Thiếu niên Hàn Lập đến Thất Huyền Môn bái sư Mặc đại phu cùng Trương Thiết sư huynh, "
                "luyện Trường Xuân Công cảm ứng linh khí thiên địa trên con đường tu tiên.\n\n"
                "Chương 2: Khổ luyện Trường Xuân Công và Linh Dược\n\n"
                "Hàn Lập sư đệ bất ngờ gặp Nam Cung Uyển tiên tử đang phi hành ngang qua rặng núi. "
                "Nam Cung Uyển tiên tử khẽ gật đầu trước con đường tu tiên và tông môn."
            )

        chapters = split_into_chapters(raw_text)
        self.assertGreaterEqual(len(chapters), 2)

        # Tạo novel test trong database
        async with await get_db_connection() as conn:
            await conn.execute("DELETE FROM novels WHERE id = ?", (test_novel_id,))
            await conn.execute("DELETE FROM chapters WHERE novel_id = ?", (test_novel_id,))
            await conn.execute("DELETE FROM novel_characters WHERE novel_id = ?", (test_novel_id,))
            await conn.execute(
                """
                INSERT INTO novels (id, title, author, source_lang, genre, total_chapters)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (test_novel_id, "Phàm Nhân Tu Tiên", "Vong Ngữ", "vi", "unknown", len(chapters))
            )
            for idx, ch in enumerate(chapters, start=1):
                await conn.execute(
                    """
                    INSERT INTO chapters (id, novel_id, chapter_index, title, original_text, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (f"chap_xx_{idx}", test_novel_id, idx, ch["title"], ch["content"], "pending")
                )
            await conn.commit()

        # Quét Story Bible tự động
        result = await scan_and_enrich_story_bible(test_novel_id)
        self.assertEqual(result["genre"], "xianxia")
        self.assertEqual(result["pronoun_pair"], "huynh - muội")
        self.assertIn("Tu Tiên", result["world_setting"])

        chars = await get_novel_characters(test_novel_id)
        char_names = [c["name"] for c in chars]
        self.assertTrue(any("Hàn Lập" in n for n in char_names))
        self.assertTrue(any("Nam Cung Uyển" in n for n in char_names))

        # Kiểm tra đại từ gán theo thể loại tiên hiệp
        nam_cung = next((c for c in chars if "Nam Cung Uyển" in c["name"]), None)
        self.assertIsNotNone(nam_cung)
        self.assertEqual(nam_cung["gender"], "female")
        self.assertEqual(nam_cung["pronoun_self"], "muội")
        self.assertEqual(nam_cung["pronoun_other"], "huynh")

        han_lap = next((c for c in chars if "Hàn Lập" in c["name"]), None)
        self.assertIsNotNone(han_lap)
        self.assertEqual(han_lap["gender"], "male")
        self.assertEqual(han_lap["pronoun_self"], "huynh")
        self.assertEqual(han_lap["pronoun_other"], "muội")

        # Dọn dẹp test novel
        async with await get_db_connection() as conn:
            await conn.execute("DELETE FROM novels WHERE id = ?", (test_novel_id,))
            await conn.execute("DELETE FROM chapters WHERE novel_id = ?", (test_novel_id,))
            await conn.execute("DELETE FROM novel_characters WHERE novel_id = ?", (test_novel_id,))
            await conn.commit()

    def test_language_and_format_detector(self):
        from app.engine.parser.language_detector import detect_language, detect_file_format

        # Test Language Detection
        ja_sample = "――これは本気でヤバい。固い地べたの感触を顔面に味わい、彼は自分がうつ伏せに倒れたのだと気付いた。"
        zh_sample = "修真者，炼气化神，逆天而行。韩立闭关三年，终于结成金丹。"
        en_sample = "Ayanokouji Kiyotaka sat quietly in the back corner of Class D."
        vi_sample = "Thiếu niên Hàn Lập xuất thân từ một sơn thôn nghèo khó nơi hẻo lánh."

        self.assertEqual(detect_language(ja_sample)["lang"], "ja")
        self.assertEqual(detect_language(zh_sample)["lang"], "zh")
        self.assertEqual(detect_language(en_sample)["lang"], "en")
        self.assertEqual(detect_language(vi_sample)["lang"], "vi")

        # Test File Format Detection
        self.assertEqual(detect_file_format("novel.epub", b"PK\x03\x04..."), "epub")
        self.assertEqual(detect_file_format("document.pdf", b"%PDF-1.4..."), "pdf")
        self.assertEqual(detect_file_format("scan.png", b"\x89PNG\r\n\x1a\n..."), "image")
        self.assertEqual(detect_file_format("story.txt", b"Hello world"), "txt")

    def test_neural_ocr_engine(self):
        from app.engine.parser.image_parser import ocr_image_local
        from PIL import Image, ImageDraw
        import io

        # Tạo ảnh mẫu chứa text
        img = Image.new("RGB", (320, 80), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((10, 10), "ToolDich OCR 2026", fill=(0, 0, 0))

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        img_bytes = buf.getvalue()

        extracted = ocr_image_local(img_bytes)
        self.assertIsNotNone(extracted)
        self.assertTrue(len(extracted) > 0)
        self.assertTrue("OCR" in extracted or "ToolDich" in extracted or "2026" in extracted)

    def test_crawler_clean_paragraphs(self):
        from app.engine.crawler.novel_crawler import clean_text_paragraphs
        from bs4 import BeautifulSoup

        raw_html = "<div><p>Đoạn 1<br>Dòng tiếp theo</p><script>alert('spam');</script><p>Đoạn 2</p></div>"
        soup = BeautifulSoup(raw_html, "html.parser")
        soup.script.decompose()
        cleaned = clean_text_paragraphs(soup)
        self.assertIn("Đoạn 1", cleaned)
        self.assertIn("Đoạn 2", cleaned)
        self.assertNotIn("spam", cleaned)


    def test_literary_post_editor_refinements(self):
        """Kiểm tra bộ lọc Hậu Kỳ Văn Học: chuẩn hóa ngôi kể POV, làm mượt câu văn và khử dịch thô"""
        from app.engine.cleaner.post_editor import post_edit_translation

        raw_sample = (
            "Điều này thực sự nguy hiểm.\n\n"
            "Anh cảm thấy mặt đất cứng trên mặt mình và nhận ra rằng mình đã ngã úp mặt.\n\n"
            "Toàn thân tôi không còn sức lực, tay cũng không còn cảm giác nữa.\n\n"
            "Tuy nhiên, có một sức nóng ở giữa cơ thể khiến tôi muốn cắt cổ mình.\n\n"
            "Khoảnh khắc tôi mở miệng hét lên, tôi ho và khạc ra nguồn sống.\n\n"
            "Anh ta ho ra nhiều máu đến nỗi ướt sũng. Tôi thấy máu chảy một cách nhanh chóng."
        )
        refined = post_edit_translation(raw_sample)
        # Kiểm tra chuyển đổi thành ngữ nguy hiểm
        self.assertIn("Phen này nguy to rồi", refined)
        # Kiểm tra sửa lỗi 'cắt cổ mình'
        self.assertIn("muốn cào xé cuống họng", refined)
        # Kiểm tra sửa lỗi 'nguồn sống' -> 'sinh mệnh'
        self.assertIn("sinh mệnh", refined)
        # Kiểm tra khử 'một cách nhanh chóng' -> 'nhanh chóng'
        self.assertIn("nhanh chóng", refined)
        self.assertNotIn("một cách nhanh chóng", refined)
        # Kiểm tra chuẩn hóa POV không bị lẫn 'Anh ta ho ra' khi nhân vật đang xưng 'tôi'
        self.assertNotIn("Anh ta ho ra", refined)
        self.assertIn("Tôi ho ra", refined)


    def test_human_cognitive_pipeline(self):
        """Kiểm tra toàn diện cỗ máy HumanCognitivePipeline mô phỏng 5 giai đoạn con người"""
        from app.engine.translator.human_pipeline import human_translator

        japanese_sample = (
            "――これは本気でヤバい。\n\n"
            "固い地べたの感触を顔面に味わい、彼は自分がうつ伏せに倒れたのだと気付いた。\n\n"
            "俺の血が流れている。"
        )

        # Giai đoạn 1: Cảm thụ
        scene = human_translator.stage1_perceive_scene_and_tone(japanese_sample, genre="lightnovel")
        self.assertEqual(scene.pacing, "action_fast")
        self.assertEqual(scene.dominant_pov, "first_person")
        self.assertIn("Kịch tính", scene.emotional_tone)

        # Giai đoạn 2: Định vị xưng hô
        characters = [
            {"name": "Subaru", "gender": "male"},
            {"name": "Emilia", "gender": "female"}
        ]
        binding = human_translator.stage2_bind_personas_and_relations(
            genre="lightnovel",
            novel_characters=characters,
            default_pronoun_pair="tôi - cậu",
            scene=scene
        )
        self.assertEqual(binding.dominant_pair, "tôi - cậu")
        self.assertIn("Emilia", binding.female_characters)

        # Giai đoạn 4: Gọt giũa nhạc điệu & Ngôi kể
        draft = (
            "Anh cảm thấy mặt đất cứng trên mặt mình.\n\n"
            "Toàn thân tôi không còn sức lực một cách nhanh chóng.\n\n"
            "Anh ta ho ra máu."
        )
        polished = human_translator.stage4_polish_cadence_and_flow(draft, scene, binding)
        self.assertIn("Tôi cảm thấy mặt đất", polished)
        self.assertIn("nhanh chóng", polished)
        self.assertNotIn("một cách nhanh chóng", polished)
        self.assertNotIn("Anh ta ho ra", polished)

        # Giai đoạn 5: Thẩm định thuật ngữ & chú thích
        glossary = [{"original_term": "mặt đất", "translated_term": "nền đất lạnh"}]
        final_text, audit = human_translator.stage5_audit_integrity_and_glossary(
            polished_text=polished,
            original_text=japanese_sample,
            glossary_items=glossary
        )
        self.assertTrue(audit["integrity_passed"])
        self.assertEqual(audit["applied_glossary_terms"], 1)
        self.assertIn("nền đất lạnh", final_text)

    def test_dialogue_protection_in_pov_harmonizer(self):
        """Kiểm tra tính năng bảo vệ 100% lời thoại trong ngoặc kép khi chuẩn hóa ngôi kể POV"""
        from app.engine.cleaner.post_editor import harmonize_narrative_pov

        sample = (
            'Anh ta nhận ra mọi chuyện đã quá muộn.\n\n'
            '“Anh ta nhận ra chúng ta rồi à?” Horikita lo lắng hỏi.\n\n'
            'Anh cảm thấy mặt đất rung chuyển dữ dội.\n\n'
            '「Anh cảm thấy mặt đất đang sụt lún không?」 Sudou hét lớn.'
        )
        harmonized = harmonize_narrative_pov(sample, dominant_pov="first_person")

        # Câu dẫn truyện ngoài ngoặc kép phải được chuyển về ngôi thứ nhất
        self.assertIn("Tôi nhận ra mọi chuyện đã quá muộn.", harmonized)
        self.assertIn("Tôi cảm thấy mặt đất rung chuyển dữ dội.", harmonized)

        # Lời thoại trong ngoặc kép tuyệt đối KHÔNG bị sửa đổi làm sai lệch câu hỏi thoại của nhân vật
        self.assertIn('“Anh ta nhận ra chúng ta rồi à?”', harmonized)
        self.assertIn('「Anh cảm thấy mặt đất đang sụt lún không?」', harmonized)

    def test_full_character_dossier_in_system_prompt(self):
        """Kiểm tra System Prompt tích hợp trọn vẹn hồ sơ nhân vật Story Bible (vai trò, xưng hô, ghi chú)"""
        characters = [
            {
                "name": "Ayanokouji Kiyotaka",
                "gender": "male",
                "role": "Nhân vật chính",
                "pronoun_self": "Tôi",
                "pronoun_other": "Cậu",
                "aliases": "Kiyotaka",
                "notes": "Học sinh lớp D, kín tiếng, giấu thực lực"
            },
            {
                "name": "Horikita Suzune",
                "gender": "female",
                "role": "Nữ chính",
                "pronoun_self": "Tôi",
                "pronoun_other": "Cậu",
                "aliases": "Suzune",
                "notes": "Học sinh lớp D, lạnh lùng"
            }
        ]
        prompt = build_system_prompt(
            genre="lightnovel",
            source_lang="ja",
            story_characters=characters,
            default_pronouns="tôi - cậu"
        )
        self.assertIn("Ayanokouji Kiyotaka", prompt)
        self.assertIn("Vai trò: Nhân vật chính", prompt)
        self.assertIn("Tự xưng: 'Tôi' - Gọi đối phương: 'Cậu'", prompt)
        self.assertIn("Học sinh lớp D, kín tiếng", prompt)
        self.assertIn("Horikita Suzune", prompt)
        self.assertIn("LƯU Ý ĐẶC BIỆT VỚI NHÂN VẬT NỮ (Horikita Suzune)", prompt)

    def test_narrative_memory_json_sanitizer(self):
        """Kiểm tra bộ khử độc Narrative Memory loại bỏ hoàn toàn JSON dump và markdown rác"""
        from app.engine.cleaner.narrative_memory import sanitize_summary_text

        raw_json_leak = '{"role": "assistant", "content": "Ayanokouji gặp Horikita trên xe buýt trường học."}'
        cleaned = sanitize_summary_text(raw_json_leak)
        self.assertEqual(cleaned, "Ayanokouji gặp Horikita trên xe buýt trường học.")

        raw_markdown = "```markdown\nTóm tắt: Horikita từ chối lời đề nghị của Kushida.\n```"
        cleaned_md = sanitize_summary_text(raw_markdown)
        self.assertEqual(cleaned_md, "Horikita từ chối lời đề nghị của Kushida.")


if __name__ == "__main__":
    unittest.main()
