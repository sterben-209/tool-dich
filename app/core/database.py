import aiosqlite
from typing import Optional, List, Dict, Any
from app.core.config import DB_PATH
from app.core.logger import logger
from app.core.async_worker import SQLiteConnectionManager

db_manager = SQLiteConnectionManager(str(DB_PATH))


class DBConnectionContext:
    def __init__(self, conn: aiosqlite.Connection):
        self.conn = conn

    async def __aenter__(self) -> aiosqlite.Connection:
        return self.conn

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.conn.close()

    def __getattr__(self, item):
        return getattr(self.conn, item)


async def get_db_connection() -> DBConnectionContext:
    conn = await aiosqlite.connect(DB_PATH)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON")
    await conn.execute("PRAGMA journal_mode = WAL")
    await conn.execute("PRAGMA synchronous = NORMAL")
    await conn.execute("PRAGMA wal_autocheckpoint = 1000")
    return DBConnectionContext(conn)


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

        CREATE TABLE IF NOT EXISTS novel_characters (
            id TEXT PRIMARY KEY,
            novel_id TEXT NOT NULL,
            name TEXT NOT NULL,
            aliases TEXT DEFAULT '',
            gender TEXT DEFAULT 'unknown',
            role TEXT DEFAULT '',
            pronoun_self TEXT DEFAULT 'tôi',
            pronoun_other TEXT DEFAULT 'cậu',
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(novel_id) REFERENCES novels(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS entity_annotations (
            term TEXT PRIMARY KEY,
            vietnamese_title TEXT NOT NULL,
            annotation TEXT NOT NULL,
            source TEXT DEFAULT 'wikipedia',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS chapter_summaries (
            id TEXT PRIMARY KEY,
            novel_id TEXT NOT NULL,
            chapter_index INTEGER NOT NULL,
            summary_text TEXT NOT NULL,
            key_events TEXT DEFAULT '',
            active_characters TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(novel_id) REFERENCES novels(id) ON DELETE CASCADE,
            UNIQUE(novel_id, chapter_index)
        );
        """)

        # Kiểm tra và thêm cột mới vào bảng novels nếu chưa có
        async with conn.execute("PRAGMA table_info(novels)") as cursor:
            existing_cols = [row["name"] for row in await cursor.fetchall()]
            if "world_setting" not in existing_cols:
                await conn.execute("ALTER TABLE novels ADD COLUMN world_setting TEXT DEFAULT ''")
            if "default_pronoun_pair" not in existing_cols:
                await conn.execute("ALTER TABLE novels ADD COLUMN default_pronoun_pair TEXT DEFAULT 'tôi - cậu'")

        # Kiểm tra và thêm cột literary_score vào bảng chapters nếu chưa có
        async with conn.execute("PRAGMA table_info(chapters)") as cursor:
            chap_cols = [row["name"] for row in await cursor.fetchall()]
            if "literary_score" not in chap_cols:
                await conn.execute("ALTER TABLE chapters ADD COLUMN literary_score REAL DEFAULT 85.0")

        # Khởi tạo bảng Knowledge Graph & FTS5 Virtual Table
        await conn.executescript("""
        CREATE TABLE IF NOT EXISTS character_relations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            novel_id TEXT NOT NULL,
            char_a TEXT NOT NULL,
            char_b TEXT NOT NULL,
            relation_type TEXT NOT NULL,
            affinity_score INTEGER DEFAULT 0,
            pronoun_a_to_b TEXT DEFAULT '',
            pronoun_b_to_a TEXT DEFAULT '',
            context_note TEXT DEFAULT '',
            first_chapter INTEGER DEFAULT 1,
            last_updated_chapter INTEGER DEFAULT 1,
            UNIQUE(novel_id, char_a, char_b)
        );

        CREATE INDEX IF NOT EXISTS idx_char_rel_a ON character_relations(novel_id, char_a);
        CREATE INDEX IF NOT EXISTS idx_char_rel_b ON character_relations(novel_id, char_b);

        CREATE TABLE IF NOT EXISTS plot_threads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            novel_id TEXT NOT NULL,
            thread_code TEXT NOT NULL,
            thread_name TEXT NOT NULL,
            thread_category TEXT DEFAULT 'vow',
            status TEXT DEFAULT 'active',
            importance INTEGER DEFAULT 5,
            involved_entities TEXT DEFAULT '',
            summary TEXT NOT NULL,
            origin_chapter INTEGER NOT NULL,
            last_mentioned_chapter INTEGER NOT NULL,
            UNIQUE(novel_id, thread_code)
        );

        CREATE INDEX IF NOT EXISTS idx_plot_threads_active
        ON plot_threads(novel_id, status, importance DESC);

        CREATE TABLE IF NOT EXISTS chapter_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            novel_id TEXT NOT NULL,
            chapter_number INTEGER NOT NULL,
            event_type TEXT DEFAULT 'milestone',
            entities_mentioned TEXT NOT NULL,
            keywords TEXT NOT NULL,
            event_summary TEXT NOT NULL,
            raw_excerpt TEXT DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_chapter_events_novel_chap
        ON chapter_events(novel_id, chapter_number);

        CREATE VIRTUAL TABLE IF NOT EXISTS chapter_events_fts USING fts5(
            entities_mentioned,
            keywords,
            event_summary,
            raw_excerpt,
            content='chapter_events',
            content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        );

        CREATE TRIGGER IF NOT EXISTS trg_chapter_events_ai AFTER INSERT ON chapter_events BEGIN
            INSERT INTO chapter_events_fts(rowid, entities_mentioned, keywords, event_summary, raw_excerpt)
            VALUES (new.id, new.entities_mentioned, new.keywords, new.event_summary, new.raw_excerpt);
        END;

        CREATE TRIGGER IF NOT EXISTS trg_chapter_events_ad AFTER DELETE ON chapter_events BEGIN
            INSERT INTO chapter_events_fts(chapter_events_fts, rowid, entities_mentioned, keywords, event_summary, raw_excerpt)
            VALUES ('delete', old.id, old.entities_mentioned, old.keywords, old.event_summary, old.raw_excerpt);
        END;

        CREATE TRIGGER IF NOT EXISTS trg_chapter_events_au AFTER UPDATE ON chapter_events BEGIN
            INSERT INTO chapter_events_fts(chapter_events_fts, rowid, entities_mentioned, keywords, event_summary, raw_excerpt)
            VALUES ('delete', old.id, old.entities_mentioned, old.keywords, old.event_summary, old.raw_excerpt);
            INSERT INTO chapter_events_fts(rowid, entities_mentioned, keywords, event_summary, raw_excerpt)
            VALUES (new.id, new.entities_mentioned, new.keywords, new.event_summary, new.raw_excerpt);
        END;
        """)

        await conn.commit()
    logger.info("Khởi tạo cơ sở dữ liệu thành công.")


async def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    async with await get_db_connection() as conn:
        async with conn.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cursor:
            row = await cursor.fetchone()
            if row is not None:
                return row["value"]
    from app.core.config import settings as app_settings
    env_val = getattr(app_settings, key, None)
    if env_val is not None and env_val != "":
        if isinstance(env_val, bool):
            return "true" if env_val else "false"
        return str(env_val)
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


async def optimize_database() -> Dict[str, Any]:
    """
    Zero-Bloat Maintenance Engine:
    Thu dọn rác phân mảnh, checkpoint toàn bộ file WAL vào database chính
    và thu hồi dung lượng đĩa thừa về cho hệ điều hành.
    """
    async with await get_db_connection() as conn:
        await conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        await conn.execute("PRAGMA incremental_vacuum")
        await conn.execute("PRAGMA optimize")
    
    size_bytes = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    size_mb = round(size_bytes / (1024 * 1024), 2)
    logger.info(f"Đã hoàn thành tối ưu hóa database SQLite. Dung lượng hiện tại: {size_mb} MB")
    return {
        "success": True,
        "db_size_mb": size_mb,
        "status": "optimized"
    }
