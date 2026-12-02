# 📚 Tool Dịch - Hệ Thống Dịch Tiểu Thuyết Đa Ngôn Ngữ (Nhật / Trung / Anh → Việt)

<p align="center">
  <b>Dịch tiểu thuyết Nhật Bản, Trung Quốc và Tiếng Anh sang Tiếng Việt tự nhiên như dịch giả người thật.</b><br/>
  <i>Chạy được ngay ở Chế độ Miễn Phí (0 API Key), hỗ trợ Gemini / Groq / Ollama / Local GGUF, Split-View đối chiếu song song, CLI và xuất EPUB/TXT 1-click.</i>
</p>

---

## ✨ Tính Năng Nổi Bật

- 🆓 **Chạy Ngay Không Cần API Key (`Free Mode`):** Chuỗi điều phối tự động ưu tiên chất lượng miễn phí:
  `Gemini Free Key Pool` → `Groq Free Key Pool` → `Ollama Local` → `Local GGUF` → `Kilo Free AI` → `OVHcloud Free AI` → `Pollinations Keyless AI` → `Google GTX (dự phòng cuối)`.
- 🌏 **Đa Ngôn Ngữ Chuẩn Xác (JA / ZH / EN → VI):**
  - **Tiếng Nhật (Light Novel):** Tự động lọc furigana (`<rt>/<rp>`) khi nạp EPUB, bảo toàn kính ngữ (`-san`, `-kun`, `-chan`, `-sama`), xử lý nói lắp và ngữ khí khẩu ngữ.
  - **Tiếng Trung (Tiên hiệp / Huyền huyễn / Đô thị):** Bóc tách nhân vật/danh hiệu, khử văn phong VietPhrase/convert thô cứng.
  - **Tiếng Anh (Văn học / Fantasy / LN dịch):** Chuẩn hóa khoảng trắng OCR/HTML, khử câu bị động và calque Anh-Việt.
- 🧠 **Pipeline Dịch Thuật Nhận Thức 5 Giai Đoạn (`HumanCognitivePipeline`):**
  - **Story Bible + AI Quét Sâu:** Lưu giới tính, vai vế, ma trận quan hệ cặp đôi và cặp xưng hô xuyên suốt cả bộ truyện.
  - **Knowledge Graph (SQLite FTS5) + Rolling Memory:** Nhắc lại ngữ cảnh nhân vật/sự kiện liên chương và dịch cuốn chiếu theo ngữ cảnh trượt (Sliding Context).
  - **Style Exemplar Bank + Hậu Kỳ Văn Học:** 12 mẫu văn phong đa thể loại, kiểm tra nhịp điệu & tự động Micro-Repair theo cơ chế Quality Ratchet.
- 🖥️ **Đủ Cả Web UI Lẫn CLI:** Giao diện đối chiếu song ngữ (chế độ Song ngữ / Chỉ dịch / Chỉ gốc, khóa cuộn, bôi đen ghim Từ Điển, OCR ảnh scan) + dòng lệnh [`cli.py`](cli.py) + xuất **EPUB / TXT** 1-click.

---

## ⚡ Cài Đặt & Chạy Trong 1 Phút (`git clone` là chạy)

> **Yêu cầu:** Python `>= 3.10` (khuyên dùng kèm [`uv`](https://docs.astral.sh/uv/) để cài cực nhanh, hoặc dùng `python3 -m venv` / `pip` có sẵn).

### 1. Linux / macOS
```bash
git clone https://github.com/sterben-209/tool-dich.git
cd tool-dich
chmod +x start.sh
./start.sh
```

### 2. Windows
```bat
git clone https://github.com/sterben-209/tool-dich.git
cd tool-dich
start.bat
```
*(Hoặc mở thư mục vừa clone và nhấp đúp vào `start.bat`.)*

👉 Sau khi khởi động, mở trình duyệt tại **`http://localhost:8000`**.
Mặc định `.env.example` đã bật `FREE_MODE=true` và `ACTIVE_PROVIDER=free`, bạn có thể upload `.epub` / `.txt` / `.pdf` / ảnh và dịch thử ngay mà chưa cần điền API Key.

---

## 🔑 Nâng Chất Lượng Cao Nhất (Miễn Phí Nhưng Ổn Định Hơn Gateway Công Cộng)

1. **Dùng Key Miễn Phí (khuyên dùng cho bộ truyện dài):** Vào mục **Cài Đặt & Keys** (`/settings`) hoặc điền vào `.env`:
   - `GEMINI_API_KEYS`: Lấy miễn phí tại [Google AI Studio](https://aistudio.google.com/apikey) (hỗ trợ dán nhiều key cách nhau dấu phẩy để xoay vòng).
   - `GROQ_API_KEYS`: Lấy miễn phí tại [Groq Console](https://console.groq.com/keys).
2. **Dùng AI Offline 100% Trên Máy:**
   - **Ollama:** Cài Ollama, kéo model (vd `ollama pull qwen2.5:14b`) và giữ `OLLAMA_BASE_URL=http://localhost:11434`.
   - **Local GGUF (`llama.cpp`):** Đặt file `.gguf` vào `storage/models/` hoặc trỏ `LOCAL_SLM_SERVER_URL`.

---

## 💻 Sử Dụng Qua Dòng Lệnh (CLI)

Kiểm tra trạng thái toàn bộ các engine miễn phí & keys hiện có:
```bash
python cli.py status
```

Dịch nhanh file `.epub` hoặc `.txt` từ terminal (hỗ trợ lưu vào DB và xuất EPUB/TXT):
```bash
python cli.py translate ./truyen.epub --lang ja --genre lightnovel --free --chapters 1-5 --export-epub ./output.epub
```

---

## 🧪 Chạy Bộ Kiểm Thử (Tests)

```bash
python -m compileall -q app cli.py main.py
python -m unittest discover -s tests -v
```

---

## 📖 Tài Liệu Kỹ Thuật (`docs/`)

- [`docs/01_ARCHITECTURE.md`](docs/01_ARCHITECTURE.md) — Kiến trúc hệ thống & SQLite schema
- [`docs/02_GETTING_STARTED.md`](docs/02_GETTING_STARTED.md) — Hướng dẫn cài đặt chi tiết
- [`docs/03_API_SPECIFICATION.md`](docs/03_API_SPECIFICATION.md) — REST Endpoints & WebSocket
- [`docs/04_PROMPT_ENGINEERING_GUIDE.md`](docs/04_PROMPT_ENGINEERING_GUIDE.md) — Prompt đa ngôn ngữ & văn phong
- [`docs/06_TROUBLESHOOTING_RUNBOOK.md`](docs/06_TROUBLESHOOTING_RUNBOOK.md) — Xử lý lỗi thường gặp

---

## 🛡️ License

Phát hành theo giấy phép MIT License. Sử dụng tự do cho mục đích cá nhân và cộng đồng dịch thuật.
