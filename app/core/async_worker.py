# File: app/core/async_worker.py
from __future__ import annotations

import asyncio
import sqlite3
import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Awaitable, Callable, Optional, Union


class TaskPriority(IntEnum):
    INTERACTIVE_SINGLE = 0   # Ưu tiên cao nhất: Reader Studio dịch 1 chương / Lưu tay / Thêm Glossary
    RETRY_REPOLISH = 1       # Ưu tiên cao: Dịch / nhuận sắc lại đoạn điểm thẩm mỹ thấp
    BATCH_BACKGROUND = 10    # Chạy ngầm: WebSocket Batch Translation (50-100 chương)
    MAINTENANCE = 20         # Bảo trì: FTS5 optimize / incremental_vacuum


@dataclass(slots=True)
class WriteOperation:
    sql: str
    params: Any = ()
    many: bool = False
    future: Optional[asyncio.Future[int]] = None


class SQLiteConnectionManager:
    """
    Quản lý kết nối SQLite WAL tối ưu trên Arch Linux & đa nền tảng:
    - Đa luồng đọc không khóa (Wait-free Readers).
    - Duy nhất 1 Daemon ghi bất đồng bộ có gom nhóm giao dịch (Coalesced Single-Writer).
    """

    def __init__(self, db_path: str) -> None:
        self.db_path = str(db_path)
        self._write_queue: asyncio.Queue[Optional[WriteOperation]] = asyncio.Queue(maxsize=4096)
        self._writer_task: Optional[asyncio.Task[None]] = None
        self._running = False
        self.stats = {"commits": 0, "ops_executed": 0, "lock_errors": 0}

    def create_connection(self, readonly: bool = False) -> sqlite3.Connection:
        uri = f"file:{self.db_path}{'?mode=ro' if readonly else ''}"
        conn = sqlite3.connect(
            uri if readonly else self.db_path,
            uri=readonly,
            timeout=15.0,
            isolation_level=None,  # Autocommit mode để chủ động điều khiển BEGIN IMMEDIATE
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        if not readonly:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA wal_autocheckpoint = 1000;")
            conn.execute("PRAGMA journal_size_limit = 67108864;")
            conn.execute("PRAGMA auto_vacuum = INCREMENTAL;")
        conn.execute("PRAGMA mmap_size = 67108864;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    async def start_writer_daemon(
        self, batch_window_ms: float = 25.0, max_batch_ops: int = 32
    ) -> None:
        if self._running:
            return
        self._running = True
        self._writer_task = asyncio.create_task(
            self._writer_loop(batch_window_ms=batch_window_ms, max_batch_ops=max_batch_ops)
        )

    async def stop_writer_daemon(self) -> None:
        if not self._running:
            return
        self._running = False
        await self._write_queue.put(None)
        if self._writer_task:
            await self._writer_task

    async def execute_write(
        self,
        sql: str,
        params: Any = (),
        many: bool = False,
        wait: bool = True,
    ) -> int:
        """Đẩy lệnh ghi vào hàng đợi Single-Writer, ngăn chặn lỗi database is locked."""
        loop = asyncio.get_running_loop()
        fut: Optional[asyncio.Future[int]] = loop.create_future() if wait else None
        op = WriteOperation(sql=sql, params=params, many=many, future=fut)
        await self._write_queue.put(op)
        if fut is not None:
            return await fut
        return 0

    async def _writer_loop(self, batch_window_ms: float, max_batch_ops: int) -> None:
        conn = self.create_connection(readonly=False)
        try:
            while self._running or not self._write_queue.empty():
                first_op = await self._write_queue.get()
                if first_op is None:
                    self._write_queue.task_done()
                    break

                batch: list[WriteOperation] = [first_op]
                deadline = time.monotonic() + (batch_window_ms / 1000.0)

                while len(batch) < max_batch_ops:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    try:
                        next_op = await asyncio.wait_for(
                            self._write_queue.get(), timeout=remaining
                        )
                        if next_op is None:
                            self._running = False
                            self._write_queue.task_done()
                            break
                        batch.append(next_op)
                    except asyncio.TimeoutError:
                        break

                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    results: list[int] = []
                    for op in batch:
                        if op.many:
                            cur = conn.executemany(op.sql, op.params)
                        else:
                            cur = conn.execute(op.sql, op.params)
                        results.append(cur.lastrowid or cur.rowcount)
                        self.stats["ops_executed"] += 1
                    conn.execute("COMMIT;")
                    self.stats["commits"] += 1

                    for op, res in zip(batch, results):
                        if op.future and not op.future.done():
                            op.future.set_result(res)
                except Exception as exc:
                    try:
                        conn.execute("ROLLBACK;")
                    except sqlite3.Error:
                        pass
                    if isinstance(exc, sqlite3.OperationalError):
                        self.stats["lock_errors"] += 1
                    for op in batch:
                        if op.future and not op.future.done():
                            op.future.set_exception(exc)
                finally:
                    for _ in batch:
                        self._write_queue.task_done()
        finally:
            conn.close()


@dataclass(order=True)
class PrioritizedTranslationJob:
    priority: int
    sequence_id: int
    novel_id: Union[str, int] = field(compare=False)
    chapter_id: Union[str, int] = field(compare=False)
    chapter_number: int = field(compare=False)
    raw_title: str = field(compare=False)
    raw_text: str = field(compare=False)
    is_batch: bool = field(compare=False, default=False)
    progress_callback: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = field(
        compare=False, default=None
    )
    future: Optional[asyncio.Future[dict[str, Any]]] = field(compare=False, default=None)


class PreemptiveTranslationWorker:
    """
    Worker bất đồng bộ hỗ trợ:
    1. Chiếm quyền ưu tiên (Pre-emption): Khi người dùng dịch 1 chương trên Reader Studio,
       tạm dừng luồng Batch ngầm trong 5 giây để phục vụ người dùng trước.
    2. Batch Commits: Gom 5-10 chương dịch hàng loạt vào 1 transaction SQLite duy nhất.
    """

    def __init__(
        self,
        db_manager: SQLiteConnectionManager,
        pipeline_executor: Callable[[PrioritizedTranslationJob], Awaitable[dict[str, Any]]],
        batch_commit_size: int = 5,
    ) -> None:
        self.db_manager = db_manager
        self.pipeline_executor = pipeline_executor
        self.batch_commit_size = batch_commit_size
        self.queue: asyncio.PriorityQueue[Optional[PrioritizedTranslationJob]] = (
            asyncio.PriorityQueue()
        )
        self._seq = 0
        self._interactive_gate = asyncio.Event()
        self._interactive_gate.set()
        self._pause_timer_task: Optional[asyncio.Task[None]] = None
        self._worker_task: Optional[asyncio.Task[None]] = None
        self._chapter_buffer: list[tuple[str, str, float, Union[str, int]]] = []
        self._event_buffer: list[tuple[Union[str, int], int, str, str, str, str, str]] = []

    async def start(self) -> None:
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        await self.queue.put(None)
        if self._worker_task:
            await self._worker_task

    def preempt_batch_for_interactive(self, pause_seconds: float = 5.0) -> None:
        """Tạm dừng luồng Batch trong 5 giây để ưu tiên cho Reader Studio."""
        self._interactive_gate.clear()
        if self._pause_timer_task and not self._pause_timer_task.done():
            self._pause_timer_task.cancel()

        async def _resume_after_delay() -> None:
            try:
                await asyncio.sleep(pause_seconds)
            except asyncio.CancelledError:
                return
            finally:
                self._interactive_gate.set()

        self._pause_timer_task = asyncio.create_task(_resume_after_delay())

    async def submit_chapter(
        self,
        novel_id: Union[str, int],
        chapter_id: Union[str, int],
        chapter_number: int,
        raw_title: str,
        raw_text: str,
        priority: TaskPriority = TaskPriority.INTERACTIVE_SINGLE,
        preempt_pause_sec: float = 5.0,
        progress_callback: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = None,
    ) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._seq += 1
        is_batch = priority == TaskPriority.BATCH_BACKGROUND

        if priority == TaskPriority.INTERACTIVE_SINGLE:
            await self.flush_batch_buffer()
            self.preempt_batch_for_interactive(pause_seconds=preempt_pause_sec)

        job = PrioritizedTranslationJob(
            priority=int(priority),
            sequence_id=self._seq,
            novel_id=novel_id,
            chapter_id=chapter_id,
            chapter_number=chapter_number,
            raw_title=raw_title,
            raw_text=raw_text,
            is_batch=is_batch,
            progress_callback=progress_callback,
            future=fut,
        )
        await self.queue.put(job)
        return await fut

    async def flush_batch_buffer(self) -> None:
        """Ghi gộp toàn bộ các chương Batch đã hoàn thành xuống SQLite trong 1 lần."""
        if self._chapter_buffer:
            chapters_to_commit = list(self._chapter_buffer)
            self._chapter_buffer.clear()
            await self.db_manager.execute_write(
                """
                UPDATE chapters
                SET translated_title = ?,
                    translated_text = ?,
                    literary_score = ?,
                    status = 'translated',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                chapters_to_commit,
                many=True,
                wait=True,
            )

        if self._event_buffer:
            events_to_commit = list(self._event_buffer)
            self._event_buffer.clear()
            await self.db_manager.execute_write(
                """
                INSERT INTO chapter_events (
                    novel_id, chapter_number, event_type,
                    entities_mentioned, keywords, event_summary, raw_excerpt
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                events_to_commit,
                many=True,
                wait=True,
            )

    async def _run_loop(self) -> None:
        while True:
            job = await self.queue.get()
            if job is None:
                await self.flush_batch_buffer()
                self.queue.task_done()
                break

            try:
                if job.is_batch:
                    await self._interactive_gate.wait()

                result = await self.pipeline_executor(job)
                passed = bool(result.get("integrity_passed", False))
                translated_text = str(result.get("translated_text", "")).strip()

                # Chặn tuyệt đối việc ghi chuỗi rỗng vào DB (Ngừa tái phát Bug 1)
                if not passed or not translated_text:
                    await self.db_manager.execute_write(
                        "UPDATE chapters SET status = 'error' WHERE id = ?",
                        (job.chapter_id,),
                        many=False,
                        wait=True,
                    )
                    if job.future and not job.future.done():
                        job.future.set_result(result)
                    continue

                translated_title = str(result.get("translated_title", job.raw_title))
                lit_score = float(result.get("literary_score", 85.0))
                kg_events: list[dict[str, Any]] = result.get("extracted_events", [])

                if job.is_batch:
                    self._chapter_buffer.append(
                        (translated_title, translated_text, lit_score, job.chapter_id)
                    )
                    for ev in kg_events:
                        self._event_buffer.append(
                            (
                                ev["novel_id"],
                                ev["chapter_number"],
                                ev["event_type"],
                                ev["entities_mentioned"],
                                ev["keywords"],
                                ev["event_summary"],
                                ev["raw_excerpt"],
                            )
                        )
                    if (
                        len(self._chapter_buffer) >= self.batch_commit_size
                        or self.queue.empty()
                    ):
                        await self.flush_batch_buffer()
                else:
                    await self.db_manager.execute_write(
                        """
                        UPDATE chapters
                        SET translated_title = ?,
                            translated_text = ?,
                            literary_score = ?,
                            status = 'translated',
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (translated_title, translated_text, lit_score, job.chapter_id),
                        many=False,
                        wait=True,
                    )
                    if kg_events:
                        await self.db_manager.execute_write(
                            """
                            INSERT INTO chapter_events (
                                novel_id, chapter_number, event_type,
                                entities_mentioned, keywords, event_summary, raw_excerpt
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            [
                                (
                                    ev["novel_id"],
                                    ev["chapter_number"],
                                    ev["event_type"],
                                    ev["entities_mentioned"],
                                    ev["keywords"],
                                    ev["event_summary"],
                                    ev["raw_excerpt"],
                                )
                                for ev in kg_events
                            ],
                            many=True,
                            wait=True,
                        )
                    self._interactive_gate.set()

                if job.progress_callback:
                    await job.progress_callback(result)

                if job.future and not job.future.done():
                    job.future.set_result(result)

            except Exception as exc:
                if job.future and not job.future.done():
                    job.future.set_exception(exc)
            finally:
                self.queue.task_done()
