# File: app/engine/cleaner/literary_auditor.py
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any


@dataclass(slots=True)
class LiteraryAuditReport:
    overall_score: float
    mt_marker_per_1k: float
    passive_per_1k: float
    sentence_length_cv: float
    cadence_alignment_score: float
    bigram_repetition_rate: float
    needs_repolish: bool
    flagged_paragraph_indices: list[int] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    paragraph_diagnostics: dict[int, list[str]] = field(default_factory=dict)


class LiteraryQualityAuditor:
    """
    Hệ thống chấm điểm thẩm mỹ văn phong tự động (< 2ms / chương 60.000 ký tự).
    Đo lường mật độ từ nối dịch máy, cấu trúc bị động, nhịp điệu câu theo Giai đoạn 1
    và mật độ lặp từ để tự động chỉ định đoạn văn cần nhuận sắc lại.
    """

    MT_MARKERS_PATTERN = re.compile(
        r"\b(một cách|được cho là|đối với tôi mà nói|vào thời điểm này|"
        r"ở một mức độ nào đó|không thể không nói rằng|dường như là một|"
        r"thực hiện một cuộc|có thể thấy được rằng|trong trường hợp này|"
        r"dưới sự giúp đỡ của)\b",
        re.IGNORECASE | re.UNICODE,
    )
    PASSIVE_CLUNKY_PATTERN = re.compile(
        r"\b(bị\s+\w+\s+bởi|được\s+\w+\s+bởi|được\s+tôi\s+\w+|bị\s+tôi\s+\w+|"
        r"được\s+nhìn\s+thấy\s+bởi|bị\s+đánh\s+bại\s+bởi|được\s+thực\s+hiện\s+bởi)\b",
        re.IGNORECASE | re.UNICODE,
    )

    SCENE_CADENCE_PROFILES: dict[str, dict[str, float]] = {
        "action_fast": {"target_mean": 12.0, "target_cv": 0.55},
        "dialogue_heavy": {"target_mean": 14.0, "target_cv": 0.60},
        "introspective_slow": {"target_mean": 22.0, "target_cv": 0.48},
        "narrative_balanced": {"target_mean": 17.0, "target_cv": 0.50},
    }

    def evaluate_chapter(
        self,
        translated_text: str,
        scene_type: str = "narrative_balanced",
        repolish_threshold: float = 72.0,
    ) -> LiteraryAuditReport:
        paragraphs = [p.strip() for p in translated_text.split("\n") if p.strip()]
        words = re.findall(r"\w+", translated_text.lower(), flags=re.UNICODE)
        total_words = max(len(words), 1)

        mt_hits = len(self.MT_MARKERS_PATTERN.findall(translated_text))
        passive_hits = len(self.PASSIVE_CLUNKY_PATTERN.findall(translated_text))

        mt_per_1k = (mt_hits / total_words) * 1000.0
        passive_per_1k = (passive_hits / total_words) * 1000.0

        sentences = [
            s.strip()
            for s in re.split(r"[.!?…]+", translated_text)
            if len(re.findall(r"\w+", s, flags=re.UNICODE)) >= 2
        ]
        sent_lengths = [
            len(re.findall(r"\w+", s, flags=re.UNICODE)) for s in sentences
        ] or [12]
        mean_len = sum(sent_lengths) / len(sent_lengths)
        variance = sum((x - mean_len) ** 2 for x in sent_lengths) / max(
            len(sent_lengths), 1
        )
        std_dev = math.sqrt(variance)
        cv = std_dev / max(mean_len, 1.0)

        profile = self.SCENE_CADENCE_PROFILES.get(
            scene_type, self.SCENE_CADENCE_PROFILES["narrative_balanced"]
        )
        mean_diff_ratio = abs(mean_len - profile["target_mean"]) / profile["target_mean"]
        cv_diff = abs(cv - profile["target_cv"])
        cadence_score = max(0.0, 100.0 - (mean_diff_ratio * 35.0 + cv_diff * 55.0))

        bigram_repeats = 0
        if len(words) >= 4:
            bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
            for i in range(len(bigrams)):
                window = bigrams[max(0, i - 15) : i]
                if bigrams[i] in window:
                    bigram_repeats += 1
        bigram_rep_rate = (bigram_repeats / total_words) * 100.0

        penalty_mt = min(40.0, mt_per_1k * 2.8 + passive_per_1k * 4.2)
        penalty_rep = min(25.0, max(0.0, (bigram_rep_rate - 1.8) * 4.5))
        penalty_cadence = (100.0 - cadence_score) * 0.35

        overall_score = round(
            max(0.0, min(100.0, 100.0 - penalty_mt - penalty_rep - penalty_cadence)), 2
        )

        MODAL_PARTICLES_PATTERN = re.compile(
            r"\b(à|ư|nhỉ|nhé|sao|đâu|đấy|chứ|hả|cơ|vậy|chăng|nha|nè|nghen|nhá|thôi|đành|cả|đây|rồi|mà|nữa|luôn|với|lắm|thật|đó|kia|này|nào|ha|hở|hử|nhể|mất|xong)\b\s*[”\"'?!.]*$",
            re.IGNORECASE | re.UNICODE,
        )

        flagged_indices: list[int] = []
        paragraph_diagnostics: dict[int, list[str]] = {}

        for idx, para in enumerate(paragraphs):
            p_diag: list[str] = []
            p_words = max(len(re.findall(r"\w+", para, flags=re.UNICODE)), 1)
            if p_words < 5:
                continue

            mt_matches = self.MT_MARKERS_PATTERN.findall(para)
            passive_matches = self.PASSIVE_CLUNKY_PATTERN.findall(para)
            p_mt = len(mt_matches) + len(passive_matches) * 1.5
            p_mt_rate = (p_mt / p_words) * 1000.0

            if mt_matches:
                p_diag.append(f"Chứa cụm từ dịch máy: {', '.join(set(mt_matches[:2]))}")
            if passive_matches:
                p_diag.append(f"Cấu trúc bị động máy móc: {', '.join(set(passive_matches[:2]))}")

            p_sentences = [
                s.strip()
                for s in re.split(r"[.!?…]+", para)
                if len(re.findall(r"\w+", s, flags=re.UNICODE)) >= 2
            ]
            for s in p_sentences:
                s_word_count = len(re.findall(r"\w+", s, flags=re.UNICODE))
                if s_word_count > 42 and ("," not in s and ";" not in s):
                    p_diag.append(f"Câu quá dài ({s_word_count} chữ) thiếu ngắt nhịp tự nhiên")
                    break

            clean_para = para.strip()
            is_dialogue = clean_para.startswith(('"', '“', '「', '-', '—')) or ('"' in clean_para or '“' in clean_para)
            if is_dialogue:
                if re.search(r'["“「]\s*(?:Bởi vì|Tại vì|Do đó|Cho nên)\b', para, re.IGNORECASE):
                    p_diag.append("Hội thoại mở đầu bằng liên từ dịch máy thô ('Bởi vì/Tại vì...')")

                if p_words >= 8:
                    dialogue_spans = re.findall(r'["“「](.*?)["”」]|(?:^|\n)\s*[-—]\s*(.+)', para)
                    for d1, d2 in dialogue_spans:
                        d_text = (d1 or d2).strip()
                        d_words = len(re.findall(r"\w+", d_text, flags=re.UNICODE))
                        if d_words >= 6 and not MODAL_PARTICLES_PATTERN.search(d_text):
                            if d_text.endswith((".", "…")) and not re.search(r'(?:không|chưa)\s*[?.]*$', d_text, re.IGNORECASE):
                                p_diag.append("Hội thoại thiếu tiểu từ tình thái tự nhiên (à, ư, nhỉ, nhé, sao, đấy, chứ)")
                                break

            if p_mt_rate > 20.0 or len(p_diag) >= 1:
                flagged_indices.append(idx)
                paragraph_diagnostics[idx] = p_diag

        if overall_score < repolish_threshold and not flagged_indices:
            scored_paras = []
            for idx, para in enumerate(paragraphs):
                p_words = len(re.findall(r"\w+", para, flags=re.UNICODE))
                if p_words >= 8:
                    scored_paras.append((p_words, idx))
            scored_paras.sort(reverse=True)
            for _, top_idx in scored_paras[:2]:
                flagged_indices.append(top_idx)
                paragraph_diagnostics[top_idx] = ["Cần tái cấu trúc câu để cải thiện nhịp điệu toàn chương"]

        diagnostics: list[str] = []
        if mt_per_1k > 8.0:
            diagnostics.append(f"Mật độ từ nối dịch máy cao ({mt_per_1k:.1f}/1k từ)")
        if passive_per_1k > 4.0:
            diagnostics.append(f"Cấu trúc bị động gượng gạo ({passive_per_1k:.1f}/1k từ)")
        if cv < 0.25:
            diagnostics.append(f"Nhịp câu đơn điệu, thiếu biến thiên độ dài (CV={cv:.2f})")

        return LiteraryAuditReport(
            overall_score=overall_score,
            mt_marker_per_1k=round(mt_per_1k, 2),
            passive_per_1k=round(passive_per_1k, 2),
            sentence_length_cv=round(cv, 3),
            cadence_alignment_score=round(cadence_score, 2),
            bigram_repetition_rate=round(bigram_rep_rate, 2),
            needs_repolish=(
                overall_score < repolish_threshold or len(flagged_indices) > 0
            ),
            flagged_paragraph_indices=flagged_indices,
            diagnostics=diagnostics,
            paragraph_diagnostics=paragraph_diagnostics,
        )


class SafeVietnamesePostEditor:
    """
    Bộ hậu kỳ văn phong thế hệ 2:
    - Tách biệt vùng trong ngoặc thoại và ngoài ngoặc thoại.
    - Che chắn từ ghép tiếng Việt (Compound Masking) và câu đảo ngữ nghệ thuật
      (Inversion Clause Masking) trước khi chạy regex chuẩn hóa POV và khử bị động.
    """

    QUOTE_SPAN_PATTERN = re.compile(
        r'(".*?"|“.*?”|「.*?」|『.*?』|«.*?»)', re.DOTALL
    )

    PROTECTED_COMPOUNDS = (
        "kết bạn", "tình bạn", "người bạn", "bạn bè", "bạn đọc", "bạn đồng hành",
        "bạn hữu", "bạn đời", "bạn cùng lớp", "bạn cùng bàn", "bạn thân", "bạn học",
        "bạn gái", "bạn trai", "bạn của bạn", "bạn của cậu", "bạn của tôi", "bạn bè của",
        "kết bạn với cậu", "làm bạn với", "trở thành bạn",
        "cô bạn", "cậu bạn", "bạn của em",
        "anh hùng", "anh dũng", "anh minh", "anh linh",
        "anh hào", "anh tài", "anh ánh", "anh em", "anh chị", "anh chàng", "anh bạn",
        "cô độc", "cô đơn", "cô đọng", "cô lập", "cô tịch", "cô gái", "cô nương",
        "trang bị", "chuẩn bị", "thiết bị", "bị thương", "bị động", "bị cáo", "bị hại",
        "bản thân", "hiện thân", "chân thân", "thân ảnh", "thân pháp", "thân thể",
    )

    COMPOUND_REGEX = re.compile(
        r"\b(" + "|".join(re.escape(w) for w in PROTECTED_COMPOUNDS) + r")\b",
        re.IGNORECASE | re.UNICODE,
    )

    INVERTED_CLAUSE_PATTERN = re.compile(
        r"(?:^|(?<=[.!?]\s))((?:Từ\s+trong|Dưới\s+ánh|Trên\s+bầu\s+trời|"
        r"Giữa\s+không\s+trung|Đứng\s+trước|Nơi\s+đáy\s+mắt|Phía\s+sau\s+lưng|"
        r"Thoáng\s+chốc|Từ\s+phía\s+xa)[^,]{3,45},\s*(?:là|xuất\s+hiện|vang\s+lên|"
        r"hiện\s+ra)\s+[^.!?]{5,65})",
        re.UNICODE,
    )

    def post_edit(self, text: str, dominant_pov: str = "first_person") -> str:
        cleaned = (
            text.replace("\u200b", "")
            .replace("\ufeff", "")
            .replace("\xa0", " ")
        )
        segments = self.QUOTE_SPAN_PATTERN.split(cleaned)
        processed: list[str] = []

        for seg in segments:
            if not seg:
                continue
            if self.QUOTE_SPAN_PATTERN.fullmatch(seg):
                processed.append(self._polish_dialogue_segment(seg))
            else:
                processed.append(self._polish_narrative_segment(seg, dominant_pov))

        result = "".join(processed)
        return self.deduplicate_phrases_and_colons(result)

    @staticmethod
    def deduplicate_phrases_and_colons(text: str) -> str:
        """Chuẩn hóa khoảng trắng sau dấu hai chấm và khử lặp cụm 2-5 từ cơ học."""
        text = re.sub(r'(?<!http)(?<!https):(?=[A-Za-zÀ-Ỹà-ỹ])', ': ', text)
        phrase_pat = re.compile(
            r'\b([A-Za-zÀ-Ỹà-ỹ]{2,}(?:\s+[A-Za-zÀ-Ỹà-ỹ]{1,}){1,4})\s+\1\b',
            flags=re.IGNORECASE | re.UNICODE,
        )

        def _dedup_phrase(m: re.Match[str]) -> str:
            phrase = m.group(1)
            if re.search(r'\b(?:từng|mỗi)\b', phrase, flags=re.IGNORECASE):
                return m.group(0)
            return phrase

        text = phrase_pat.sub(_dedup_phrase, text)
        text = phrase_pat.sub(_dedup_phrase, text)
        return text

    def _mask_spans(
        self, text: str, include_inverted: bool = False
    ) -> tuple[str, dict[str, str]]:
        vault: dict[str, str] = {}
        counter = 0

        if include_inverted:
            def _inv_repl(match: re.Match[str]) -> str:
                nonlocal counter
                token = f"__INV_SPAN_{counter}__"
                vault[token] = match.group(0)
                counter += 1
                return token

            text = self.INVERTED_CLAUSE_PATTERN.sub(_inv_repl, text)

        def _comp_repl(match: re.Match[str]) -> str:
            nonlocal counter
            token = f"__COMP_SPAN_{counter}__"
            vault[token] = match.group(0)
            counter += 1
            return token

        text = self.COMPOUND_REGEX.sub(_comp_repl, text)
        return text, vault

    @staticmethod
    def _unmask_spans(text: str, vault: dict[str, str]) -> str:
        for token in reversed(list(vault.keys())):
            text = text.replace(token, vault[token])
        return text

    def _polish_dialogue_segment(self, quote_seg: str) -> str:
        masked, vault = self._mask_spans(quote_seg, include_inverted=False)
        masked = re.sub(r"\bBạn\b", "Cậu", masked)
        masked = re.sub(r"\bbạn\b", "cậu", masked)

        # 1. Chuẩn hóa cú pháp mở đầu câu thoại trực tiếp (Discourse Opening Normalizer)
        def _clean_dialogue_opening(m: re.Match[str]) -> str:
            q = m.group(1)
            conj = m.group(2)
            rest = m.group(3)
            if re.match(r'^(?:tôi|mình|tớ|ta|chúng\s+tôi|chúng\s+ta)\s+(?:không|chẳng|chưa|đâu|chả)\b', rest, re.IGNORECASE):
                rest_cap = rest[0].upper() + rest[1:] if rest else ""
                return f"{q}{rest_cap}"
            if re.match(r'^(?:cậu|bạn|anh|em|ngươi|mày)\s+(?:không\s+thể|không\s+chịu|đã|chưa)\b', rest, re.IGNORECASE):
                return f"{q}Chính vì {rest}"
            return f"{q}Vì {rest}"

        masked = re.sub(
            r'([“\"‘「『«]\s*)(Bởi\s+vì|Bởi\s+lẽ|Tại\s+vì)\s+([^\n”\"’」』»]+)',
            _clean_dialogue_opening,
            masked
        )

        # 2. Khử sạch tiền tố xưng hô ngô nghê trước tên nhân vật trong hội thoại
        masked = re.sub(
            r'([“\"‘「『«]\s*)(?:cô\s+bạn|cậu\s+bạn|người\s+bạn)\s+([A-ZÀ-Ỹ][a-zà-ỹ]+)\b',
            r'\1\2',
            masked,
            flags=re.UNICODE
        )

        loanword_replacements = (
            (r"\bđinh\s+bấm\s+và\s+la\s+bàn\b", "đinh bấm và đầu kim compa"),
            (r"\bla\s+bàn\s+và\s+đinh\s+bấm\b", "đầu kim compa và đinh bấm"),
            (r"\bkim\s+la\s+bàn\b", "đầu kim compa"),
            (r"\bla\s+bàn\s+toán\s+học\b", "cây compa"),
            (r"\bthước\s+xoay\b", "cây compa"),

            # Biệt danh Hakase (Tiến Sĩ) trong hội thoại
            (r"\b(gọi\s+[^\.,\n]+?\s+là|biệt\s+danh\s+là|biệt\s+hiệu\s+là)\s+[\"“\x27]?Bác\s+sĩ[\"”\x27]?", r"\1 “Tiến Sĩ”"),
            (r"\b(?:Chào|Này|Này\s+này)\s+[Bb]ác\s+sĩ\b", "Này Tiến Sĩ"),
            (r"\bchào\s+bác\s+sĩ\b", "chào Tiến Sĩ"),
            (r"(?:^|(?<=[“\"\s]))[Bb]ác\s+sĩ,\s*(vui\s+lòng|ghi\s+lại|hãy|cậu|xếp\s+hạng|giúp)\b", r"Tiến Sĩ, \1"),
            (r"[\"“\x27][Bb]ác\s+sĩ[\"”\x27]\s*,\s*(vui\s+lòng|ghi\s+lại|hãy|cậu|xếp\s+hạng|giúp)\b", r"“Tiến Sĩ”, \1"),
            (r"\b(nhờ|bảo|hỏi)\s+bác\s+sĩ\b", r"\1 Tiến Sĩ"),
            (r"\bÝ\s+(?:anh|cậu)\s+là\s+sao!\?\s*Bác\s+sĩ!\b", r"Ý cậu là sao!? Tiến Sĩ!"),
            (r"\b(phía\s+sau|với|cùng)\s+bác\s+sĩ\b", r"\1 Tiến Sĩ"),
            (r"\bbác\s+sĩ\s+nói\s+cô\s+ấy\s+thực\s+sự\s+khác\s+thường\b", "tôi cũng thấy cô ấy quả thực rất khác người"),

            # Khử lỗi 'cậu của cậu' / 'bạn của bạn' trong hội thoại
            (r"\b(?:trở\s+thành|làm|coi\s+tôi\s+là|là)\s+cậu\s+của\s+cậu\b", "trở thành bạn của cậu"),
            (r"\bcậu\s+bé\s+này\s+là\s+cậu\s+của\s+cậu\s+à\b", "cậu bạn này là bạn của em à"),
            (r"\bcậu\s+của\s+cậu\b", "bạn của cậu"),
            (r"\bbạn\s+của\s+bạn\b", "bạn của cậu"),
            (r"\bkết\s+bạn\s+với\s+bạn\b", "kết bạn với cậu"),

            # Sắc thái tâm lý thay cho 'chán nản'
            (r"\b(?:đây\s+)?không\s+phải\s+(?:là\s+)?lúc\s+để\s+chán\s+nản(?:\s+đâu)?\b", "đây không phải lúc để ủ rũ đâu"),
            (r"\bkhông\s+phải\s+lúc\s+để\s+chán\s+nản(?:\s+đâu)?\b", "không phải lúc để nản lòng"),
            (r"\bdù\s+có\s+chán\s+nản\s+đến\s+đâu\b", "dù có xuống tinh thần đến đâu"),
            (r"\bthật\s+là\s+chán\s+nản\b", "thật là nản lòng"),

            # Sửa lỗi Kushida bị dịch thành Den trong hội thoại
            (r"\bDen\b", "Kushida"),
            (r"\bvới\s+Tadashi\b", "với Kushida"),
        )
        for pat, repl in loanword_replacements:
            masked = re.sub(pat, repl, masked, flags=re.IGNORECASE | re.UNICODE)

        # Bảo toàn và chuẩn hóa hậu tố kính ngữ tiếng Nhật (-san, -kun, -chan, kèm dấu ~) trong hội thoại
        masked = self._normalize_jp_honorifics(masked)

        return self._unmask_spans(masked, vault)

    @staticmethod
    def _normalize_jp_honorifics(text: str) -> str:
        text = re.sub(r'[\u301c\uff5e]', '~', text)
        return re.sub(
            r"\b([A-ZÀ-Ỹ][a-zà-ỹ]{1,})\s*[-–—]?\s*(san|kun|chan|sama|sensei|senpai|dono|kouhai)\b(?:\s*(~+))?",
            lambda m: f"{m.group(1)}-{m.group(2)}{m.group(3) or ''}",
            text,
            flags=re.IGNORECASE
        )

    def _polish_narrative_segment(self, nar_seg: str, dominant_pov: str) -> str:
        masked, vault = self._mask_spans(nar_seg, include_inverted=True)

        # Khử tiền tố xưng hô ngô nghê trước tên nhân vật trong lời kể
        masked = re.sub(
            r'\b(?:cô\s+bạn|cậu\s+bạn|người\s+bạn)\s+([A-ZÀ-Ỹ][a-zà-ỹ]+)\b',
            r'\1',
            masked,
            flags=re.UNICODE
        )

        replacements = (
            (r"\bvào thời điểm này\b", "lúc này"),
            (r"\bđối với tôi mà nói\b", "với tôi"),
            (r"\bmột cách nhanh chóng\b", "nhanh chóng"),
            (r"\bmột cách lạnh lùng\b", "lạnh lùng"),
            (r"\bmột cách cẩn thận\b", "cẩn thận"),
            (r"\bđược tôi nhìn thấy\b", "lọt vào mắt tôi"),
            (r"\bđinh\s+bấm\s+và\s+la\s+bàn\b", "đinh bấm và đầu kim compa"),
            (r"\bla\s+bàn\s+và\s+đinh\s+bấm\b", "đầu kim compa và đinh bấm"),
            (r"\bkim\s+la\s+bàn\b", "đầu kim compa"),
            (r"\bla bàn toán học\b", "cây compa"),
            (r"\bthước xoay\b", "cây compa"),
            (r"\bđịa vị,\s*địa vị\b", "vị thế và địa vị"),

            # Biệt danh Hakase (Tiến Sĩ) trong lời kể
            (r"\b(gọi\s+[^\.,\n]+?\s+là|biệt\s+danh\s+là|biệt\s+hiệu\s+là)\s+[\"“\x27]?Bác\s+sĩ[\"”\x27]?", r"\1 “Tiến Sĩ”"),
            (r"\bBác\s+sĩ\s+lấy\s+máy\s+tính\s+bảng\b", "Tiến Sĩ lấy máy tính bảng"),
            (r"\b(với|nhóm|vai|phía\s+sau)\s+bác\s+sĩ\b", r"\1 Tiến Sĩ"),
            (r"\bở\s+cùng\s+nhóm(?:\s+du\s+lịch)?\s+với\s+bác\s+sĩ\b", "ở cùng nhóm với Tiến Sĩ"),
            (r"\b[Bb]ác\s+sĩ\s+lắc\s+đầu\b", "Tiến Sĩ lắc đầu"),
            (r"\bbác\s+sĩ\s+nói\s+cô\s+ấy\s+thực\s+sự\s+khác\s+thường\b", "tôi cũng thấy cô ấy quả thực rất khác người"),

            # Khử lỗi 'cậu của cậu' trong lời kể
            (r"\b(?:trở\s+thành|làm|coi\s+tôi\s+là|là)\s+cậu\s+của\s+cậu\b", "trở thành bạn của cậu"),
            (r"\bcậu\s+bé\s+này\s+là\s+cậu\s+của\s+cậu\s+à\b", "cậu bạn này là bạn của em à"),
            (r"\bcậu\s+của\s+cậu\b", "bạn của cậu"),
            (r"\bbạn\s+của\s+bạn\b", "bạn của cậu"),
            (r"\bngười\s+bạn\s+của\s+bạn\b", "người bạn của cậu"),

            # Sắc thái tâm lý thay cho 'chán nản'
            (r"\bchán\s+nản\s+rút\s+lui\b", "ủ rũ rút lui"),
            (r"\btỏ\s+ra\s+chán\s+nản\b", "trông vô cùng ủ rũ"),
            (r"\bngười\s+chán\s+nản\s+rút\s+lui\b", "người ủ rũ rút lui"),
            (r"\bnhanh\s+chóng\s+chán\s+nản\s+và\s+đứng\s+dậy\b", "cảm thấy tẻ nhạt nên đứng dậy"),
            (r"\btâm\s+trạng\s+chán\s+nản\b", "tâm trạng ủ rũ"),
            (r"\bcảm\s+thấy\s+chán\s+nản\b", "cảm thấy ngán ngẩm"),
            (r"\bnghiến\s+chặt\s+răng\s+chán\s+nản\b", "nghiến chặt răng tức tối"),
            (r"\bnhân\s+viên\s+làm\s+công\s+ăn\s+lương\s+chán\s+nản\b", "nhân viên văn phòng uể oải"),
            (r"\bthật\s+là\s+chán\s+nản\b", "thật là nản lòng"),

            # Sửa lỗi lệch giới tính và tiền tố xưng hô thô cứng với nhân vật nữ (Horikita)
            (r"([“\"‘])\s*(?:cô\s+bạn|cậu)\s+Horikita\s*[\.,]", r"\1Horikita à,"),
            (r"([“\"‘])\s*(?:cô\s+bạn|cậu)\s+Horikita\b", r"\1Horikita"),
            (r"\b(?:cô\s+bạn|cậu)\s+(Horikita|Kushida|Sakura|Hasebe|Ibuki|Ichinose|Karuizawa)\b", r"\1"),
            (r"\bHorikita\s+(?:hiện\s+tại\s+)?là\s+một\s+chàng\s+trai\s+tốt\b", "Horikita là một cô gái tốt"),
            (r"\bMặc\s+dù\s+anh\s+ấy\s+là\s+phụ\s+nữ\b", "Mặc dù cô ấy là con gái"),
            (r"\bThật\s+tốt\s+khi\s+anh\s+ấy\s+là\s+một\s+người\s+lạc\s+hậu\b", "Thật tốt khi cô ấy lại là người mù mờ công nghệ"),

            # Khử bẫy dịch máy liên từ logic tiếng Nhật (〜から / 〜からだ -> "Bởi vì...")
            (r"([“\"‘])\s*Bởi\s+vì\s+tôi\s+không\s+(?:hề\s+)?có\s+hứng\s+thú(?:\s+gì)?\b", r"\1Tôi không có hứng thú"),
            (r"([“\"‘])\s*Bởi\s+vì\s+tôi\s+không\b", r"\1Tôi không"),
            (r"([“\"‘])\s*Bởi\s+vì\s+cậu\s+không\s+thể\b", r"\1Chính vì cậu không thể"),
            (r"([“\"‘])\s*Bởi\s+vì\b", r"\1Vì"),
            (r"\b(?:Đó\s+là\s+)?bởi\s+vì\s+tôi\s+không\s+có\s+hứng\s+thú\b", "chẳng qua tôi không có chút hứng thú nào"),
            (r"\bĐó\s+là\s+bởi\s+vì\b", "Chẳng qua là vì"),
            (r"\bđó\s+là\s+bởi\s+vì\b", "chẳng qua là vì"),
            (r"\bBởi\s+vì\s+tôi\s+bắt\s+đầu\s+cảm\s+thấy\b", "Bởi lẽ tôi bắt đầu cảm thấy"),

            # Sửa lỗi rụng chữ Hán nguyên tác khiến Kushida (櫛田) bị dịch thành Den / Ta / Tadashi
            (r"\bvới\s+Tadashi\b", "với Kushida"),
            (r"\bNhưng\s+Ta\s+không\s+(?:mất|hề\s+mất)\b", "Nhưng Kushida không hề mất"),
            (r"\b(?:lời\s+mời|gọi|nói\s+chuyện)\s+của\s+Ta\b", lambda m: m.group(0).replace("Ta", "Kushida")),
            (r"\bTa\s+(?:nắm\s+lấy|bất\s+ngờ)\b", lambda m: m.group(0).replace("Ta", "Kushida")),
            (r"\bDen\b", "Kushida"),
        )
        for pat, repl in replacements:
            masked = re.sub(pat, repl, masked, flags=re.IGNORECASE | re.UNICODE)

        masked = self._normalize_jp_honorifics(masked)

        if dominant_pov == "first_person":
            masked = re.sub(r"\bAnh cảm thấy\b", "Tôi cảm thấy", masked)
            masked = re.sub(r"\banh cảm thấy\b", "tôi cảm thấy", masked)
            masked = re.sub(r"\bAnh nhận ra\b", "Tôi nhận ra", masked)
            masked = re.sub(r"\banh nhận ra\b", "tôi nhận ra", masked)

        return self._unmask_spans(masked, vault)
