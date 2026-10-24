import os
from pathlib import Path
from typing import List, Dict, Optional
import ebooklib
from ebooklib import epub
from app.core.logger import logger
from app.core.config import EXPORT_DIR


def export_novel_to_epub(
    novel_title: str,
    author: str,
    chapters: List[Dict[str, str]],
    output_path: Optional[Path] = None,
    cover_path: Optional[Path] = None
) -> Path:
    """Đóng gói toàn bộ các chương đã dịch thành file sách điện tử EPUB chuẩn mực kèm bìa sách"""
    book = epub.EpubBook()

    # Thiết lập metadata
    book.set_identifier(f"tooldich-{abs(hash(novel_title))}")
    book.set_title(novel_title)
    book.set_language("vi")
    book.add_author(author or "Dịch giả AI - Tool Dịch")

    # Thiết lập ảnh bìa nếu có
    if cover_path and cover_path.exists():
        try:
            cover_ext = cover_path.suffix.lower()
            if cover_ext in [".jpg", ".jpeg", ".png"]:
                book.set_cover(f"cover{cover_ext}", cover_path.read_bytes())
                logger.info(f"Đã nhúng ảnh bìa vào file EPUB: {cover_path.name}")
        except Exception as e:
            logger.warning(f"Lỗi nhúng ảnh bìa vào EPUB: {e}")

    # CSS cơ bản định dạng văn bản đọc sách đẹp mắt
    style = """
    @namespace epub "http://www.idpf.org/2007/ops";
    body {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Georgia, serif;
        line-height: 1.8;
        padding: 5% 5%;
        text-align: justify;
    }
    h1, h2 {
        text-align: center;
        font-weight: bold;
        margin-bottom: 2em;
    }
    p {
        text-indent: 1.5em;
        margin-bottom: 0.8em;
    }
    """
    default_css = epub.EpubItem(
        uid="style_nav",
        file_name="style/nav.css",
        media_type="text/css",
        content=style
    )
    book.add_item(default_css)

    spine = ["nav"]
    toc = []

    for i, chap in enumerate(chapters, 1):
        chap_title = chap.get("translated_title") or chap.get("title") or f"Chương {i}"
        content_text = chap.get("translated_text") or chap.get("original_text") or ""
        
        # Chuyển đổi đoạn văn sang thẻ <p>
        paragraphs = [f"<p>{p.strip()}</p>" for p in content_text.split("\n") if p.strip()]
        html_content = f"<h2>{chap_title}</h2>\n" + "\n".join(paragraphs)

        c = epub.EpubHtml(
            title=chap_title,
            file_name=f"chap_{i:04d}.xhtml",
            lang="vi"
        )
        c.content = html_content
        c.add_item(default_css)
        book.add_item(c)
        
        spine.append(c)
        toc.append(c)

    book.toc = tuple(toc)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = spine

    # Lưu file ra đĩa
    safe_title = "".join(c for c in novel_title if c.isalnum() or c in (" ", "_", "-")).strip()
    if not safe_title:
        safe_title = "novel"
    
    if output_path is None:
        output_path = EXPORT_DIR / f"{safe_title}.epub"
        
    epub.write_epub(str(output_path), book, {})
    logger.info(f"Đã xuất file EPUB thành công: {output_path}")
    return output_path


def export_novel_to_txt(
    novel_title: str,
    chapters: List[Dict[str, str]],
    output_path: Optional[Path] = None
) -> Path:
    """Xuất truyện sang file TXT thuần"""
    safe_title = "".join(c for c in novel_title if c.isalnum() or c in (" ", "_", "-")).strip()
    if not safe_title:
        safe_title = "novel"
        
    if output_path is None:
        output_path = EXPORT_DIR / f"{safe_title}.txt"

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"=== {novel_title} ===\n\n")
        for i, chap in enumerate(chapters, 1):
            chap_title = chap.get("translated_title") or chap.get("title") or f"Chương {i}"
            content = chap.get("translated_text") or chap.get("original_text") or ""
            f.write(f"\n\n--- {chap_title} ---\n\n")
            f.write(content)
            
    return output_path
