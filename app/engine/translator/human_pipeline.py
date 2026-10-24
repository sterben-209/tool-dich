import re
import time
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field

from app.core.logger import logger
from app.engine.prompts.templates import build_system_prompt
from app.engine.router.llm_router import router as llm_router
from app.engine.cleaner.post_editor import (
    refiner_clean_loanwords_and_polysemy,
    refiner_fix_japanese_suffixes,
    refiner_fix_dialogue_pronoun_gender,
    refiner_harmonize_dialogue_pronouns,
    refiner_merge_orphan_dialogue_tags,
    harmonize_narrative_pov,
    smooth_vietnamese_flow,
    deduplicate_consecutive_words
)
from app.engine.cleaner.entity_annotator import annotate_text_sync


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
        first_person_patterns = [
            r'[俺僕私あたし自分]',  # Japanese
            r'\b(?:I|my|me|myself|mine)\b',  # English
            r'[我俺]'  # Chinese
        ]
        fp_cues = 0
        for pat in first_person_patterns:
            fp_cues += len(re.findall(pat, original_text, flags=re.IGNORECASE))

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

        pair = default_pronoun_pair or "tôi - cậu"
        if genre == "xianxia" and pair == "tôi - cậu":
            pair = "huynh - đệ / đạo hữu"

        logger.info(f"[Human Pipeline - Stage 2] Định vị xưng hô: Cặp chính='{pair}', Nữ={len(female_names)}, Nam={len(male_names)}")
        return PersonaBinding(
            dominant_pair=pair,
            characters=novel_characters or [],
            female_characters=female_names,
            male_characters=male_names,
            relationship_notes=rel_notes
        )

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
        model: Optional[str] = None
    ) -> Tuple[bool, str, str, Dict[str, Any]]:
        """
        GIAI ĐOẠN 3: Thoát Ly Ngữ Pháp Nguồn & Dịch Nghĩa Hình Tượng.
        Truyền khung cảm thụ của Giai đoạn 1 & 2 vào hệ thống dịch AI/MT.
        """
        start_time = time.time()

        # Dịch tiêu đề riêng biệt
        translated_title = await llm_router.translate_single_line(original_title)
        if not translated_title:
            translated_title = original_title

        # Xây dựng System Prompt nhận thức cho LLM với hồ sơ nhân vật đầy đủ từ Story Bible
        system_prompt = build_system_prompt(
            genre=genre,
            source_lang=source_lang,
            glossary_items=glossary_items,
            context_summary=context_summary,
            story_characters=binding.characters,
            world_setting=world_setting,
            default_pronouns=binding.dominant_pair
        )

        # Bổ sung chỉ dẫn cảm thụ nhận thức từ Giai đoạn 1 vào Prompt
        cognitive_directive = (
            f"\n\n### CHỈ DẪN CẢM THỤ PHÂN CẢNH (STAGE 1 & 2 COGNITIVE FRAMING):\n"
            f"- Tông giọng cảm xúc: {scene.emotional_tone}.\n"
            f"- Ngôi kể chủ đạo: {'Ngôi thứ nhất (Tôi/Mình nhất quán)' if scene.dominant_pov == 'first_person' else 'Ngôi thứ ba'}.\n"
            f"- Nhịp độ văn bản: {scene.pacing}.\n"
            f"- Thoát ý nghĩa hình tượng: Tuyệt đối không dịch dính chữ, dùng ngôn từ tiếng Việt giàu hình ảnh để tái hiện không khí phân cảnh."
        )
        full_system_prompt = system_prompt + cognitive_directive

        # Gọi Router dịch thuật (tự động xử lý xoay key và fallback Google GTX)
        # run_post_editor=False để tránh thực thi lặp lại các khâu hậu kỳ vì Giai đoạn 4 & 5 sẽ xử lý chuyên sâu
        success, draft_text, meta = await llm_router.translate(
            system_prompt=full_system_prompt,
            user_content=original_text,
            provider=provider,
            model=model,
            glossary_items=glossary_items,
            novel_characters=binding.characters,
            pronoun_pair=binding.dominant_pair,
            run_post_editor=False
        )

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

        # 4.6 Ghép các lời dẫn thoại bị rớt dòng
        text = refiner_merge_orphan_dialogue_tags(text)

        # 4.7 Sửa từ mượn hiện đại, thành ngữ và từ đa nghĩa
        text = refiner_clean_loanwords_and_polysemy(text)

        # 4.8 Khử từ lặp cơ học do va chạm thế chỗ regex
        text = deduplicate_consecutive_words(text)

        logger.info(f"[Human Pipeline - Stage 4] Đã hoàn thành gọt giũa nhạc điệu & khử mùi dịch máy.")
        return text

    def stage5_audit_integrity_and_glossary(
        self,
        polished_text: str,
        original_text: str,
        glossary_items: Optional[List[Dict[str, str]]] = None
    ) -> Tuple[str, Dict[str, Any]]:
        """
        GIAI ĐOẠN 5: Thẩm Định Toàn Vẹn & Đối Chiếu Thuật Ngữ.
        Ép buộc thuật ngữ bắt buộc (Glossary Enforcement) và gắn chú thích tác phẩm kinh điển.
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

        audit_metrics = {
            "orig_paragraphs": len(orig_paras),
            "trans_paragraphs": len(trans_paras),
            "applied_glossary_terms": applied_terms_count,
            "integrity_passed": len(trans_paras) >= max(1, int(len(orig_paras) * 0.7))
        }

        logger.info(f"[Human Pipeline - Stage 5] Thẩm định toàn vẹn: {audit_metrics['trans_paragraphs']}/{audit_metrics['orig_paragraphs']} đoạn, {applied_terms_count} thuật ngữ.")
        return text, audit_metrics

    async def translate_chapter(
        self,
        original_text: str,
        original_title: str,
        genre: str = "lightnovel",
        source_lang: str = "ja",
        novel_characters: Optional[List[Dict[str, Any]]] = None,
        default_pronoun_pair: Optional[str] = "tôi - cậu",
        glossary_items: Optional[List[Dict[str, str]]] = None,
        context_summary: Optional[str] = None,
        world_setting: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None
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
            model=model
        )

        if not success:
            return False, original_title, draft_text, meta

        # GIAI ĐOẠN 4: Gọt Giũa Nhạc Điệu Tiếng Việt
        polished_text = self.stage4_polish_cadence_and_flow(
            draft_text=draft_text,
            scene=scene,
            binding=binding
        )

        # GIAI ĐOẠN 5: Thẩm Định Toàn Vẹn & Thuật Ngữ
        final_text, audit = self.stage5_audit_integrity_and_glossary(
            polished_text=polished_text,
            original_text=original_text,
            glossary_items=glossary_items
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
