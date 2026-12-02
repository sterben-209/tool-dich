"""
CLI tiện ích cho Tool Dịch: kiểm tra trạng thái Free Engines và dịch tiểu thuyết JA/ZH/EN -> VI trực tiếp.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.database import get_db_connection, init_db
from app.engine.cleaner.narrative_memory import extract_heuristic_summary
from app.engine.cleaner.story_bible import scan_and_enrich_story_bible
from app.engine.exporter.epub_exporter import export_novel_to_epub, export_novel_to_txt
from app.engine.parser.epub_parser import parse_epub_file
from app.engine.parser.language_detector import detect_file_format, detect_language
from app.engine.parser.pdf_parser import parse_pdf_file
from app.engine.parser.txt_parser import detect_and_decode, split_into_chapters
from app.engine.router.llm_router import router as llm_router
from app.engine.translator import human_translator


def _parse_chapter_range(spec: Optional[str], total: int) -> Tuple[int, int]:
    if not spec:
        return 1, total
    spec = spec.strip()
    if "-" in spec:
        a, b = spec.split("-", 1)
        start = max(1, int(a)) if a.strip() else 1
        end = min(total, int(b)) if b.strip() else total
        return start, max(start, end)
    idx = max(1, min(total, int(spec)))
    return idx, idx


def _load_chapters_from_file(file_path: Path) -> Tuple[List[Dict[str, str]], Dict[str, str]]:
    raw_bytes = file_path.read_bytes()
    fmt = detect_file_format(file_path.name, raw_bytes)
    meta = {"title": file_path.stem, "author": "", "language": "auto"}
    if fmt == "epub":
        chapters, epub_meta = parse_epub_file(raw_bytes)
        meta.update({k: v for k, v in epub_meta.items() if v})
        return chapters, meta
    if fmt == "pdf":
        chapters = parse_pdf_file(raw_bytes)
        return chapters, meta
    decoded, _ = detect_and_decode(raw_bytes)
    chapters = split_into_chapters(decoded)
    return chapters, meta


async def cmd_status() -> int:
    await init_db()
    status = await llm_router.check_free_providers_status()
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


async def cmd_translate(args: argparse.Namespace) -> int:
    await init_db()
    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"Không tìm thấy tệp: {input_path}", file=sys.stderr)
        return 1

    chapters_raw, meta = _load_chapters_from_file(input_path)
    if not chapters_raw:
        print("Không tách được chương nào từ tệp đầu vào.", file=sys.stderr)
        return 1

    sample = "\n\n".join(c["content"] for c in chapters_raw[:3])
    detected = detect_language(sample)
    source_lang = meta["language"] if args.lang == "auto" and meta.get("language") in ("ja", "zh", "en") else (
        detected["lang"] if args.lang == "auto" else args.lang
    )

    if args.genre == "auto":
        genre = "lightnovel" if source_lang == "ja" else ("xianxia" if source_lang == "zh" else "fantasy")
    else:
        genre = args.genre

    start_idx, end_idx = _parse_chapter_range(args.chapters, len(chapters_raw))
    target_chapters = chapters_raw[start_idx - 1 : end_idx]

    print(
        f"📘 {meta.get('title', input_path.stem)} | Ngôn ngữ: {source_lang.upper()} | "
        f"Thể loại: {genre} | Free Mode: {args.free} | Chương: {start_idx}-{end_idx}/{len(chapters_raw)}"
    )

    novel_id: Optional[str] = None
    if args.save_db:
        novel_id = f"nov_{uuid.uuid4().hex[:8]}"
        async with await get_db_connection() as conn:
            await conn.execute(
                "INSERT INTO novels (id, title, author, source_lang, genre, total_chapters, completed_chapters) VALUES (?, ?, ?, ?, ?, ?, 0)",
                (novel_id, meta.get("title", input_path.stem), meta.get("author", ""), source_lang, genre, len(chapters_raw)),
            )
            for idx, c in enumerate(chapters_raw, 1):
                await conn.execute(
                    "INSERT INTO chapters (id, novel_id, chapter_index, title, original_text, status) VALUES (?, ?, ?, ?, ?, 'pending')",
                    (f"chap_{novel_id}_{idx:04d}", novel_id, idx, c["title"], c["content"]),
                )
            await conn.commit()
        await scan_and_enrich_story_bible(novel_id)

    rolling_summaries: List[str] = []
    exported_chapters: List[Dict[str, str]] = []

    for offset, chap in enumerate(target_chapters, start=start_idx):
        context_summary = "\n".join(rolling_summaries[-3:]) if rolling_summaries else None
        ok, trans_title, trans_text, pipe_meta = await human_translator.translate_chapter(
            original_text=chap["content"],
            original_title=chap["title"],
            genre=genre,
            source_lang=source_lang,
            context_summary=context_summary,
            provider=args.provider,
            model=args.model,
            novel_id=novel_id,
            chapter_index=offset,
            free_mode=args.free,
        )
        if not ok:
            print(f"  ✕ Chương {offset} ({chap['title']}): {trans_text}", file=sys.stderr)
            continue

        score = pipe_meta.get("human_pipeline", {}).get("stage5_audit", {}).get("literary_score", 0.0)
        used_prov = pipe_meta.get("provider", "?")
        print(f"  ✓ Chương {offset}: {trans_title} [{used_prov} | Thẩm mỹ: {score}/100]")

        rolling_summaries.append(f"Chương {offset} ({trans_title}): {extract_heuristic_summary(trans_text, trans_title)}")
        exported_chapters.append({"translated_title": trans_title, "translated_text": trans_text})

        if novel_id:
            async with await get_db_connection() as conn:
                await conn.execute(
                    "UPDATE chapters SET translated_title = ?, translated_text = ?, literary_score = ?, status = 'completed' WHERE id = ?",
                    (trans_title, trans_text, score, f"chap_{novel_id}_{offset:04d}"),
                )
                await conn.execute(
                    "UPDATE novels SET completed_chapters = (SELECT COUNT(*) FROM chapters WHERE novel_id = ? AND status = 'completed') WHERE id = ?",
                    (novel_id, novel_id),
                )
                await conn.commit()

    if not exported_chapters:
        print("Không có chương nào được dịch thành công.", file=sys.stderr)
        return 2

    if args.export_epub:
        out = export_novel_to_epub(
            novel_title=meta.get("title", input_path.stem),
            author=meta.get("author", "Tool Dịch"),
            chapters=exported_chapters,
            output_path=Path(args.export_epub),
        )
        print(f"📦 Đã xuất EPUB: {out}")

    if args.export_txt:
        out_txt = export_novel_to_txt(
            novel_title=meta.get("title", input_path.stem),
            chapters=exported_chapters,
            output_path=Path(args.export_txt),
        )
        print(f"📄 Đã xuất TXT: {out_txt}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tool Dịch CLI (JA / ZH / EN -> VI, hỗ trợ Free Mode)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Kiểm tra trạng thái các engine miễn phí & API keys")

    tr = sub.add_parser("translate", help="Dịch trực tiếp file EPUB / TXT / PDF")
    tr.add_argument("input", help="Đường dẫn file truyện nguồn (.epub, .txt, .pdf)")
    tr.add_argument("--free", action=argparse.BooleanOptionalAction, default=True, help="Bật/tắt Chế Độ Miễn Phí (mặc định: bật)")
    tr.add_argument("--provider", default=None, help="Chỉ định provider: free, gemini, groq, ollama, local_slm, pollinations, google_free, deepseek")
    tr.add_argument("--model", default=None, help="Tên model cụ thể")
    tr.add_argument("--lang", default="auto", choices=["auto", "ja", "zh", "en"], help="Ngôn ngữ gốc")
    tr.add_argument("--genre", default="auto", choices=["auto", "lightnovel", "xianxia", "urban", "fantasy"], help="Thể loại văn phong")
    tr.add_argument("--chapters", default=None, help="Dải chương cần dịch, vd: 1-3 hoặc 2")
    tr.add_argument("--save-db", action="store_true", help="Lưu bộ truyện và kết quả dịch vào SQLite DB")
    tr.add_argument("--export-epub", default=None, help="Xuất bản dịch ra file EPUB")
    tr.add_argument("--export-txt", default=None, help="Xuất bản dịch ra file TXT")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "status":
        return asyncio.run(cmd_status())
    if args.command == "translate":
        return asyncio.run(cmd_translate(args))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
