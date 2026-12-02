# File: app/engine/translator/human_pipeline_v2_integration.py
from __future__ import annotations

import sqlite3
from typing import Any, Optional, Union

from app.engine.cleaner.knowledge_graph import LightweightKnowledgeGraph
from app.engine.cleaner.literary_auditor import (
    LiteraryQualityAuditor,
    SafeVietnamesePostEditor,
)
from app.engine.router.local_slm_provider import LocalGGUFProvider


class UpgradedCognitivePipelineMixin:
    """
    Mixin nâng cấp cho HumanCognitivePipeline tại app/engine/translator/human_pipeline.py.
    Kết nối Đồ thị Tri thức FTS5 (Giai đoạn 2), SafeVietnamesePostEditor (Giai đoạn 4)
    và LiteraryQualityAuditor + Local SLM Selective Re-Polishing (Giai đoạn 5).
    """

    def __init__(
        self,
        read_conn: sqlite3.Connection,
        local_slm: Optional[LocalGGUFProvider] = None,
    ) -> None:
        self.kg = LightweightKnowledgeGraph(read_conn)
        self.kg.ensure_schema()
        self.post_editor = SafeVietnamesePostEditor()
        self.auditor = LiteraryQualityAuditor()
        self.local_slm = local_slm or LocalGGUFProvider()

    def build_stage2_enriched_context(
        self,
        novel_id: Union[str, int],
        chapter_number: int,
        raw_text: str,
        novel_characters: list[dict[str, Any]],
        rolling_narrative_context: str,
    ) -> tuple[str, list[str]]:
        """
        Giai đoạn 2 nâng cấp: Quét nhân vật xuất hiện trong chương, truy vấn SQLite FTS5
        trong < 1ms và hợp nhất với Rolling Narrative Memory.
        """
        active_chars = self.kg.detect_active_entities(raw_text, novel_characters)
        kg_bundle = self.kg.query_long_range_context(
            novel_id=novel_id,
            current_chapter_number=chapter_number,
            active_character_names=active_chars,
        )
        kg_prompt_block = kg_bundle.to_prompt_section()
        combined_context = "\n\n".join(
            part for part in (rolling_narrative_context, kg_prompt_block) if part
        )
        return combined_context, active_chars

    async def execute_stage4_and_stage5(
        self,
        novel_id: Union[str, int],
        chapter_number: int,
        raw_text: str,
        draft_translated_text: str,
        scene_type: str,
        dominant_pov: str,
        active_chars: list[dict[str, Any]] | list[str],
        system_context: str,
    ) -> dict[str, Any]:
        """
        Giai đoạn 4 & 5 nâng cấp:
        - Chạy SafeVietnamesePostEditor (bảo vệ từ ghép & câu đảo ngữ).
        - Chấm điểm thẩm mỹ văn phong tự động (LiteraryQualityAuditor).
        - Nếu có đoạn văn dưới ngưỡng (< 72.0 điểm) và Local SLM sẵn sàng, tự động
          viết lại đúng các đoạn bị gắn cờ.
        - Kiểm tra cổng toàn vẹn (Audit Gate >= 70% số đoạn gốc) và trích xuất
          sự kiện mới vào Đồ thị Tri thức.
        """
        if not draft_translated_text or not draft_translated_text.strip():
            return {
                "integrity_passed": False,
                "translated_text": "",
                "literary_score": 0.0,
                "audit_diagnostics": ["Bản dịch rỗng (Blocked by Audit Gate)"],
                "extracted_events": [],
            }

        polished_text = self.post_editor.post_edit(
            draft_translated_text, dominant_pov=dominant_pov
        )

        audit_report = self.auditor.evaluate_chapter(
            polished_text, scene_type=scene_type, repolish_threshold=72.0
        )

        if audit_report.needs_repolish and audit_report.flagged_paragraph_indices:
            paragraphs = [p.strip() for p in polished_text.split("\n") if p.strip()]
            repolished_paragraphs = await self.local_slm.repolish_flagged_paragraphs(
                paragraphs=paragraphs,
                flagged_indices=audit_report.flagged_paragraph_indices,
                system_context=system_context,
                dominant_pov=dominant_pov,
            )
            polished_text = "\n\n".join(repolished_paragraphs)
            audit_report = self.auditor.evaluate_chapter(
                polished_text, scene_type=scene_type, repolish_threshold=72.0
            )

        src_paras = [p.strip() for p in raw_text.split("\n") if p.strip()]
        dst_paras = [p.strip() for p in polished_text.split("\n") if p.strip()]
        ratio = len(dst_paras) / max(len(src_paras), 1)
        integrity_passed = bool(polished_text.strip()) and (ratio >= 0.70)

        char_names = [
            c["name"] if isinstance(c, dict) else str(c) for c in active_chars
        ]
        extracted_events = (
            self.kg.extract_events_heuristic(
                novel_id=novel_id,
                chapter_number=chapter_number,
                translated_text=polished_text,
                active_character_names=char_names,
            )
            if integrity_passed
            else []
        )

        return {
            "integrity_passed": integrity_passed,
            "translated_text": polished_text,
            "literary_score": audit_report.overall_score,
            "mt_marker_per_1k": audit_report.mt_marker_per_1k,
            "sentence_length_cv": audit_report.sentence_length_cv,
            "flagged_paragraphs": audit_report.flagged_paragraph_indices,
            "audit_diagnostics": audit_report.diagnostics,
            "extracted_events": extracted_events,
        }
