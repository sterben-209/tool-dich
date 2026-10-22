# 📚 Tool Dịch - Hệ Thống Dịch Tiểu Thuyết Đa Ngôn Ngữ Chuyên Nghiệp

<p align="center">
  <b>Biến tiểu thuyết Trung, Nhật, Anh thành bản dịch Tiếng Việt chuẩn văn phong dịch giả người thật.</b><br/>
  <i>Tích hợp Multi-Key Pool không lo cạn token, giao diện Split-View đối chiếu song song, xuất file EPUB 1-click.</i>
</p>

---

## ✨ Điểm Nổi Bật

- 🚀 **Không Giới Hạn Token / Lượt Dịch:** Cơ chế Multi-Key Pool tự động xoay tua danh sách API Key miễn phí (Google Gemini 2.0/2.5 Flash, Groq Llama-3.3 70B, DeepSeek). Gặp Rate Limit 429 tự động nhảy key tiếp theo!
- 📖 **Văn Phong Tự Nhiên Như Người Dịch:**
  - **Tiên hiệp / Cổ đại:** Chuẩn Hán Việt (Trúc Cơ, Kim Đan, Trảm Thiên Kiếm), xưng hô chuẩn mực (*Huynh - Đệ, Sư phụ - Đồ nhi, Bản tọa*).
  - **Đô thị / Hiện đại:** Xưng hô đời thường, tự nhiên (*Anh - Em, Tôi - Cậu*).
  - **Tây phương / Light Novel:** Danh hiệu quý tộc (*Ngài, Bệ hạ, Kỵ sĩ*), xử lý kính ngữ tiếng Nhật chuẩn xác.
- 📑 **Đầu Vào Đa Định Dạng:** Nạp trực tiếp file **TXT** (tự động nhận diện bảng mã GBK, Shift-JIS, UTF-8), **PDF** (bóc tách 2 cột thông minh), và **Ảnh scan truyện** qua Vision AI.
- 🖥️ **Giao Diện Split-View Hiện Đại:** Xem bản gốc và bản dịch song song đối chiếu, hỗ trợ đồng bộ cuộn trang (sync scrolling). Bôi đen từ bất kỳ để ghim vào **Từ Điển (Glossary)** cho các chương sau tự động áp dụng.
- 📱 **Xuất Bản 1-Click:** Tải truyện hoàn chỉnh sang định dạng **EPUB** (đọc mượt trên Apple Books, Kindle, Kobo kèm mục lục bìa sách) hoặc **TXT**.

---

## ⚡ Khởi Chạy Nhanh (Quick Start)

### Trên Linux / macOS
```bash
git clone https://github.com/sterben-209/tool-dich.git
cd tool-dich
chmod +x start.sh
./start.sh
```

### Trên Windows
- Mở thư mục dự án và nhấp đúp vào file `start.bat`.

👉 Mở trình duyệt truy cập: **`http://localhost:8000`**

---

## 📖 Trọn Bộ Tài Liệu Kỹ Thuật (Docs)

Hệ thống được tài liệu hóa chi tiết 100% trong thư mục [`docs/`](docs/):
- [**01. Kiến Trúc Hệ Thống (Architecture)**](docs/01_ARCHITECTURE.md): Sơ đồ luồng dữ liệu, Database Schema SQLite, cơ chế xoay key.
- [**02. Hướng Dẫn Cài Đặt (Getting Started)**](docs/02_GETTING_STARTED.md): Hướng dẫn chi tiết Linux, Windows, macOS và cách lấy API Key miễn phí.
- [**03. Đặc Tả API (API Specification)**](docs/03_API_SPECIFICATION.md): Tài liệu toàn bộ REST Endpoints và giao thức WebSocket.
- [**04. Cẩm Nang Văn Phong (Prompt Engineering)**](docs/04_PROMPT_ENGINEERING_GUIDE.md): Ma trận đại từ nhân xưng, quy tắc Hán Việt, sliding context.
- [**05. Quy Chuẩn Code (Coding Rules)**](docs/05_CODING_RULES_AND_STANDARDS.md): PEP 8, Type-hinting, quy tắc Async/Await.
- [**06. Cẩm Nang Fix Bug (Troubleshooting)**](docs/06_TROUBLESHOOTING_RUNBOOK.md): Xử lý lỗi 429 quota, lỗi font Trung/Nhật, PDF scan, OOM.
- [**07. Kế Hoạch & Tiến Độ (Task Roadmap)**](docs/07_TASK_ROADMAP.md): Checklist nghiệm thu tính năng từng giai đoạn.

---

## 🛡️ License
Phát hành theo giấy phép MIT License. Sử dụng tự do cho mục đích cá nhân và cộng đồng dịch thuật.
