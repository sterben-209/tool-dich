import re
import urllib.parse
from typing import Optional, Dict, Tuple, List, Any
import httpx
from app.core.logger import logger
from app.core.database import get_db_connection


# ==============================================================================
# KHO TRI THỨC NỘI TẠI (BUILT-IN LITERARY & PHILOSOPHY KNOWLEDGE BASE)
# Đảm bảo tốc độ phản hồi 0ms và hoạt động 100% offline không phụ thuộc internet
# ==============================================================================
BUILTIN_ENTITIES: List[Dict[str, Any]] = [
    {
        "patterns": [
            r"\bGakumon\s+no\s+Su(?:su)?me\b",
            r"\bAn\s+Encouragement\s+of\s+Learning\b",
            r"\btác\s+phẩm\s+Khuyến\s+[Hh]ọc\b"
        ],
        "title": "Khuyến Học",
        "annotation": "Tác phẩm kinh điển 'Khuyến Học' (Gakumon no Susume - 1872) của Fukuzawa Yukichi, nhà tư tưởng khai sáng vĩ đại của Nhật Bản thời Minh Trị. Tác phẩm mở đầu bằng tư tưởng bình đẳng nổi tiếng: 'Trời không tạo ra người đứng trên người, cũng không tạo ra người đứng dưới người.'"
    },
    {
        "patterns": [
            r"\bThe\s+Art\s+of\s+War\b",
            r"\bSun\s+Tzu'?s?\s+Art\s+of\s+War\b",
            r"\bBinh\s+[Pp]háp\s+Tôn\s+Tử\b"
        ],
        "title": "Binh Pháp Tôn Tử",
        "annotation": "Kiệt tác quân sự kinh điển thời Xuân Thu của Tôn Vũ, gồm 13 thiên triết lý sâu sắc về chiến lược, tâm lý và thế cục binh gia."
    },
    {
        "patterns": [
            r"\bCrime\s+and\s+Punishment\b",
            r"\bTội\s+[Áá]c\s+và\s+Trừng\s+[Pp]hạt\b"
        ],
        "title": "Tội Ác và Trừng Phạt",
        "annotation": "Đại kiệt tác văn học hiện thực tâm lý của Fyodor Dostoevsky (1866), khám phá sâu sắc về đạo đức, sự cắn rứt lương tâm và con đường cứu rỗi linh hồn."
    },
    {
        "patterns": [
            r"\bNo\s+Longer\s+Human\b",
            r"\bThất\s+[Ll]ạc\s+Cõi\s+[Nn]gười\b"
        ],
        "title": "Thất Lạc Cõi Người",
        "annotation": "Tác phẩm bán tự truyện nổi tiếng của Dazai Osamu (1948), khắc họa nỗi cô độc, sự lạc lõng và hoang mang hiện sinh của con người trước xã hội."
    },
    {
        "patterns": [
            r"\bThe\s+Metamorphosis\b",
            r"\bHóa\s+[Tt]hân\s+của\s+Kafka\b"
        ],
        "title": "Hóa Thân",
        "annotation": "Truyện vừa kinh điển của Franz Kafka (1915), kể về Gregor Samsa một sáng thức dậy thấy mình biến thành một con bọ khổng lồ, ẩn dụ cho sự tha hóa và cô độc tột cùng."
    },
    {
        "patterns": [
            r"\bDemian\b"
        ],
        "title": "Demian: Tuổi Trẻ Băn Khoăn",
        "annotation": "Tiểu thuyết tâm lý triết học của Hermann Hesse (1919), hành trình khám phá bản ngã, sự giao tranh giữa thiện - ác và ánh sáng nội tâm của tuổi trẻ."
    },
    {
        "patterns": [
            r"\bThe\s+Republic\b",
            r"\bPlato'?s?\s+Republic\b"
        ],
        "title": "Cộng Hòa",
        "annotation": "Tác phẩm triết học đối thoại kinh điển của Plato (khoảng 375 TCN), luận bàn về công lý, trật tự xã hội và mô hình nhà nước lý tưởng do các triết gia trị vì."
    },
    {
        "patterns": [
            r"\bThe\s+Prince\b(?=.*(?:Machiavelli|chính\s+trị|quyền\s+lực))",
            r"\bNiccolò\s+Machiavelli\b"
        ],
        "title": "Quân Vương",
        "annotation": "Chuyên luận chính trị kinh điển của Niccolò Machiavelli (1532), bàn về thực tế tàn khốc của quyền lực, nghệ thuật cai trị và việc nhà lãnh đạo nên được sợ hãi hay được yêu mến."
    },
    {
        "patterns": [
            r"\bThus\s+Spoke\s+Zarathustra\b",
            r"\bZarathustra\s+Đã\s+Nói\s+Như\s+Thế\b"
        ],
        "title": "Zarathustra Đã Nói Như Thế",
        "annotation": "Tác phẩm triết học thi ca bất hủ của Friedrich Nietzsche (1883), khởi xướng tư tưởng 'Siêu nhân' (Übermensch) và sự vượt lên trên đạo đức truyền thống."
    },
    {
        "patterns": [
            r"\bThe\s+Count\s+of\s+Monte\s+Cristo\b",
            r"\bBá\s+[Tt]ước\s+Monte\s+Cristo\b"
        ],
        "title": "Bá Tước Monte Cristo",
        "annotation": "Tiểu thuyết phiêu lưu báo thù kiệt xuất của Alexandre Dumas (1844), xoay quanh sự phản bội, đức kiên nhẫn, sự phục hận và công lý của Edmond Dantès."
    },
    {
        "patterns": [
            r"\bLes\s+Misérables\b",
            r"\bNhững\s+[Nn]gười\s+[Kk]hốn\s+[Kk]hổ\b"
        ],
        "title": "Những Người Khốn Khổ",
        "annotation": "Thiên sử thi văn học của Victor Hugo (1862), bức tranh hiện thực rộng lớn về lòng trắc ẩn, luật pháp và sự cứu rỗi của kiếp người."
    },
    {
        "patterns": [
            r"\bNorwegian\s+Wood\b",
            r"\bRừng\s+Na\s+Uy\b"
        ],
        "title": "Rừng Na Uy",
        "annotation": "Tiểu thuyết kinh điển của Haruki Murakami (1987), khắc họa nỗi hoài niệm, sự mất mát và những vết thương tâm lý sâu kín của tuổi thanh xuân."
    },
    {
        "patterns": [
            r"\bKokoro\b(?=.*(?:Soseki|Natsume|tiểu\s+thuyết|nhà\s+văn))",
            r"\bNỗi\s+Lòng\s+của\s+Soseki\b"
        ],
        "title": "Nỗi Lòng",
        "annotation": "Tác phẩm xuất sắc của Natsume Soseki (1914), mổ xẻ sự cô đơn và rạn nứt nội tâm của thế hệ trí thức Nhật Bản thời kỳ chuyển giao hiện đại."
    }
]


async def get_cached_annotation(term: str) -> Optional[Tuple[str, str]]:
    """Tra cứu chú thích đã được lưu trong bộ nhớ SQLite"""
    try:
        async with await get_db_connection() as conn:
            async with conn.execute(
                "SELECT vietnamese_title, annotation FROM entity_annotations WHERE LOWER(term) = LOWER(?)",
                (term.strip(),)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return row["vietnamese_title"], row["annotation"]
    except Exception as e:
        logger.warning(f"Lỗi truy vấn cache entity: {e}")
    return None


async def save_annotation(term: str, vi_title: str, annotation: str, source: str = "wikipedia") -> None:
    """Lưu chú thích mới vào SQLite để dùng lại vĩnh viễn với độ trễ 0ms"""
    try:
        async with await get_db_connection() as conn:
            await conn.execute(
                """
                INSERT INTO entity_annotations (term, vietnamese_title, annotation, source, created_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(term) DO UPDATE SET 
                    vietnamese_title = excluded.vietnamese_title,
                    annotation = excluded.annotation,
                    source = excluded.source
                """,
                (term.strip(), vi_title.strip(), annotation.strip(), source)
            )
            await conn.commit()
    except Exception as e:
        logger.warning(f"Lỗi lưu cache entity: {e}")


async def fetch_wikipedia_summary(term: str) -> Optional[Tuple[str, str]]:
    """
    Tra cứu thời gian thực tóm tắt thực thể từ Wikipedia REST API.
    Hỗ trợ cả Tiếng Việt và Tiếng Anh với timeout ngắn (2.0s) để không bao giờ làm chậm tiến trình dịch.
    """
    clean_term = term.strip().strip('"*“\'”')
    if not clean_term or len(clean_term) < 3:
        return None

    # Thử trên Wikipedia Tiếng Việt trước
    headers = {"User-Agent": "ToolDichBot/1.0 (https://github.com/tool-dich; automated assistant)"}
    
    try:
        encoded_term = urllib.parse.quote(clean_term.replace(" ", "_"))
        url_vi = f"https://vi.wikipedia.org/api/rest_v1/page/summary/{encoded_term}"
        
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(url_vi, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                title = data.get("title", clean_term)
                extract = data.get("extract", "")
                if extract:
                    first_sent = extract.split(". ")[0].strip() + "."
                    return title, first_sent
                    
            # Nếu không thấy trên vi.wikipedia, thử en.wikipedia
            url_en = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded_term}"
            resp_en = await client.get(url_en, headers=headers)
            if resp_en.status_code == 200:
                data_en = resp_en.json()
                title = data_en.get("title", clean_term)
                desc = data_en.get("description", "")
                extract = data_en.get("extract", "")
                
                # Tóm tắt 1 câu
                summary = desc if desc else (extract.split(". ")[0] + "." if extract else "")
                if summary:
                    return title, summary
    except Exception as e:
        # Lỗi mạng / timeout / offline: bỏ qua nhẹ nhàng
        logger.debug(f"Wiki lookup timeout hoặc offline cho '{clean_term}': {e}")

    return None


async def lookup_or_annotate_entity(term: str) -> Optional[Tuple[str, str]]:
    """
    Tra cứu đa tầng:
    1. Kiểm tra Built-in Knowledge Base.
    2. Kiểm tra SQLite Cache.
    3. Nếu chưa có và có mạng: Tra cứu Wikipedia REST API và tự động lưu vào Cache.
    """
    clean_term = term.strip().strip('"*“\'”')
    if not clean_term:
        return None

    # Tầng 1: Built-in Knowledge Base
    for item in BUILTIN_ENTITIES:
        for p in item["patterns"]:
            if re.search(p, clean_term, flags=re.IGNORECASE):
                return item["title"], item["annotation"]

    # Tầng 2: SQLite Cache
    cached = await get_cached_annotation(clean_term)
    if cached:
        return cached

    # Tầng 3: Wikipedia REST API (Micro Search)
    online_res = await fetch_wikipedia_summary(clean_term)
    if online_res:
        vi_title, annotation = online_res
        await save_annotation(clean_term, vi_title, annotation, source="wikipedia")
        return vi_title, annotation

    return None


def annotate_text_sync(text: str) -> str:
    """
    Hàm chèn chú thích đồng bộ dùng Built-in Knowledge Base (chạy tức thì, 0ms latency).
    Áp dụng trong luồng Post-Editor chuẩn.
    """
    if not text:
        return text

    for item in BUILTIN_ENTITIES:
        title = item["title"]
        annotation = item["annotation"]
        note_str = f"*{title}* [Chú thích: {annotation}]"

        for pattern in item["patterns"]:
            # Nếu đã có chú thích này trong bài rồi thì không lặp lại
            if f"[Chú thích:" in text and title in text:
                continue
            if re.search(pattern, text, flags=re.IGNORECASE):
                text = re.sub(pattern, note_str, text, count=1, flags=re.IGNORECASE)
                break

    return text
