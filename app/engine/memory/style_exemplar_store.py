"""
Style Exemplar Store - Ngân hàng Văn Mẫu Phong Cách Tức Thời (SQLite FTS5 + BM25).
Triển khai Tầng 1 kiến trúc PRISM-Lit: Zero-RAM, Zero-GPU Style RAG.
Truy vấn các cặp văn mẫu đối chiếu (Dịch thô vs Dịch văn học xuất bản) trong < 1ms
để bơm làm mỏ neo phong cách (Few-Shot Anchors) vào Prompt dịch thuật.
"""

import logging
import sqlite3
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

logger = logging.getLogger("tool_dich.style_exemplar_store")

DB_PATH = "storage/tool_dich.db"

# Kho văn mẫu mẫu chuẩn văn học Light Novel xuất bản (COTE, Oregairu, Hyouka, v.v.)
DEFAULT_EXEMPLARS = [
    {
        "scene_tone": "dialogue_banter",
        "archetype_tags": "châm_chọc trêu_ngươi đối_đáp học_đường kuudere",
        "keywords": "horikita ayanokouji nói chuyện bạn bè cà phê",
        "literal_draft_vi": "Cô bạn Horikita mở miệng nói: 'Bởi vì tôi không có hứng thú với việc kết bạn, cho nên tôi từ chối lời đề nghị của cậu.'",
        "literary_master_vi": "Horikita liếc tôi bằng ánh mắt lạnh tanh rồi cất lời:\n\"Tôi chẳng có chút hứng thú nào với mấy trò kết bạn cả, nên dẹp ý định đó đi.\"",
        "rhythm_notes": "Bỏ hẳn 'Cô bạn', bỏ liên từ 'Bởi vì... cho nên...', dùng khẩu khí sắc lạnh, dứt khoát với tiểu từ 'cả', 'đi'."
    },
    {
        "scene_tone": "dialogue_banter",
        "archetype_tags": "dễ_thương thân_thiện nhí_nhảnh rủ_rê kushida",
        "keywords": "kushida rủ đi cà phê horikita-san bạn bè",
        "literal_draft_vi": "Kushida nói: 'Horikita-san, tôi định đi uống cà phê với người bạn. Cậu có muốn đi cùng với tôi không?'",
        "literary_master_vi": "Kushida khẽ nghiêng đầu mỉm cười:\n\"Horikita-san~, tớ định đi uống cà phê với bạn một lát. Cậu có muốn đi cùng tớ không nè?\"",
        "rhythm_notes": "Giữ nguyên 'Horikita-san~' với âm điệu ngân dài, xưng hô 'cậu - tớ', thêm tiểu từ mềm mại 'nè', 'nha'."
    },
    {
        "scene_tone": "introspective_monologue",
        "archetype_tags": "độc_thoại triết_lý quan_sát điềm_tĩnh ayanokouji",
        "keywords": "bình đẳng con người xã hội suy nghĩ bản chất",
        "literal_draft_vi": "Con người có thực sự bình đẳng hay không? Trong thời đại ngày nay, mọi người luôn nói về sự bình đẳng. Tuy nhiên, tôi nghĩ điều đó là không đúng.",
        "literary_master_vi": "Con người liệu có thực sự bình đẳng?\nThời buổi này, đi đâu người ta cũng ra rả về hai chữ 'bình đẳng'. Thế nhưng, nếu nhìn thẳng vào hiện thực, mọi chuyện đâu có đơn giản như vậy.",
        "rhythm_notes": "Câu hỏi tu từ ngắn gãy gọn, đảo ngữ tự nhiên, biến 'nói về sự bình đẳng' thành 'ra rả về hai chữ bình đẳng'."
    },
    {
        "scene_tone": "dialogue_conflict",
        "archetype_tags": "đối_đầu phản_biện đanh_thép học_sinh giáo_viên horikita chabashira",
        "keywords": "phế phẩm lớp D phản đối kỳ thi giáo viên bất công",
        "literal_draft_vi": "Horikita nói với cô giáo: 'Tôi phản đối. Lớp D không phải là sản phẩm lỗi. Nếu cơ thể bị kích thích thì ý thức sẽ được đánh thức. Tôi suy nghĩ như vậy.'",
        "literary_master_vi": "Horikita vẫn ghim thẳng ánh mắt sắc lạnh về phía bục giảng, cất giọng đanh thép:\n\"Em không phục. Lớp D tuyệt đối không phải là một lũ phế phẩm. Chỉ cần chịu một cú hích đủ mạnh, ý thức tự khắc sẽ bừng tỉnh. Ít nhất, em tin là vậy.\"",
        "rhythm_notes": "Bỏ câu bị động 'bị kích thích / được đánh thức', chuyển thành 'chịu một cú hích... tự khắc bừng tỉnh', dùng 'Em không phục' thay cho 'Tôi phản đối'."
    },
    {
        "scene_tone": "narrative_school",
        "archetype_tags": "miêu_tả phong_cảnh lớp_học xe_buýt thường_nhật",
        "keywords": "xe buýt buổi sáng học sinh đi học ánh nắng",
        "literal_draft_vi": "Chiếc xe buýt đã bắt đầu di chuyển một cách chậm chạp. Có rất nhiều học sinh đang đứng ở trên xe. Tôi nhìn ra ngoài cửa sổ xe buýt.",
        "literary_master_vi": "Chiếc xe buýt chầm chậm lăn bánh giữa dòng người. Trong khoang xe ken đặc những bộ đồng phục tinh tươm. Tôi tựa trán vào ô kính, lặng lẽ ngắm nhìn khung cảnh bên ngoài vụt trôi.",
        "rhythm_notes": "Khử triệt để 'một cách chậm chạp' thành từ láy 'chầm chậm', dùng hình ảnh gợi hình 'ken đặc những bộ đồng phục tinh tươm'."
    },
    {
        "scene_tone": "action_fast",
        "archetype_tags": "hành_động nhanh dồn_dập giằng_co bất_ngờ xô_xát lightnovel",
        "keywords": "nắm tay giằng co tấn công phản xạ né tránh sudou siết cổ",
        "literal_draft_vi": "Anh ta đã tung ra một cú đấm về phía tôi một cách bất ngờ. Tôi đã kịp thời né tránh nó và sau đó giữ lấy cổ tay của anh ta.",
        "literary_master_vi": "Bất thình lình, một cú đấm xé gió lao thẳng về phía tôi. Nhẹ nghiêng người né đòn trong gang tấc, tôi lập tức khóa chặt cổ tay đối phương.",
        "rhythm_notes": "Dùng câu ngắn, nhịp dồn dập 4-6 âm tiết, động từ mạnh 'xé gió lao thẳng', 'khóa chặt' thay vì dịch nối 'và sau đó'."
    },
    {
        "scene_tone": "dialogue_banter",
        "archetype_tags": "trêu_chọc giằng_co khẩu_khí_bạn_bè lightnovel",
        "keywords": "kẹp cổ dừng lại đầu hàng bạn bè trêu chọc ike sudou",
        "literal_draft_vi": "Đ, Đang xiết rồi, xiết rồi đấy! Thua rồi thua rồi! Nói linh tinh nữa là tôi siết cổ cậu đấy.",
        "literary_master_vi": "“M-mày đang siết thật rồi còn gì! Buông ra, tao đầu hàng!”\n“Còn mở miệng nói nhảm là tao siết cho tắt thở luôn đấy!”",
        "rhythm_notes": "Khôi phục chủ-tân ngữ và ngữ cảnh hành động trong lời thoại ngắn, giữ khẩu khí suồng sã 'tao - mày', nói lắp tự nhiên với gạch nối."
    },
    {
        "scene_tone": "xianxia_cultivation",
        "archetype_tags": "tiên_hiệp cổ_phong tu_luyện xianxia",
        "keywords": "đấu khí linh lực đột phá cảnh giới tông môn trưởng lão phế vật",
        "literal_draft_vi": "Bên trong nội tâm hắn vô pháp lý giải tại dưới tình huống này vì sao tu vi của thiếu niên lại tiến hành tăng vọt một cách kỳ lạ.",
        "literary_master_vi": "Trong lòng gã dậy sóng, không sao hiểu nổi vì đâu tu vi của thiếu niên kia lại bỗng chốc bạo tăng như vậy.",
        "rhythm_notes": "Khử sạch từ convert ('bên trong nội tâm', 'vô pháp', 'tại dưới tình huống', 'tiến hành'), dùng động từ Hán Việt súc tích có khí thế."
    },
    {
        "scene_tone": "xianxia_dialogue",
        "archetype_tags": "tiên_hiệp đối_thoại sư_môn khí_phách xianxia",
        "keywords": "đạo hữu tiền bối sư huynh sư muội tại hạ các hạ",
        "literal_draft_vi": "Người bạn đạo xin hãy dừng bước, tôi có một chuyện muốn tiến hành thương lượng với bạn.",
        "literary_master_vi": "“Đạo hữu xin dừng bước, tại hạ có một việc muốn cùng các hạ thương nghị.”",
        "rhythm_notes": "Chuyển 'người bạn đạo' -> 'đạo hữu', 'tôi/bạn' -> 'tại hạ/các hạ' đúng lễ nghi tu chân giới."
    },
    {
        "scene_tone": "urban_modern",
        "archetype_tags": "đô_thị hiện_đại đời_thường urban",
        "keywords": "công ty văn phòng điện thoại cà phê anh em đô thị",
        "literal_draft_vi": "Anh ta nhanh chóng tiến hành kiểm tra tin nhắn trên điện thoại thông minh, biểu cảm trên gương mặt lập tức trở nên một cách nghiêm túc.",
        "literary_master_vi": "Anh liếc nhanh màn hình điện thoại, sắc mặt lập tức sầm xuống.",
        "rhythm_notes": "Đô thị ưu tiên thuần Việt ngắn gọn ('liếc nhanh', 'sầm xuống'), không dùng Hán Việt cổ hay 'tiến hành'."
    },
    {
        "scene_tone": "fantasy_epic",
        "archetype_tags": "tây_phương huyền_huyễn quý_tộc ma_pháp fantasy",
        "keywords": "bệ hạ điện hạ kỵ sĩ ma pháp vương quốc công tước",
        "literal_draft_vi": "Vị kỵ sĩ đã quỳ xuống một cách cung kính trước vị vua và nói rằng mệnh lệnh của ngài sẽ được thực hiện bởi tôi.",
        "literary_master_vi": "Chàng kỵ sĩ quỳ một gối xuống nền đá lạnh, cung kính đáp:\n“Thần xin tuân theo thánh ý của Bệ hạ.”",
        "rhythm_notes": "Văn phong Tây phương trang trọng, loại bỏ bị động 'được thực hiện bởi tôi', dùng xưng hô 'Thần - Bệ hạ'."
    }
]


class StyleExemplarStore:
    """
    Quản lý bảng ảo SQLite FTS5 lưu trữ cặp văn mẫu đối chiếu.
    Không tốn RAM, không dùng Vector DB, truy vấn BM25 < 1ms.
    """

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_fts5_table()
        self._ensure_default_exemplars()

    @contextmanager
    def _connection(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            yield conn
        finally:
            conn.close()

    def _init_fts5_table(self):
        """Khởi tạo bảng ảo FTS5 hỗ trợ tiếng Việt có dấu và gạch dưới"""
        try:
            with self._connection() as conn:
                conn.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS literary_exemplars_fts USING fts5(
                        scene_tone,
                        archetype_tags,
                        keywords,
                        literal_draft_vi UNINDEXED,
                        literary_master_vi,
                        rhythm_notes UNINDEXED,
                        tokenize = "unicode61 remove_diacritics 0 tokenchars '-_'"
                    );
                """)
                conn.commit()
        except Exception as e:
            logger.error(f"[StyleExemplarStore] Lỗi tạo bảng FTS5: {e}")

    def _ensure_default_exemplars(self):
        """Nạp bổ sung văn mẫu mặc định còn thiếu vào FTS5 (tương thích cả DB cũ)."""
        try:
            with self._connection() as conn:
                existing = {
                    (r[0], r[1])
                    for r in conn.execute("SELECT scene_tone, archetype_tags FROM literary_exemplars_fts").fetchall()
                }
                inserted = 0
                for item in DEFAULT_EXEMPLARS:
                    if (item["scene_tone"], item["archetype_tags"]) not in existing:
                        conn.execute("""
                            INSERT INTO literary_exemplars_fts(
                                scene_tone, archetype_tags, keywords,
                                literal_draft_vi, literary_master_vi, rhythm_notes
                            ) VALUES (?, ?, ?, ?, ?, ?)
                        """, (
                            item["scene_tone"],
                            item["archetype_tags"],
                            item["keywords"],
                            item["literal_draft_vi"],
                            item["literary_master_vi"],
                            item["rhythm_notes"]
                        ))
                        inserted += 1
                if inserted:
                    conn.commit()
                    logger.info(f"[StyleExemplarStore] Đã nạp {inserted} văn mẫu chuẩn xuất bản vào FTS5.")
        except Exception as e:
            logger.warning(f"[StyleExemplarStore] Không thể kiểm tra dữ liệu mẫu: {e}")

    def add_exemplar(
        self,
        scene_tone: str,
        archetype_tags: str,
        keywords: str,
        literal_draft_vi: str,
        literary_master_vi: str,
        rhythm_notes: str = "Học từ bản biên tập chuẩn của dịch giả",
    ) -> bool:
        """Lưu thêm một cặp văn mẫu mới (học từ bản dịch tay chất lượng cao của người dùng)."""
        if not literary_master_vi.strip():
            return False
        try:
            with self._connection() as conn:
                conn.execute(
                    """
                    INSERT INTO literary_exemplars_fts(
                        scene_tone, archetype_tags, keywords,
                        literal_draft_vi, literary_master_vi, rhythm_notes
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        scene_tone or "dialogue_banter",
                        archetype_tags or "user_edited",
                        keywords or "",
                        literal_draft_vi or "",
                        literary_master_vi.strip(),
                        rhythm_notes,
                    ),
                )
                conn.commit()
            return True
        except Exception as e:
            logger.warning(f"[StyleExemplarStore] Không thể lưu văn mẫu mới: {e}")
            return False

    def retrieve_style_exemplars(
        self,
        scene_tone: str,
        query_text: str = "",
        top_k: int = 2,
        genre: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """
        Truy vấn BM25 siêu tốc (<1ms) tìm cặp văn mẫu sát nhất với thể loại và nhịp độ phân cảnh.
        """
        pacing_to_tone = {
            "dialogue_heavy": "dialogue_banter",
            "introspective_slow": "introspective_monologue",
            "narrative_balanced": "narrative_school",
            "action_fast": "action_fast",
        }
        genre_to_tone = {
            "xianxia": "xianxia_cultivation",
            "urban": "urban_modern",
            "fantasy": "fantasy_epic",
            "western_fantasy": "fantasy_epic",
        }
        mapped_tone = genre_to_tone.get(genre or "", pacing_to_tone.get(scene_tone, scene_tone))

        try:
            raw_tokens = [
                w.strip() for w in f"{mapped_tone} {genre or ''} {query_text}".split()
                if 2 <= len(w.strip()) <= 28 and (w.isalnum() or "_" in w)
            ]
            # Lọc token có chữ Latin/Việt/chỉ định tông giọng để tránh query CJK dài không khớp từ khóa
            words = [t for t in raw_tokens if any("a" <= ch.lower() <= "z" for ch in t)]
            if not words:
                words = [mapped_tone or "dialogue_banter"]

            fts_query = " OR ".join(f'"{token}"' for token in words[:8])

            sql = """
                SELECT 
                    scene_tone,
                    literal_draft_vi,
                    literary_master_vi,
                    rhythm_notes,
                    bm25(literary_exemplars_fts, 10.0, 6.0, 4.0, 1.0) AS relevance_score
                FROM literary_exemplars_fts
                WHERE literary_exemplars_fts MATCH ?
                ORDER BY relevance_score ASC
                LIMIT ?;
            """
            with self._connection() as conn:
                rows = conn.execute(sql, (fts_query, top_k)).fetchall()
                if rows:
                    return [dict(row) for row in rows]

                fallback_rows = conn.execute(
                    "SELECT scene_tone, literal_draft_vi, literary_master_vi, rhythm_notes "
                    "FROM literary_exemplars_fts WHERE scene_tone = ? LIMIT ?",
                    (mapped_tone, top_k)
                ).fetchall()
                if fallback_rows:
                    return [dict(r) for r in fallback_rows]

                any_rows = conn.execute(
                    "SELECT scene_tone, literal_draft_vi, literary_master_vi, rhythm_notes "
                    "FROM literary_exemplars_fts LIMIT ?", (top_k,)
                ).fetchall()
                return [dict(r) for r in any_rows]
        except Exception as e:
            logger.warning(f"[StyleExemplarStore] Lỗi truy vấn BM25: {e}")
            return []

    def format_exemplars_for_prompt(self, exemplars: List[Dict[str, str]], compact: bool = False) -> str:
        """Định dạng các mẫu đối chiếu thành khối Few-Shot mỏ neo phong cách cho Prompt."""
        if not exemplars:
            return ""

        if compact:
            ex = exemplars[0]
            return (
                "[MỎ NEO VĂN PHONG XUẤT BẢN]\n"
                f"Tránh dịch thô: {ex.get('literal_draft_vi', '')}\n"
                f"Viết tự nhiên: {ex.get('literary_master_vi', '')}"
            )

        lines = [
            "[VĂN MẪU ĐỐI CHIẾU XUẤT BẢN - HỌC TẬP CÁCH GỌT GIŨA NHỊP ĐIỆU]",
            "Tuyệt đối không dịch máy thô cứng; hãy học tập cách tái cấu trúc câu như các ví dụ sau:"
        ]
        for idx, ex in enumerate(exemplars, 1):
            lines.append(f"--- MẪU {idx} (Tông: {ex.get('scene_tone', 'chuẩn')}) ---")
            lines.append(f"❌ Dịch thô máy móc: {ex.get('literal_draft_vi', '')}")
            lines.append(f"✨ Văn học xuất bản: {ex.get('literary_master_vi', '')}")
            if ex.get("rhythm_notes"):
                lines.append(f"💡 Bí quyết nhịp điệu: {ex.get('rhythm_notes')}")
        return "\n".join(lines)


# Singleton
exemplar_store = StyleExemplarStore()
