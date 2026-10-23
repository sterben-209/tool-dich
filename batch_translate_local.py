import asyncio
import sqlite3
import time
import httpx
from typing import List

DB_PATH = "/home/agnis/tool-dich/storage/tool_dich.db"

async def translate_text_gtx(client: httpx.AsyncClient, text: str, source_lang: str = "en", target_lang: str = "vi") -> str:
    """Dịch đoạn văn bằng Google Translate Web GTX (Miễn phí 100%, không cần API Key)"""
    if not text.strip():
        return ""
    
    url = "https://translate.googleapis.com/translate_a/single"
    params = {
        "client": "gtx",
        "sl": source_lang,
        "tl": target_lang,
        "dt": "t",
        "q": text
    }
    
    for attempt in range(3):
        try:
            resp = await client.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=15.0)
            if resp.status_code == 200:
                data = resp.json()
                translated = "".join(item[0] for item in data[0] if item and item[0])
                return translated
            await asyncio.sleep(0.5)
        except Exception:
            await asyncio.sleep(1.0)
            
    return text  # fallback if failed


async def translate_chapter_content(client: httpx.AsyncClient, original_text: str, source_lang: str = "en") -> str:
    """Tách nhỏ văn bản theo đoạn và dịch song song để đạt tốc độ tối đa"""
    paragraphs = original_text.split("\n")
    chunks = []
    curr = []
    curr_len = 0
    
    for p in paragraphs:
        if curr_len + len(p) > 1200 and curr:
            chunks.append("\n".join(curr))
            curr = [p]
            curr_len = len(p)
        else:
            curr.append(p)
            curr_len += len(p) + 1
            
    if curr:
        chunks.append("\n".join(curr))
        
    tasks = [translate_text_gtx(client, c, source_lang, "vi") for c in chunks]
    results = await asyncio.gather(*tasks)
    return "\n\n".join(results)


async def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Lấy 10 chương đầu của truyện Classroom of the Elite (hoặc truyện có id nov_cdc74b78)
    c.execute("""
        SELECT id, chapter_index, title, original_text 
        FROM chapters 
        WHERE novel_id = 'nov_cdc74b78' AND chapter_index <= 10 
        ORDER BY chapter_index
    """)
    chapters = c.fetchall()
    
    print(f"Bắt đầu dịch tự động {len(chapters)} chương bằng AI Free (Google GTX)...")
    
    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=10, max_keepalive_connections=5)) as client:
        for chap_id, chap_idx, orig_title, orig_text in chapters:
            t0 = time.time()
            print(f"\n[Chương {chap_idx}] Đang dịch: {orig_title} ({len(orig_text):,} ký tự)...")
            
            # Dịch tiêu đề
            trans_title = await translate_text_gtx(client, orig_title, "en", "vi")
            # Dịch nội dung
            trans_content = await translate_chapter_content(client, orig_text, "en")
            
            # Cập nhật vào DB
            c.execute("""
                UPDATE chapters 
                SET translated_title = ?, translated_text = ?, status = 'completed', error_message = '', updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
            """, (trans_title, trans_content, chap_id))
            conn.commit()
            
            elapsed = time.time() - t0
            print(f"  ✓ Hoàn thành trong {elapsed:.1f}s | Tiêu đề dịch: {trans_title}")

    # Cập nhật số chương hoàn thành của truyện
    c.execute("""
        UPDATE novels 
        SET completed_chapters = (SELECT COUNT(*) FROM chapters WHERE novel_id = 'nov_cdc74b78' AND status = 'completed'),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = 'nov_cdc74b78'
    """)
    conn.commit()
    
    c.execute("SELECT completed_chapters, total_chapters FROM novels WHERE id = 'nov_cdc74b78'")
    row = c.fetchone()
    print(f"\n🎉 Đã dịch thành công {row[0]}/{row[1]} chương cho bộ truyện!")
    conn.close()

if __name__ == "__main__":
    asyncio.run(main())
