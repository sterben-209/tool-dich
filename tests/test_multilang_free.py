"""
Tests for Multi-Language (JA/ZH/EN) High-Quality Translation & Hybrid Free Mode.
"""
import asyncio
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from main import app
from app.engine.cleaner.post_editor import smooth_vietnamese_flow
from app.engine.cleaner.story_bible import scan_and_enrich_story_bible
from app.engine.parser.epub_parser import clean_html_content, parse_epub_file
from app.engine.prompts.templates import build_system_prompt
from app.engine.router.llm_router import LLMRouter, _clean_llm_output
from app.engine.translator.human_pipeline import (
    HumanCognitivePipeline,
    PersonaBinding,
    ScenePerception,
)


class TestMultiLangAndFreeMode(unittest.TestCase):

    def test_01_epub_strips_japanese_furigana_ruby(self):
        html_snippet = (
            '<p class="bold">○<ruby>終<rt>お</rt></ruby>わる<ruby>日常<rt>にちじょう</rt></ruby></p>'
            '<p>「<ruby>綾小路<rt>あやのこうじ</rt></ruby>くん、少しいいかしら？」</p>'
        )
        extracted = clean_html_content(html_snippet)
        self.assertIn("○終わる日常", extracted)
        self.assertIn("「綾小路くん、少しいいかしら？」", extracted)
        self.assertNotIn("おわる", extracted)
        self.assertNotIn("あやのこうじ", extracted)

        jp_epub = "/home/agnis/tool-dich/ようこそ実力至上主義の教室へ 1.epub"
        if os.path.isfile(jp_epub):
            chaps, meta = parse_epub_file(jp_epub)
            self.assertEqual(meta["language"], "ja")
            self.assertGreaterEqual(len(chaps), 5)
            self.assertNotIn("終おわる", chaps[0]["content"])

    def test_02_prompts_cover_ja_zh_en_and_genre_aliases(self):
        p_ja = build_system_prompt(genre="modern_school", source_lang="ja")
        self.assertIn("LIGHT NOVEL NHẬT BẢN", p_ja)
        self.assertIn("NGUYÊN TÁC TIẾNG NHẬT", p_ja)

        p_zh = build_system_prompt(genre="xianxia", source_lang="zh")
        self.assertIn("TIÊN HIỆP", p_zh)
        self.assertIn("VIETPHRASE", p_zh)

        p_en = build_system_prompt(genre="western_fantasy", source_lang="en")
        self.assertIn("TÂY PHƯƠNG HUYỀN HUYỄN", p_en)
        self.assertIn("NGUYÊN TÁC TIẾNG ANH", p_en)

    def test_03_post_editor_cleans_vietphrase_and_english_calques(self):
        raw = (
            "Bên trong nội tâm hắn vô pháp lý giải tại dưới tình huống này, "
            "đối phương vẫn tiến hành công kích một cách nghiêm túc và được nhìn thấy bởi mọi người."
        )
        cleaned = smooth_vietnamese_flow(raw)
        self.assertIn("trong lòng", cleaned.lower())
        self.assertIn("không thể lý giải", cleaned.lower())
        self.assertIn("trong hoàn cảnh này", cleaned.lower())
        self.assertNotIn("tiến hành công kích", cleaned.lower())
        self.assertIn("lọt vào tầm mắt của", cleaned.lower())
        self.assertNotIn("một cách nghiêm túc", cleaned.lower())

    def test_04_story_bible_detects_cjk_honorifics_and_titles(self):
        sample = (
            "「堀北さん、おはよう。」\n"
            "「綾小路くん、ちょっと待って。」\n"
            "綾小路くんは堀北さんを見つめた。\n"
            "林动师兄看着苏晴仙子，说道：苏晴仙子小心。\n"
            "林动师兄点点头。"
        )

        async def run_scan():
            with patch("app.engine.cleaner.story_bible.add_or_update_character", new=AsyncMock(side_effect=lambda **kw: kw)), \
                 patch("app.engine.cleaner.story_bible.update_novel_context", new=AsyncMock()):
                return await scan_and_enrich_story_bible("nov_test_cjk", sample_text=sample)

        res = asyncio.run(run_scan())
        names = {c["name"]: c["gender"] for c in res["discovered_characters"]}
        self.assertIn("綾小路", names)
        self.assertEqual(names["綾小路"], "male")
        self.assertIn("堀北", names)
        self.assertIn("林动", names)
        self.assertEqual(names["林动"], "male")
        self.assertIn("苏晴", names)
        self.assertEqual(names["苏晴"], "female")

    def test_05_free_mode_chain_skips_paid_and_no_gtx_on_rescue(self):
        router = LLMRouter()

        async def run_chain_checks():
            async def fake_get_setting(key, default=None):
                mapping = {
                    "gemini_api_keys": "",
                    "groq_api_keys": "",
                    "deepseek_api_key": "sk-paid-key",
                    "free_mode": "true",
                    "active_provider": "deepseek",
                    "active_model": "deepseek-chat",
                }
                return mapping.get(key, default)

            mock_slm = MagicMock()
            mock_slm.is_available.return_value = True
            with patch("app.engine.router.llm_router.get_setting", side_effect=fake_get_setting), \
                 patch.object(router, "_probe_ollama", new=AsyncMock(return_value=(True, ["qwen2.5:14b"]))), \
                 patch.object(router, "_build_local_slm_provider", new=AsyncMock(return_value=mock_slm)):

                await router.reload_keys()
                chain = await router._build_candidate_chain(
                    target_provider="deepseek",
                    target_model="deepseek-chat",
                    is_free_mode=True,
                    allow_google_fallback=True,
                )
                provs = [p for p, _ in chain]
                self.assertNotIn("deepseek", provs)
                self.assertEqual(provs, ["ollama", "local_slm", "kilo", "ovh", "pollinations", "google_free"])

                rescue_chain = await router._build_candidate_chain(
                    target_provider="free",
                    target_model="gemini-2.5-flash",
                    is_free_mode=True,
                    allow_google_fallback=False,
                )
                self.assertNotIn("google_free", [p for p, _ in rescue_chain])

        asyncio.run(run_chain_checks())

    def test_06_pollinations_long_text_no_unbound_local_and_clean_think(self):
        self.assertEqual(_clean_llm_output("<think>reasoning</think>\nBản dịch sạch."), "Bản dịch sạch.")
        router = LLMRouter()

        async def run_pollinations_long():
            long_text = "\n\n".join([f"Paragraph {i} with enough text for chunking." for i in range(100)])
            with patch.object(router, "_call_pollinations_chunked", new=AsyncMock(return_value=(True, "OK", {"provider": "pollinations"}))) as m_chk:
                ok, txt, _ = await router._call_pollinations("openai", "sys", long_text, 0.3)
                self.assertTrue(ok)
                self.assertEqual(txt, "OK")
                m_chk.assert_awaited_once()

        asyncio.run(run_pollinations_long())

    def test_07_pipeline_stage3_sliding_context_chunking(self):
        pipeline = HumanCognitivePipeline()
        scene = ScenePerception(
            pacing="narrative_balanced",
            dominant_pov="first_person",
            emotional_tone="Tự nhiên",
            exclamation_density=0.0,
            dialogue_density=0.2,
            first_person_cues=4,
        )
        binding = PersonaBinding(dominant_pair="tôi - cậu")
        long_chapter = "\n\n".join([f"Đoạn văn thứ {i}: Tôi bước dọc hành lang lớp học." for i in range(120)])

        captured_prompts = []

        async def fake_translate(**kwargs):
            captured_prompts.append(kwargs["system_prompt"])
            return True, "Tôi tiếp tục bước đi.\n\nCậu ấy mỉm cười.", {"provider": "pollinations"}

        async def run_stage3():
            with patch("app.engine.translator.human_pipeline.llm_router.translate_title_smart", new=AsyncMock(return_value="Chương 1")), \
                 patch("app.engine.translator.human_pipeline.llm_router.reload_keys", new=AsyncMock()), \
                 patch("app.engine.translator.human_pipeline.llm_router.translate", side_effect=fake_translate):
                ok, title, draft, meta = await pipeline.stage3_deverbalize_and_translate(
                    original_text=long_chapter,
                    original_title="Chapter 1",
                    genre="lightnovel",
                    source_lang="ja",
                    scene=scene,
                    binding=binding,
                    provider="pollinations",
                )
                self.assertTrue(ok)
                self.assertEqual(title, "Chương 1")
                self.assertGreaterEqual(meta.get("chunks_count", 0), 2)
                self.assertIn("NGỮ CẢNH NỐI TIẾP", captured_prompts[1])

        asyncio.run(run_stage3())

    def test_08_settings_status_endpoint(self):
        with TestClient(app) as client:
            resp = client.get("/api/settings/status")
            self.assertEqual(resp.status_code, 200)
            payload = resp.json()
            self.assertTrue(payload["success"])
            data = payload["data"]
            self.assertIn("free_mode", data)
            self.assertIn("pollinations", data)
            self.assertTrue(data["pollinations"]["ready"])

    def test_09_stage1_pov_ignores_dialogue_and_hanzi_substring_自(self):
        pipeline = HumanCognitivePipeline()
        zh_third_person = (
            "少年面无表情，唇角有着一抹自嘲，紧握的手掌微微发颤。\n\n"
            "“三段？嘿嘿，果然不出我所料，这个天才又在原地踏步！”\n\n"
            "少年缓缓抬起头，嘴角的自嘲变得更加苦涩。"
        )
        scene = pipeline.stage1_perceive_scene_and_tone(zh_third_person, genre="xianxia")
        self.assertEqual(scene.dominant_pov, "third_person")

    def test_10_japanese_suffix_preserves_trailing_space(self):
        from app.engine.cleaner.post_editor import refiner_fix_japanese_suffixes
        from app.engine.cleaner.literary_auditor import SafeVietnamesePostEditor
        s = "“Ayanokouji-kun cũng kết bạn với Karuizawa-san với Horikita-san~ rồi nhỉ?” Ngoài lớp có Kushida-chan nữa."
        for out in (
            refiner_fix_japanese_suffixes(s),
            SafeVietnamesePostEditor().post_edit(s, dominant_pov="first_person"),
        ):
            self.assertIn("Ayanokouji-kun cũng", out)
            self.assertIn("Karuizawa-san với", out)
            self.assertIn("Horikita-san~ rồi", out)
            self.assertIn("Kushida-chan nữa", out)

    def test_11_post_editor_fixes_stutter_spelling_and_kanji_idiom(self):
        s = "“Đ, Đang xiết rồi!” “D, dừng lại!” Trường này là chế độ thực lực vi tôn."
        cleaned = smooth_vietnamese_flow(s)
        self.assertIn("“Đ-đang siết rồi!”", cleaned)
        self.assertIn("“D-dừng lại!”", cleaned)
        self.assertIn("chủ nghĩa thực lực", cleaned)

    def test_12_style_exemplar_multi_genre_and_compact_mode(self):
        from app.engine.memory.style_exemplar_store import exemplar_store
        xianxia_ex = exemplar_store.retrieve_style_exemplars(
            scene_tone="narrative_balanced",
            query_text="林动看着石碑，心中冷笑。",
            top_k=2,
            genre="xianxia",
        )
        self.assertTrue(xianxia_ex)
        self.assertTrue(any("xianxia" in ex.get("scene_tone", "") for ex in xianxia_ex))
        compact_block = exemplar_store.format_exemplars_for_prompt(xianxia_ex, compact=True)
        self.assertIn("[MỎ NEO VĂN PHONG XUẤT BẢN]", compact_block)
        self.assertLess(len(compact_block), 600)

    def test_13_auditor_accepts_natural_vietnamese_dialogue_particles(self):
        from app.engine.cleaner.literary_auditor import LiteraryQualityAuditor
        auditor = LiteraryQualityAuditor()
        text = "“Tôi chẳng trông mong gì ở cậu cả.”\n\n“Chuyện này coi như xong rồi.”"
        rep = auditor.evaluate_chapter(text, scene_type="dialogue_heavy")
        self.assertEqual(rep.flagged_paragraph_indices, [])

    def test_14_title_formatter_and_free_mode_title_no_pollinations(self):
        self.assertEqual(LLMRouter._format_vietnamese_title("bữa tiệc chiến thắng."), "Bữa tiệc chiến thắng")
        self.assertEqual(
            LLMRouter._format_vietnamese_title("chương 1:cấu trúc xã hội Nhật Bản."),
            "Chương 1: Cấu trúc xã hội Nhật Bản",
        )
        router = LLMRouter()

        async def run_title_check():
            with patch.object(router, "is_llm_available", new=AsyncMock(return_value=False)), \
                 patch.object(router, "_probe_ollama", new=AsyncMock(return_value=(False, []))), \
                 patch.object(router, "translate", new=AsyncMock(return_value=(True, "«bữa tiệc ăn mừng.»", {"provider": "kilo"}))) as m_tr:
                out = await router.translate_title_smart("祝勝会", source_lang="ja", genre="lightnovel", free_mode=True)
                self.assertEqual(out, "Bữa tiệc ăn mừng")
                self.assertFalse(m_tr.call_args.kwargs.get("allow_pollinations"))

        asyncio.run(run_title_check())

    def test_15_english_spacing_and_multiword_deduplication(self):
        from app.engine.parser.epub_parser import clean_ocr_text
        from app.engine.cleaner.post_editor import deduplicate_consecutive_words
        from app.engine.cleaner.literary_auditor import SafeVietnamesePostEditor

        en_cleaned = clean_ocr_text("Chapter 1:The Structure ofJapanese Society")
        self.assertEqual(en_cleaned, "Chapter 1: The Structure of Japanese Society")

        vi_dup = "Mất máu là nguy hiểm đến tính mạng đến tính mạng, nhưng phải bước từng bước từng bước."
        self.assertEqual(
            deduplicate_consecutive_words(vi_dup),
            "Mất máu là nguy hiểm đến tính mạng, nhưng phải bước từng bước từng bước.",
        )

        safe_out = SafeVietnamesePostEditor().post_edit(
            "Chương 1:Cấu trúc lớp học. Việc này nguy hiểm đến tính mạng đến tính mạng.",
            dominant_pov="first_person",
        )
        self.assertIn("Chương 1: Cấu trúc lớp học.", safe_out)
        self.assertIn("nguy hiểm đến tính mạng.", safe_out)


if __name__ == "__main__":
    unittest.main()
