import re
import urllib.parse
from html import unescape
from typing import Dict, List, Optional, Any
import httpx
from bs4 import BeautifulSoup

from app.core.logger import logger
from app.engine.parser.language_detector import detect_language


COMMON_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "ja,zh-CN,zh;q=0.9,en-US,en;q=0.8,vi;q=0.7",
}


async def fetch_html(url: str, timeout: float = 20.0) -> str:
    """Tải mã nguồn HTML từ URL với xử lý redirect và timeout linh hoạt"""
    async with httpx.AsyncClient(headers=COMMON_HEADERS, follow_redirects=True, timeout=timeout) as client:
        res = await client.get(url)
        res.raise_for_status()
        # Tự động nhận diện encoding từ header hoặc content
        content_type = res.headers.get("content-type", "").lower()
        if "shift_jis" in content_type or "sjis" in content_type:
            return res.content.decode("shift_jis", errors="replace")
        elif "gbk" in content_type or "gb2312" in content_type or "gb18030" in content_type:
            return res.content.decode("gb18030", errors="replace")
        elif "euc-jp" in content_type:
            return res.content.decode("euc-jp", errors="replace")
        return res.text


def clean_text_paragraphs(element) -> str:
    """Lấy danh sách đoạn văn bản từ thẻ HTML và làm sạch khoảng trắng thừa"""
    if not element:
        return ""
    
    # Xử lý các thẻ ngắt dòng <br> thành newline
    for br in element.find_all(["br", "p"]):
        br.replace_with(f"\n{br.text}\n")

    text = element.get_text()
    lines = [unescape(l).strip() for l in text.split("\n")]
    # Bỏ dòng rỗng liên tiếp
    cleaned = []
    for l in lines:
        if l:
            cleaned.append(l)
    return "\n\n".join(cleaned)


async def crawl_syosetu(url: str, max_chapters: int = 15) -> Dict[str, Any]:
    """Cào truyện từ Shousetsuka ni Narou (ncode.syosetu.com)"""
    logger.info(f"[Crawler] Đang cào dữ liệu từ Syosetu: {url}")
    html = await fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")

    # Kiểm tra xem đây là link 1 chương đơn hay trang mục lục TOC
    is_single_chapter = bool(re.search(r'ncode\.syosetu\.com/[a-z0-9]+/\d+/?', url))

    if is_single_chapter:
        # Link 1 chương cụ thể
        title_tag = soup.find("h1", class_=lambda c: c and "title" in c) or soup.find("p", class_="novel_subtitle") or soup.find("title")
        title = title_tag.get_text().strip() if title_tag else "Chương 1"

        novel_title_tag = soup.find("p", class_="novel_title") or soup.find("a", class_="p-novel__series-link")
        novel_title = novel_title_tag.get_text().strip() if novel_title_tag else title

        author_tag = soup.find("div", class_="novel_writername") or soup.find("div", class_="p-novel__author")
        author = author_tag.get_text().replace("作者：", "").strip() if author_tag else "Tác giả mạng"

        body_tag = soup.find("div", class_=lambda c: c and "p-novel__text" in c) or soup.find("div", id="novel_honbun")
        content = clean_text_paragraphs(body_tag)

        chapters = [{"title": title, "content": content}]
        return {
            "title": novel_title,
            "author": author,
            "chapters": chapters,
            "source_url": url
        }
    else:
        # Link Trang Mục Lục (TOC)
        title_tag = soup.find("p", class_="novel_title") or soup.find("h1", class_="p-novel__title") or soup.find("title")
        novel_title = title_tag.get_text().strip() if title_tag else "Truyện Syosetu"

        author_tag = soup.find("div", class_="novel_writername") or soup.find("div", class_="p-novel__author")
        author = author_tag.get_text().replace("作者：", "").strip() if author_tag else "Tác giả mạng"

        # Lấy danh sách link các chương
        chapter_links = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if re.search(r'/[a-z0-9]+/\d+/?$', href):
                full_url = urllib.parse.urljoin(url, href)
                c_title = a.get_text().strip()
                if c_title and full_url not in [x[0] for x in chapter_links]:
                    chapter_links.append((full_url, c_title))

        logger.info(f"[Crawler] Tìm thấy {len(chapter_links)} chương trên Syosetu TOC. Bắt đầu tải {min(len(chapter_links), max_chapters)} chương...")

        chapters = []
        for c_url, c_title in chapter_links[:max_chapters]:
            try:
                c_html = await fetch_html(c_url)
                c_soup = BeautifulSoup(c_html, "html.parser")
                b_tag = c_soup.find("div", class_=lambda c: c and "p-novel__text" in c) or c_soup.find("div", id="novel_honbun")
                c_content = clean_text_paragraphs(b_tag)
                chapters.append({"title": c_title, "content": c_content})
            except Exception as e:
                logger.warning(f"Lỗi tải chương {c_url}: {e}")

        return {
            "title": novel_title,
            "author": author,
            "chapters": chapters,
            "source_url": url
        }


async def crawl_kakuyomu(url: str, max_chapters: int = 15) -> Dict[str, Any]:
    """Cào truyện từ Kakuyomu (kakuyomu.jp)"""
    logger.info(f"[Crawler] Đang cào dữ liệu từ Kakuyomu: {url}")
    html = await fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")

    is_episode = "/episodes/" in url
    if is_episode:
        ep_title = soup.find("p", class_="widget-episodeTitle") or soup.find("h1")
        title = ep_title.get_text().strip() if ep_title else "Tập 1"

        work_title = soup.find("a", id="workTitle") or soup.find("span", id="workTitle")
        novel_title = work_title.get_text().strip() if work_title else title

        author_tag = soup.find("span", id="workAuthor-activityName") or soup.find("div", class_="widget-workAuthor")
        author = author_tag.get_text().strip() if author_tag else "Tác giả Kakuyomu"

        body = soup.find("div", class_="widget-episodeBody")
        content = clean_text_paragraphs(body)

        return {
            "title": novel_title,
            "author": author,
            "chapters": [{"title": title, "content": content}],
            "source_url": url
        }
    else:
        # Trang tổng quan tác phẩm
        work_title = soup.find("h1", id="workTitle") or soup.find("title")
        novel_title = work_title.get_text().strip() if work_title else "Tác phẩm Kakuyomu"

        author_tag = soup.find("span", id="workAuthor-activityName")
        author = author_tag.get_text().strip() if author_tag else "Tác giả Kakuyomu"

        links = []
        for a in soup.find_all("a", href=True):
            if "/episodes/" in a["href"]:
                full_url = urllib.parse.urljoin(url, a["href"])
                if full_url not in [x[0] for x in links]:
                    links.append((full_url, a.get_text().strip()))

        chapters = []
        for c_url, c_title in links[:max_chapters]:
            try:
                c_html = await fetch_html(c_url)
                c_soup = BeautifulSoup(c_html, "html.parser")
                body = c_soup.find("div", class_="widget-episodeBody")
                c_content = clean_text_paragraphs(body)
                chapters.append({"title": c_title or f"Chương {len(chapters)+1}", "content": c_content})
            except Exception as e:
                logger.warning(f"Lỗi tải chương Kakuyomu {c_url}: {e}")

        return {
            "title": novel_title,
            "author": author,
            "chapters": chapters,
            "source_url": url
        }


async def crawl_generic_web(url: str) -> Dict[str, Any]:
    """Cào truyện thông minh từ bất kỳ trang web truyện nào (Readability Heuristics)"""
    logger.info(f"[Crawler] Cào tổng quát từ trang web: {url}")
    html = await fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")

    # Loại bỏ các thẻ rác, quảng cáo, điều hướng
    for trash in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "iframe"]):
        trash.decompose()

    # Tìm tiêu đề truyện / chương
    title = ""
    for selector in ["h1", "title", "meta[property='og:title']"]:
        found = soup.select_one(selector)
        if found:
            title = found.get("content", "") if found.name == "meta" else found.get_text().strip()
            if title:
                break
    if not title:
        title = "Truyện Web Nhập Khẩu"

    # Tìm tác giả
    author = "Tác giả mạng"
    author_meta = soup.select_one("meta[name='author'], meta[property='article:author']")
    if author_meta and author_meta.get("content"):
        author = author_meta["content"].strip()

    # Tìm vùng nội dung chính chứa văn bản truyện
    # Thử các class/id thông dụng của các web novel
    content_element = None
    common_selectors = [
        ".chapter-content", "#chapter-content",
        ".novel-content", "#novel-content",
        ".read-content", "#read-content",
        ".entry-content", ".post-content",
        "#content", ".content",
        "article", ".text", ".chapter_content"
    ]
    for sel in common_selectors:
        candidate = soup.select_one(sel)
        if candidate and len(candidate.get_text()) > 300:
            content_element = candidate
            break

    # Nếu không tìm thấy bằng selector phổ biến, chọn thẻ <div> có nhiều đoạn <p> nhất
    if not content_element:
        best_candidate = None
        max_p_len = 0
        for div in soup.find_all(["div", "section", "article"]):
            p_text = "".join(p.get_text() for p in div.find_all("p"))
            if len(p_text) > max_p_len:
                max_p_len = len(p_text)
                best_candidate = div
        content_element = best_candidate if max_p_len > 250 else soup.body

    content = clean_text_paragraphs(content_element)
    
    return {
        "title": title,
        "author": author,
        "chapters": [{"title": title, "content": content}],
        "source_url": url
    }


async def crawl_novel(url: str, max_chapters: int = 15) -> Dict[str, Any]:
    """
    Hàm điều phối trung tâm cào tiểu thuyết từ URL bất kỳ.
    Tự động phân giải site đặc thù (Syosetu, Kakuyomu) hoặc fallback chế độ Readability.
    Tự động nhận diện ngôn ngữ nguyên tác (`ja`, `zh`, `en`, `vi`).
    """
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("URL không hợp lệ. Vui lòng nhập link bắt đầu bằng http:// hoặc https://")

    # 1. Định tuyến cào theo domain
    parsed = urllib.parse.urlparse(url)
    domain = parsed.netloc.lower()

    if "syosetu.com" in domain:
        result = await crawl_syosetu(url, max_chapters=max_chapters)
    elif "kakuyomu.jp" in domain:
        result = await crawl_kakuyomu(url, max_chapters=max_chapters)
    else:
        result = await crawl_generic_web(url)

    chapters = result.get("chapters", [])
    if not chapters:
        raise ValueError("Không tìm thấy nội dung văn bản nào tại địa chỉ này.")

    # 2. Tự động nhận diện ngôn ngữ từ nội dung chương đầu tiên
    first_sample = chapters[0]["content"] if chapters else ""
    lang_info = detect_language(first_sample)

    result["detected_lang"] = lang_info["lang"]
    result["lang_name"] = lang_info["name"]
    result["confidence"] = lang_info["confidence"]

    logger.info(f"[Crawler] Đã cào thành công '{result['title']}' ({len(chapters)} chương). Ngôn ngữ tự nhận diện: {lang_info['name']}")
    return result
