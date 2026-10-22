import aiosqlite
from typing import Optional, List, Dict, Any
from app.core.config import DB_PATH
from app.core.logger import logger


async def get_db_connection() -> aiosqlite.Connection:
    conn = await aiosqlite.connect(DB_PATH)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON")
    return conn


async def init_db() -> None:
    """Khởi tạo toàn bộ bảng trong SQLite nếu chưa tồn tại"""
    logger.info(f"Khởi tạo cơ sở dữ liệu tại {DB_PATH}")
    async with await get_db_connection() as conn:
        await conn.executescript("""
        CREATE TABLE IF NOT EXISTS novels (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            author TEXT DEFAULT '',
            source_lang TEXT NOT NULL,
            genre TEXT DEFAULT 'xianxia',
            description TEXT DEFAULT '',
            cover_image TEXT DEFAULT '',
            total_chapters INTEGER DEFAULT 0,
            completed_chapters INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS chapters (
            id TEXT PRIMARY KEY,
            novel_id TEXT NOT NULL,
            chapter_index INTEGER NOT NULL,
            title TEXT NOT NULL,
            translated_title TEXT DEFAULT '',
            original_text TEXT NOT NULL,
            translated_text TEXT DEFAULT '',
            status TEXT DEFAULT 'pending',
            error_message TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(novel_id) REFERENCES novels(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS glossaries (
            id TEXT PRIMARY KEY,
            novel_id TEXT NOT NULL,
            original_term TEXT NOT NULL,
            translated_term TEXT NOT NULL,
            category TEXT DEFAULT 'character',
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(novel_id) REFERENCES novels(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        await conn.commit()
    logger.info("Khởi tạo cơ sở dữ liệu thành công.")


async def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    async with await get_db_connection() as conn:
        async with conn.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return row["value"]
    return default


async def set_setting(key: str, value: str) -> None:
    async with await get_db_connection() as conn:
        await conn.execute(
            """
            INSERT INTO settings (key, value, updated_at) 
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
            """,
            (key, value)
        )
        await conn.commit()
