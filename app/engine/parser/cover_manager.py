import re
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET
from app.core.config import BASE_DIR
from app.core.logger import logger

COVERS_DIR = BASE_DIR / "storage" / "covers"
COVERS_DIR.mkdir(parents=True, exist_ok=True)


def generate_procedural_cover(novel_id: str, title: str, author: str = "", genre: str = "Light Novel") -> str:
    """
    Tự động tạo ảnh bìa vector SVG phong cách Obsidian Cyber-Library.
    Cực kỳ sắc nét, sang trọng, dung lượng siêu nhẹ (~2KB) và 100% không phụ thuộc thư viện đồ họa ngoài.
    """
    clean_title = title if len(title) <= 32 else title[:29] + "..."
    clean_author = author.strip() if author and author.strip() else "Tác Giả Chưa Rõ"
    genre_display = (genre or "Tiểu Thuyết").upper()

    # Chọn tông màu gradient theo thể loại
    genre_lower = (genre or "").lower()
    if "xianxia" in genre_lower or "tiên" in genre_lower or "kiếm" in genre_lower:
        stop_mid = "#831843"   # Hồng mận / Kiếm hiệp cổ phong
        stop_end = "#F59E0B"   # Hoàng kim
        accent_color = "#FBBF24"
        icon = "⚔️"
    elif "fantasy" in genre_lower or "tây" in genre_lower or "kỳ ảo" in genre_lower:
        stop_mid = "#312E81"   # Chàm sâu / Ma pháp phương Tây
        stop_end = "#9333EA"   # Tím huyền bí
        accent_color = "#C084FC"
        icon = "🔮"
    else:
        stop_mid = "#1E1B4B"   # Xanh chàm hiện đại / Light Novel
        stop_end = "#0284C7"   # Cyan tươi sáng
        accent_color = "#38BDF8"
        icon = "📚"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 600" width="400" height="600">
  <defs>
    <linearGradient id="bgGrad_{novel_id}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0B0F19" />
      <stop offset="50%" stop-color="{stop_mid}" />
      <stop offset="100%" stop-color="{stop_end}" />
    </linearGradient>
    <radialGradient id="glow_{novel_id}" cx="50%" cy="30%" r="65%">
      <stop offset="0%" stop-color="{accent_color}" stop-opacity="0.35" />
      <stop offset="100%" stop-color="#0B0F19" stop-opacity="0" />
    </radialGradient>
  </defs>

  <!-- Nền chính -->
  <rect width="400" height="600" rx="16" fill="url(#bgGrad_{novel_id})" />
  <rect width="400" height="600" rx="16" fill="url(#glow_{novel_id})" />

  <!-- Khung viền vi tinh tế -->
  <rect x="18" y="18" width="364" height="564" rx="12" fill="none" stroke="{accent_color}" stroke-width="1.5" stroke-opacity="0.45" stroke-dasharray="6 4" />
  <rect x="26" y="26" width="348" height="548" rx="8" fill="none" stroke="#FFFFFF" stroke-width="0.5" stroke-opacity="0.15" />

  <!-- Huy hiệu thể loại -->
  <rect x="36" y="44" width="130" height="28" rx="14" fill="{accent_color}" fill-opacity="0.18" stroke="{accent_color}" stroke-width="1" />
  <text x="101" y="63" fill="{accent_color}" font-family="system-ui, -apple-system, sans-serif" font-size="11" font-weight="bold" text-anchor="middle" letter-spacing="1.2">{genre_display}</text>

  <!-- Biểu tượng trung tâm -->
  <g transform="translate(200, 200)">
    <circle r="46" fill="#111827" stroke="{accent_color}" stroke-width="2" stroke-opacity="0.7" />
    <text y="14" font-size="34" text-anchor="middle">{icon}</text>
  </g>

  <!-- Tên tác phẩm -->
  <text x="200" y="315" fill="#F8FAFC" font-family="'Literata', Georgia, serif, sans-serif" font-size="22" font-weight="bold" text-anchor="middle">
    {clean_title}
  </text>

  <!-- Đường gạch chỉ cách điệu -->
  <line x1="145" y1="345" x2="255" y2="345" stroke="{accent_color}" stroke-width="2" stroke-linecap="round" />

  <!-- Tác giả -->
  <text x="200" y="380" fill="#94A3B8" font-family="system-ui, -apple-system, sans-serif" font-size="14" text-anchor="middle" letter-spacing="0.5">
    {clean_author}
  </text>

  <!-- Footer Tag -->
  <text x="200" y="540" fill="#64748B" font-family="monospace, sans-serif" font-size="10" text-anchor="middle" letter-spacing="2">
    TOOL DỊCH • NOVEL ARCHIVE
  </text>
</svg>"""

    file_path = COVERS_DIR / f"{novel_id}.svg"
    file_path.write_text(svg, encoding="utf-8")
    return f"/covers/{novel_id}.svg"


def extract_and_save_cover(
    file_bytes: bytes,
    ext: str,
    novel_id: str,
    title: str,
    author: str = "",
    genre: str = "lightnovel"
) -> str:
    """
    Trích xuất ảnh bìa gốc từ EPUB nếu có, nếu không tự động sinh ảnh bìa vector chuẩn đẹp.
    """
    if ext == ".epub":
        try:
            import io
            with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as z:
                # 1. Quét tìm image files trong EPUB
                image_names = [n for n in z.namelist() if any(n.lower().endswith(e) for e in [".jpg", ".jpeg", ".png", ".webp"])]
                if image_names:
                    # Ưu tiên các file có tên 'cover', 'titlepage', 'page_0'
                    cover_cand = None
                    for name in image_names:
                        lower = name.lower()
                        if "cover" in lower or "titlepage" in lower or "page_0" in lower:
                            cover_cand = name
                            break
                    if not cover_cand:
                        cover_cand = image_names[0]

                    # Ghi ra file ảnh
                    img_data = z.read(cover_cand)
                    img_ext = Path(cover_cand).suffix.lower()
                    out_file = COVERS_DIR / f"{novel_id}{img_ext}"
                    out_file.write_bytes(img_data)
                    logger.info(f"Đã trích xuất thành công ảnh bìa gốc từ EPUB ({cover_cand}): {len(img_data)} bytes")
                    return f"/covers/{novel_id}{img_ext}"
        except Exception as e:
            logger.warning(f"Lỗi khi tìm ảnh bìa trong EPUB: {e}")

    # Fallback tự động sinh bìa SVG chuẩn đẹp
    return generate_procedural_cover(novel_id, title, author, genre)
