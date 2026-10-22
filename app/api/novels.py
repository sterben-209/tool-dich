import uuid
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

from app.core.database import get_db_connection
from app.core.logger import logger
from app.core.config import UPLOAD_DIR
from app.engine.parser.txt_parser import detect_and_decode, split_into_chapters
from app.engine.parser.pdf_parser import parse_pdf_file

router = APIRouter(prefix="/api/novels", tags=["Novels"])


class ChapterUpdatePayload(BaseModel):
    translated_title: Optional[str] = None
    translated_text: Optional[str] = None


@router.post("/upload")
async def upload_novel(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    author: Optional[str] = Form(""),
    source_lang: str = Form("zh"),
    genre: str = Form("xianxia"),
):
    """Tải lên file tiểu thuyết (TXT, PDF), tự động bóc tách và tạo danh sách chương"""
    filename = file.filename or "novel.txt"
    ext = Path(filename).suffix.lower()
    novel_title = title.strip() if title and title.strip() else Path(filename).stem
    
    file_bytes = await file.read()
    novel_id = f"nov_{uuid.uuid4().hex[:8]}"
    
    logger.info(f"Đang xử lý file tải lên: {filename} ({len(file_bytes)} bytes) cho truyện '{novel_title}'")
    
    chapters_raw = []
    if ext == ".txt":
        decoded_text, used_encoding = detect_and_decode(file_bytes)
        logger.info(f"File TXT decode thành công bằng charset: {used_encoding}")
        chapters_raw = split_into_chapters(decoded_text)
    elif ext == ".pdf":
        chapters_raw = parse_pdf_file(file_bytes)
    else:
        # Fallback thử decode như text
        decoded_text, _ = detect_and_decode(file_bytes)
        chapters_raw = split_into_chapters(decoded_text)
        
    if not chapters_raw:
        raise HTTPException(status_code=400, detail="Không thể bóc tách nội dung chương nào từ file này.")
        
    total_chapters = len(chapters_raw)
    logger.info(f"Đã bóc tách thành công {total_chapters} chương.")
    
    # Lưu vào database
    async with await get_db_connection() as conn:
        await conn.execute(
            """
            INSERT INTO novels (id, title, author, source_lang, genre, total_chapters, completed_chapters)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (novel_id, novel_title, author, source_lang, genre, total_chapters)
        )
        
        for idx, chap in enumerate(chapters_raw, 1):
            chap_id = f"chap_{uuid.uuid4().hex[:10]}"
            await conn.execute(
                """
                INSERT INTO chapters (id, novel_id, chapter_index, title, original_text, status)
                VALUES (?, ?, ?, ?, ?, 'pending')
                """,
                (chap_id, novel_id, idx, chap["title"], chap["content"])
            )
            
        await conn.commit()
        
    return {
        "success": True,
        "data": {
            "novel_id": novel_id,
            "title": novel_title,
            "author": author,
            "source_lang": source_lang,
            "genre": genre,
            "total_chapters": total_chapters
        }
    }


@router.get("")
async def list_novels():
    """Lấy danh sách tất cả các bộ truyện"""
    async with await get_db_connection() as conn:
        async with conn.execute("""
            SELECT id, title, author, source_lang, genre, total_chapters, completed_chapters, created_at, updated_at
            FROM novels
            ORDER BY updated_at DESC
        """) as cursor:
            rows = await cursor.fetchall()
            return {"success": True, "data": [dict(r) for r in rows]}


@router.get("/{novel_id}")
async def get_novel_detail(novel_id: str):
    """Lấy thông tin chi tiết truyện kèm danh sách các chương"""
    async with await get_db_connection() as conn:
        # Thông tin truyện
        async with conn.execute("SELECT * FROM novels WHERE id = ?", (novel_id,)) as cursor:
            novel_row = await cursor.fetchone()
            if not novel_row:
                raise HTTPException(status_code=404, detail="Không tìm thấy truyện.")
            novel_data = dict(novel_row)
            
        # Danh sách chương (rút gọn chỉ lấy id, index, title, status)
        async with conn.execute("""
            SELECT id, chapter_index, title, translated_title, status, error_message, updated_at
            FROM chapters
            WHERE novel_id = ?
            ORDER BY chapter_index ASC
        """, (novel_id,)) as cursor:
            chapters = await cursor.fetchall()
            novel_data["chapters"] = [dict(c) for c in chapters]
            
        return {"success": True, "data": novel_data}


@router.get("/chapter/{chapter_id}")
async def get_chapter_content(chapter_id: str):
    """Lấy toàn bộ nội dung nguyên tác và bản dịch của 1 chương"""
    async with await get_db_connection() as conn:
        async with conn.execute("SELECT * FROM chapters WHERE id = ?", (chapter_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Không tìm thấy chương này.")
            return {"success": True, "data": dict(row)}


@router.put("/chapter/{chapter_id}")
async def update_chapter_content(chapter_id: str, payload: ChapterUpdatePayload):
    """Cập nhật nội dung bản dịch hoặc tiêu đề do người dùng tự sửa tay"""
    async with await get_db_connection() as conn:
        updates = []
        params = []
        if payload.translated_title is not None:
            updates.append("translated_title = ?")
            params.append(payload.translated_title)
        if payload.translated_text is not None:
            updates.append("translated_text = ?")
            params.append(payload.translated_text)
            updates.append("status = 'completed'")
            
        if not updates:
            return {"success": True, "message": "Không có gì thay đổi."}
            
        params.append(chapter_id)
        query = f"UPDATE chapters SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?"
        await conn.execute(query, tuple(params))
        await conn.commit()
        
    return {"success": True, "message": "Đã lưu bản dịch chỉnh sửa."}


@router.delete("/{novel_id}")
async def delete_novel(novel_id: str):
    """Xóa truyện và các dữ liệu liên quan"""
    async with await get_db_connection() as conn:
        await conn.execute("DELETE FROM novels WHERE id = ?", (novel_id,))
        await conn.commit()
    return {"success": True, "message": "Đã xóa truyện thành công."}
