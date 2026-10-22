import base64
from typing import List, Dict
from app.core.logger import logger
from app.engine.parser.txt_parser import split_into_chapters


def encode_image_to_base64(image_bytes: bytes) -> str:
    """Chuyển đổi bytes ảnh sang chuỗi base64"""
    return base64.b64encode(image_bytes).decode("utf-8")


async def ocr_image_with_vision(image_bytes: bytes, mime_type: str = "image/jpeg", api_key: str = "") -> str:
    """Sử dụng Gemini Vision để OCR hình ảnh trang truyện/scan với độ chính xác cao"""
    import httpx
    
    if not api_key:
        logger.warning("Không có API key để chạy Vision OCR, chuyển sang fallback.")
        return "[Hình ảnh truyện scan - Vui lòng cấu hình Gemini API Key để tự động nhận diện chữ]"
        
    b64_data = encode_image_to_base64(image_bytes)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    
    payload = {
        "contents": [{
            "parts": [
                {"text": "Hãy trích xuất toàn bộ văn bản trong hình ảnh này một cách chính xác tuyệt đối theo thứ tự đọc tự nhiên từ trên xuống dưới, từ phải sang trái nếu là truyện tiếng Nhật/Trung. Giữ nguyên cấu trúc phân đoạn và lời thoại, không thêm bớt bình luận."},
                {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": b64_data
                    }
                }
            ]
        }]
    }
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.post(url, json=payload)
        if res.status_code == 200:
            data = res.json()
            extracted_text = data["candidates"][0]["content"]["parts"][0]["text"]
            return extracted_text
        else:
            logger.error(f"Lỗi Vision OCR: {res.status_code} - {res.text}")
            return f"[Lỗi OCR: {res.status_code}]"
