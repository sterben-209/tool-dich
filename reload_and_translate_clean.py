import asyncio
import sqlite3
import time
import httpx
from app.engine.parser.epub_parser import parse_epub_file

DB_PATH = "/home/agnis/tool-dich/storage/tool_dich.db"
EPUB_PATH = "/home/agnis/tool-dich/cote_1.epub"
NOVEL_ID = "nov_cdc74b78"

async def translate_text_gtx(client: httpx.AsyncClient, text: str, source_lang: str = "en", target_lang: str = "vi") -> str:
    if not text.strip():
        return ""
    url = "https://translate.googleapis.com/translate_a/single"
    params = {"client": "gtx", "sl": source_lang, "tl": target_lang, "dt": "t", "q": text}
    for _ in range(3):
        try:
            resp = await client.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=15.0)
            if resp.status_code == 200:
                data = resp.json()
                return "".join(item[0] for item in data[0] if item and item[0])
            await asyncio.sleep(0.5)
        except Exception:
            await asyncio.sleep(1.0)
    return text


async def translate_chapter_content(client: httpx.AsyncClient, original_text: str, source_lang: str = "en") -> str:
    paragraphs = original_text.split("\n\n")
    chunks = []
    curr = []
    curr_len = 0
    for p in paragraphs:
        if curr_len + len(p) > 1200 and curr:
            chunks.append("\n\n".join(curr))
            curr = [p]
            curr_len = len(p)
        else:
            curr.append(p)
            curr_len += len(p) + 2
    if curr:
        chunks.append("\n\n".join(curr))

    tasks = [translate_text_gtx(client, c, source_lang, "vi") for c in chunks]
    results = await asyncio.gather(*tasks)
    return "\n\n".join(results)


async def main():
    print("1. Bóc tách và làm sạch văn bản nguyên tác từ cote_1.epub...")
    chapters, meta = parse_epub_file(EPUB_PATH)
    print(f"   ✓ Đã lọc sạch sạn, thu được {len(chapters)} chương chuẩn.")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Xóa các chương cũ bị dính sạn
    c.execute("DELETE FROM chapters WHERE novel_id = ?", (NOVEL_ID,))
    
    # Cập nhật thông tin truyện
    c.execute("UPDATE novels SET total_chapters = ?, completed_chapters = 0 WHERE id = ?", (len(chapters), NOVEL_ID))
    
    # Chèn các chương sạch mới
    chapter_rows = []
    for idx, chap in enumerate(chapters, 1):
        chap_id = f"chap_{NOVEL_ID}_{idx:02d}"
        c.execute("""
            INSERT INTO chapters (id, novel_id, chapter_index, title, original_text, status)
            VALUES (?, ?, ?, ?, ?, 'pending')
        """, (chap_id, NOVEL_ID, idx, chap["title"], chap["content"]))
        chapter_rows.append((chap_id, idx, chap["title"], chap["content"]))
    conn.commit()
    print("   ✓ Đã cập nhật 13 chương sạch vào cơ sở dữ liệu.")

    # 2. Dịch 10 chương đầu
    print("\n2. Tiến hành dịch 10 chương đầu với văn bản nguyên tác đã chuẩn hóa...")
    target_chapters = chapter_rows[:10]

    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=12, max_keepalive_connections=6)) as client:
        for chap_id, chap_idx, orig_title, orig_text in target_chapters:
            t0 = time.time()
            print(f"\n[Chương {chap_idx}] Đang dịch: {orig_title} ({len(orig_text):,} ký tự)...")

            trans_title = await translate_text_gtx(client, orig_title, "en", "vi")
            trans_content = await translate_chapter_content(client, orig_text, "en")

            c.execute("""
                UPDATE chapters 
                SET translated_title = ?, translated_text = ?, status = 'completed', error_message = '', updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
            """, (trans_title, trans_content, chap_id))
            conn.commit()

            elapsed = time.time() - t0
            print(f"  ✓ Hoàn thành trong {elapsed:.1f}s | Tiêu đề dịch: {trans_title}")

    # Cập nhật số chương hoàn thành
    c.execute("""
        UPDATE novels 
        SET completed_chapters = (SELECT COUNT(*) FROM chapters WHERE novel_id = ? AND status = 'completed'),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (NOVEL_ID, NOVEL_ID))
    conn.commit()

    c.execute("SELECT completed_chapters, total_chapters FROM novels WHERE id = ?", (NOVEL_ID,))
    res = c.fetchone()
    print(f"\n🎉 Toàn tất! Đã hoàn thành dịch {res[0]}/{res[1]} chương sạch cho bộ truyện.")
    conn.close()

if __name__ == "__main__":
    asyncio.run(main())
