# 5. QUY CHUẨN CODE & QUY TẮC ĐÓNG GÓP (CODING RULES & STANDARDS)

Tài liệu này là quy ước bắt buộc dành cho mọi lập trình viên hoặc AI agent khi viết mã nguồn và đóng góp vào dự án **Tool Dịch**.

---

## 5.1. Triết Lý Thiết Kế Code (Core Philosophy)

1. **Đơn giản & Độc lập (Simplicity & Self-contained):** Ưu tiên các giải pháp ít phụ thuộc bên ngoài nhất có thể. Không đưa vào các thư viện nặng nề nếu chỉ cần vài dòng thuật toán chuẩn.
2. **Không Blocking (Non-blocking I/O):** Vì ứng dụng xử lý tải file lớn và gọi API LLM liên tục, mọi tương tác mạng, đọc ghi database và file đều phải là `async / await`.
3. **Phản hồi lỗi rõ ràng (Explicit Errors):** Không bao giờ để ngoại lệ rơi vào im lặng (`except: pass`). Mọi lỗi phải được log và thông báo mã lỗi rõ ràng cho client.

---

## 5.2. Quy Chuẩn Python (PEP 8 & Type Hints)

- **Định danh Type Hints:** Bắt buộc 100% cho mọi hàm và phương thức:
  ```python
  # ĐÚNG
  async def get_chapter(novel_id: str, chapter_index: int) -> Optional[dict]:
      ...

  # SAI (Tuyệt đối tránh)
  def get_chapter(novel_id, chapter_index):
      ...
  ```
- **Đặt tên:**
  - Biến và hàm: `snake_case` (ví dụ: `parse_txt_file`, `rotate_api_key`).
  - Lớp (Class): `PascalCase` (ví dụ: `LLMRouter`, `ChapterParser`).
  - Hằng số: `UPPER_SNAKE_CASE` (ví dụ: `DEFAULT_TIMEOUT`, `MAX_RETRIES`).
- **Thư viện mạng:** Sử dụng `httpx.AsyncClient` thay vì `requests`.

---

## 5.3. Quy Chuẩn Cơ Sở Dữ Liệu & Async

- Luôn sử dụng Connection Pool hoặc Context Manager khi tương tác với database:
  ```python
  # ĐÚNG
  async with aiosqlite.connect(DB_PATH) as db:
      db.row_factory = aiosqlite.Row
      async with db.execute("SELECT * FROM novels WHERE id = ?", (novel_id,)) as cursor:
          row = await cursor.fetchone()
          return dict(row) if row else None
  ```
- Không tự ý commit khi đang trong transaction lồng nhau nếu chưa bắt ngoại lệ.

---

## 5.4. Quy Chuẩn Frontend (HTML/JS/CSS)

- **Không dùng framework cồng kềnh yêu cầu build step (Webpack/Vite):** Để đảm bảo người dùng chỉ cần clone về là chạy ngay không cần cài `npm` hay `node_modules`, frontend được xây dựng bằng **Modern ES6 JavaScript** dạng module hoặc CDN hiện đại kết hợp **Tailwind CSS**.
- **Tương thích Mobile:** Giao diện Split-View phải tự động xếp chồng (stack) trên màn hình điện thoại và chia đôi 2 cột trên máy tính.
- **WebSocket Reconnection:** Phía client luôn phải có cơ chế tự động thử kết nối lại (Auto-reconnect với Exponential Backoff) khi mất mạng tạm thời.

---

## 5.5. Quy Ước Commit Git (Conventional Commits)

Mỗi commit phải có tiền tố mô tả rõ mục đích:
- `feat:` Thêm tính năng mới (ví dụ: `feat: add support for PDF two-column layout`).
- `fix:` Sửa lỗi (ví dụ: `fix: handle 429 rate limit cooldown in gemini router`).
- `docs:` Thay đổi hoặc bổ sung tài liệu (ví dụ: `docs: update getting started guide for Windows`).
- `perf:` Tối ưu hóa hiệu năng (ví dụ: `perf: stream chapters directly to reduce memory usage`).
- `refactor:` Tái cấu trúc mã nguồn mà không đổi logic (ví dụ: `refactor: extract prompt templates into separate files`).
