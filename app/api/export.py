from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from app.core.config import BASE_DIR
from app.core.database import get_db_connection
from app.engine.exporter.epub_exporter import export_novel_to_epub, export_novel_to_txt

router = APIRouter(prefix="/api/novels", tags=["Export"])


@router.get("/{novel_id}/export/epub")
async def api_export_epub(novel_id: str):
    """Xuất truyện sang file sách điện tử EPUB hoàn chỉnh kèm ảnh bìa"""
    async with await get_db_connection() as conn:
        async with conn.execute("SELECT title, author, cover_image FROM novels WHERE id = ?", (novel_id,)) as cursor:
            novel_row = await cursor.fetchone()
            if not novel_row:
                raise HTTPException(status_code=404, detail="Không tìm thấy truyện.")
            novel_title = novel_row["title"]
            author = novel_row["author"]
            cover_img = novel_row["cover_image"]

        async with conn.execute("""
            SELECT chapter_index, title, translated_title, original_text, translated_text
            FROM chapters
            WHERE novel_id = ?
            ORDER BY chapter_index ASC
        """, (novel_id,)) as cursor:
            chapters = [dict(c) for c in await cursor.fetchall()]

    if not chapters:
        raise HTTPException(status_code=400, detail="Truyện chưa có chương nào để xuất.")

    cover_path = None
    if cover_img and "/covers/" in cover_img:
        cand = BASE_DIR / "storage" / "covers" / Path(cover_img).name
        if cand.exists():
            cover_path = cand

    output_path = export_novel_to_epub(novel_title, author, chapters, cover_path=cover_path)
    return FileResponse(
        path=str(output_path),
        filename=output_path.name,
        media_type="application/epub+zip"
    )


@router.get("/{novel_id}/export/txt")
async def api_export_txt(novel_id: str):
    """Xuất truyện sang file văn bản TXT thuần"""
    async with await get_db_connection() as conn:
        async with conn.execute("SELECT title FROM novels WHERE id = ?", (novel_id,)) as cursor:
            novel_row = await cursor.fetchone()
            if not novel_row:
                raise HTTPException(status_code=404, detail="Không tìm thấy truyện.")
            novel_title = novel_row["title"]

        async with conn.execute("""
            SELECT chapter_index, title, translated_title, original_text, translated_text
            FROM chapters
            WHERE novel_id = ?
            ORDER BY chapter_index ASC
        """, (novel_id,)) as cursor:
            chapters = [dict(c) for c in await cursor.fetchall()]

    output_path = export_novel_to_txt(novel_title, chapters)
    return FileResponse(
        path=str(output_path),
        filename=output_path.name,
        media_type="text/plain; charset=utf-8"
    )
