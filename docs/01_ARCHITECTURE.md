# 1. KIẾN TRÚC HỆ THỐNG (SYSTEM ARCHITECTURE)

Tài liệu này mô tả chi tiết thiết kế kỹ thuật, luồng dữ liệu, cấu trúc cơ sở dữ liệu và cơ chế vận hành của dự án **Tool Dịch** (NovelTranslate AI).

---

## 1.1. Sơ Đồ Kiến Trúc Tổng Thể (High-Level Architecture)

Hệ thống được thiết kế theo mô hình **Modular Monolith** kết hợp bất đồng bộ (**Asynchronous Event-Driven**), tối ưu hóa cho việc chạy trên máy trạm cá nhân hoặc máy chủ nhỏ với hiệu năng cao và độ trễ thấp.

```
+-----------------------------------------------------------------------+
|                             WEB BROWSER                               |
|        (Dashboard, Split-View Reader, Glossary UI, Settings)          |
+-----------------------------------+-----------------------------------+
                                    | HTTP / REST & WebSocket
                                    v
+-----------------------------------------------------------------------+
|                    FASTAPI APPLICATION SERVER                         |
|  - CORS & Static Files Server (FastAPI ASGI)                         |
|  - REST Endpoints (Novels, Chapters, Glossary, Settings, Export)      |
|  - WebSocket Manager (Real-time Translation Progress Streaming)       |
+-----------------------------------+-----------------------------------+
          |                         |                         |
          v                         v                         v
+------------------+     +--------------------+     +-------------------+
| PARSER PIPELINE  |     |  DATABASE LAYER    |     |  STORAGE LAYER    |
| - TXT Parser     |     |  (aiosqlite)       |     |  - Raw Uploads    |
|   (GBK/SJIS/UTF8)|     |  - novels          |     |  - Split Chapters |
| - PDF Extractor  |     |  - chapters        |     |  - Exported EPUB  |
| - OCR / Vision   |     |  - glossaries      |     +-------------------+
+------------------+     |  - settings        |
                         +--------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                      TRANSLATION ENGINE CORE                          |
|  +-----------------------------------------------------------------+  |
|  | Context & Glossary Engine                                       |  |
|  | - Entity Injection (NER matching)                               |  |
|  | - Genre Tone Matrix (Tiên hiệp, Đô thị, Light Novel...)         |  |
|  | - Sliding Window Memory (Tóm tắt mạch chương trước)             |  |
|  +-----------------------------------------------------------------+  |
|  +-----------------------------------------------------------------+  |
|  | Multi-Provider Smart Router & Key Pool                          |  |
|  | - Round-Robin Key Rotation (3-10 keys Gemini Free Tier)         |  |
|  | - Exponential Backoff & 429 Rate Limit Handling                 |  |
|  | - Fallback Providers: Groq (Llama 3.3) -> DeepSeek -> Ollama    |  |
|  +-----------------------------------------------------------------+  |
+-----------------------------------+-----------------------------------+
                                    |
         +--------------------------+--------------------------+
         v                          v                          v
+------------------+      +-------------------+      +------------------+
| Google Gemini    |      | Groq Cloud API    |      | DeepSeek /       |
| 2.0 / 2.5 Flash  |      | Llama-3.3-70B     |      | Local Ollama     |
| (Context 1M tok) |      | (300+ tokens/s)   |      | (Self-hosted)    |
+------------------+      +-------------------+      +------------------+
```

---

## 1.2. Luồng Dữ Liệu Chi Tiết (Data Flow)

### Giai đoạn 1: Nạp & Tiền Xử Lý (Ingestion Pipeline)
1. Người dùng kéo thả file `.txt`, `.pdf` hoặc ảnh scan lên giao diện.
2. Hệ thống kiểm tra phần mở rộng và thực hiện:
   - **File TXT:** Đọc mẫu 10KB đầu tiên, dùng `charset_normalizer` xác định bảng mã (`GB18030`/`GBK` cho tiếng Trung, `Shift-JIS`/`EUC-JP` cho tiếng Nhật, `UTF-8` cho tiếng Anh/Việt).
   - **File PDF:** Dùng `PyMuPDF` bóc tách từng trang, loại bỏ header, footer, số trang thừa.
   - **File Ảnh:** Gửi trực tiếp qua multimodal vision hoặc bộ OCR để trích xuất text.
3. Bộ **Chapter Splitter Regex Engine** phân tích văn bản theo mẫu:
   - Tiếng Trung: `第[0-9零一二三四五六七八九十百千万]+[章回节卷]`
   - Tiếng Anh: `Chapter\s+[0-9IVXLCDM]+`
   - Tiếng Nhật: `第?[0-9一二三四五六七八九十]+話`
   - Tiếng Việt: `Chương\s+[0-9]+`
4. Mỗi chương được lưu vào bảng `chapters` với trạng thái `pending`.

### Giai đoạn 2: Xử Lý Ngữ Cảnh & Dịch Thuật (Translation Pipeline)
1. Khi có lệnh dịch một chương hoặc hàng loạt:
   - Hệ thống truy vấn bảng `glossaries` để lấy danh sách từ khóa tương ứng với bộ truyện.
   - Quét qua nội dung chương gốc, lọc ra các từ khóa xuất hiện và đính kèm vào System Prompt.
   - Truy vấn 1 chương trước đó đã dịch để tạo đoạn tóm tắt ngữ cảnh (Context Memory).
2. Xây dựng Prompt dịch tối ưu theo thể loại đã cấu hình (Tiên hiệp, Đô thị, Tây phương...).
3. Gửi payload đến **Multi-Provider Router**:
   - Router chọn 1 API key khả dụng theo thuật toán xoay vòng Round-Robin.
   - Nếu API trả về `429 Too Many Requests` hoặc lỗi hạn ngạch, router tự động đánh dấu key tạm thời cooldown và chuyển sang key tiếp theo ngay lập tức.
   - Kết quả dịch được stream trực tiếp qua WebSocket về trình duyệt người dùng.
4. Lưu bản dịch hoàn tất vào bảng `chapters` với trạng thái `completed`.

---

## 1.3. Cấu Trúc Cơ Sở Dữ Liệu (Database Schema)

Dữ liệu được quản lý bằng **SQLite** thông qua thư viện `aiosqlite`, đặt tại `storage/tool_dich.db`.

```sql
-- Bảng quản lý bộ truyện
CREATE TABLE IF NOT EXISTS novels (
    id TEXT PRIMARY KEY,               -- UUID hoặc slug của truyện
    title TEXT NOT NULL,               -- Tên truyện gốc
    author TEXT DEFAULT '',            -- Tác giả
    source_lang TEXT NOT NULL,         -- 'zh', 'ja', 'en'
    genre TEXT DEFAULT 'xianxia',      -- 'xianxia', 'urban', 'fantasy', 'lightnovel'
    description TEXT DEFAULT '',       -- Giới thiệu vắn tắt
    cover_image TEXT DEFAULT '',       -- Đường dẫn ảnh bìa
    total_chapters INTEGER DEFAULT 0,  -- Tổng số chương
    completed_chapters INTEGER DEFAULT 0, -- Số chương đã dịch xong
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Bảng quản lý từng chương
CREATE TABLE IF NOT EXISTS chapters (
    id TEXT PRIMARY KEY,               -- UUID
    novel_id TEXT NOT NULL,            -- Khóa ngoại trỏ đến novels(id)
    chapter_index INTEGER NOT NULL,    -- Số thứ tự chương (1, 2, 3...)
    title TEXT NOT NULL,               -- Tiêu đề chương gốc
    translated_title TEXT DEFAULT '',  -- Tiêu đề chương đã dịch
    original_text TEXT NOT NULL,       -- Nội dung nguyên tác
    translated_text TEXT DEFAULT '',   -- Nội dung bản dịch
    status TEXT DEFAULT 'pending',     -- 'pending', 'translating', 'completed', 'error'
    error_message TEXT DEFAULT '',     -- Chi tiết lỗi nếu có
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(novel_id) REFERENCES novels(id) ON DELETE CASCADE
);

-- Bảng quản lý từ điển thực thể & xưng hô (Glossary)
CREATE TABLE IF NOT EXISTS glossaries (
    id TEXT PRIMARY KEY,               -- UUID
    novel_id TEXT NOT NULL,            -- Khóa ngoại trỏ đến novels(id)
    original_term TEXT NOT NULL,       -- Thuật ngữ / Tên gốc (ví dụ: 叶修, 诛仙剑)
    translated_term TEXT NOT NULL,     -- Thuật ngữ / Tên dịch chuẩn (ví dụ: Diệp Tu, Tru Tiên Kiếm)
    category TEXT DEFAULT 'character', -- 'character', 'location', 'sect', 'skill', 'item'
    notes TEXT DEFAULT '',             -- Ghi chú thêm (giới tính, bối cảnh)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(novel_id) REFERENCES novels(id) ON DELETE CASCADE
);

-- Bảng cấu hình hệ thống & API Key Pool
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,              -- Tên cấu hình (ví dụ: 'gemini_api_keys', 'active_provider')
    value TEXT NOT NULL,               -- Chuỗi JSON hoặc giá trị text
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 1.4. Thiết Kế Thuật Toán Xoay Vòng Key (Key Rotation Algorithm)

Để giải quyết triệt để bài toán **"không lo hết lượt hay hết token"**:

```mermaid
flowchart TD
    Start["Gửi yêu cầu dịch chương"] --> PickKey["Lấy Key khả dụng tiếp theo (Round-Robin)"]
    PickKey --> CallAPI["Gọi API (Gemini / Groq / DeepSeek)"]
    CallAPI --> CheckSuccess{"Thành công (200 OK)?"}
    
    CheckSuccess -- Có --> ReturnResult["Trả kết quả, cập nhật DB & Stream WebSocket"]
    
    CheckSuccess -- Không (Lỗi 429 hoặc Quota) --> MarkCooldown["Đánh dấu Key hiện tại Cooldown 60s"]
    MarkCooldown --> CheckNextKey{"Còn Key khác trong Pool?"}
    
    CheckNextKey -- Có --> PickKey
    CheckNextKey -- Không --> FallbackProvider["Chuyển sang Provider dự phòng (Groq / Ollama)"]
    FallbackProvider --> CallAPI
```

Cơ chế này cho phép người dùng chỉ cần thêm 3 đến 5 API key Gemini miễn phí, hệ thống sẽ luân phiên gọi lần lượt từng key. Do Gemini Free Tier cho phép 15 requests/phút cho mỗi key, việc kết hợp 4 key sẽ cho công suất lên đến **60 chương/phút** mà không tốn bất kỳ chi phí nào!
