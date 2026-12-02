import uuid
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

from app.core.database import get_db_connection, optimize_database
from app.core.logger import logger
from app.core.config import UPLOAD_DIR
from app.engine.parser.txt_parser import detect_and_decode, split_into_chapters
from app.engine.parser.pdf_parser import parse_pdf_file
from app.engine.parser.epub_parser import parse_epub_file
from app.engine.parser.cover_manager import extract_and_save_cover
from app.engine.parser.language_detector import detect_language, detect_file_format
from app.engine.parser.image_parser import parse_image_novel
from app.engine.cleaner.story_bible import (
    scan_and_enrich_story_bible,
    enrich_story_bible_with_llm,
    get_novel_context,
    add_or_update_character,
    delete_character,
    update_novel_context,
    get_character_relations,
    add_or_update_character_relation,
    delete_character_relation
)
from app.engine.cleaner.entity_annotator import lookup_or_annotate_entity, save_annotation
from app.engine.cleaner.narrative_memory import get_all_chapter_summaries, auto_populate_missing_summaries

router = APIRouter(prefix="/api/novels", tags=["Novels"])


class ChapterUpdatePayload(BaseModel):
    translated_title: Optional[str] = None
    translated_text: Optional[str] = None
    original_text: Optional[str] = None


class CharacterPayload(BaseModel):
    name: str
    gender: Optional[str] = "unknown"
    aliases: Optional[str] = ""
    role: Optional[str] = ""
    pronoun_self: Optional[str] = "tôi"
    pronoun_other: Optional[str] = "cậu"
    notes: Optional[str] = ""


class CharacterRelationPayload(BaseModel):
    char_a: str
    char_b: str
    relation_type: str = "bạn_bè"
    pronoun_a_to_b: Optional[str] = ""
    pronoun_b_to_a: Optional[str] = ""
    context_note: Optional[str] = ""


class StoryBibleSettingsPayload(BaseModel):
    genre: Optional[str] = None
    world_setting: Optional[str] = None
    default_pronoun_pair: Optional[str] = None


class EntityLookupPayload(BaseModel):
    term: str


class StyleExemplarPayload(BaseModel):
    scene_tone: str = "dialogue_banter"
    archetype_tags: str = "user_edited"
    keywords: str = ""
    literal_draft_vi: str = ""
    literary_master_vi: str
    rhythm_notes: str = "Học từ bản sửa tay của dịch giả"


@router.post("/upload")
async def upload_novel(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    author: Optional[str] = Form(""),
    source_lang: str = Form("auto"),
    genre: str = Form("xianxia"),
):
    """
    Tải lên file tiểu thuyết (EPUB, TXT, PDF, hoặc Ảnh scan OCR).
    Tự động nhận diện định dạng file và ngôn ngữ nguyên tác (tiếng Nhật, Trung, Anh).
    """
    filename = file.filename or "novel.txt"
    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Tệp tin rỗng.")

    novel_title = title.strip() if title and title.strip() else Path(filename).stem
    ext = Path(filename).suffix.lower()
    novel_id = f"nov_{uuid.uuid4().hex[:8]}"

    # 1. Tự động nhận diện định dạng file (EPUB, PDF, Image OCR, TXT)
    file_fmt = detect_file_format(filename, file_bytes)
    logger.info(f"Đang xử lý file tải lên: {filename} ({len(file_bytes)} bytes) - Định dạng phát hiện: {file_fmt.upper()}")

    chapters_raw = []
    if file_fmt == "epub":
        chapters_raw, epub_meta = parse_epub_file(file_bytes)
        if not title and epub_meta.get("title"):
            novel_title = epub_meta["title"]
        if not author and epub_meta.get("author"):
            author = epub_meta["author"]
        if source_lang == "auto" and epub_meta.get("language") in ["zh", "ja", "en", "vi"]:
            source_lang = epub_meta["language"]
        logger.info(f"File EPUB bóc tách thành công: {len(chapters_raw)} chương.")
    elif file_fmt == "pdf":
        chapters_raw = parse_pdf_file(file_bytes)
    elif file_fmt == "image":
        # Chạy OCR thần kinh cục bộ từ ảnh
        chapters_raw = await parse_image_novel(file_bytes, mime_type=file.content_type or "image/jpeg")
        logger.info(f"Đã OCR ảnh thành công: {len(chapters_raw)} phần văn bản.")
    else:
        # File văn bản (TXT, HTML raw)
        decoded_text, used_encoding = detect_and_decode(file_bytes)
        logger.info(f"File TXT decode thành công bằng charset: {used_encoding}")
        chapters_raw = split_into_chapters(decoded_text)

    if not chapters_raw:
        raise HTTPException(status_code=400, detail="Không thể bóc tách nội dung chương nào từ file này.")

    # 2. Tự động nhận diện ngôn ngữ nguyên tác nếu người dùng để 'auto'
    sample_text = "\n\n".join([c["content"] for c in chapters_raw[:3]])
    lang_info = detect_language(sample_text)
    if source_lang == "auto" or not source_lang:
        source_lang = lang_info["lang"]
        logger.info(f"Tự động nhận diện ngôn ngữ: {lang_info['name']} (Độ tin cậy: {lang_info['confidence']})")

    # Điều chỉnh thể loại mặc định phù hợp với ngôn ngữ nếu chưa chỉ định rõ
    if genre == "xianxia" and source_lang == "ja":
        genre = "lightnovel"
    elif genre == "xianxia" and source_lang == "en":
        genre = "fantasy"

    total_chapters = len(chapters_raw)
    logger.info(f"Đã chuẩn bị {total_chapters} chương ({source_lang.upper()}, {genre}).")

    # 3. Trích xuất hoặc tự động sinh ảnh bìa đẹp mắt cho bộ truyện
    cover_url = extract_and_save_cover(file_bytes, ext, novel_id, novel_title, author, genre)

    # 4. Lưu vào database SQLite
    async with await get_db_connection() as conn:
        await conn.execute(
            """
            INSERT INTO novels (id, title, author, source_lang, genre, cover_image, total_chapters, completed_chapters)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (novel_id, novel_title, author, source_lang, genre, cover_url, total_chapters)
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

    # 5. Tự động kích hoạt quét Story Bible nhận diện bối cảnh thế giới & nhân vật
    try:
        await scan_and_enrich_story_bible(novel_id)
    except Exception as e:
        logger.warning(f"Lỗi tự động phân tích Story Bible khi nạp truyện: {e}")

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
    """Lấy danh sách tất cả các bộ truyện kèm ảnh bìa và tiến độ"""
    async with await get_db_connection() as conn:
        async with conn.execute("""
            SELECT id, title, author, source_lang, genre, cover_image, total_chapters, completed_chapters, created_at, updated_at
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
            
        # Danh sách chương (rút gọn chỉ lấy id, index, title, status, literary_score)
        async with conn.execute("""
            SELECT id, chapter_index, title, translated_title, status, literary_score, error_message, updated_at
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
        new_score = None
        if payload.translated_text is not None:
            updates.append("translated_text = ?")
            params.append(payload.translated_text)
            updates.append("status = 'completed'")
            try:
                from app.engine.cleaner.literary_auditor import LiteraryQualityAuditor
                rep = LiteraryQualityAuditor().evaluate_chapter(payload.translated_text)
                new_score = rep.overall_score
                updates.append("literary_score = ?")
                params.append(new_score)
            except Exception:
                pass
        if payload.original_text is not None:
            updates.append("original_text = ?")
            params.append(payload.original_text)
            
        if not updates:
            return {"success": True, "message": "Không có gì thay đổi."}
            
        params.append(chapter_id)
        query = f"UPDATE chapters SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?"
        await conn.execute(query, tuple(params))
        await conn.commit()
        
    return {"success": True, "message": "Đã lưu bản dịch chỉnh sửa.", "literary_score": new_score}


@router.delete("/{novel_id}")
async def delete_novel(novel_id: str):
    """Xóa truyện và các dữ liệu liên quan"""
    async with await get_db_connection() as conn:
        await conn.execute("DELETE FROM novels WHERE id = ?", (novel_id,))
        await conn.commit()
    return {"success": True, "message": "Đã xóa truyện thành công."}


# ==============================================================================
# STORY BIBLE & CONTEXT MANAGEMENT ENDPOINTS
# ==============================================================================

@router.get("/{novel_id}/story-bible")
async def api_get_story_bible(novel_id: str):
    """Lấy thông tin Story Bible (Hồ sơ thế giới, nhân vật và xưng hô)"""
    ctx = await get_novel_context(novel_id)
    if not ctx:
        raise HTTPException(status_code=404, detail="Không tìm thấy truyện.")
    return {"success": True, "data": ctx}


@router.post("/{novel_id}/story-bible/scan")
async def api_scan_story_bible(novel_id: str):
    """Kích hoạt quét sâu các chương để tự động phát hiện nhân vật và giới tính"""
    res = await scan_and_enrich_story_bible(novel_id)
    return {"success": True, "data": res}


@router.post("/{novel_id}/story-bible/ai-enrich")
async def api_ai_enrich_story_bible(novel_id: str):
    """Dùng AI LLM (hỗ trợ Free Mode) bóc tách nhân vật, xưng hô và thuật ngữ cho JA/ZH/EN."""
    res = await enrich_story_bible_with_llm(novel_id)
    return {"success": True, "data": res}


@router.post("/{novel_id}/story-bible/character")
async def api_add_character(novel_id: str, payload: CharacterPayload):
    """Thêm hoặc sửa một nhân vật trong Story Bible"""
    saved = await add_or_update_character(
        novel_id=novel_id,
        name=payload.name,
        gender=payload.gender or "unknown",
        aliases=payload.aliases or "",
        role=payload.role or "",
        pronoun_self=payload.pronoun_self or "tôi",
        pronoun_other=payload.pronoun_other or "cậu",
        notes=payload.notes or ""
    )
    return {"success": True, "data": saved}


@router.delete("/{novel_id}/story-bible/character/{char_id}")
async def api_delete_character(novel_id: str, char_id: str):
    """Xóa nhân vật khỏi Story Bible"""
    success = await delete_character(char_id)
    return {"success": success}


@router.put("/{novel_id}/story-bible/settings")
async def api_update_story_bible_settings(novel_id: str, payload: StoryBibleSettingsPayload):
    """Cập nhật thể loại, bối cảnh thế giới và cặp xưng hô chủ đạo"""
    await update_novel_context(
        novel_id=novel_id,
        genre=payload.genre,
        world_setting=payload.world_setting,
        default_pronoun_pair=payload.default_pronoun_pair
    )
    return {"success": True, "message": "Đã cập nhật bối cảnh Story Bible."}


@router.get("/{novel_id}/story-bible/relations")
async def api_get_relations(novel_id: str):
    """Lấy danh sách quan hệ nhân vật và ma trận xưng hô"""
    rels = await get_character_relations(novel_id)
    return {"success": True, "data": rels}


@router.post("/{novel_id}/story-bible/relation")
async def api_add_relation(novel_id: str, payload: CharacterRelationPayload):
    """Thêm hoặc sửa quan hệ xưng hô giữa hai nhân vật"""
    saved = await add_or_update_character_relation(
        novel_id=novel_id,
        char_a=payload.char_a,
        char_b=payload.char_b,
        relation_type=payload.relation_type,
        pronoun_a_to_b=payload.pronoun_a_to_b or "",
        pronoun_b_to_a=payload.pronoun_b_to_a or "",
        context_note=payload.context_note or ""
    )
    return {"success": True, "data": saved}


@router.delete("/{novel_id}/story-bible/relation/{rel_id}")
async def api_delete_relation(novel_id: str, rel_id: int):
    """Xóa một quan hệ nhân vật"""
    success = await delete_character_relation(rel_id)
    return {"success": success}


@router.post("/entity-lookup")
async def api_entity_lookup(payload: EntityLookupPayload):
    """Tra cứu trực tiếp thực thể văn hóa / danh tác qua Wikipedia và cache SQLite"""
    res = await lookup_or_annotate_entity(payload.term)
    if not res:
        return {"success": False, "message": f"Không tìm thấy thông tin cho '{payload.term}'"}
    vi_title, annotation = res
    return {
        "success": True,
        "data": {
            "term": payload.term,
            "vietnamese_title": vi_title,
            "annotation": annotation
        }
    }


# ==============================================================================
# ROLLING NARRATIVE MEMORY & DATABASE MAINTENANCE ENDPOINTS
# ==============================================================================

@router.get("/{novel_id}/summaries")
async def api_get_novel_summaries(novel_id: str):
    """Lấy danh sách tóm tắt mạch truyện các chương (Narrative Memory)"""
    summaries = await get_all_chapter_summaries(novel_id)
    return {"success": True, "data": summaries}


@router.post("/{novel_id}/summaries/populate")
async def api_populate_novel_summaries(novel_id: str):
    """Tự động sinh tóm tắt cho toàn bộ các chương đã dịch xong mà chưa có trong bộ nhớ"""
    count = await auto_populate_missing_summaries(novel_id)
    return {"success": True, "message": f"Đã sinh tóm tắt thành công cho {count} chương."}


@router.post("/optimize-db")
async def api_optimize_db():
    """Thu dọn rác phân mảnh, checkpoint file WAL và giải phóng dung lượng đĩa thừa (Zero-Bloat Engine)"""
    result = await optimize_database()
    return result


@router.post("/{novel_id}/style-exemplar")
async def api_add_style_exemplar(novel_id: str, payload: StyleExemplarPayload):
    """Lưu đoạn văn do người dùng tự trau chuốt vào Ngân hàng Văn Mẫu FTS5 để AI học phong cách."""
    from app.engine.memory.style_exemplar_store import exemplar_store
    ok = exemplar_store.add_exemplar(
        scene_tone=payload.scene_tone,
        archetype_tags=payload.archetype_tags,
        keywords=payload.keywords,
        literal_draft_vi=payload.literal_draft_vi,
        literary_master_vi=payload.literary_master_vi,
        rhythm_notes=payload.rhythm_notes,
    )
    return {"success": ok, "message": "Đã lưu văn mẫu vào bộ nhớ phong cách AI." if ok else "Nội dung văn mẫu không hợp lệ."}
