import aiosqlite
import uuid
from typing import List, Dict, Optional
from app.core.database import get_db_connection
from app.core.logger import logger


async def get_glossary_by_novel(novel_id: str) -> List[Dict[str, str]]:
    """Lấy danh sách tất cả các thuật ngữ thuộc bộ truyện"""
    async with await get_db_connection() as conn:
        async with conn.execute(
            "SELECT id, original_term, translated_term, category, notes FROM glossaries WHERE novel_id = ?",
            (novel_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def get_relevant_glossary(novel_id: str, text: str) -> List[Dict[str, str]]:
    """Chỉ lọc ra những từ trong từ điển thực sự xuất hiện trong đoạn văn bản hiện tại"""
    all_terms = await get_glossary_by_novel(novel_id)
    matched_terms = []
    for item in all_terms:
        if item["original_term"] in text:
            matched_terms.append(item)
    return matched_terms


async def add_or_update_glossary_item(
    novel_id: str,
    original_term: str,
    translated_term: str,
    category: str = "character",
    notes: str = ""
) -> Dict[str, str]:
    """Thêm hoặc cập nhật một thuật ngữ vào từ điển"""
    item_id = f"glo_{uuid.uuid4().hex[:8]}"
    async with await get_db_connection() as conn:
        # Kiểm tra xem từ đã tồn tại chưa
        async with conn.execute(
            "SELECT id FROM glossaries WHERE novel_id = ? AND original_term = ?",
            (novel_id, original_term)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                item_id = row["id"]
                await conn.execute(
                    "UPDATE glossaries SET translated_term = ?, category = ?, notes = ? WHERE id = ?",
                    (translated_term, category, notes, item_id)
                )
            else:
                await conn.execute(
                    "INSERT INTO glossaries (id, novel_id, original_term, translated_term, category, notes) VALUES (?, ?, ?, ?, ?, ?)",
                    (item_id, novel_id, original_term, translated_term, category, notes)
                )
        await conn.commit()
    
    return {
        "id": item_id,
        "novel_id": novel_id,
        "original_term": original_term,
        "translated_term": translated_term,
        "category": category,
        "notes": notes
    }


async def delete_glossary_item(item_id: str) -> bool:
    """Xóa một thuật ngữ khỏi từ điển"""
    async with await get_db_connection() as conn:
        await conn.execute("DELETE FROM glossaries WHERE id = ?", (item_id,))
        await conn.commit()
    return True
