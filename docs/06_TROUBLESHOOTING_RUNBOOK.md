# 6. CẨM NANG CHẨN ĐOÁN & KHẮC PHỤC LỖI (TROUBLESHOOTING RUNBOOK)

Tài liệu này tổng hợp các sự cố thường gặp nhất trong quá trình vận hành hệ thống **Tool Dịch**, nguyên nhân gốc rễ và hướng dẫn từng bước để xử lý dứt điểm.

---

## 6.1. Bảng Tra Cứu Nhanh Sự Cố (Quick Lookup)

| Triệu chứng | Nguyên nhân có thể | Giải pháp ngay lập tức |
| :--- | :--- | :--- |
| **Báo lỗi 429 Too Many Requests** | Vượt quá hạn mức gọi API/phút | Thêm 2-3 API key mới vào Key Pool, hệ thống sẽ tự động xoay vòng. |
| **Tiếng Trung/Nhật bị lỗi ô vuông / dấu hỏi (``)** | Sai bảng mã encoding của file TXT | Hệ thống đã có auto-charset, nếu vẫn lỗi chọn encoding thủ công `GB18030` hoặc `Shift-JIS` trong giao diện upload. |
| **File PDF tải lên nhưng không ra chương nào** | PDF là dạng scan ảnh chứ không phải text native | Chọn chế độ "OCR / Vision Mode" khi tải file để kích hoạt nhận diện chữ từ ảnh. |
| **WebSocket tự ngắt kết nối khi đang dịch dở** | Timeout mạng hoặc proxy cắt kết nối | Kiểm tra kết nối mạng; client tự động kết nối lại và tiếp tục từ chương bị gián đoạn. |
| **Server báo lỗi `Address already in use: 8000`** | Cổng 8000 đang bị ứng dụng khác chiếm | Đổi cổng chạy bằng cách gõ `PORT=8080 ./start.sh` hoặc tắt tiến trình cũ. |

---

## 6.2. Hướng Dẫn Xử Lý Chi Tiết Từng Lỗi

### Lỗi 1: `HTTP 429 - Resource Exhausted / Rate Limit Exceeded`
- **Nguyên nhân:** Google Gemini Free Tier giới hạn 15 lượt gọi mỗi phút cho 1 API key.
- **Cách khắc phục:**
  1. Mở trang **Cài Đặt** trên giao diện Web.
  2. Tại mục **Gemini API Key Pool**, dán thêm từ 2 đến 5 API key (mỗi key từ một tài khoản Google khác nhau).
  3. Bấm **Lưu Cài Đặt**. Hệ thống Router sẽ tự động phân phối tải đều cho các key và tự động bỏ qua key đang bị giới hạn trong 60 giây.

### Lỗi 2: Trích Xuất Lỗi Font Tiếng Trung Cổ (GBK vs UTF-8)
- **Triệu chứng:** Khi mở file TXT thì thấy các ký tự như `Ã¨Â¡...` hoặc ``.
- **Cách khắc phục:**
  - Bộ parser `txt_parser.py` sử dụng thư viện `charset_normalizer`.
  - Nếu file bị mã hóa dị dạng: Bạn có thể mở file gốc bằng Notepad trên máy tính $\rightarrow$ Chọn **Save As** $\rightarrow$ Phần Encoding chọn **UTF-8** $\rightarrow$ Lưu lại và tải lên.

### Lỗi 3: Không Có Text Khi Tải Sách PDF
- **Nguyên nhân:** File PDF tiểu thuyết tải trên mạng thường là PDF ảnh chụp (scan từ sách in giấy). Khi dùng công cụ đọc text thông thường thì kết quả trả về rỗng.
- **Cách khắc phục:**
  - Hệ thống tự động phát hiện số lượng ký tự/trang. Nếu phát hiện trang có ảnh mà không có text, hệ thống sẽ chuyển trang đó sang định dạng ảnh PNG và gửi đến Gemini Vision để bóc tách chữ tự động.

### Lỗi 4: Giải Phóng Cổng Khi Bị Treo Tiến Trình Cũ
Nếu bạn tắt terminal không đúng cách và khi chạy lại gặp lỗi:
```bash
OSError: [Errno 98] Address already in use
```
- **Lệnh giải phóng:**
```bash
# Tìm tiến trình đang chiếm cổng 8000
fuser -k 8000/tcp
# Hoặc khởi động với cổng khác
PORT=8080 ./start.sh
```
