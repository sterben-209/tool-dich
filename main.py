from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, Response
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from app.core.config import settings, BASE_DIR
from app.core.database import init_db
from app.core.logger import logger
from app.engine.router.llm_router import router as llm_router

# Import API Routers
from app.api.novels import router as novels_router
from app.api.translate import router as translate_router
from app.api.glossary import router as glossary_router
from app.api.settings import router as settings_router
from app.api.export import router as export_router
from app.api.crawler import router as crawler_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Khởi tạo Database khi server bật
    await init_db()
    # Nạp danh sách API keys
    await llm_router.reload_keys()
    logger.info("Máy chủ Tool Dịch đã sẵn sàng phục vụ.")
    yield
    logger.info("Đang tắt máy chủ...")


app = FastAPI(
    title="Tool Dịch - NovelTranslate AI",
    version="1.0.0",
    description="Hệ thống web dịch tiểu thuyết chuyên nghiệp Trung/Nhật/Anh sang Tiếng Việt",
    lifespan=lifespan
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Đăng ký các API Routers
app.include_router(novels_router)
app.include_router(translate_router)
app.include_router(glossary_router)
app.include_router(settings_router)
app.include_router(export_router)
app.include_router(crawler_router)

# Thư mục giao diện tĩnh và ảnh bìa sách
STATIC_DIR = BASE_DIR / "app" / "static"
COVERS_DIR = BASE_DIR / "storage" / "covers"
COVERS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/covers", StaticFiles(directory=COVERS_DIR), name="covers")


# HTML Page Routes
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0f172a"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" font-size="38">📚</text></svg>'
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
async def page_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/reader", response_class=HTMLResponse)
async def page_reader():
    return FileResponse(STATIC_DIR / "reader.html")


@app.get("/glossary", response_class=HTMLResponse)
async def page_glossary():
    return FileResponse(STATIC_DIR / "glossary.html")


@app.get("/settings", response_class=HTMLResponse)
async def page_settings():
    return FileResponse(STATIC_DIR / "settings.html")


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )
