# 3. ĐẶC TẢ API & GIAO THỨC TRUYỀN THÔNG (API SPECIFICATION)

Tài liệu này cung cấp chi tiết toàn bộ các Endpoint RESTful và kênh WebSocket dành cho lập trình viên muốn tích hợp hoặc mở rộng hệ thống Tool Dịch.

---

## 3.1. Định Dạng Chuẩn Của Phản Hồi (Standard Response Format)

Mọi phản hồi HTTP JSON từ hệ thống đều tuân thủ cấu trúc đồng nhất:

```json
{
  "success": true,
  "data": {},
  "message": "Mô tả trạng thái nếu cần",
  "error": null
}
```

Nếu có lỗi:
```json
{
  "success": false,
  "data": null,
  "message": "Đã xảy ra lỗi khi bóc tách chương",
  "error": {
    "code": "PARSER_ENCODING_ERROR",
    "details": "Không thể giải mã file với bảng mã chỉ định"
  }
}
```

---

## 3.2. Nhóm Endpoint Quản Lý Truyện (Novels API)

### 1. `POST /api/novels/upload`
Tải lên file văn bản (TXT), tài liệu (PDF) hoặc ảnh scan truyện.

- **Content-Type:** `multipart/form-data`
- **Body:**
  - `file`: File upload (`.txt`, `.pdf`, `.zip`, `.png`, `.jpg`).
  - `title`: Tên bộ truyện (chuỗi).
  - `author`: Tác giả (chuỗi, tùy chọn).
  - `source_lang`: Ngôn ngữ gốc (`zh`, `ja`, `en`).
  - `genre`: Thể loại (`xianxia`, `urban`, `fantasy`, `lightnovel`).
- **Phản hồi mẫu:**
```json
{
  "success": true,
  "data": {
    "novel_id": "nov_a1b2c3d4",
    "title": "Toàn Chức Cao Thủ",
    "source_lang": "zh",
    "genre": "urban",
    "total_chapters": 1728
  }
}
```

### 2. `GET /api/novels`
Lấy danh sách tất cả các bộ truyện trong hệ thống.
- **Query Params:** `limit=50`, `offset=0`

### 3. `GET /api/novels/{novel_id}`
Lấy thông tin chi tiết một bộ truyện kèm danh sách các chương và trạng thái dịch (`pending`, `completed`).

### 4. `DELETE /api/novels/{novel_id}`
Xóa toàn bộ truyện, các chương và từ điển liên kết khỏi hệ thống.

---

## 3.3. Nhóm Endpoint Dịch Thuật (Translation API)

### 1. `POST /api/translate/chapter/{chapter_id}`
Thực hiện dịch một chương đơn lẻ.
- **Body:**
```json
{
  "override_provider": "gemini", // Tùy chọn: 'gemini', 'groq', 'deepseek', 'ollama'
  "override_model": "gemini-2.5-flash",
  "temperature": 0.3
}
```
- **Phản hồi:**
```json
{
  "success": true,
  "data": {
    "chapter_id": "chap_9876",
    "translated_title": "Chương 1: Người Chơi Cũ Xuất Thế",
    "translated_text": "Tuyết lớn rơi ngập tràn bên ngoài tiệm net Hưng Hân...",
    "tokens_used": 1420,
    "elapsed_seconds": 2.1
  }
}
```

---

## 3.4. Kênh WebSocket Thời Gian Thực (WebSocket Streaming)

Để theo dõi tiến độ dịch hàng loạt (Batch Translation) và xem từng câu dịch xuất hiện trực tiếp mà không cần tải lại trang:

### `WS /ws/translate/{novel_id}`

#### Luồng hoạt động:
1. Client kết nối tới `ws://localhost:8000/ws/translate/nov_a1b2c3d4`.
2. Client gửi lệnh bắt đầu dịch hàng loạt:
```json
{
  "action": "start_batch",
  "start_chapter_index": 1,
  "end_chapter_index": 50,
  "concurrency": 2
}
```
3. Server liên tục gửi các frame cập nhật:
```json
{
  "event": "chapter_progress",
  "chapter_id": "chap_001",
  "chapter_index": 1,
  "status": "translating",
  "percentage": 45,
  "current_chunk": "Diệp Tu thong thả hút một điếu thuốc..."
}
```
4. Khi hoàn thành:
```json
{
  "event": "chapter_done",
  "chapter_id": "chap_001",
  "chapter_index": 1,
  "total_completed": 1,
  "total_remaining": 49
}
```

---

## 3.5. Nhóm Endpoint Từ Điển & Thuật Ngữ (Glossary API)

### 1. `GET /api/novels/{novel_id}/glossary`
Lấy toàn bộ từ điển và quy chuẩn xưng hô của truyện.

### 2. `POST /api/novels/{novel_id}/glossary`
Thêm mới hoặc cập nhật một mục từ điển.
- **Body:**
```json
{
  "original_term": "君莫笑",
  "translated_term": "Quân Mạc Tiếu",
  "category": "character",
  "notes": "Tài khoản game cấp 1 của Diệp Tu"
}
```

### 3. `DELETE /api/glossary/{glossary_id}`
Xóa một từ khóa khỏi từ điển.

---

## 3.6. Nhóm Endpoint Xuất File Ebook (Export API)

### 1. `GET /api/novels/{novel_id}/export/epub`
Xuất file `.epub` chuẩn cho Kindle, Kobo, Apple Books, kèm bìa sách và mục lục điều hướng chương đầy đủ.

### 2. `GET /api/novels/{novel_id}/export/txt`
Xuất file `.txt` thuần gộp tất cả các chương đã dịch.
