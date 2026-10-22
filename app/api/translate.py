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

router = APIRouter(tags=["Translation"])


class SingleTranslateRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    temperature: float = 0.3


async def process_translate_chapter(chapter_id: str, provider: Optional[str] = None, model: Optional[str] = None) -> dict:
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

    # 1. Lọc từ điển thực thể liên quan
    glossary_items = await get_relevant_glossary(novel_id, original_text)

    # 2. Lấy bối cảnh chương trước đó nếu có
    context_summary = None
    if chapter_idx > 1:
        async with await get_db_connection() as conn:
            async with conn.execute("""
                SELECT translated_title, translated_text 
                FROM chapters 
                WHERE novel_id = ? AND chapter_index = ? AND status = 'completed'
            """, (novel_id, chapter_idx - 1)) as cursor:
                prev_chap = await cursor.fetchone()
                if prev_chap and prev_chap["translated_text"]:
                    # Lấy 200 từ cuối của chương trước làm bối cảnh nối tiếp
                    prev_text = prev_chap["translated_text"]
                    tail = prev_text[-500:] if len(prev_text) > 500 else prev_text
                    context_summary = f"Chương trước ({prev_chap['translated_title']}) kết thúc với đoạn:\n\"{tail.strip()}\""

    # 3. Tạo Prompt
    system_prompt = build_system_prompt(
        genre=genre,
        source_lang=source_lang,
        glossary_items=glossary_items,
        context_summary=context_summary
    )
    user_payload = build_translation_payload(original_title, original_text)

    # 4. Gọi LLM Router (tự động xoay key, retry, fallback)
    success, result_text, meta = await llm_router.translate(
        system_prompt=system_prompt,
        user_content=user_payload,
        provider=provider,
        model=model
    )

    if not success:
        async with await get_db_connection() as conn:
            await conn.execute(
                "UPDATE chapters SET status = 'error', error_message = ? WHERE id = ?",
                (result_text, chapter_id)
            )
            await conn.commit()
        return {"success": False, "error": result_text}

    # Tách tiêu đề dịch và nội dung dịch
    lines = result_text.strip().split("\n")
    translated_title = lines[0].replace("Tiêu đề:", "").replace("Tiêu đề chương:", "").strip()
    translated_content = "\n".join(lines[1:]).strip() if len(lines) > 1 else result_text.strip()

    # Lưu kết quả vào database
    async with await get_db_connection() as conn:
        await conn.execute("""
            UPDATE chapters 
            SET translated_title = ?, translated_text = ?, status = 'completed', error_message = '', updated_at = CURRENT_TIMESTAMP 
            WHERE id = ?
        """, (translated_title, translated_content, chapter_id))
        
        # Cập nhật số chương hoàn thành của truyện
        await conn.execute("""
            UPDATE novels 
            SET completed_chapters = (SELECT COUNT(*) FROM chapters WHERE novel_id = ? AND status = 'completed'),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (novel_id, novel_id))
        await conn.commit()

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
        res = await process_translate_chapter(chapter_id, provider=req.provider, model=req.model)
        if not res["success"]:
            raise HTTPException(status_code=500, detail=res.get("error", "Lỗi dịch chương"))
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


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
                    res = await process_translate_chapter(chap_id, provider=provider, model=model)

                    if res.get("success"):
                        await websocket.send_json({
                            "event": "chapter_done",
                            "chapter_id": chap_id,
                            "chapter_index": chap_idx,
                            "translated_title": res.get("translated_title"),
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
