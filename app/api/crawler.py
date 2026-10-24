import uuid
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

from app.core.database import get_db_connection
from app.core.logger import logger
from app.engine.crawler.novel_crawler import crawl_novel
from app.engine.parser.cover_manager import generate_procedural_cover
from app.engine.parser.language_detector import detect_language
from app.engine.parser.image_parser import ocr_image_local
from app.engine.cleaner.story_bible import scan_and_enrich_story_bible


router = APIRouter(prefix="/api", tags=["Crawler & OCR"])


class CrawlRequest(BaseModel):
    url: str
    max_chapters: Optional[int] = 15
    title: Optional[str] = None
    author: Optional[str] = None
    genre: Optional[str] = None


@router.post("/crawler/preview")
async def preview_crawl(req: CrawlRequest):
    """Xem trước dữ liệu cào từ một liên kết web novel (tiêu đề, tác giả, số chương, ngôn ngữ tự nhận diện)"""
    try:
        data = await crawl_novel(req.url, max_chapters=req.max_chapters or 5)
        return {
            "success": True,
            "data": {
                "title": data["title"],
                "author": data["author"],
                "total_chapters": len(data["chapters"]),
                "detected_lang": data["detected_lang"],
                "lang_name": data["lang_name"],
                "confidence": data["confidence"],
                "chapters_preview": [{"title": c["title"], "length": len(c["content"])} for c in data["chapters"][:5]]
            }
        }
    except Exception as e:
        logger.error(f"Lỗi preview crawl: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/crawler/ingest")
async def ingest_crawl(req: CrawlRequest):
    """Cào truyện từ web và tự động nạp thành một bộ tiểu thuyết hoàn chỉnh trong Tủ Sách"""
    try:
        data = await crawl_novel(req.url, max_chapters=req.max_chapters or 15)
        novel_title = req.title.strip() if req.title and req.title.strip() else data["title"]
        author = req.author.strip() if req.author and req.author.strip() else data["author"]
        source_lang = data["detected_lang"]
        
        # Thể loại mặc định theo ngôn ngữ nếu người dùng chưa chọn
        genre = req.genre or ("lightnovel" if source_lang == "ja" else "xianxia" if source_lang == "zh" else "fantasy")
        novel_id = f"nov_{uuid.uuid4().hex[:8]}"

        # Tự động sinh bìa sách vector nghệ thuật Obsidian
        cover_url = generate_procedural_cover(novel_id, novel_title, author, genre)

        chapters = data["chapters"]
        total_chapters = len(chapters)

        async with await get_db_connection() as conn:
            await conn.execute(
                """
                INSERT INTO novels (id, title, author, source_lang, genre, cover_image, total_chapters, completed_chapters)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (novel_id, novel_title, author, source_lang, genre, cover_url, total_chapters)
            )

            for idx, ch in enumerate(chapters, start=1):
                chap_id = f"chap_{uuid.uuid4().hex[:10]}"
                await conn.execute(
                    """
                    INSERT INTO chapters (id, novel_id, chapter_index, title, original_text, status)
                    VALUES (?, ?, ?, ?, ?, 'pending')
                    """,
                    (chap_id, novel_id, idx, ch["title"], ch["content"])
                )
            await conn.commit()

        # Tự động quét Story Bible
        try:
            await scan_and_enrich_story_bible(novel_id)
        except Exception as e:
            logger.warning(f"Lỗi quét Story Bible sau khi cào: {e}")

        logger.info(f"[Crawler] Đã nạp thành công bộ truyện '{novel_title}' ({total_chapters} chương) vào database!")
        return {
            "success": True,
            "data": {
                "novel_id": novel_id,
                "title": novel_title,
                "author": author,
                "source_lang": source_lang,
                "genre": genre,
                "total_chapters": total_chapters,
                "cover_image": cover_url
            }
        }
    except Exception as e:
        logger.error(f"Lỗi cào và nạp truyện: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/ocr/recognize")
async def recognize_image_ocr(file: UploadFile = File(...)):
    """Nhận diện chữ nhanh từ ảnh chụp trang truyện / screenshot (OCR Cục Bộ)"""
    try:
        image_bytes = await file.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="File ảnh rỗng.")

        text = ocr_image_local(image_bytes)
        if not text:
            raise HTTPException(status_code=422, detail="Không nhận diện được ký tự nào từ hình ảnh này.")

        lang_info = detect_language(text)
        return {
            "success": True,
            "data": {
                "text": text,
                "char_count": len(text),
                "detected_lang": lang_info["lang"],
                "lang_name": lang_info["name"],
                "confidence": lang_info["confidence"]
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Lỗi OCR ảnh: {e}")
        raise HTTPException(status_code=500, detail=f"Lỗi xử lý OCR: {e}")
