from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.engine.glossary.manager import (
    get_glossary_by_novel,
    add_or_update_glossary_item,
    delete_glossary_item
)

router = APIRouter(tags=["Glossary"])


class GlossaryCreatePayload(BaseModel):
    original_term: str
    translated_term: str
    category: str = "character"
    notes: Optional[str] = ""


@router.get("/api/novels/{novel_id}/glossary")
async def api_get_glossary(novel_id: str):
    """Lấy danh sách từ điển thuật ngữ của truyện"""
    items = await get_glossary_by_novel(novel_id)
    return {"success": True, "data": items}


@router.post("/api/novels/{novel_id}/glossary")
async def api_add_glossary_item(novel_id: str, payload: GlossaryCreatePayload):
    """Thêm hoặc sửa một mục từ điển"""
    if not payload.original_term.strip() or not payload.translated_term.strip():
        raise HTTPException(status_code=400, detail="Thuật ngữ gốc và dịch không được để trống.")
        
    result = await add_or_update_glossary_item(
        novel_id=novel_id,
        original_term=payload.original_term.strip(),
        translated_term=payload.translated_term.strip(),
        category=payload.category,
        notes=payload.notes or ""
    )
    return {"success": True, "data": result}


@router.delete("/api/glossary/{item_id}")
async def api_delete_glossary_item(item_id: str):
    """Xóa mục từ điển"""
    await delete_glossary_item(item_id)
    return {"success": True, "message": "Đã xóa mục từ điển thành công."}
