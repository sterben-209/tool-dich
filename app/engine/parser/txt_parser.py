import re
from typing import List, Dict, Tuple
from charset_normalizer import from_bytes
from app.core.logger import logger

# Regex patterns for Chinese, Japanese, English, Vietnamese chapter headings
CHAPTER_PATTERNS = [
    # Tiếng Trung: 第1章, 第一百二十章, 第12回, 楔子, 序章
    r"^\s*(第[0-9零一二三四五六七八九十百千万]+[章回节卷部篇][^\n\r]*)",
    r"^\s*(序章|楔子|尾声|番外[^\n\r]*)",
    # Tiếng Anh: Chapter 1, CHAPTER I, Episode 12, Prologue, Epilogue
    r"^\s*(Chapter\s+[0-9IVXLCDM]+[^\n\r]*)",
    r"^\s*(CHAPTER\s+[0-9IVXLCDM]+[^\n\r]*)",
    r"^\s*(Prologue|Epilogue|Side\s*Story[^\n\r]*)",
    # Tiếng Nhật: 第1話, 第12章, プロローグ
    r"^\s*(第?[0-9一二三四五六七八九十百千万]+[話章幕][^\n\r]*)",
    r"^\s*(プロローグ|エピローグ[^\n\r]*)",
    # Tiếng Việt: Chương 1, Hồi 12
    r"^\s*(Chương\s+[0-9]+[^\n\r]*)",
    r"^\s*(Hồi\s+[0-9]+[^\n\r]*)",
]

COMBINED_PATTERN = re.compile("|".join(f"({p})" for p in CHAPTER_PATTERNS), re.IGNORECASE | re.MULTILINE)


def detect_and_decode(raw_bytes: bytes) -> Tuple[str, str]:
    """Tự động phát hiện encoding và decode văn bản chính xác nhất"""
    # Thử UTF-8 trước
    try:
        text = raw_bytes.decode("utf-8")
        return text, "utf-8"
    except UnicodeDecodeError:
        pass

    # Dùng charset_normalizer đoán bảng mã (GB18030, Shift-JIS, Big5,...)
    results = from_bytes(raw_bytes)
    best_match = results.best()
    if best_match is not None:
        encoding = best_match.encoding
        logger.info(f"Charset auto-detected: {encoding}")
        return str(best_match), encoding

    # Fallback dự phòng cho tiếng Trung
    for enc in ["gb18030", "gbk", "shift_jis", "cp932", "latin-1"]:
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue

    return raw_bytes.decode("utf-8", errors="replace"), "utf-8-replaced"


def split_into_chapters(text: str) -> List[Dict[str, str]]:
    """Phân tách văn bản thành danh sách các chương chuẩn"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    
    chapters: List[Dict[str, str]] = []
    current_title = "Phần Mở Đầu"
    current_lines: List[str] = []
    
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current_lines:
                current_lines.append("")
            continue
            
        # Kiểm tra xem dòng có phải là tiêu đề chương không
        is_chapter_heading = False
        if len(stripped) <= 80:
            for pattern in CHAPTER_PATTERNS:
                if re.match(pattern, stripped, re.IGNORECASE):
                    is_chapter_heading = True
                    break
        
        if is_chapter_heading:
            content = "\n".join(current_lines).strip()
            if content:
                chapters.append({
                    "title": current_title,
                    "content": content
                })
            current_title = stripped
            current_lines = []
        else:
            current_lines.append(line)
            
    # Thêm chương cuối cùng
    if current_lines:
        content = "\n".join(current_lines).strip()
        if content:
            chapters.append({
                "title": current_title,
                "content": content
            })
            
    # Nếu không tìm thấy chương nào theo regex (ví dụ truyện ngắn không có đề mục)
    # Tự động chia nhỏ theo khối ~3000 từ để dịch mượt mà
    if len(chapters) <= 1 and len(text) > 6000:
        logger.info("Không nhận diện được tiêu đề chương, tự động chia theo khối ký tự...")
        return chunk_text_by_length(text)
        
    return chapters


def chunk_text_by_length(text: str, chunk_size: int = 3500) -> List[Dict[str, str]]:
    """Chia nhỏ văn bản không có tiêu đề thành các phần tương đương chương"""
    paragraphs = text.split("\n")
    chunks = []
    current_chunk = []
    current_len = 0
    part = 1
    
    for para in paragraphs:
        current_chunk.append(para)
        current_len += len(para)
        if current_len >= chunk_size:
            chunks.append({
                "title": f"Phần {part}",
                "content": "\n".join(current_chunk).strip()
            })
            part += 1
            current_chunk = []
            current_len = 0
            
    if current_chunk:
        chunks.append({
            "title": f"Phần {part}",
            "content": "\n".join(current_chunk).strip()
        })
        
    return chunks
