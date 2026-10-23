# 7. KẾ HOẠCH & TIẾN ĐỘ TRIỂN KHAI (TASK ROADMAP)

Tài liệu này theo dõi toàn bộ danh sách các đầu mục công việc (Task Breakdown), trạng thái hoàn thành và tiêu chí nghiệm thu của hệ thống **Tool Dịch**.

---

## 7.1. Bảng Kế Hoạch & Tiến Độ Chi Tiết

| Mã Task | Hạng Mục Công Việc | Trạng Thái | Mô Tả & Tiêu Chí Nghiệm Thu |
| :--- | :--- | :---: | :--- |
| **DOC-01** | Trọn bộ tài liệu hướng dẫn (`docs/`) | ✅ Hoàn thành | 8 tài liệu kỹ thuật, hướng dẫn, troubleshooting, UX/UI spec, Handover report. |
| **CORE-01**| Cấu hình dự án & `pyproject.toml` | ✅ Hoàn thành | Khai báo dependencies siêu tốc qua `uv`, scripts `start.sh` và `start.bat`. |
| **CORE-02**| Thiết kế Database SQLite & Schema | ✅ Hoàn thành | Bảng `novels`, `chapters`, `glossaries`, `settings` với `aiosqlite` & `DBConnectionContext`. |
| **ENG-01** | Bộ giải mã & bóc tách TXT/PDF/EPUB | ✅ Hoàn thành | Hỗ trợ TXT (GBK/Shift-JIS/UTF-8), PDF 2 cột, và EPUB scan OCR có bộ lọc khử sạn chuyên sâu. |
| **ENG-02** | Multi-Provider Router & Key Pool | ✅ Hoàn thành | Hỗ trợ Gemini Pool, Groq Cloud, DeepSeek, Ollama, Free AI (Pollinations.ai) và Google Free (GTX). |
| **ENG-03** | Prompt Engine & Thể loại chuyên sâu | ✅ Hoàn thành | Template văn phong Tiên hiệp, Đô thị, Tây phương, Light Novel kèm Glossary Injection. |
| **ENG-04** | Bộ xuất bản sách EPUB & TXT | ✅ Hoàn thành | Tạo file EPUB chuẩn đọc trên Kindle/Kobo/Apple Books kèm mục lục. |
| **API-01** | Hệ thống REST API hoàn chỉnh | ✅ Hoàn thành | CRUD truyện, chương, từ điển, cài đặt. |
| **API-02** | WebSocket Streaming Controller | ✅ Hoàn thành | Kênh truyền tiến độ dịch thời gian thực và batch processing có HUD drawer. |
| **UI-01**  | Giao diện Dashboard & Upload | ✅ Hoàn thành | Cyber-Library Obsidian: Dropzone động, thẻ thể loại, tủ sách dạng lưới với tiến độ %. |
| **UI-02**  | Giao diện Split-View Reader | ✅ Hoàn thành | 2 cột song song, đồng bộ cuộn, chuyển font Serif/Sans, chỉnh cỡ chữ, floating capsule ghim từ điển. |
| **UI-03**  | Giao diện Quản Lý Key & Settings | ✅ Hoàn thành | Cấu hình Key Pool, hỗ trợ chế độ Free AI không cần key, kiểm tra kết nối 1-click. |
| **VERIF**  | Kiểm thử tự động & Xác minh thực tế | ✅ Hoàn thành | 5/5 unit tests pass, bóc tách và dịch thành công 10 chương thực tế của *Classroom of the Elite Vol 1*. |

---

## 7.2. Các Hạng Mục Tiếp Theo (Backlog)

1. [ ] Dịch nốt 3 chương còn lại (Chương 11, 12 và Lời bạt) của *Classroom of the Elite Vol 1*.
2. [ ] Trích xuất ảnh bìa (Cover Image) từ EPUB và hiển thị lên Card sách.
3. [ ] Thuật toán tự động quét và đề xuất từ điển nhân vật (Glossary Auto-Suggestion).
4. [ ] Bổ sung script cài đặt `systemd --user` cho Arch Linux.
