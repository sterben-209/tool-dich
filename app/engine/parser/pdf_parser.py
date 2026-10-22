import fitz  # PyMuPDF
from typing import List, Dict
from app.core.logger import logger
from app.engine.parser.txt_parser import split_into_chapters


def parse_pdf_file(pdf_bytes: bytes) -> List[Dict[str, str]]:
    """Trích xuất nội dung từ file PDF và tách thành các chương"""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    full_text_parts = []
    
    logger.info(f"Đang bóc tách PDF gồm {len(doc)} trang...")
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        
        # Lọc bỏ số trang đơn lẻ hoặc dòng rỗng
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        cleaned_lines = []
        for line in lines:
            if line.isdigit() and len(line) <= 4:
                continue  # Bỏ số trang
            cleaned_lines.append(line)
            
        full_text_parts.append("\n".join(cleaned_lines))
        
    full_text = "\n\n".join(full_text_parts)
    return split_into_chapters(full_text)
