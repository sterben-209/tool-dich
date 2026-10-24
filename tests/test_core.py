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
        sample = 'Horikita trừng mắt: "Anh đâm tôi bằng thước xoay toán học, bạn có biết là đau lắm không?"'
        chars = [{"name": "Horikita", "gender": "female"}]
        refined = post_edit_translation(sample, novel_characters=chars, pronoun_pair="tôi - cậu")
        self.assertIn("compa", refined)
        self.assertNotIn("thước xoay", refined)
        self.assertIn("Cậu đâm tôi", refined)
        self.assertNotIn("Anh đâm tôi", refined)
        self.assertIn("cậu có biết", refined)
        self.assertNotIn("bạn có biết", refined)

    async def test_narrative_memory_and_optimization(self):
        from app.engine.cleaner.narrative_memory import (
            extract_heuristic_summary,
            generate_and_save_chapter_summary,
            get_rolling_narrative_context
        )
        from app.core.database import optimize_database

        # Test Heuristic summarizer
        sample_text = "Học sinh lớp D bắt đầu ngày học đầu tiên. Sudou ngủ gật trong lớp. Horikita khuyên Ayanokouji tập trung học bài."
        summary = extract_heuristic_summary(sample_text, "Chương Test", ["Horikita", "Sudou"])
        self.assertIn("Học sinh lớp D", summary)
        self.assertIn("Horikita", summary)

        # Test Save & Get rolling context
        await generate_and_save_chapter_summary(
            novel_id="nov_cdc74b78",
            chapter_idx=999,
            chapter_title="Chương 999: Thử Nghiệm",
            translated_text=sample_text
        )
        ctx = await get_rolling_narrative_context("nov_cdc74b78", 1000)
        self.assertIsNotNone(ctx)
        self.assertIn("Chương 999", ctx)

        # Test DB optimization
        opt = await optimize_database()
        self.assertTrue(opt["success"])
        self.assertGreater(opt["db_size_mb"], 0)


if __name__ == "__main__":
    unittest.main()
