import re
from typing import Dict, Any, Tuple


def detect_language(text: str) -> Dict[str, Any]:
    """
    Tự động nhận diện ngôn ngữ của văn bản tiểu thuyết dựa trên phân bổ ký tự Unicode.
    Độ chính xác cao, không phụ thuộc thư viện ngoài, xử lý tức thì (0ms).
    
    Hỗ trợ:
      - 'ja': Tiếng Nhật (phát hiện qua Hiragana & Katakana độc hữu)
      - 'zh': Tiếng Trung (phát hiện qua Hán tự CJK chiếm đa số, không có kana)
      - 'vi': Tiếng Việt (phát hiện qua nguyên âm có dấu đặc trưng)
      - 'en': Tiếng Anh (ký tự chữ cái Latin)
    """
    if not text or not text.strip():
        return {
            "lang": "en",
            "code": "en",
            "name": "🇬🇧 Tiếng Anh",
            "confidence": 0.0
        }

    # Lấy mẫu tối đa 6,000 ký tự đầu tiên để phân tích
    sample = text[:6000]

    # Đếm các lớp ký tự
    ja_kana = len(re.findall(r'[\u3040-\u309F\u30A0-\u30FF]', sample))
    cjk = len(re.findall(r'[\u4E00-\u9FFF]', sample))
    vi = len(re.findall(
        r'[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]',
        sample,
        re.IGNORECASE
    ))
    latin = len(re.findall(r'[a-zA-Z]', sample))

    total = max(ja_kana + cjk + vi + latin, 1)

    # 1. Tiếng Nhật: chỉ cần có Hiragana/Katakana là chắc chắn 100% tiếng Nhật
    if ja_kana >= 3 or (ja_kana / total > 0.015):
        confidence = min(1.0, round((ja_kana * 2 + cjk) / total, 2))
        return {
            "lang": "ja",
            "code": "ja",
            "name": "🇯🇵 Tiếng Nhật (Japanese)",
            "confidence": max(confidence, 0.85)
        }

    # 2. Tiếng Trung: Hán tự chiếm đa số và không có kana hay dấu tiếng Việt
    if cjk > latin and vi < 4:
        confidence = min(1.0, round(cjk / total, 2))
        return {
            "lang": "zh",
            "code": "zh",
            "name": "🇨🇳 Tiếng Trung (Chinese)",
            "confidence": max(confidence, 0.85)
        }

    # 3. Tiếng Việt: Có các nguyên âm có dấu thanh đặc thù
    if vi >= 4:
        return {
            "lang": "vi",
            "code": "vi",
            "name": "🇻🇳 Tiếng Việt (Vietnamese)",
            "confidence": min(1.0, round((vi * 3) / total, 2))
        }

    # 4. Tiếng Anh hoặc ngôn ngữ hệ chữ Latin khác
    confidence = min(1.0, round(latin / total, 2))
    return {
        "lang": "en",
        "code": "en",
        "name": "🇬🇧 Tiếng Anh (English)",
        "confidence": max(confidence, 0.80)
    }


def detect_file_format(filename: str, file_bytes: bytes) -> str:
    """
    Tự động nhận diện định dạng file dựa trên Magic Bytes và phần mở rộng.
    Trả về: 'epub', 'pdf', 'image', hoặc 'txt'.
    """
    lower_name = (filename or "").lower()

    # Kiểm tra Magic Bytes
    if file_bytes.startswith(b"PK\x03\x04"):
        return "epub"
    if file_bytes.startswith(b"%PDF"):
        return "pdf"
    if file_bytes.startswith(b"\x89PNG") or file_bytes.startswith(b"\xff\xd8\xff") or file_bytes.startswith(b"RIFF"):
        return "image"

    # Kiểm tra phần mở rộng
    if lower_name.endswith(".epub"):
        return "epub"
    if lower_name.endswith(".pdf"):
        return "pdf"
    if any(lower_name.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"]):
        return "image"

    return "txt"
