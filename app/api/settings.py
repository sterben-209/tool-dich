from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional, List
from app.core.database import get_setting, set_setting
from app.engine.router.llm_router import router as llm_router

router = APIRouter(prefix="/api/settings", tags=["Settings"])


class SettingsUpdatePayload(BaseModel):
    gemini_api_keys: Optional[str] = None
    groq_api_keys: Optional[str] = None
    deepseek_api_key: Optional[str] = None
    ollama_base_url: Optional[str] = None
    active_provider: Optional[str] = None
    active_model: Optional[str] = None


@router.get("")
async def api_get_settings():
    """Lấy danh sách các thiết lập hiện tại"""
    gemini_keys = await get_setting("gemini_api_keys", "")
    groq_keys = await get_setting("groq_api_keys", "")
    deepseek_key = await get_setting("deepseek_api_key", "")
    ollama_url = await get_setting("ollama_base_url", "http://localhost:11434")
    active_provider = await get_setting("active_provider", "gemini")
    active_model = await get_setting("active_model", "gemini-2.5-flash")

    # Đếm số lượng key trong pool
    gemini_count = len([k for k in gemini_keys.split(",") if k.strip()])
    groq_count = len([k for k in groq_keys.split(",") if k.strip()])

    return {
        "success": True,
        "data": {
            "gemini_api_keys": gemini_keys,
            "gemini_count": gemini_count,
            "groq_api_keys": groq_keys,
            "groq_count": groq_count,
            "deepseek_api_key": deepseek_key,
            "ollama_base_url": ollama_url,
            "active_provider": active_provider,
            "active_model": active_model
        }
    }


@router.post("")
async def api_update_settings(payload: SettingsUpdatePayload):
    """Cập nhật thiết lập hệ thống"""
    if payload.gemini_api_keys is not None:
        await set_setting("gemini_api_keys", payload.gemini_api_keys.strip())
    if payload.groq_api_keys is not None:
        await set_setting("groq_api_keys", payload.groq_api_keys.strip())
    if payload.deepseek_api_key is not None:
        await set_setting("deepseek_api_key", payload.deepseek_api_key.strip())
    if payload.ollama_base_url is not None:
        await set_setting("ollama_base_url", payload.ollama_base_url.strip())
    if payload.active_provider is not None:
        await set_setting("active_provider", payload.active_provider)
    if payload.active_model is not None:
        await set_setting("active_model", payload.active_model)

    # Nạp lại key cho router
    await llm_router.reload_keys()

    return {"success": True, "message": "Đã lưu cài đặt thành công."}
