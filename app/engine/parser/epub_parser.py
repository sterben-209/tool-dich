import io
import re
import html
import zipfile
from pathlib import Path
from typing import List, Dict, Union, Tuple, Optional
from xml.etree import ElementTree as ET

from app.core.logger import logger
from app.engine.parser.txt_parser import split_into_chapters, chunk_text_by_length


def clean_ocr_text(text: str) -> str:
    """
    Lọc sạch toàn bộ tạp chất, watermark, lỗi ký tự OCR và phân đoạn văn bản công thái học
    cho cả Tiếng Anh, Tiếng Nhật và Tiếng Trung.
    """
    # 1. Xóa link, watermark scan và các số trang OCR
    text = re.sub(r'Page\|\d+.*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'Goldenagato.*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'Stay up to date On Light Novels.*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    text = re.sub(r'Zerobooks.*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    text = re.sub(r'^\s*Page\s+\d+\s*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    text = re.sub(r'\bPage\s+\d+\b', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\bfo\|\s*', '', text)
    text = re.sub(r'\*®', '', text)

    has_cjk = bool(re.search(r'[\u3040-\u30FF\u4E00-\u9FFF]', text[:3000]))

    if not has_cjk:
        # 2. Khắc phục lỗi nhận diện ký tự ngoặc kép (Quotes) từ OCR tiếng Anh
        text = re.sub(r'(?:^|\s)66\s*', ' “', text)
        text = re.sub(r'66(?=[A-Z])', '“', text)
        text = re.sub(r'(?:^|\s)99\s*', '” ', text)
        text = re.sub(r'’’', '”', text)
        text = re.sub(r'“‘|‘“', '“', text)
        text = re.sub(r'“\s*”', '', text)

        # 3. Khắc phục lỗi nhận diện chữ cái tiếng Anh từ OCR
        text = re.sub(r'you’\s+ll', 'you’ll', text)
        text = re.sub(r'“T\s+', '“I ', text)
        text = re.sub(r'“Tf\s+', '“If ', text)
        text = re.sub(r'\bT’m\b', 'I’m', text)
        text = re.sub(r'\bT’d\b', 'I’d', text)
        text = re.sub(r'\bT’ll\b', 'I’ll', text)
        text = re.sub(r'\btt\s+continues\b', 'it continues', text, flags=re.IGNORECASE)
        text = re.sub(r'\bO,\s+May\s+1\b', 'On May 1', text)
        text = re.sub(r'\bO\.\s+our\s+second\b', 'On our second', text)
        text = re.sub(r'\bMhy\s+1\b', 'May 1', text)
        text = re.sub(r'\bI\s+was\s+Thursday\b', 'It was Thursday', text)

        # Khắc phục lỗi OCR tên nhân vật thường gặp trong Light Novel
        text = re.sub(r'Asatoron\s+cin', 'Ayanokouji-kun,', text)
        text = re.sub(r'(?:\.\s*V4\s*)?WSoSouchan|WSouchan|WSoSou', 'Ayanokouji-kun', text)
        text = re.sub(r'“\s*\.\s*V4\s*', '“', text)
        text = re.sub(r'\bGene\s+strode\b', 'Sensei strode', text)
        text = re.sub(r'\bIll\s+tell\b', "I'll tell", text)

        # 4. Chuẩn hóa dấu hai chấm và ghép từ do inline HTML bị rớt khoảng trắng (en)
        text = re.sub(r'(?<!http)(?<!https):(?=[A-Za-z])', ': ', text)
        text = re.sub(r'\b(of|in|on|at|to|by|for|and|the|with|from)([A-Z][a-z]{2,})\b', r'\1 \2', text)

        # 5. Phân đoạn văn bản công thái học (Tách lời thoại và lời dẫn tự nhiên)
        text = re.sub(r'([”\"\'’])\s*([“\"\'‘])', r'\1\n\n\2', text)
        text = re.sub(r'([.!?][”\"\'’])\s+([A-Z][a-z])', r'\1\n\n\2', text)
        text = re.sub(r'([.!?])\s+([“\"\'‘])', r'\1\n\n\2', text)
    else:
        # Chuẩn hóa khoảng trắng và tách lời thoại CJK (「」 『』 “”)
        text = re.sub(r'([」』”])\s*([「『“])', r'\1\n\n\2', text)
        text = re.sub(r'([。！？])\s+([「『“])', r'\1\n\n\2', text)
        text = text.replace('\u3000', ' ').strip()

    # Chuẩn hóa khoảng trắng và dòng
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    return '\n\n'.join(lines)


def clean_html_content(raw_html: Union[str, bytes]) -> str:
    """Loại bỏ thẻ HTML, style, script và furigana (<rt>, <rp>) thô để giữ nguyên văn sạch."""
    if isinstance(raw_html, bytes):
        raw_html = raw_html.decode('utf-8', errors='ignore')
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(raw_html, 'html.parser')
        for tag in soup.find_all(['script', 'style', 'rt', 'rp']):
            tag.decompose()
        for br in soup.find_all('br'):
            br.replace_with('\n')
        for blk in soup.find_all(['p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'tr']):
            blk.append('\n')
        return html.unescape(soup.get_text())
    except Exception:
        text = re.sub(r'<(script|style|rt|rp)[^>]*>.*?</\1>', '', raw_html, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<(p|div|h[1-6]|li|tr|br)[^>]*>', '\n', text, flags=re.IGNORECASE)
        text = re.sub(r'<[^>]+>', ' ', text)
        return html.unescape(text)


def extract_epub_metadata(z: zipfile.ZipFile, opf_path: str) -> Dict[str, str]:
    """Trích xuất Metadata từ OPF package (Title, Author, Language)"""
    meta = {"title": "", "author": "", "language": "en"}
    try:
        opf_data = z.read(opf_path)
        tree = ET.fromstring(opf_data)
        ns = {
            'opf': 'http://www.idpf.org/2007/opf',
            'dc': 'http://purl.org/dc/elements/1.1/'
        }
        title_el = tree.find('.//dc:title', ns)
        if title_el is not None and title_el.text:
            meta["title"] = title_el.text.strip()
        creator_el = tree.find('.//dc:creator', ns)
        if creator_el is not None and creator_el.text:
            meta["author"] = creator_el.text.strip()
        lang_el = tree.find('.//dc:language', ns)
        if lang_el is not None and lang_el.text:
            raw_lang = lang_el.text.strip().lower()
            if raw_lang.startswith(('ja', 'jpn')):
                meta["language"] = "ja"
            elif raw_lang.startswith(('zh', 'cmn', 'zho')):
                meta["language"] = "zh"
            elif raw_lang.startswith(('vi', 'vie')):
                meta["language"] = "vi"
            else:
                meta["language"] = raw_lang[:2]
    except Exception as e:
        logger.warning(f"Không thể đọc metadata OPF: {e}")
    return meta


def extract_chapters_from_ebooklib_toc(file_input: Union[bytes, str, Path]) -> List[Dict[str, str]]:
    """Trích xuất chương dựa trên cấu trúc mục lục chuẩn EPUB (TOC/NCX/Nav)"""
    try:
        import ebooklib
        from ebooklib import epub

        if isinstance(file_input, bytes):
            book = epub.read_epub(io.BytesIO(file_input))
        else:
            book = epub.read_epub(str(file_input))

        flat_links = []
        def flatten(items):
            for it in items:
                if isinstance(it, epub.Link):
                    flat_links.append(it)
                elif isinstance(it, tuple) and len(it) == 2:
                    flatten(it[1])
                elif isinstance(it, list):
                    flatten(it)
        flatten(book.toc)

        if len(flat_links) < 2:
            return []

        item_map = {}
        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                item_map[item.get_name()] = item

        skip_keywords = ['cover', 'table of contents', 'mục lục', 'contents', 'gallery', 'copyright', 'credits', 'title page', 'colophon', '奥付', '表紙']
        chapters = []
        seen_hrefs = set()

        for link in flat_links:
            title = link.title.strip() if link.title else ""
            if not title:
                continue
            href = link.href.split('#')[0]

            if any(k in title.lower() for k in skip_keywords):
                continue
            if href in seen_hrefs:
                continue

            item = item_map.get(href)
            if not item:
                for name, it in item_map.items():
                    if name.endswith(href) or href.endswith(name):
                        item = it
                        break

            if item:
                text = clean_html_content(item.get_content())
                cleaned_text = clean_ocr_text(text)
                if len(cleaned_text.strip()) > 150:
                    seen_hrefs.add(href)
                    chapters.append({
                        "title": title,
                        "content": cleaned_text.strip()
                    })

        return chapters
    except Exception as e:
        logger.debug(f"Không thể trích xuất qua ebooklib TOC: {e}")
        return []


def parse_epub_file(file_input: Union[bytes, str, Path]) -> Tuple[List[Dict[str, str]], Dict[str, str]]:
    """
    Bóc tách file EPUB thành danh sách các chương sạch và metadata.
    Tự động đối chiếu Table of Contents theo thứ tự trang tăng dần,
    loại bỏ toàn bộ sạn OCR, phân đoạn văn bản công thái học.
    """
    if isinstance(file_input, bytes):
        zip_obj = zipfile.ZipFile(io.BytesIO(file_input))
    else:
        zip_obj = zipfile.ZipFile(str(file_input))

    with zip_obj as z:
        # 1. Tìm đường dẫn file OPF
        opf_path = None
        try:
            container_xml = z.read("META-INF/container.xml")
            c_tree = ET.fromstring(container_xml)
            rootfile = c_tree.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
            if rootfile is not None:
                opf_path = rootfile.attrib.get("full-path")
        except Exception:
            pass

        if not opf_path:
            for name in z.namelist():
                if name.endswith(".opf"):
                    opf_path = name
                    break
        if not opf_path:
            opf_path = "content.opf"

        opf_dir = opf_path.rsplit('/', 1)[0] if '/' in opf_path else ''
        metadata = extract_epub_metadata(z, opf_path)

        # 1.1 Thử trích xuất theo cấu trúc mục lục chuẩn TOC/NCX trước
        toc_chapters = extract_chapters_from_ebooklib_toc(file_input)
        if len(toc_chapters) >= 2:
            logger.info(f"EPUB parsed via Standard TOC: {len(toc_chapters)} chapters extracted successfully.")
            return toc_chapters, metadata

        # 2. Đọc Manifest & Spine theo đúng thứ tự đọc sách
        spine_files = []
        try:
            opf_tree = ET.fromstring(z.read(opf_path))
            manifest = {}
            for item in opf_tree.iter('{http://www.idpf.org/2007/opf}item'):
                manifest[item.attrib.get('id', '')] = item.attrib.get('href', '')

            for itemref in opf_tree.iter('{http://www.idpf.org/2007/opf}itemref'):
                idref = itemref.attrib.get('idref', '')
                if idref in manifest:
                    href = manifest[idref]
                    full_p = f"{opf_dir}/{href}" if opf_dir else href
                    spine_files.append(full_p)
        except Exception as e:
            logger.warning(f"Lỗi đọc spine OPF: {e}")
            spine_files = [n for n in z.namelist() if n.endswith(('.html', '.xhtml', '.htm'))]
            spine_files.sort()

        # 3. Đọc nội dung thô của các trang
        pages_content = []
        toc_titles: List[str] = []

        toc_pattern = re.compile(
            r'(Chapter\s+[0-9IVXLCDM]+(?::\s*[A-Za-z0-9\s,\'’?!-]+?)?|Chương\s+[0-9]+(?::\s*[^\n.]+)?|第[0-9零一二三四五六七八九十百千万]+[章回节卷部篇][^\n\r]*|Prologue|Epilogue|Postscript|Afterword)'
            r'(?=\s+(?:Chapter\s+[0-9IVXLCDM]+|Chương\s+[0-9]+|第[0-9]+|Postscript|Newsletter|Prologue|Epilogue|Afterword|Page|$))',
            re.IGNORECASE
        )

        for p_path in spine_files:
            if p_path in z.namelist() and p_path.endswith(('.html', '.xhtml', '.htm')):
                raw_bytes = z.read(p_path)
                text = clean_html_content(raw_bytes.decode('utf-8', errors='ignore'))
                pages_content.append(text)

                # Tìm danh sách mục lục (TOC)
                if not toc_titles and ("table of contents" in text.lower() or "mục lục" in text.lower()):
                    found = toc_pattern.findall(text)
                    if len(found) >= 3:
                        seen = set()
                        for t in found:
                            clean_t = t.strip()
                            if clean_t and clean_t.lower() not in seen:
                                seen.add(clean_t.lower())
                                toc_titles.append(clean_t)

        chapters: List[Dict[str, str]] = []

        # 4. Quét tìm các điểm bắt đầu của từng chương theo thứ tự tăng dần
        if toc_titles and len(toc_titles) >= 3:
            main_titles = [t for t in toc_titles if not re.match(r'^(Postscript|Afterword|Lời bạt)', t, re.IGNORECASE)]
            postscript_title = next((t for t in toc_titles if re.match(r'^(Postscript|Afterword|Lời bạt)', t, re.IGNORECASE)), None)

            chapter_starts: List[Tuple[int, str]] = []
            current_search_start = 5  # Bỏ qua vài trang bìa/TOC đầu tiên

            for title in main_titles:
                chap_prefix = title.split(':')[0].strip()
                for p_idx in range(current_search_start, len(pages_content)):
                    text = pages_content[p_idx]
                    is_toc = 'table of contents' in text.lower() or 'mục lục' in text.lower()
                    is_credit = 'copyright' in text.lower() or 'all rights reserved' in text.lower()
                    if not is_toc and not is_credit:
                        if re.search(r'\b' + re.escape(chap_prefix) + r'\b', text, re.IGNORECASE):
                            chapter_starts.append((p_idx, title))
                            current_search_start = p_idx + 1
                            break

            # Tìm Postscript sau chương chính cuối cùng
            if postscript_title and chapter_starts:
                last_p = chapter_starts[-1][0]
                for p_idx in range(last_p + 1, len(pages_content)):
                    text = pages_content[p_idx]
                    if re.search(r'\b(Postscript|Afterword)\b', text, re.IGNORECASE):
                        chapter_starts.append((p_idx, postscript_title))
                        break

            # Tạo danh sách chương
            if len(chapter_starts) >= 3:
                for i, (p_start, title) in enumerate(chapter_starts):
                    p_end = chapter_starts[i + 1][0] if i + 1 < len(chapter_starts) else len(pages_content)
                    raw_chap = '\n\n'.join(pages_content[p_start:p_end])
                    cleaned_body = clean_ocr_text(raw_chap)

                    # Xóa phần tiêu đề bị dính ở đầu nội dung
                    chap_prefix = title.split(':')[0].strip()
                    cleaned_body = re.sub(r'^\s*' + re.escape(title) + r'\s*', '', cleaned_body, flags=re.IGNORECASE)
                    cleaned_body = re.sub(r'^\s*' + re.escape(chap_prefix) + r':?[^\n]*\n*', '', cleaned_body, flags=re.IGNORECASE).strip()

                    if len(cleaned_body) >= 100:
                        chapters.append({
                            "title": title,
                            "content": cleaned_body
                        })

        # Fallback nếu không tách được theo TOC
        if len(chapters) < 2:
            full_clean = clean_ocr_text('\n\n'.join(pages_content))
            chapters = split_into_chapters(full_clean)

        if len(chapters) <= 1:
            full_clean = clean_ocr_text('\n\n'.join(pages_content))
            chapters = chunk_text_by_length(full_clean)

        logger.info(f"EPUB parsed & cleaned: {len(chapters)} chapters extracted successfully.")
        return chapters, metadata
