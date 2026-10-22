# 2. HƯỚNG DẪN CÀI ĐẶT & VẬN HÀNH (GETTING STARTED)

Tài liệu này hướng dẫn chi tiết cách cài đặt, cấu hình và khởi chạy ứng dụng **Tool Dịch** trên các hệ điều hành khác nhau, cùng cách lấy API Key miễn phí không giới hạn.

---

## 2.1. Yêu Cầu Hệ Thống (System Requirements)

- **Hệ điều hành:** Linux (Arch, Ubuntu, Debian, Fedora), Windows 10/11, macOS.
- **Python:** Phiên bản 3.10 trở lên.
- **Trình quản lý gói khuyên dùng:** `uv` (siêu nhanh, không cần quyền root) hoặc `pip`.
- **Phần cứng khuyến nghị:**
  - CPU: 2 Cores trở lên.
  - RAM: Tối thiểu 2GB (Đề xuất 4GB - 8GB).
  - Dung lượng ổ cứng trống: 500MB cho mã nguồn và môi trường ảo.

---

## 2.2. Hướng Dẫn Cài Đặt Chi Tiết

### Cách 1: Chạy Siêu Tốc Bằng `uv` (Khuyên Dùng - Tự Động 100%)

Nếu máy bạn đã có `uv` (ví dụ trên Arch Linux):

```bash
# 1. Truy cập thư mục dự án
cd /home/agnis/tool-dich

# 2. Cấp quyền thực thi cho script khởi chạy
chmod +x start.sh

# 3. Khởi chạy 1-click
./start.sh
```
*Script `start.sh` sẽ tự động tạo môi trường ảo `.venv`, cài đặt các thư viện cần thiết và khởi động web server tại `http://localhost:8000`.*

---

### Cách 2: Cài Đặt Bằng Python Chuẩn (`venv` + `pip`)

#### Trên Linux / macOS:
```bash
cd tool-dich

# Tạo môi trường ảo
python3 -m venv .venv

# Kích hoạt môi trường ảo
source .venv/bin/activate

# Nâng cấp pip và cài đặt thư viện
pip install --upgrade pip
pip install -r requirements.txt

# Khởi động server
python main.py
```

#### Trên Windows (Command Prompt hoặc PowerShell):
```cmd
cd tool-dich

# Tạo môi trường ảo
python -m venv .venv

# Kích hoạt môi trường ảo
.venv\Scripts\activate

# Cài đặt thư viện
pip install -r requirements.txt

# Chạy server hoặc click đúp vào file start.bat
python main.py
```

---

## 2.3. Hướng Dẫn Lấy API Key Hoàn Toàn Miễn Phí (Zero Cost)

Để dịch truyện liên tục hàng triệu chữ mà không mất tiền:

### 1. Google Gemini API (Khuyên dùng số 1 - Miễn phí 100%)
- **Ưu điểm:** Context window lên tới 1.000.000 token, hiểu bối cảnh truyện cực sâu, tốc độ dịch nhanh, dịch tiếng Trung sang Hán Việt cực mượt.
- **Hạn mức miễn phí:** 15 requests / phút (RPM) và 1 triệu token / phút (TPM) cho mỗi key.
- **Cách lấy key:**
  1. Truy cập [Google AI Studio](https://aistudio.google.com/).
  2. Đăng nhập bằng tài khoản Google.
  3. Bấm vào nút **Get API key** $\rightarrow$ **Create API key**.
  4. Sao chép chuỗi khóa (bắt đầu bằng `AIzaSy...`).
  > **Mẹo pro:** Bạn có thể dùng 2 - 3 tài khoản Google khác nhau để tạo 3 - 5 API key rồi dán toàn bộ vào mục Cài đặt của Tool Dịch. Hệ thống sẽ tự động xoay tua, dịch hàng ngàn chương không bao giờ bị dừng lại!

### 2. Groq Cloud API (Dự phòng tốc độ bàn thờ)
- **Ưu điểm:** Tốc độ suy luận đạt 300 - 500 token/giây với mô hình Llama 3.3 70B Versatile.
- **Cách lấy key:**
  1. Truy cập [Groq Cloud Console](https://console.groq.com/).
  2. Đăng nhập bằng GitHub hoặc Google.
  3. Vào mục **API Keys** $\rightarrow$ Tạo mới và copy key (bắt đầu bằng `gsk_...`).

### 3. DeepSeek API (Nếu muốn trả phí siêu rẻ)
- **Ưu điểm:** Mô hình DeepSeek V3/R1 dịch tiểu thuyết xuất sắc với giá thành cực rẻ (~0.14$ / 1 triệu token).
- **Cách lấy key:** Đăng ký tài khoản tại [DeepSeek Platform](https://platform.deepseek.com/) $\rightarrow$ Nạp 1-2$ $\rightarrow$ Tạo API key.

---

## 2.4. Cấu Hình Biến Môi Trường (`.env`)

Bạn có thể cấu hình API key trực tiếp trên Giao diện Web (mục **Cài Đặt**) hoặc tạo file `.env` ở thư mục gốc:

```env
# Cổng chạy ứng dụng
HOST=0.0.0.0
PORT=8000

# Khóa bí mật cho session
SECRET_KEY=tooldich-super-secret-key-2026

# Cấu hình danh sách API Key Gemini (phân cách bằng dấu phẩy)
GEMINI_API_KEYS=AIzaSyA_key1...,AIzaSyB_key2...,AIzaSyC_key3...

# Cấu hình Groq API Key
GROQ_API_KEYS=gsk_your_groq_key_here...

# Cấu hình DeepSeek API
DEEPSEEK_API_KEY=sk-your-deepseek-key...

# Cấu hình Provider mặc định ('gemini', 'groq', 'deepseek', 'ollama')
ACTIVE_PROVIDER=gemini
ACTIVE_MODEL=gemini-2.5-flash
```

---

## 2.5. Vận Hành Nền Bằng Systemd Service (Chạy 24/7 trên Máy Chủ / VPS)

Tạo file dịch vụ tại `/etc/systemd/system/tooldich.service`:

```ini
[Unit]
Description=Tool Dich Novel Translation Service
After=network.target

[Service]
User=agnis
WorkingDirectory=/home/agnis/tool-dich
ExecStart=/home/agnis/tool-dich/.venv/bin/python main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Kích hoạt và khởi chạy:
```bash
sudo systemctl daemon-reload
sudo systemctl enable tooldich
sudo systemctl start tooldich
sudo systemctl status tooldich
```
Giờ đây, bạn có thể truy cập web từ bất kỳ thiết bị nào cùng mạng nội bộ hoặc qua IP Public nếu mở port 8000!
