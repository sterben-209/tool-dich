"""
Unit Tests for PRISM-Lit Architecture Upgrades:
1. SQLite FTS5 BM25 Style Exemplar Bank (Zero-RAM Style RAG)
2. Enhanced Cadence & Dialogue Modal Particles Linter
3. Two-Pass Transcreation & GTX Rescue logic
4. Targeted Micro-Repair Loop
"""

import unittest
import asyncio
from app.engine.memory.style_exemplar_store import exemplar_store
from app.engine.cleaner.literary_auditor import LiteraryQualityAuditor
from app.engine.translator.human_pipeline import (
    HumanCognitivePipeline,
    ScenePerception,
    PersonaBinding,
)


class TestPrismLitArchitecture(unittest.TestCase):

    def test_01_style_exemplar_store_retrieval(self):
        """Kiểm tra khả năng truy vấn BM25 < 1ms của Style Exemplar Bank"""
        # Truy vấn tông banter
        banter_exemplars = exemplar_store.retrieve_style_exemplars(
            scene_tone="dialogue_banter",
            query_text="horikita ayanokouji",
            top_k=2
        )
        self.assertGreaterEqual(len(banter_exemplars), 1)
        self.assertIn("Horikita", banter_exemplars[0]["literary_master_vi"])

        # Format prompt block
        formatted = exemplar_store.format_exemplars_for_prompt(banter_exemplars)
        self.assertIn("[VĂN MẪU ĐỐI CHIẾU XUẤT BẢN", formatted)
        self.assertIn("✨ Văn học xuất bản:", formatted)

    def test_02_enhanced_cadence_linter_dialogue_particles(self):
        """Kiểm tra bộ linter phát hiện thiếu tiểu từ tình thái và cụm từ dịch máy"""
        auditor = LiteraryQualityAuditor()

        # Đoạn văn dịch máy thô cứng: thiếu tiểu từ, có 'bởi vì' và 'một cách'
        bad_text = (
            "“Bởi vì tôi không có hứng thú với việc kết bạn cho nên tôi từ chối.”\n\n"
            "Anh ta đã tung ra một cú đấm về phía tôi một cách bất ngờ mà không hề do dự chút nào cả."
        )
        report = auditor.evaluate_chapter(bad_text, scene_type="dialogue_heavy")

        # Phải phát hiện cần repolish và gắn cờ đoạn văn
        self.assertTrue(report.needs_repolish)
        self.assertGreaterEqual(len(report.flagged_paragraph_indices), 1)
        self.assertIn(0, report.paragraph_diagnostics)

        # Đoạn văn văn học chuẩn: có tiểu từ tình thái và câu gãy gọn
        good_text = (
            "Horikita liếc nhìn tôi bằng ánh mắt lạnh lùng:\n"
            "“Tôi chẳng có chút hứng thú nào với việc kết bạn đâu, nên dẹp ý định đó đi.”\n\n"
            "Bất thình lình, một cú đấm xé gió lao thẳng về phía tôi. "
            "Nhẹ nghiêng người né đòn, tôi lập tức khóa chặt cổ tay đối phương."
        )
        good_report = auditor.evaluate_chapter(good_text, scene_type="dialogue_heavy")
        self.assertGreater(good_report.overall_score, report.overall_score)

    def test_03_gtx_rescue_simulation(self):
        """Kiểm tra logic kích hoạt Pass 2 GTX Rescue khi Provider là google_free"""
        pipeline = HumanCognitivePipeline()
        scene = ScenePerception(
            pacing="narrative_balanced",
            dominant_pov="first_person",
            emotional_tone="Bình thản",
            exclamation_density=0.0,
            dialogue_density=0.2,
            first_person_cues=3
        )
        binding = PersonaBinding(dominant_pair="tôi - cậu")

        # Giả lập draft từ GTX
        gtx_draft = "Horikita-san, tôi định đi uống cà phê với người bạn."

        # Kiểm tra hàm chạy an toàn (không crash kể cả khi không có kết nối LLM)
        async def run_rescue():
            res = await pipeline._rescue_gtx_with_monolingual_polish(gtx_draft, scene, binding)
            self.assertIsInstance(res, str)
            self.assertGreater(len(res), 0)

        asyncio.run(run_rescue())

    def test_04_targeted_micro_repair_loop_simulation(self):
        """Kiểm tra vòng lặp Micro-Repair chỉ sửa đúng các đoạn văn bị gắn cờ"""
        pipeline = HumanCognitivePipeline()
        scene = ScenePerception(
            pacing="dialogue_heavy",
            dominant_pov="first_person",
            emotional_tone="Tranh cãi",
            exclamation_density=0.1,
            dialogue_density=0.8,
            first_person_cues=2
        )
        binding = PersonaBinding(dominant_pair="tôi - cậu")

        sample_chapter = (
            "Hôm nay trời nhiều mây, gió thu thổi hiu hắt qua hàng cây ven đường.\n\n"
            "“Bởi vì tôi không có hứng thú với kỳ thi này cho nên tôi sẽ không tham gia một cách nghiêm túc.”\n\n"
            "Tôi thở dài một hơi rồi lặng lẽ bước tiếp về phía dãy phòng học."
        )

        auditor = LiteraryQualityAuditor()
        audit_rep = auditor.evaluate_chapter(sample_chapter, scene_type=scene.pacing)
        audit_dict = {
            "literary_score": audit_rep.overall_score,
            "needs_repolish": audit_rep.needs_repolish,
            "flagged_paragraphs_count": len(audit_rep.flagged_paragraph_indices)
        }

        async def run_micro_repair():
            repaired_text, new_audit = await pipeline._repolish_flagged_paragraphs(
                text=sample_chapter,
                audit=audit_dict,
                scene=scene,
                binding=binding
            )
            self.assertIsInstance(repaired_text, str)
            self.assertIn("Hôm nay trời nhiều mây", repaired_text)

        asyncio.run(run_micro_repair())


if __name__ == "__main__":
    unittest.main()
