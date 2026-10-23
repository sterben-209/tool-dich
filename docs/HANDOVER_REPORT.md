# 📋 BÁO CÁO BÀN GIAO TIẾN ĐỘ DỰ ÁN (HANDOVER REPORT)

**Dự án:** Tool Dịch - Trạm Dịch Thuật & Biên Tập Tiểu Thuyết Thông Minh  
**Môi trường:** Arch Linux (Rolling) • Python 3.14 • uv • SQLite  
**Thư mục làm việc:** `/home/agnis/tool-dich`  
**Trạng thái máy chủ:** 🟢 Đang chạy nền tại `http://localhost:8000`  
**Ngày cập nhật:** 23/10/2026 - Kết thúc phiên làm việc tối

---

## 1. TỔNG KẾT TOÀN DIỆN CÁC HẠNG MỤC ĐÃ HOÀN THÀNH

### 1.1. Kiến Trúc "Tam Tầng Đồng Tâm" (3-Tier Universal Hybrid Engine)
Giải quyết dứt điểm các bài toán về chất lượng dịch thuật, văn phong tự nhiên, xưng hô giới tính và chú thích văn hóa mà **không phụ thuộc Fandom bên ngoài, áp dụng được cho mọi thể loại truyện**:

1. **Tầng 1 - Cốt Lõi Tự Thân (`app/engine/cleaner/story_bible.py`):**
   - Tự động bóc tách nhân vật từ chính nội dung chương truyện bằng giải thuật Heuristic NLP (quét lời dẫn thoại `X said`, `said X`, hậu tố `-san`, `-kun`, `-chan`, danh xưng tiên hiệp).
   - Tự động suy luận giới tính (`female`, `male`, `unknown`) dựa trên đại từ lân cận (`she/her` vs `he/his`).
   - Tự động nhận diện thể loại (`modern_school`, `xianxia`, `western_fantasy`) và gán cặp xưng hô chủ đạo (`tôi - cậu`, `huynh - muội`, `tôi - cô`).
   - Lưu trữ bền vững vào bảng CSDL mới `novel_characters` và các cột `world_setting`, `default_pronoun_pair` trong bảng `novels`.

2. **Tầng 2 - Tra Cứu Thực Thể & Điển Tích Văn Hóa (`app/engine/cleaner/entity_annotator.py`):**
   - Kho tri thức nội tại (0ms latency): *Khuyến Học* (Gakumon no Susume - Fukuzawa Yukichi), *Binh Pháp Tôn Tử*, *Tội Ác và Trừng Phạt*, *Thất Lạc Cõi Người*, *Hóa Thân*, *Demian*, *Cộng Hòa*, *Quân Vương*, *Zarathustra*, *Bá Tước Monte Cristo*...
   - Tra cứu Wikipedia REST API mở rộng khi gặp tác phẩm lạ với User-Agent chuẩn và timeout 2.0s, tự động đính kèm cước chú `*Tên Tác Phẩm* [Chú thích: ...]`.
   - Bảng cache SQLite `entity_annotations` lưu vĩnh viễn kết quả tra cứu, không bao giờ gửi lại cùng một query ra internet.

3. **Tầng 3 - Bộ Hậu Kỳ Văn Phong Toàn Hệ Thống (`app/engine/cleaner/post_editor.py`):**
   - **Đồng bộ hóa đại từ trong hội thoại:** Tự động chuyển toàn bộ `"bạn"` thành `"cậu"` trong đối thoại bạn bè học đường, loại bỏ hoàn toàn giọng điệu robot của máy dịch; bảo vệ 100% các cụm danh từ chỉ tình bạn (`kết bạn`, `người bạn`, `bạn bè`, `bạn học`, `bạn thân`, `bạn cùng lớp`, `bạn gái`, `bạn trai`...).
   - **Sửa lỗi giới tính động theo Story Bible:** Bất kỳ nhân vật nữ nào trong Story Bible đều được bảo vệ, không bao giờ bị gọi là "anh" (`anh Horikita` $\rightarrow$ `cậu/cô Horikita`, `anh đâm tôi` $\rightarrow$ `cậu đâm tôi`).
   - **Chuẩn hóa từ mượn và thành ngữ:** `thước xoay toán học / la bàn` $\rightarrow$ `đầu kim compa`, `position and status` $\rightarrow$ `vị thế và địa vị`, `open book` $\rightarrow$ `lộ rõ mồn một trên mặt`, `gây ấn tượng với chính mình` $\rightarrow$ `tạo ấn tượng mạnh mẽ`...

### 1.2. Nâng Cấp Giao Diện Người Dùng (UI)
- **Nút & Modal `🎭 Story Bible` trong Trình Đọc (`reader.html` & `app.js`):**
  - Cho phép người đọc xem & chỉnh sửa Thể loại, Cặp xưng hô chủ đạo, Tóm tắt thế giới.
  - Hiển thị bảng danh sách nhân vật kèm huy hiệu giới tính (`♀ Nữ`, `♂ Nam`, `Chưa rõ`), đại từ xưng hô, ghi chú.
  - Tích hợp nút **`🔍 Tự Động Quét Lại`** (1-click scan toàn bộ truyện) và **`➕ Thêm Nhân Vật`** thủ công.
- **Sửa triệt để lỗi cuộn giao diện Trình đọc (`reader.html` & `style.css`):**
  - Giải quyết dứt điểm lỗi flexbox trap bằng `min-height: 0;` và `flex: 1 1 0%`.
  - Đồng bộ hóa cuộn chuẩn xác giữa khung nguyên tác `#left-pane-content` và khung biên tập `#right-translated-text`.

### 1.3. Cơ Sở Dữ Liệu & Dữ Liệu Truyện Hiện Tại
- **CSDL SQLite (`storage/tool_dich.db`):**
  - Các bảng: `novels`, `chapters`, `glossaries`, `settings`, `novel_characters`, `entity_annotations`.
- **Dữ liệu truyện mẫu `cote_1.epub` (`nov_cdc74b78`):**
  - Đã bóc tách chuẩn xác **13/13 chương** (12 chương chính + 1 chương Lời bạt).
  - **100% cả 13 chương đã được dịch và nâng cấp qua bộ Story Bible & Post-Editor mới nhất**: Điển tích *Khuyến Học* đã có chú thích, compa chuẩn xác, xưng hô chương 1, 2, 3 tự nhiên.

### 1.4. Kiểm Thử Hệ Thống (Unit Tests)
- Toàn bộ **7/7 unit tests** trong `tests/test_core.py` đều vượt qua thành công:
  - `test_txt_parser_chinese` (OK)
  - `test_key_pool_rotation` (OK)
  - `test_prompt_genre_and_glossary` (OK)
  - `test_epub_and_txt_export` (OK)
  - `test_epub_parser` (OK)
  - `test_entity_annotator` (OK)
  - `test_post_editor_dynamic_story_bible` (OK)

---

## 2. TRẠNG THÁI HIỆN TẠI CỦA MÁY CHỦ

| Thành Phần | Trạng Thái | Chi Tiết |
| :--- | :---: | :--- |
| **Web Server** | 🟢 Đang chạy | Chạy nền daemon qua `main.py` trên cổng `8000` |
| **Database SQLite** | 🟢 Hoàn chỉnh | `storage/tool_dich.db` (Đã nạp đầy đủ schema mới) |
| **Dữ liệu truyện COTE** | 🟢 Hoàn tất | 13/13 chương dịch hoàn chỉnh, văn phong mượt mà |
| **Story Bible & Annotator** | 🟢 Hoạt động | Đã nạp 7 nhân vật mẫu và tri thức danh tác |
| **Kiểm thử tự động** | 🟢 100% Pass | 7/7 bài test chạy trong 0.25s |

---

## 3. CÂU HỎI & VẤN ĐỀ TRỌNG TÂM CHO NGÀY MAI (USER'S AGENDA)

> [!IMPORTANT]
> **CÂU HỎI CỦA BẠN: VẤN ĐỀ BỘ NHỚ (MEMORY ARCHITECTURE)**  
> Đã được lưu lại làm **Nhiệm vụ Ưu tiên Số 1** ngay khi mở đầu phiên làm việc ngày mai.

### 4 Khía Cạnh Cụ Thể Của "Vấn Đề Bộ Nhớ" Sẽ Được Mổ Xẻ Và Giải Quyết:
1. **Bộ Nhớ Ngữ Cảnh Dài Hạn (Long-term Context Memory / Rolling Narrative Summary):**
   - *Vấn đề:* Khi dịch đến chương 50 hoặc 100, làm sao để AI vẫn "nhớ" được các sự kiện, bí mật, biến cố then chốt từ chương 1 mà không bị tràn giới hạn Token (Context Window Limit)?
   - *Hướng giải quyết:* Cơ chế Tóm tắt luân chuyển (Rolling Summary Buffer) + Bộ nhớ thực thể ngữ cảnh (Entity Context Memory) tích hợp thẳng vào SQLite.
2. **Bộ Nhớ Trạng Thái Nhân Vật Tiến Trình (Stateful Story Bible):**
   - *Vấn đề:* Quan hệ và đại từ xưng hô thay đổi theo diễn biến truyện (ví dụ: ban đầu là người lạ xưng "tôi - cô", sau thành đồng đội xưng "cậu - tớ", hoặc tu vi cảnh giới thăng cấp, thay đổi chức vị).
   - *Hướng giải quyết:* Cho phép Story Bible cập nhật trạng thái theo mốc chương (Chapter Milestones).
3. **Bộ Nhớ Phần Cứng & RAM (System Memory & RAM Leak Prevention):**
   - *Vấn đề:* Khi dịch hàng loạt (Batch Translation) hàng trăm chương truyện lớn, đảm bảo tiến trình Python trên Arch Linux không bị phình RAM hay nghẽn bộ nhớ.
   - *Hướng giải quyết:* Thu dọn rác tường minh (`gc.collect()`), tối ưu luồng cursor database và bộ nhớ đệm HTTP.
4. **Bộ Nhớ Đệm Dịch Thuật (Translation Memory - TM):**
   - *Vấn đề:* Tái sử dụng các đoạn dịch lặp lại hoặc các câu cố định để tăng tốc độ và tiết kiệm request.

---

## 4. DANH SÁCH CÔNG VIỆC KỸ THUẬT TIẾP THEO (BACKLOG)

Khi tiếp tục vào ngày mai, bạn có thể chọn làm các hạng mục sau:

1. **Trải nghiệm & Nạp truyện mới:**
   - Nạp thử một file sách mới hoàn toàn (thể loại Tiên hiệp, Tây huyễn phương Tây, hoặc một tập Light Novel khác) để kiểm chứng khả năng tự động bóc tách nhân vật & gán xưng hô của Story Bible.
2. **Trích xuất ảnh bìa (Cover Image) cho sách EPUB:**
   - Đọc tự động ảnh bìa từ file EPUB tải lên để hiển thị đẹp mắt lên card sách ở Trang chủ (`index.html`).
3. **Mở rộng tùy chọn xuất file (Export Format):**
   - Hiện đã có xuất EPUB và TXT; có thể bổ sung thêm nút xuất file PDF hoặc định dạng sách Kindle MOBI nếu có nhu cầu.
4. **Cấu hình Systemd Service tự khởi động (Tùy chọn):**
   - Tạo file service systemd để server tự chạy ngầm mỗi khi mở máy Arch Linux.

---

## 4. HƯỚNG DẪN BẬT / TẮT NHANH CHO NGÀY MAI

- **Kiểm tra trạng thái server:**
  ```bash
  curl -s http://localhost:8000/api/novels | jq .
  ```
- **Khởi động server (nếu đã tắt máy):**
  ```bash
  cd ~/tool-dich
  uv run python main.py
  ```
- **Mở giao diện Trình đọc trực tiếp trên trình duyệt:**
  `http://localhost:8000/reader?novel_id=nov_cdc74b78`
