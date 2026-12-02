from pathlib import Path
from pydantic_settings import BaseSettings
from typing import List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent.parent
STORAGE_DIR = BASE_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
EXPORT_DIR = STORAGE_DIR / "exports"
DB_PATH = STORAGE_DIR / "tool_dich.db"

# Ensure directories exist
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
EXPORT_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    app_name: str = "Tool Dịch"
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = True
    
    # API Keys
    gemini_api_keys: str = ""
    groq_api_keys: str = ""
    deepseek_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    local_slm_model_path: str = "storage/models/qwen2.5-7b-instruct-q4_k_m.gguf"
    local_slm_server_url: str = "http://127.0.0.1:8089/v1/chat/completions"

    # Defaults & Free Mode
    free_mode: bool = True
    active_provider: str = "free"
    active_model: str = "gemini-2.5-flash"
    default_genre: str = "xianxia"
    
    class Config:
        env_file = BASE_DIR / ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
