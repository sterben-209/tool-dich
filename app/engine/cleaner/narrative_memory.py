import re
import uuid
import httpx
from typing import Optional, Dict, List, Any
from app.core.logger import logger
from app.core.database import get_db_connection


def extract_heuristic_summary(text: str, title: str, active_chars: Optional[List[str]] = None) -> str:
    """
    Rút trích tóm tắt 2 câu thông minh không cần gọi AI (0ms latency, 100% offline).
    Dung lượng siêu nhẹ (~200 bytes) giúp lưu trữ hàng nghìn chương mà không tốn dung lượng.
    """
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paras:
        return f"{title}: Đã hoàn thành chương."

    # Lấy câu mở đầu thiết lập bối cảnh
    first_para = paras[0]
    first_sent = first_para.split(".")[0].strip()
    if len(first_sent) > 130:
        first_sent = first_sent[:130].rsplit(" ", 1)[0] + "..."
    if not first_sent.endswith((".", "!", "?", "”", "\"")):
        first_sent += "."

    # Lấy câu kết thúc trạng thái
    last_para = paras[-1]
    sentences = re.split(r'(?<=[\.\?!])\s+', last_para)
    last_sent = sentences[-1].strip() if sentences else last_para
    if len(last_sent) > 130:
        last_sent = last_sent[:130].rsplit(" ", 1)[0] + "..."
    if not last_sent.endswith((".", "!", "?", "”", "\"")):
        last_sent += "."

    # Nêu bật nhân vật trọng tâm nếu có
    char_str = ""
    if active_chars:
        char_str = f"Nhân vật chính xuất hiện: {', '.join(active_chars[:4])}. "

    summary = f"{first_sent} {char_str}Kết thúc: {last_sent}".strip()
    return summary


async def generate_and_save_chapter_summary(
    novel_id: str,
    chapter_idx: int,
    chapter_title: str,
    translated_text: str,
    provider: Optional[str] = None
) -> str:
    """
    Tự động sinh và lưu bản tóm tắt 2 câu của chương vào SQLite.
    Ưu tiên gọi LLM siêu ngắn nếu online, tự động fallback sang Heuristic nếu offline.
    """
    if not translated_text:
        return ""

    summary_text = ""

    # 1. Thu thập nhân vật xuất hiện trong chương
    active_chars = []
    try:
        async with await get_db_connection() as conn:
            async with conn.execute(
                "SELECT name FROM novel_characters WHERE novel_id = ?",
                (novel_id,)
            ) as cursor:
                rows = await cursor.fetchall()
                for r in rows:
                    name = r["name"]
                    if name in translated_text:
                        active_chars.append(name)
    except Exception as e:
        logger.debug(f"Lỗi đọc novel_characters cho summary: {e}")

    # 2. Thử tóm tắt bằng Free LLM / Pollinations nếu có thể (Timeout 3.0s)
    if provider in ["pollinations", "gemini", "groq"]:
        try:
            # Lấy 1000 ký tự đầu và 800 ký tự cuối để làm mẫu tóm tắt
            sample_snippet = translated_text[:1200] + "\n...\n" + translated_text[-800:]
            prompt = (
                f"Hãy đọc đoạn trích sau của chương '{chapter_title}' và tóm tắt đúng 2 câu ngắn gọn (tổng cộng dưới 35 từ) "
                f"bằng tiếng Việt về: (1) Biến cố then chốt; (2) Trạng thái cuối của nhân vật. Không viết lời dẫn."
            )
            # Thử gọi pollinations nếu provider là pollinations
            if provider == "pollinations":
                async with httpx.AsyncClient(timeout=3.0) as client:
                    resp = await client.post(
                        "https://text.pollinations.ai/",
                        json={
                            "messages": [
                                {"role": "system", "content": prompt},
                                {"role": "user", "content": sample_snippet}
                            ],
                            "model": "openai",
                            "temperature": 0.2
                        }
                    )
                    if resp.status_code == 200 and len(resp.text.strip()) > 15:
                        summary_text = resp.text.strip().replace("\n", " ")
        except Exception:
            pass  # Fallback to heuristic

    # 3. Fallback Heuristic tức thì nếu chưa có summary
    if not summary_text or len(summary_text) < 10:
        summary_text = extract_heuristic_summary(translated_text, chapter_title, active_chars)

    # 4. Lưu vào database
    summary_id = f"sum_{uuid.uuid4().hex[:8]}"
    chars_joined = ", ".join(active_chars)
    try:
        async with await get_db_connection() as conn:
            await conn.execute(
                """
                INSERT INTO chapter_summaries (id, novel_id, chapter_index, summary_text, key_events, active_characters, created_at)
                VALUES (?, ?, ?, ?, '', ?, CURRENT_TIMESTAMP)
                ON CONFLICT(novel_id, chapter_index) DO UPDATE SET
                    summary_text = excluded.summary_text,
                    active_characters = excluded.active_characters,
                    created_at = CURRENT_TIMESTAMP
                """,
                (summary_id, novel_id, chapter_idx, summary_text, chars_joined)
            )
            await conn.commit()
            logger.info(f"Đã lưu Narrative Memory cho Chương {chapter_idx}: {summary_text[:70]}...")
    except Exception as e:
        logger.warning(f"Lỗi lưu chapter_summaries: {e}")

    return summary_text


async def get_rolling_narrative_context(
    novel_id: str,
    current_chapter_idx: int,
    max_previous: int = 2
) -> Optional[str]:
    """
    Trích xuất ngữ cảnh luân chuyển (Rolling Narrative Context) từ các chương trước.
    Ghép tóm tắt 1-2 chương liền trước + 150 chữ kết thúc của chương sát sườn.
    Tổng độ dài chỉ ~150-250 tokens, siêu tiết kiệm bộ nhớ nhưng giữ mạch truyện liền mạch 100%.
    """
    if current_chapter_idx <= 1:
        return None

    summaries = []
    prev_tail = ""
    prev_title = ""

    async with await get_db_connection() as conn:
        # 1. Lấy các bản tóm tắt gần nhất
        async with conn.execute(
            """
            SELECT cs.chapter_index, cs.summary_text, c.translated_title, c.title
            FROM chapter_summaries cs
            LEFT JOIN chapters c ON cs.novel_id = c.novel_id AND cs.chapter_index = c.chapter_index
            WHERE cs.novel_id = ? AND cs.chapter_index < ?
            ORDER BY cs.chapter_index DESC
            LIMIT ?
            """,
            (novel_id, current_chapter_idx, max_previous)
        ) as cursor:
            rows = await cursor.fetchall()
            summaries = list(reversed([dict(r) for r in rows]))

        # 2. Lấy 300 ký tự cuối của chương sát trước (Chương N-1)
        async with conn.execute(
            """
            SELECT translated_title, title, translated_text
            FROM chapters
            WHERE novel_id = ? AND chapter_index = ? AND status = 'completed'
            """,
            (novel_id, current_chapter_idx - 1)
        ) as cursor:
            prev_chap = await cursor.fetchone()
            if prev_chap and prev_chap["translated_text"]:
                prev_title = prev_chap["translated_title"] or prev_chap["title"]
                full_prev = prev_chap["translated_text"].strip()
                prev_tail = full_prev[-350:] if len(full_prev) > 350 else full_prev

    if not summaries and not prev_tail:
        return None

    # Ghép thành prompt ngữ cảnh tinh gọn
    lines = ["### MẠCH TRUYỆN & DIỄN BIẾN LIỀN TRƯỚC (ROLLING NARRATIVE MEMORY):"]
    if summaries:
        for s in summaries:
            title = s.get("translated_title") or s.get("title") or f"Chương {s['chapter_index']}"
            lines.append(f"- {title}: {s['summary_text']}")

    if prev_tail:
        lines.append(f"- Đoạn kết thúc của chương trước ({prev_title}):\n  \"{prev_tail.strip()}\"")

    return "\n".join(lines)


async def get_all_chapter_summaries(novel_id: str) -> List[Dict[str, Any]]:
    """Lấy danh sách tất cả tóm tắt chương để hiển thị lên giao diện độc giả"""
    async with await get_db_connection() as conn:
        async with conn.execute(
            """
            SELECT cs.chapter_index, cs.summary_text, cs.active_characters, c.translated_title, c.title
            FROM chapter_summaries cs
            LEFT JOIN chapters c ON cs.novel_id = c.novel_id AND cs.chapter_index = c.chapter_index
            WHERE cs.novel_id = ?
            ORDER BY cs.chapter_index ASC
            """,
            (novel_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def auto_populate_missing_summaries(novel_id: str) -> int:
    """Tự động sinh tóm tắt cho toàn bộ các chương đã dịch xong mà chưa có trong bộ nhớ"""
    count = 0
    async with await get_db_connection() as conn:
        async with conn.execute(
            """
            SELECT c.chapter_index, c.title, c.translated_title, c.translated_text
            FROM chapters c
            LEFT JOIN chapter_summaries cs ON c.novel_id = cs.novel_id AND c.chapter_index = cs.chapter_index
            WHERE c.novel_id = ? AND c.status = 'completed' AND cs.id IS NULL
            ORDER BY c.chapter_index ASC
            """,
            (novel_id,)
        ) as cursor:
            missing_chaps = [dict(r) for r in await cursor.fetchall()]

    for chap in missing_chaps:
        title = chap["translated_title"] or chap["title"]
        text = chap["translated_text"]
        await generate_and_save_chapter_summary(
            novel_id=novel_id,
            chapter_idx=chap["chapter_index"],
            chapter_title=title,
            translated_text=text
        )
        count += 1

    return count
