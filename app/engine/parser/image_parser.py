import io
import base64
from typing import List, Dict, Optional, Tuple, Any
from app.core.logger import logger
from app.engine.parser.txt_parser import split_into_chapters

_ocr_engine = None


def get_ocr_engine():
    """Khởi tạo singleton RapidOCR engine để tiết kiệm bộ nhớ và tái sử dụng mô hình ONNX"""
    global _ocr_engine
    if _ocr_engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_engine = RapidOCR()
            logger.info("Đã khởi tạo mô hình RapidOCR ONNX thành công.")
        except Exception as e:
            logger.error(f"Không thể khởi tạo RapidOCR: {e}")
            _ocr_engine = False
    return _ocr_engine if _ocr_engine is not False else None


def ocr_image_local(image_bytes: bytes) -> str:
    """
    Nhận diện chữ (OCR) trực tiếp từ hình ảnh bằng mô hình thần kinh ONNX cục bộ.
    Chạy offline 100%, tốc độ cao, hỗ trợ tiếng Nhật, tiếng Trung và tiếng Anh/Việt.
    """
    engine = get_ocr_engine()
    if engine is None:
        logger.warning("RapidOCR không khả dụng, không thể nhận diện ảnh cục bộ.")
        return ""

    try:
        result, elapse = engine(image_bytes)
        if not result:
            return ""

        # result dạng list các item: [ [ [x1,y1], [x2,y2], [x3,y3], [x4,y4] ], text, score ]
        # Sắp xếp các dòng theo thứ tự đọc tự nhiên từ trên xuống dưới
        # Nếu chênh lệch Y nhỏ hơn 15px thì xem như cùng dòng và xếp từ trái sang phải
        def get_sort_key(item):
            box = item[0]
            top_y = min(pt[1] for pt in box)
            left_x = min(pt[0] for pt in box)
            return (round(top_y / 18) * 18, left_x)

        sorted_items = sorted(result, key=get_sort_key)
        lines = [item[1].strip() for item in sorted_items if item[1].strip()]

        # Ghép thành các đoạn văn mạch lạc
        text = "\n\n".join(lines)
        logger.info(f"Đã OCR thành công {len(lines)} dòng chữ (thời gian xử lý: {elapse if isinstance(elapse, (int, float)) else 'N/A'}s)")
        return text
    except Exception as e:
        logger.error(f"Lỗi khi chạy OCR cục bộ: {e}")
        return ""


async def ocr_image_with_vision(image_bytes: bytes, mime_type: str = "image/jpeg", api_key: str = "") -> str:
    """Fallback nhận diện chữ qua Gemini Vision API khi người dùng chỉ định"""
    import httpx
    
    if not api_key:
        return ""
        
    b64_data = base64.b64encode(image_bytes).decode("utf-8")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    
    payload = {
        "contents": [{
            "parts": [
                {"text": "Hãy trích xuất toàn bộ văn bản trong hình ảnh này một cách chính xác tuyệt đối theo thứ tự đọc tự nhiên từ trên xuống dưới. Giữ nguyên cấu trúc phân đoạn và lời thoại, không thêm bớt bình luận."},
                {
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": b64_data
                    }
                }
            ]
        }]
    }
    
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            res = await client.post(url, json=payload)
            if res.status_code == 200:
                data = res.json()
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            else:
                logger.error(f"Lỗi Vision OCR: {res.status_code} - {res.text}")
                return ""
    except Exception as e:
        logger.error(f"Lỗi gọi Gemini Vision: {e}")
        return ""


async def parse_image_novel(image_bytes: bytes, mime_type: str = "image/jpeg", api_key: str = "") -> List[Dict[str, str]]:
    """
    Xử lý file ảnh hoặc scan trang truyện thành danh sách chương sẵn sàng cho Tool Dịch.
    Ưu tiên chạy RapidOCR cục bộ, nếu không có chữ thì thử Vision OCR.
    """
    text = ocr_image_local(image_bytes)
    
    if not text and api_key:
        logger.info("Chạy fallback Vision OCR cho hình ảnh...")
        text = await ocr_image_with_vision(image_bytes, mime_type, api_key)
        
    if not text:
        text = "[Không phát hiện được văn bản trong ảnh này. Vui lòng kiểm tra lại chất lượng hoặc độ phân giải ảnh.]"

    return split_into_chapters(text)
