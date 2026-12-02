import asyncio
import json
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel

from app.core.database import get_db_connection
from app.core.logger import logger
from app.engine.router.llm_router import router as llm_router
from app.engine.prompts.templates import build_system_prompt, build_translation_payload
from app.engine.glossary.manager import get_relevant_glossary
from app.engine.cleaner.story_bible import get_novel_context
from app.engine.cleaner.narrative_memory import get_rolling_narrative_context, generate_and_save_chapter_summary
from app.engine.translator import human_translator

router = APIRouter(tags=["Translation"])


class SingleTranslateRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    temperature: float = 0.3
    free_mode: Optional[bool] = None


async def process_translate_chapter(
    chapter_id: str,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    free_mode: Optional[bool] = None,
) -> dict:
    """Hàm lõi thực hiện toàn bộ quy trình dịch 1 chương"""
    async with await get_db_connection() as conn:
        async with conn.execute("""
            SELECT c.*, n.source_lang, n.genre 
            FROM chapters c 
            JOIN novels n ON c.novel_id = n.id 
            WHERE c.id = ?
        """, (chapter_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                raise ValueError("Không tìm thấy chương.")
            chap_data = dict(row)

    novel_id = chap_data["novel_id"]
    original_text = chap_data["original_text"]
    original_title = chap_data["title"]
    source_lang = chap_data["source_lang"]
    genre = chap_data["genre"]
    chapter_idx = chap_data["chapter_index"]

    # 1. Lấy thông tin Story Bible và hồ sơ nhân vật (Non-spoil Context)
    novel_ctx = await get_novel_context(novel_id)
    novel_characters = novel_ctx.get("characters", [])
    character_relations = novel_ctx.get("relations", [])
    world_setting = novel_ctx.get("world_setting", "")
    default_pronoun_pair = novel_ctx.get("default_pronoun_pair", "tôi - cậu")

    # 2. Lọc từ điển thực thể liên quan
    glossary_items = await get_relevant_glossary(novel_id, original_text)

    # 3. Lấy bối cảnh mạch truyện luân chuyển (Rolling Narrative Memory)
    context_summary = await get_rolling_narrative_context(novel_id, chapter_idx)

    # 4. Kích hoạt Human Cognitive Pipeline (Mô phỏng 5 Giai Đoạn Dịch Giả Con Người)
    success, translated_title, translated_content, meta = await human_translator.translate_chapter(
        original_text=original_text,
        original_title=original_title,
        genre=genre,
        source_lang=source_lang,
        novel_characters=novel_characters,
        character_relations=character_relations,
        default_pronoun_pair=default_pronoun_pair,
        glossary_items=glossary_items,
        context_summary=context_summary,
        world_setting=world_setting,
        provider=provider,
        model=model,
        novel_id=novel_id,
        chapter_index=chapter_idx,
        free_mode=free_mode,
    )

    if not success or not translated_content or not translated_content.strip():
        err_msg = translated_content if (not success and translated_content) else "Lỗi: Không nhận được nội dung bản dịch từ dịch vụ dịch thuật (Vui lòng thử lại)."
        async with await get_db_connection() as conn:
            await conn.execute(
                "UPDATE chapters SET status = 'error', error_message = ? WHERE id = ?",
                (err_msg, chapter_id)
            )
            await conn.commit()
        return {"success": False, "error": err_msg}

    # Lưu kết quả hoàn chỉnh vào database
    lit_score = 85.0
    if isinstance(meta, dict) and "human_pipeline" in meta:
        lit_score = meta["human_pipeline"].get("stage5_audit", {}).get("literary_score", 85.0)

    async with await get_db_connection() as conn:
        await conn.execute("""
            UPDATE chapters 
            SET translated_title = ?, translated_text = ?, literary_score = ?, status = 'completed', error_message = '', updated_at = CURRENT_TIMESTAMP 
            WHERE id = ?
        """, (translated_title, translated_content, lit_score, chapter_id))
        
        # Cập nhật số chương hoàn thành của truyện
        await conn.execute("""
            UPDATE novels 
            SET completed_chapters = (SELECT COUNT(*) FROM chapters WHERE novel_id = ? AND status = 'completed'),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (novel_id, novel_id))
        await conn.commit()

    # 7. Tự động sinh và lưu Rolling Narrative Memory cho chương này
    try:
        await generate_and_save_chapter_summary(
            novel_id=novel_id,
            chapter_idx=chapter_idx,
            chapter_title=translated_title,
            translated_text=translated_content,
            provider=provider
        )
    except Exception as e:
        logger.warning(f"Lỗi tạo Narrative Memory cho chương {chapter_idx}: {e}")

    return {
        "success": True,
        "translated_title": translated_title,
        "translated_text": translated_content,
        "meta": meta
    }


@router.post("/api/translate/chapter/{chapter_id}")
async def api_translate_single_chapter(chapter_id: str, req: SingleTranslateRequest):
    """Endpoint REST dịch một chương đơn"""
    try:
        res = await process_translate_chapter(chapter_id, provider=req.provider, model=req.model, free_mode=req.free_mode)
        return res
    except Exception as e:
        logger.error(f"Lỗi dịch chương {chapter_id}: {e}", exc_info=True)
        return {"success": False, "error": f"Lỗi dịch chương: {str(e)}"}


@router.websocket("/ws/translate/{novel_id}")
async def websocket_batch_translate(websocket: WebSocket, novel_id: str):
    """Kênh WebSocket điều khiển dịch hàng loạt và stream tiến độ thời gian thực"""
    await websocket.accept()
    logger.info(f"WebSocket kết nối cho truyện: {novel_id}")
    
    try:
        while True:
            raw_msg = await websocket.receive_text()
            data = json.loads(raw_msg)
            action = data.get("action")

            if action == "start_batch":
                start_idx = data.get("start_chapter_index", 1)
                end_idx = data.get("end_chapter_index", 999999)
                provider = data.get("provider")
                model = data.get("model")
                free_mode = data.get("free_mode")

                async with await get_db_connection() as conn:
                    async with conn.execute("""
                        SELECT id, chapter_index, title, status 
                        FROM chapters 
                        WHERE novel_id = ? AND chapter_index >= ? AND chapter_index <= ?
                        ORDER BY chapter_index ASC
                    """, (novel_id, start_idx, end_idx)) as cursor:
                        chapters = [dict(c) for c in await cursor.fetchall()]

                total_batch = len(chapters)
                await websocket.send_json({
                    "event": "batch_started",
                    "total": total_batch
                })

                for i, chap in enumerate(chapters, 1):
                    chap_id = chap["id"]
                    chap_idx = chap["chapter_index"]

                    # Thông báo bắt đầu dịch chương này
                    await websocket.send_json({
                        "event": "chapter_translating",
                        "chapter_id": chap_id,
                        "chapter_index": chap_idx,
                        "title": chap["title"],
                        "current": i,
                        "total": total_batch,
                        "percentage": round(((i - 1) / total_batch) * 100, 1)
                    })

                    # Dịch chương
                    res = await process_translate_chapter(chap_id, provider=provider, model=model, free_mode=free_mode)

                    if res.get("success"):
                        lit_score = res.get("meta", {}).get("human_pipeline", {}).get("stage5_audit", {}).get("literary_score")
                        await websocket.send_json({
                            "event": "chapter_done",
                            "chapter_id": chap_id,
                            "chapter_index": chap_idx,
                            "translated_title": res.get("translated_title"),
                            "literary_score": lit_score,
                            "snippet": res.get("translated_text", "")[:200] + "...",
                            "current": i,
                            "total": total_batch,
                            "percentage": round((i / total_batch) * 100, 1)
                        })
                    else:
                        await websocket.send_json({
                            "event": "chapter_error",
                            "chapter_id": chap_id,
                            "chapter_index": chap_idx,
                            "error": res.get("error", "Lỗi không xác định")
                        })
                        # Chờ 3 giây trước khi tiếp tục
                        await asyncio.sleep(3.0)

                    # Tạm nghỉ ngắn để tránh spam quá tải
                    await asyncio.sleep(0.5)

                await websocket.send_json({
                    "event": "batch_completed",
                    "total": total_batch
                })

    except WebSocketDisconnect:
        logger.info(f"WebSocket client đã ngắt kết nối cho truyện: {novel_id}")
    except Exception as e:
        logger.error(f"Lỗi WebSocket: {e}")
