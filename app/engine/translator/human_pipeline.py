import re
import time
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field

from app.core.logger import logger
from app.engine.prompts.templates import build_system_prompt
from app.engine.router.llm_router import router as llm_router
from app.engine.cleaner.literary_auditor import (
    SafeVietnamesePostEditor,
    LiteraryQualityAuditor,
    LiteraryAuditReport,
)
from app.engine.cleaner.post_editor import (
    refiner_clean_loanwords_and_polysemy,
    refiner_fix_japanese_suffixes,
    refiner_fix_dialogue_pronoun_gender,
    refiner_harmonize_dialogue_pronouns,
    refiner_fix_narrative_female_pronouns,
    refiner_merge_orphan_dialogue_tags,
    harmonize_narrative_pov,
    smooth_vietnamese_flow,
    deduplicate_consecutive_words
)
from app.engine.cleaner.entity_annotator import annotate_text_sync
from app.engine.memory.style_exemplar_store import exemplar_store


@dataclass
class ScenePerception:
    """Kết quả Giai đoạn 1: Đọc cảm thụ bối cảnh, nhịp độ & góc nhìn (POV)"""
    pacing: str  # action_fast, dialogue_heavy, introspective_slow, narrative_balanced
    dominant_pov: str  # first_person, third_person
    emotional_tone: str
    exclamation_density: float
    dialogue_density: float
    first_person_cues: int


@dataclass
class PersonaBinding:
    """Kết quả Giai đoạn 2: Định vị xưng hô, hồ sơ nhân vật & quan hệ tình huống"""
    dominant_pair: str
    characters: List[Dict[str, Any]] = field(default_factory=list)
    character_relations: List[Dict[str, Any]] = field(default_factory=list)
    female_characters: List[str] = field(default_factory=list)
    male_characters: List[str] = field(default_factory=list)
    relationship_notes: List[str] = field(default_factory=list)


class HumanCognitivePipeline:
    """
    Quy Trình Dịch Thuật Mô Phỏng Não Bộ Dịch Giả Con Người (5 Giai Đoạn Nhận Thức):
    - Giai đoạn 1: Đọc cảm thụ bối cảnh, nhịp độ & tông giọng (Global Sense & Tone Apperception).
    - Giai đoạn 2: Định vị xưng hô, hồ sơ nhân vật & quan hệ tình huống (Persona & Relational Binding).
    - Giai đoạn 3: Thoát ly ngữ pháp nguồn, dịch theo ý niệm & hình ảnh tinh thần (De-verbalization & Sense Translation).
    - Giai đoạn 4: Gọt giũa nhạc điệu, khử triệt để mùi dịch máy & cân bằng câu văn (Cadence & Literary Polish).
    - Giai đoạn 5: Thẩm định toàn vẹn nội dung, chú thích & chuẩn hóa thuật ngữ (Integrity & Consistency Audit).
    """

    def stage1_perceive_scene_and_tone(
        self,
        original_text: str,
        genre: str = "lightnovel",
        context_summary: Optional[str] = None
    ) -> ScenePerception:
        """
        GIAI ĐOẠN 1: Đọc Cảm Thụ Tổng Thể & Thiết Lập Bối Cảnh.
        Phân tích nhịp độ (pacing), góc nhìn (POV) và âm hưởng cảm xúc (tone) của phân cảnh.
        """
        text_len = max(len(original_text), 1)

        # 1. Đo lường mật độ đối thoại & câu cảm thán
        exclamation_count = len(re.findall(r'[!！?？—―]', original_text))
        dialogue_quotes_count = len(re.findall(r'[「」“”"\'«»]', original_text))
        
        exclamation_density = (exclamation_count / text_len) * 1000
        dialogue_density = (dialogue_quotes_count / text_len) * 1000

        # 2. Nhận diện góc nhìn người kể (POV: First Person vs Third Person)
        # Loại bỏ lời thoại trong ngoặc để tránh đếm nhầm đại từ "I / 我 / 俺" bên trong câu thoại ở truyện ngôi thứ 3
        narration_only = re.sub(r'「[^」]*」|『[^』]*』|“[^”]*”|"[^"]*"', ' ', original_text)
        first_person_patterns = [
            r'(?:俺|僕|私|あたし|自分)',  # Japanese
            r'\b(?:I|my|me|myself|mine)\b',  # English
            r'(?:我|俺)'  # Chinese
        ]
        fp_cues = 0
        for pat in first_person_patterns:
            fp_cues += len(re.findall(pat, narration_only, flags=re.IGNORECASE))

        dominant_pov = "first_person" if fp_cues >= 2 else "third_person"

        # 3. Phân loại nhịp độ (Pacing)
        if exclamation_density > 15 or "ヤバい" in original_text or "血" in original_text or "die" in original_text.lower():
            pacing = "action_fast"
            tone = "Kịch tính, sinh tử, dồn dập, đau đớn"
        elif dialogue_density > 20:
            pacing = "dialogue_heavy"
            tone = "Sôi nổi, giàu tính đối thoại, tươi sáng"
        elif original_text.count("\n\n") > 15:
            pacing = "introspective_slow"
            tone = "Trầm lắng, giàu độc thoại nội tâm và suy tư"
        else:
            pacing = "narrative_balanced"
            tone = {
                "lightnovel": "Thanh xuân, nhẹ nhàng, giàu cảm xúc",
                "xianxia": "Cổ kính, hào hùng, trầm mặc thâm sâu",
                "urban": "Hiện đại, gãy gọn, tự nhiên đời thường",
                "fantasy": "Trang trọng, sử thi phương Tây kỳ ảo"
            }.get(genre, "Văn học tự nhiên")

        logger.info(f"[Human Pipeline - Stage 1] Cảm thụ phân cảnh: Pacing='{pacing}', POV='{dominant_pov}', Tone='{tone}'")
        return ScenePerception(
            pacing=pacing,
            dominant_pov=dominant_pov,
            emotional_tone=tone,
            exclamation_density=round(exclamation_density, 2),
            dialogue_density=round(dialogue_density, 2),
            first_person_cues=fp_cues
        )

    def stage2_bind_personas_and_relations(
        self,
        genre: str,
        novel_characters: Optional[List[Dict[str, Any]]] = None,
        character_relations: Optional[List[Dict[str, Any]]] = None,
        default_pronoun_pair: Optional[str] = "tôi - cậu",
        scene: Optional[ScenePerception] = None
    ) -> PersonaBinding:
        """
        GIAI ĐOẠN 2: Định Vị Xưng Hô & Hồ Sơ Nhân Vật.
        Thiết lập bản đồ quan hệ nhân vật và cặp đại từ chi phối.
        """
        female_names = []
        male_names = []
        rel_notes = []

        if novel_characters:
            for c in novel_characters:
                name = c.get("name", "")
                gender = c.get("gender", "unknown")
                if gender == "female":
                    female_names.append(name)
                elif gender == "male":
                    male_names.append(name)
                
                # Ghi nhận đại từ riêng nếu có
                if c.get("pronoun_self") and c.get("pronoun_other"):
                    rel_notes.append(f"{name}: xưng '{c['pronoun_self']}', gọi người khác là '{c['pronoun_other']}'")

        if character_relations:
            for r in character_relations:
                ca = r.get("char_a", "")
                cb = r.get("char_b", "")
                rel = r.get("relation_type", "")
                p_ab = r.get("pronoun_a_to_b", "")
                p_ba = r.get("pronoun_b_to_a", "")
                note = r.get("context_note", "")
                rel_notes.append(f"{ca} <-> {cb}: {rel} ({ca} xưng '{p_ab}', gọi {cb} là '{p_ba}')" + (f" - {note}" if note else ""))

        pair = default_pronoun_pair or "tôi - cậu"
        if genre == "xianxia" and pair == "tôi - cậu":
            pair = "huynh - đệ / đạo hữu"

        logger.info(f"[Human Pipeline - Stage 2] Định vị xưng hô: Cặp chính='{pair}', Nữ={len(female_names)}, Nam={len(male_names)}, Quan hệ={len(character_relations or [])}")
        return PersonaBinding(
            dominant_pair=pair,
            characters=novel_characters or [],
            character_relations=character_relations or [],
            female_characters=female_names,
            male_characters=male_names,
            relationship_notes=rel_notes
        )

    @staticmethod
    def _query_knowledge_graph_context(
        novel_id: Optional[str],
        chapter_index: int,
        original_text: str,
        novel_characters: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Truy vấn Đồ thị Tri thức FTS5 (<1ms) để lấy quan hệ & sự kiện dài hạn."""
        if not novel_id:
            return ""
        try:
            import sqlite3
            from app.core.config import DB_PATH
            from app.engine.cleaner.knowledge_graph import LightweightKnowledgeGraph

            if not DB_PATH.exists():
                return ""
            conn = sqlite3.connect(str(DB_PATH), timeout=1.0)
            try:
                kg = LightweightKnowledgeGraph(conn)
                kg.ensure_schema()
                active_chars = kg.detect_active_entities(original_text, novel_characters or [])
                bundle = kg.query_long_range_context(
                    novel_id=novel_id,
                    current_chapter_number=chapter_index,
                    active_character_names=active_chars,
                )
                return bundle.to_prompt_section()
            finally:
                conn.close()
        except Exception as e:
            logger.debug(f"[Human Pipeline] Bỏ qua truy vấn Knowledge Graph: {e}")
            return ""

    @staticmethod
    def _split_paragraphs_into_chunks(text: str, max_chars: int = 4500) -> List[str]:
        """Tách văn bản dài thành các khối theo ranh giới đoạn văn."""
        paras = [p.strip() for p in text.split("\n") if p.strip()]
        if not paras:
            return [text]
        chunks: List[str] = []
        current: List[str] = []
        curr_len = 0
        for p in paras:
            if curr_len + len(p) > max_chars and current:
                chunks.append("\n\n".join(current))
                current = [p]
                curr_len = len(p)
            else:
                current.append(p)
                curr_len += len(p) + 2
        if current:
            chunks.append("\n\n".join(current))
        return chunks

    async def stage3_deverbalize_and_translate(
        self,
        original_text: str,
        original_title: str,
        genre: str,
        source_lang: str,
        scene: ScenePerception,
        binding: PersonaBinding,
        glossary_items: Optional[List[Dict[str, str]]] = None,
        context_summary: Optional[str] = None,
        world_setting: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        novel_id: Optional[str] = None,
        chapter_index: int = 1,
        free_mode: Optional[bool] = None,
    ) -> Tuple[bool, str, str, Dict[str, Any]]:
        """
        GIAI ĐOẠN 3: Thoát Ly Ngữ Pháp Nguồn & Dịch Nghĩa Hình Tượng.
        Truyền khung cảm thụ của Giai đoạn 1 & 2 vào hệ thống dịch AI/MT,
        kết hợp Đồ thị Tri thức FTS5 và Sliding Context cho chương dài.
        """
        start_time = time.time()

        # Dịch tiêu đề thông minh bằng LLM nếu có, fallback GTX nếu offline
        translated_title = await llm_router.translate_title_smart(
            original_title,
            source_lang=source_lang,
            genre=genre,
            provider=provider,
            model=model,
            free_mode=free_mode,
        )
        if not translated_title:
            translated_title = original_title

        # Kết hợp Rolling Narrative Memory với Đồ thị Tri thức FTS5 (Giai đoạn 2 nâng cao)
        kg_block = self._query_knowledge_graph_context(
            novel_id=novel_id,
            chapter_index=chapter_index,
            original_text=original_text,
            novel_characters=binding.characters,
        )
        merged_context = "\n\n".join(part for part in (context_summary, kg_block) if part) or None

        # Chọn chế độ Prompt gọn (~2.5KB) nếu chạy Pollinations / Local SLM / Free không có key pool lớn
        await llm_router.reload_keys()
        has_large_ctx_cloud = (provider in ("gemini", "deepseek")) or (
            provider in (None, "free") and len(llm_router.gemini_pool.keys) > 0
        )

        # Xây dựng System Prompt nhận thức cho LLM với hồ sơ nhân vật đầy đủ từ Story Bible
        system_prompt = build_system_prompt(
            genre=genre,
            source_lang=source_lang,
            glossary_items=glossary_items,
            context_summary=merged_context,
            story_characters=binding.characters,
            character_relations=binding.character_relations,
            world_setting=world_setting,
            default_pronouns=binding.dominant_pair,
            compact=not has_large_ctx_cloud,
        )

        # Bổ sung chỉ dẫn cảm thụ nhận thức từ Giai đoạn 1 vào Prompt
        cognitive_directive = (
            f"\n\n### CẢM THỤ PHÂN CẢNH:\n"
            f"- Tông: {scene.emotional_tone} | Ngôi kể: {'Ngôi thứ nhất (Tôi/Mình)' if scene.dominant_pov == 'first_person' else 'Ngôi thứ ba'} | Nhịp: {scene.pacing}."
        )

        # Tầng 1 PRISM-Lit: Bơm mỏ neo văn mẫu xuất bản từ SQLite FTS5 BM25 (đầy đủ với context lớn, 1 mẫu gọn với Free/Local)
        try:
            exemplars = exemplar_store.retrieve_style_exemplars(
                scene_tone=scene.pacing,
                query_text=original_text[:300],
                top_k=2 if has_large_ctx_cloud else 1,
                genre=genre,
            )
            exemplar_block = exemplar_store.format_exemplars_for_prompt(
                exemplars, compact=not has_large_ctx_cloud
            )
            if exemplar_block:
                cognitive_directive += f"\n\n{exemplar_block}"
        except Exception as e:
            logger.warning(f"[Human Pipeline] Không thể nạp văn mẫu từ FTS5: {e}")

        full_system_prompt = system_prompt + cognitive_directive

        # Loại bỏ dòng tiêu đề lặp lại ở đầu thân chương (vd: '○日本社会の仕組み') nếu trùng original_title
        body_to_translate = original_text.strip()
        first_nl = body_to_translate.find("\n")
        if first_nl > 0 and original_title:
            first_line = body_to_translate[:first_nl].strip().lstrip("○●・# ").strip()
            norm_title = original_title.strip().lstrip("○●・# ").strip()
            if first_line and norm_title and first_line == norm_title:
                body_to_translate = body_to_translate[first_nl:].strip()

        # Phân đoạn thông minh kèm Sliding Context cho các chương dài (bảo toàn 100% nội dung & mạch văn)
        # - Key pool lớn (Gemini/DeepSeek): 16,000 ký tự/khối
        # - Pollinations riêng lẻ: 1,800 ký tự (tránh giới hạn output ~4,800 ký tự Việt)
        # - Kilo/OVH/Ollama/Groq: 4,200 ký tự/khối (cân bằng tốc độ 15-25s/chương & ngữ cảnh)
        if has_large_ctx_cloud:
            chunk_limit = 16000
        elif provider == "pollinations":
            chunk_limit = 1800 if source_lang in ("ja", "zh") else 2600
        else:
            chunk_limit = 4200

        if provider in ("google_free", "gtx") or len(body_to_translate) <= chunk_limit:
            success, draft_text, meta = await llm_router.translate(
                system_prompt=full_system_prompt,
                user_content=body_to_translate,
                provider=provider,
                model=model,
                glossary_items=glossary_items,
                novel_characters=binding.characters,
                pronoun_pair=binding.dominant_pair,
                run_post_editor=False,
                free_mode=free_mode,
            )
        else:
            chunks = self._split_paragraphs_into_chunks(body_to_translate, max_chars=chunk_limit)
            logger.info(f"[Human Pipeline - Stage 3] Chương dài ({len(body_to_translate)} ký tự) -> Chia thành {len(chunks)} khối kèm Sliding Context.")
            translated_parts: List[str] = []
            sliding_tail = ""
            meta = {}
            success = True
            for c_idx, chunk in enumerate(chunks, 1):
                chunk_sys = full_system_prompt
                if sliding_tail:
                    chunk_sys += (
                        f"\n\n### NGỮ CẢNH NỐI TIẾP TỪ ĐOẠN VỪA DỊCH (GIỮ LIỀN MẠCH XƯNG HÔ & TÔNG GIỌNG):\n{sliding_tail}"
                    )
                ok_c, out_c, meta_c = await llm_router.translate(
                    system_prompt=chunk_sys,
                    user_content=chunk,
                    provider=provider,
                    model=model,
                    glossary_items=glossary_items,
                    novel_characters=binding.characters,
                    pronoun_pair=binding.dominant_pair,
                    run_post_editor=False,
                    free_mode=free_mode,
                )
                if not ok_c or not out_c.strip():
                    success = False
                    draft_text = out_c
                    meta = meta_c
                    break
                meta = meta_c
                translated_parts.append(out_c.strip())
                paras_c = [p.strip() for p in out_c.split("\n\n") if p.strip()]
                sliding_tail = "\n\n".join(paras_c[-2:])[-500:]
            if success:
                draft_text = "\n\n".join(translated_parts)
                meta["chunks_count"] = len(chunks)

        elapsed = round(time.time() - start_time, 2)
        logger.info(f"[Human Pipeline - Stage 3] Hoàn thành dịch thô thoát ý (Provider={meta.get('provider')}, {elapsed}s)")
        return success, translated_title, draft_text, meta

    def stage4_polish_cadence_and_flow(
        self,
        draft_text: str,
        scene: ScenePerception,
        binding: PersonaBinding
    ) -> str:
        """
        GIAI ĐOẠN 4: Gọt Giũa Nhạc Điệu & Ngữ Cảm Tiếng Việt.
        Đọc lại bản dịch, gọt bỏ câu rườm rà, khử mùi dịch máy và cân bằng nhạc điệu.
        """
        # Làm sạch ký tự vô hình và trích xuất JSON nếu engine trả nhầm
        text = (
            draft_text.replace('\u200b', '')
                      .replace('\u200c', '')
                      .replace('\u200d', '')
                      .replace('\ufeff', '')
                      .replace('\xa0', ' ')
        )
        if text.strip().startswith("{") and ('"role":' in text or '"reasoning":' in text):
            try:
                import json
                parsed = json.loads(text.strip())
                if isinstance(parsed, dict) and parsed.get("content"):
                    text = str(parsed["content"])
            except Exception:
                pass

        # 4.1 Chuẩn hóa ngôi kể POV nhất quán (khử hiện tượng anh ta vs tôi)
        if scene.dominant_pov == "first_person":
            text = harmonize_narrative_pov(text, dominant_pov=scene.dominant_pov)

        # 4.2 Làm mượt câu văn tiếng Việt, khử cấu trúc bị động máy móc
        text = smooth_vietnamese_flow(text)

        # 4.3 Sửa danh xưng tiếng Nhật (-san, -kun, -chan, -sama)
        text = refiner_fix_japanese_suffixes(text)

        # 4.4 Sửa lỗi đại từ giới tính trong đối thoại theo Story Bible
        text = refiner_fix_dialogue_pronoun_gender(
            text,
            female_names=binding.female_characters,
            pronoun_pair=binding.dominant_pair
        )

        # 4.5 Đồng bộ hóa đại từ trong hội thoại bạn bè
        text = refiner_harmonize_dialogue_pronouns(text, pronoun_pair=binding.dominant_pair)

        # 4.6 Chuẩn hóa đại từ ngôi thứ ba trong lời kể cho nhân vật nữ
        text = refiner_fix_narrative_female_pronouns(text, female_names=binding.female_characters)

        # 4.7 Ghép các lời dẫn thoại bị rớt dòng
        text = refiner_merge_orphan_dialogue_tags(text)

        # 4.7 Sửa từ mượn hiện đại, thành ngữ và từ đa nghĩa
        text = refiner_clean_loanwords_and_polysemy(text)

        # 4.8 Hậu kỳ bảo toàn cấu trúc & che chắn từ ghép (Span Masking)
        safe_editor = SafeVietnamesePostEditor()
        text = safe_editor.post_edit(text, dominant_pov=scene.dominant_pov)

        # 4.9 Khử từ lặp cơ học do va chạm thế chỗ regex
        text = deduplicate_consecutive_words(text)

        logger.info(f"[Human Pipeline - Stage 4] Đã hoàn thành gọt giũa nhạc điệu & khử mùi dịch máy.")
        return text

    def stage5_audit_integrity_and_glossary(
        self,
        polished_text: str,
        original_text: str,
        glossary_items: Optional[List[Dict[str, str]]] = None,
        scene_pacing: str = "narrative_balanced"
    ) -> Tuple[str, Dict[str, Any]]:
        """
        GIAI ĐOẠN 5: Thẩm Định Toàn Vẹn & Đối Chiếu Thuật Ngữ.
        Ép buộc thuật ngữ bắt buộc (Glossary Enforcement), gắn chú thích tác phẩm kinh điển
        và chấm điểm thẩm mỹ văn phong tự động (LiteraryQualityAuditor).
        """
        text = polished_text

        # 5.1 Nhận diện tác phẩm kinh điển & gắn chú thích dịch giả
        text = annotate_text_sync(text)

        # 5.2 Bắt buộc áp dụng Danh mục Thuật ngữ (Glossary Enforcement)
        applied_terms_count = 0
        if glossary_items:
            for item in glossary_items:
                orig = item.get("original_term", "")
                trans = item.get("translated_term", "")
                if orig and trans and orig.lower() in text.lower():
                    pattern = re.compile(re.escape(orig), re.IGNORECASE)
                    text = pattern.sub(trans, text)
                    applied_terms_count += 1

        # 5.3 Thẩm định tỷ lệ toàn vẹn đoạn văn (Paragraph Integrity Audit)
        orig_paras = [p for p in original_text.split("\n\n") if p.strip()]
        trans_paras = [p for p in text.split("\n\n") if p.strip()]

        # 5.4 Chấm điểm thẩm mỹ văn phong tự động Qlit
        auditor = LiteraryQualityAuditor()
        audit_report = auditor.evaluate_chapter(text, scene_type=scene_pacing)

        audit_metrics = {
            "orig_paragraphs": len(orig_paras),
            "trans_paragraphs": len(trans_paras),
            "applied_glossary_terms": applied_terms_count,
            "integrity_passed": len(trans_paras) >= max(1, int(len(orig_paras) * 0.7)),
            "literary_score": audit_report.overall_score,
            "mt_marker_per_1k": audit_report.mt_marker_per_1k,
            "passive_per_1k": audit_report.passive_per_1k,
            "sentence_length_cv": audit_report.sentence_length_cv,
            "diagnostics": audit_report.diagnostics,
            "needs_repolish": audit_report.needs_repolish,
            "flagged_paragraphs_count": len(audit_report.flagged_paragraph_indices),
        }

        logger.info(f"[Human Pipeline - Stage 5] Thẩm định toàn vẹn: {audit_metrics['trans_paragraphs']}/{audit_metrics['orig_paragraphs']} đoạn, {applied_terms_count} thuật ngữ. Điểm thẩm mỹ: {audit_report.overall_score}/100.")
        return text, audit_metrics

    async def _rescue_gtx_with_monolingual_polish(
        self,
        draft_text: str,
        scene: ScenePerception,
        binding: PersonaBinding,
        genre: str = "lightnovel",
        source_lang: str = "ja",
        free_mode: Optional[bool] = None,
    ) -> str:
        """
        Cơ chế GTX Rescue (Pass 2 Monolingual Polish):
        Biến bản dịch thô cơ học từ Google GTX thành văn phong xuất bản mượt mà bằng LLM (KHÔNG gọi lại GTX).
        """
        logger.info("[Human Pipeline - GTX Rescue] Kích hoạt Pass 2 Monolingual Polish cho bản dịch Google GTX...")
        genre_label = {
            "xianxia": "Tiên Hiệp / Cổ Phong Hán Việt hào hùng",
            "urban": "Đô Thị hiện đại gãy gọn tự nhiên",
            "fantasy": "Tây Phương Huyền Huyễn trang trọng",
            "western_fantasy": "Tây Phương Huyền Huyễn trang trọng",
            "lightnovel": "Light Novel học đường tự nhiên, giàu nhạc điệu",
            "modern_school": "Light Novel học đường tự nhiên, giàu nhạc điệu",
        }.get(genre, "Văn học tiểu thuyết xuất bản mượt mà")

        extra_rule = (
            "4. Giữ nguyên các kính ngữ tiếng Nhật đính kèm tên riêng dạng [Tên]-[kính ngữ] (như Horikita-san~, Ayanokouji-kun, Kushida-chan).\n"
            if source_lang == "ja" or genre in ("lightnovel", "modern_school")
            else "4. Bảo toàn tên riêng, danh hiệu và thuật ngữ chuyên ngành của nguyên tác.\n"
        )

        rescue_prompt = (
            "Bạn là Biên tập viên văn học tiểu thuyết xuất bản hàng đầu Việt Nam.\n"
            f"Dưới đây là một bản dịch tiếng Việt thô. Nhiệm vụ của bạn là BIÊN TẬP & NHUẬN SẮC lại toàn bộ văn bản sang phong cách {genre_label}.\n\n"
            "QUY TẮC BẮT BUỘC:\n"
            "1. Giữ nguyên 100% ngữ nghĩa, cốt truyện và thứ tự các đoạn văn.\n"
            f"2. Ngôi kể chủ đạo: {'Ngôi thứ nhất (Tôi/Mình)' if scene.dominant_pov == 'first_person' else 'Ngôi thứ ba'}.\n"
            f"3. Cặp đại từ xưng hô chính: {binding.dominant_pair}.\n"
            f"{extra_rule}"
            "5. Khử triệt để mùi dịch máy & convert: tuyệt đối không dùng 'bởi vì tôi không có hứng thú', 'một cách', 'được cho là', 'bên trong nội tâm', 'vô pháp'.\n"
            "6. Hội thoại phải tự nhiên, thêm các tiểu từ tình thái phù hợp (sao, đấy, nhỉ, nhé, chứ, à, ư, nha, nè).\n"
            "7. CHỈ TRẢ VỀ VĂN BẢN TIẾNG VIỆT ĐÃ ĐƯỢC TRAU CHUỐT, không kèm giải thích hay markdown codeblock."
        )
        try:
            success, polished, _ = await llm_router.translate(
                system_prompt=rescue_prompt,
                user_content=draft_text,
                temperature=0.3,
                run_post_editor=True,
                novel_characters=binding.characters,
                pronoun_pair=binding.dominant_pair,
                allow_google_fallback=False,
                free_mode=free_mode,
            )
            if success and polished and len(polished.strip()) > len(draft_text) * 0.5:
                logger.info("[Human Pipeline - GTX Rescue] Đã nâng cấp thành công văn bản GTX thành văn học xuất bản!")
                return polished
        except Exception as e:
            logger.warning(f"[Human Pipeline - GTX Rescue] Lỗi trong quá trình cứu hộ: {e}")
        return draft_text

    async def _repolish_flagged_paragraphs(
        self,
        text: str,
        audit: Dict[str, Any],
        scene: ScenePerception,
        binding: PersonaBinding,
        novel_characters: Optional[List[Dict[str, Any]]] = None,
        free_mode: Optional[bool] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """
        Vòng lặp Micro-Repair Loop (Tầng 4 PRISM-Lit):
        Trích xuất các đoạn bị đánh dấu điểm thấp để gọt giũa vi mô (~200 token) qua LLM/Local SLM,
        tuyệt đối không fallback sang Google GTX.
        """
        paragraphs = text.split("\n\n")
        auditor = LiteraryQualityAuditor()
        report = auditor.evaluate_chapter(text, scene_type=scene.pacing)

        flagged_indices = report.flagged_paragraph_indices
        if not flagged_indices:
            return text, audit

        target_indices = [idx for idx in flagged_indices if idx < len(paragraphs)][:4]
        if not target_indices:
            return text, audit

        logger.info(f"[Human Pipeline - Micro-Repair] Kích hoạt trau chuốt vi mô cho {len(target_indices)} đoạn văn bị điểm thấp: {target_indices}")

        snippets_to_fix = []
        for order, idx in enumerate(target_indices, 1):
            para_content = paragraphs[idx].strip()
            diag_reasons = report.paragraph_diagnostics.get(idx, ["Cần tái cấu trúc nhịp câu gãy gọn"])
            reasons_str = "; ".join(diag_reasons)
            snippets_to_fix.append(f"[ĐOẠN {order}] (Lỗi cần khắc phục: {reasons_str}):\n{para_content}")

        snippets_input = "\n\n".join(snippets_to_fix)

        micro_system_prompt = (
            "Bạn là Biên tập viên văn học tiểu thuyết xuất bản.\n"
            "Nhiệm vụ: Viết lại các đoạn văn tiếng Việt bị lỗi dịch máy dưới đây thành văn phong tự nhiên, gãy gọn, giàu nhạc điệu.\n\n"
            "HƯỚNG DẪN BIÊN TẬP:\n"
            f"- Tông cảm xúc phân cảnh: {scene.emotional_tone} | Pacing: {scene.pacing}.\n"
            "- Bỏ triệt để các cụm dịch máy: 'một cách', 'được cho là', 'bởi vì' ở đầu câu thoại, 'cô bạn/cậu bạn' trước tên riêng, 'bên trong nội tâm', 'vô pháp'.\n"
            "- Ngắt câu dài thành các câu ngắn đan xen nhịp nhàng.\n"
            "- Câu thoại: bổ sung tiểu từ tình thái tiếng Việt tự nhiên (sao, đấy, nhỉ, nhé, chứ, à, cơ mà...).\n"
            "ĐỊNH DẠNG ĐẦU RA BẮT BUỘC:\n"
            "Trả về đúng số lượng đoạn văn đã sửa, mỗi đoạn bắt đầu bằng [ĐOẠN 1], [ĐOẠN 2]... Tuyệt đối không thêm lời giải thích hay markdown rườm rà."
        )

        try:
            success, fixed_response, _ = await llm_router.translate(
                system_prompt=micro_system_prompt,
                user_content=snippets_input,
                temperature=0.3,
                run_post_editor=True,
                novel_characters=novel_characters,
                pronoun_pair=binding.dominant_pair,
                allow_google_fallback=False,
                free_mode=free_mode,
            )

            if success and fixed_response:
                chunks = re.split(r"\[ĐOẠN\s*\d+\]:?", fixed_response)
                valid_chunks = [c.strip() for c in chunks if c.strip()]

                if len(valid_chunks) == len(target_indices):
                    for i, target_idx in enumerate(target_indices):
                        paragraphs[target_idx] = valid_chunks[i]
                    repaired_text = "\n\n".join(paragraphs)

                    new_report = auditor.evaluate_chapter(repaired_text, scene_type=scene.pacing)
                    # Quality Ratchet: chỉ giữ bản sửa nếu điểm thẩm mỹ không bị tụt
                    if new_report.overall_score >= report.overall_score:
                        logger.info(f"[Human Pipeline - Micro-Repair] Thành công! Điểm thẩm mỹ tăng từ {report.overall_score} -> {new_report.overall_score}/100")
                        updated_audit = {
                            **audit,
                            "literary_score": new_report.overall_score,
                            "mt_marker_per_1k": new_report.mt_marker_per_1k,
                            "passive_per_1k": new_report.passive_per_1k,
                            "sentence_length_cv": new_report.sentence_length_cv,
                            "diagnostics": new_report.diagnostics,
                            "micro_repair_applied": True,
                            "micro_repair_count": len(target_indices)
                        }
                        return repaired_text, updated_audit
                    logger.info(f"[Human Pipeline - Micro-Repair] Giữ nguyên bản gốc vì điểm đã tối ưu ({report.overall_score} vs {new_report.overall_score}).")
        except Exception as e:
            logger.warning(f"[Human Pipeline - Micro-Repair] Không thể hoàn thành sửa vi mô qua Cloud/Router: {e}")

        # Fallback cục bộ qua LocalGGUFProvider nếu khả dụng
        try:
            local_slm = await llm_router._build_local_slm_provider()
            if local_slm.is_available():
                repolished_paras = await local_slm.repolish_flagged_paragraphs(
                    paragraphs=paragraphs,
                    flagged_indices=target_indices,
                    system_context=f"Cặp xưng hô: {binding.dominant_pair}",
                    dominant_pov=scene.dominant_pov,
                )
                repaired_text = "\n\n".join(repolished_paras)
                new_report = auditor.evaluate_chapter(repaired_text, scene_type=scene.pacing)
                return repaired_text, {
                    **audit,
                    "literary_score": new_report.overall_score,
                    "micro_repair_applied": True,
                    "micro_repair_count": len(target_indices),
                }
        except Exception as le:
            logger.debug(f"[Human Pipeline - Micro-Repair Local] Bỏ qua: {le}")

        return text, audit

    async def translate_chapter(
        self,
        original_text: str,
        original_title: str,
        genre: str = "lightnovel",
        source_lang: str = "ja",
        novel_characters: Optional[List[Dict[str, Any]]] = None,
        character_relations: Optional[List[Dict[str, Any]]] = None,
        default_pronoun_pair: Optional[str] = "tôi - cậu",
        glossary_items: Optional[List[Dict[str, str]]] = None,
        context_summary: Optional[str] = None,
        world_setting: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        novel_id: Optional[str] = None,
        chapter_index: int = 1,
        free_mode: Optional[bool] = None,
    ) -> Tuple[bool, str, str, Dict[str, Any]]:
        """
        HÀM ĐIỀU PHỐI TRUNG TÂM TOÀN BỘ QUY TRÌNH 5 GIAI ĐOẠN DỊCH GIẢ CON NGƯỜI:
        1. Cảm thụ phân cảnh (Scene & Tone Perception)
        2. Định vị xưng hô (Persona & Relation Binding)
        3. Thoát ý nghĩa hình tượng (De-verbalization & Translation)
        4. Gọt giũa nhạc điệu tiếng Việt (Cadence & Literary Polish)
        5. Thẩm định toàn vẹn & Thuật ngữ (Integrity Audit & Glossary Enforcement)
        """
        pipeline_start = time.time()
        logger.info(f"[Human Pipeline] Bắt đầu quy trình dịch thuật nhận thức con người 5 giai đoạn cho '{original_title}'...")

        # GIAI ĐOẠN 1: Đọc Cảm Thụ
        scene = self.stage1_perceive_scene_and_tone(
            original_text=original_text,
            genre=genre,
            context_summary=context_summary
        )

        # GIAI ĐOẠN 2: Định Vị Xưng Hô
        binding = self.stage2_bind_personas_and_relations(
            genre=genre,
            novel_characters=novel_characters,
            character_relations=character_relations,
            default_pronoun_pair=default_pronoun_pair,
            scene=scene
        )

        # GIAI ĐOẠN 3: Thoát Ly Ngữ Pháp & Dịch
        success, trans_title, draft_text, meta = await self.stage3_deverbalize_and_translate(
            original_text=original_text,
            original_title=original_title,
            genre=genre,
            source_lang=source_lang,
            scene=scene,
            binding=binding,
            glossary_items=glossary_items,
            context_summary=context_summary,
            world_setting=world_setting,
            provider=provider,
            model=model,
            novel_id=novel_id,
            chapter_index=chapter_index,
            free_mode=free_mode,
        )

        if not success:
            return False, original_title, draft_text, meta

        # GIAI ĐOẠN 4: Gọt Giũa Nhạc Điệu Tiếng Việt
        polished_text = self.stage4_polish_cadence_and_flow(
            draft_text=draft_text,
            scene=scene,
            binding=binding
        )

        # GTX RESCUE (Tầng 3 PRISM-Lit): Nếu rơi về Google GTX thô, tự động chạy Pass 2 Polish qua LLM (chỉ khi có LLM, không gọi lại GTX)
        if meta.get("provider") in ["google_free", "gtx"]:
            polished_text = await self._rescue_gtx_with_monolingual_polish(
                draft_text=polished_text,
                scene=scene,
                binding=binding,
                genre=genre,
                source_lang=source_lang,
                free_mode=free_mode,
            )

        # GIAI ĐOẠN 5: Thẩm Định Toàn Vẹn & Thuật Ngữ
        final_text, audit = self.stage5_audit_integrity_and_glossary(
            polished_text=polished_text,
            original_text=original_text,
            glossary_items=glossary_items,
            scene_pacing=scene.pacing
        )

        # GIAI ĐOẠN 5b: Targeted Micro-Repair Loop (Tầng 4 PRISM-Lit)
        # Bỏ qua nếu bản dịch đã xuất sắc (>= 90 điểm, ít dấu vết MT) hoặc dùng Pollinations đã đạt >= 80 điểm
        already_high_quality = (
            audit.get("literary_score", 0.0) >= 90.0
            and audit.get("mt_marker_per_1k", 0.0) <= 2.0
            and audit.get("passive_per_1k", 0.0) == 0.0
        )
        skip_micro_pollinations = (meta.get("provider") == "pollinations" and audit.get("literary_score", 0.0) >= 80.0)
        if not already_high_quality and not skip_micro_pollinations and audit.get("needs_repolish") and audit.get("flagged_paragraphs_count", 0) > 0:
            final_text, audit = await self._repolish_flagged_paragraphs(
                text=final_text,
                audit=audit,
                scene=scene,
                binding=binding,
                novel_characters=novel_characters,
                free_mode=free_mode,
            )

        # Kiểm tra tính toàn vẹn: không bao giờ chấp nhận bản dịch rỗng
        if not final_text.strip() or audit.get("trans_paragraphs", 0) == 0:
            logger.error(f"[Human Pipeline] Thẩm định toàn vẹn thất bại: bản dịch rỗng (0/{audit.get('orig_paragraphs', 0)} đoạn).")
            return False, original_title, "Lỗi: Không nhận được nội dung bản dịch từ dịch vụ dịch thuật (Vui lòng thử lại).", meta

        total_elapsed = round(time.time() - pipeline_start, 2)
        pipeline_meta = {
            **meta,
            "human_pipeline": {
                "stage1_scene": {
                    "pacing": scene.pacing,
                    "dominant_pov": scene.dominant_pov,
                    "tone": scene.emotional_tone,
                },
                "stage2_persona": {
                    "dominant_pair": binding.dominant_pair,
                    "females_count": len(binding.female_characters),
                    "males_count": len(binding.male_characters)
                },
                "stage4_cadence": {
                    "cadence_polished": True,
                    "pov_harmonized": scene.dominant_pov == "first_person"
                },
                "stage5_audit": audit,
                "total_pipeline_seconds": total_elapsed
            }
        }

        logger.info(f"[Human Pipeline] Hoàn tất 5 giai đoạn dịch thuật xuất sắc cho '{trans_title}' trong {total_elapsed}s!")
        return True, trans_title, final_text, pipeline_meta


# Singleton instance
human_translator = HumanCognitivePipeline()
