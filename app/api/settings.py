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
    local_slm_model_path: Optional[str] = None
    local_slm_server_url: Optional[str] = None
    free_mode: Optional[bool] = None
    active_provider: Optional[str] = None
    active_model: Optional[str] = None


def _parse_bool_setting(val: Optional[str], default: bool = True) -> bool:
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")


@router.get("")
async def api_get_settings():
    """Lấy danh sách các thiết lập hiện tại"""
    gemini_keys = await get_setting("gemini_api_keys", "") or ""
    groq_keys = await get_setting("groq_api_keys", "") or ""
    deepseek_key = await get_setting("deepseek_api_key", "") or ""
    ollama_url = await get_setting("ollama_base_url", "http://localhost:11434") or "http://localhost:11434"
    local_slm_model_path = await get_setting("local_slm_model_path", "storage/models/qwen2.5-7b-instruct-q4_k_m.gguf") or "storage/models/qwen2.5-7b-instruct-q4_k_m.gguf"
    local_slm_server_url = await get_setting("local_slm_server_url", "http://127.0.0.1:8089/v1/chat/completions") or "http://127.0.0.1:8089/v1/chat/completions"
    free_mode = _parse_bool_setting(await get_setting("free_mode", "true"), default=True)
    active_provider = await get_setting("active_provider", "free") or "free"
    active_model = await get_setting("active_model", "gemini-2.5-flash") or "gemini-2.5-flash"

    # Đếm số lượng key trong pool (hỗ trợ dấu phẩy và xuống dòng)
    gemini_count = len([k for k in gemini_keys.replace("\n", ",").split(",") if k.strip()])
    groq_count = len([k for k in groq_keys.replace("\n", ",").split(",") if k.strip()])

    return {
        "success": True,
        "data": {
            "gemini_api_keys": gemini_keys,
            "gemini_count": gemini_count,
            "groq_api_keys": groq_keys,
            "groq_count": groq_count,
            "deepseek_api_key": deepseek_key,
            "ollama_base_url": ollama_url,
            "local_slm_model_path": local_slm_model_path,
            "local_slm_server_url": local_slm_server_url,
            "free_mode": free_mode,
            "active_provider": active_provider,
            "active_model": active_model
        }
    }


@router.get("/status")
async def api_get_providers_status():
    """Kiểm tra tình trạng sẵn sàng của các engine (Free Cloud, Key Pools, Local Ollama/GGUF)"""
    status = await llm_router.check_free_providers_status()
    return {"success": True, "data": status}


@router.post("")
async def api_update_settings(payload: SettingsUpdatePayload):
    """Cập nhật thiết lập hệ thống"""
    if payload.gemini_api_keys is not None:
        cleaned = ",".join(k.strip() for k in payload.gemini_api_keys.replace("\n", ",").split(",") if k.strip())
        await set_setting("gemini_api_keys", cleaned)
    if payload.groq_api_keys is not None:
        cleaned = ",".join(k.strip() for k in payload.groq_api_keys.replace("\n", ",").split(",") if k.strip())
        await set_setting("groq_api_keys", cleaned)
    if payload.deepseek_api_key is not None:
        await set_setting("deepseek_api_key", payload.deepseek_api_key.strip())
    if payload.ollama_base_url is not None:
        await set_setting("ollama_base_url", payload.ollama_base_url.strip())
    if payload.local_slm_model_path is not None:
        await set_setting("local_slm_model_path", payload.local_slm_model_path.strip())
    if payload.local_slm_server_url is not None:
        await set_setting("local_slm_server_url", payload.local_slm_server_url.strip())
    if payload.free_mode is not None:
        await set_setting("free_mode", "true" if payload.free_mode else "false")
    if payload.active_provider is not None:
        await set_setting("active_provider", payload.active_provider)
    if payload.active_model is not None:
        await set_setting("active_model", payload.active_model)

    # Nạp lại key cho router
    await llm_router.reload_keys()

    return {"success": True, "message": "Đã lưu cài đặt thành công."}
