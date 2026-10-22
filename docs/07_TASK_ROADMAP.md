# 7. KẾ HOẠCH & TIẾN ĐỘ TRIỂN KHAI (TASK ROADMAP)

Tài liệu này theo dõi toàn bộ danh sách các đầu mục công việc (Task Breakdown), trạng thái hoàn thành và tiêu chí nghiệm thu của hệ thống **Tool Dịch**.

---

## 7.1. Bảng Kế Hoạch & Tiến Độ Chi Tiết

| Mã Task | Hạng Mục Công Việc | Trạng Thái | Mô Tả & Tiêu Chí Nghiệm Thu |
| :--- | :--- | :---: | :--- |
| **DOC-01** | Trọn bộ tài liệu hướng dẫn (`docs/`) |  Hoàn thành | 7 tài liệu kỹ thuật, hướng dẫn, troubleshooting, coding rule độc lập. |
| **CORE-01**| Cấu hình dự án & `pyproject.toml` |  Đang làm | Khai báo dependencies siêu tốc qua `uv`, scripts `start.sh` và `start.bat`. |
| **CORE-02**| Thiết kế Database SQLite & Schema |  Đang làm | Bảng `novels`, `chapters`, `glossaries`, `settings` với `aiosqlite`. |
| **ENG-01** | Bộ giải mã & bóc tách TXT/PDF/Ảnh |  Đang làm | Tự động nhận diện charset GBK/Shift-JIS/UTF-8, regex ngắt chương chuẩn. |
| **ENG-02** | Multi-Provider Router & Key Pool |  Đang làm | Hỗ trợ Gemini, Groq, DeepSeek, Ollama; xoay vòng key và auto-retry 429. |
| **ENG-03** | Prompt Engine & Thể loại chuyên sâu |  Đang làm | Template văn phong Tiên hiệp, Đô thị, Light Novel kèm Glossary Injection. |
| **ENG-04** | Bộ xuất bản sách EPUB & TXT |  Đang làm | Tạo file EPUB chuẩn đọc trên Kindle/Kobo/Apple Books kèm mục lục. |
| **API-01** | Hệ thống REST API hoàn chỉnh |  Đang làm | CRUD truyện, chương, từ điển, cài đặt. |
| **API-02** | WebSocket Streaming Controller |  Đang làm | Kênh truyền tiến độ dịch thời gian thực và batch processing. |
| **UI-01**  | Giao diện Dashboard & Upload |  Đang làm | Kéo thả file, chọn thể loại, xem danh sách truyện đã nạp. |
| **UI-02**  | Giao diện Split-View Reader |  Đang làm | 2 cột song song (gốc $\leftrightarrow$ dịch), đồng bộ cuộn, bôi đen lưu từ điển. |
| **UI-03**  | Giao diện Quản Lý Key & Settings |  Đang làm | Thêm/xóa API key, chọn nhà cung cấp AI, kiểm tra kết nối 1-click. |
| **VERIF**  | Kiểm thử tự động & Xác minh thực tế |  Chờ duyệt | Chạy thử nghiệm trọn vẹn quy trình dịch và xuất file. |

---

## 7.2. Hướng Dẫn Nghiệm Thu (Acceptance Criteria)

1. **Khởi chạy độc lập:** Người dùng mới clone repo về chỉ cần gõ `./start.sh` là ứng dụng tự tạo venv, cài gói và bật web.
2. **Xử lý file hoàn hảo:** Tải thử 1 file TXT tiếng Trung bảng mã GBK hoặc tiếng Nhật $\rightarrow$ hệ thống đọc chuẩn 100% không lỗi ký tự.
3. **Dịch tự nhiên:** Tên nhân vật được phiên âm Hán Việt chuẩn xác, xưng hô phù hợp với thể loại truyện đã chọn.
4. **Không bị nghẽn key:** Cung cấp nhiều API key $\rightarrow$ hệ thống tự động xoay tua khi gặp rate limit.
5. **Xuất file:** Bấm xuất EPUB $\rightarrow$ file mở mượt mà trên ứng dụng đọc sách điện tử.
