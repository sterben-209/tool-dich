# 08. ĐẶC TẢ THIẾT KẾ UI/UX & HỆ THỐNG GIAO DIỆN CHUYÊN NGHIỆP (UI/UX DESIGN SPEC)

> **Mục tiêu:** Bản đặc tả toàn diện về trải nghiệm người dùng (UX), hệ thống thiết kế (Design System), bố cục chi tiết (Wireframes) và các vi tương tác (Micro-interactions). Tài liệu này được chuẩn hóa để lập trình viên, designer hoặc các công cụ AI thế hệ mới (**Google Stitch**, **Google AI Studio**, **v0.dev**, **Claude**) có thể đọc hiểu và dựng nên giao diện Web dịch truyện đỉnh cao nhất.

---

## 1. Triết Lý Thiết Kế (Design Philosophy)

Một ứng dụng dịch và đọc tiểu thuyết chuyên nghiệp phải giải quyết được 3 vấn đề cốt lõi của người dùng:
1. **Công Thái Học Đọc Sách (Reading Ergonomics):** Biên dịch viên và độc giả dành hàng giờ nhìn vào màn hình. Giao diện phải tuyệt đối giảm mỏi mắt, hỗ trợ chế độ *Dark Obsidian (OLED)*, *Warm Sepia (Giấy cổ)* và *Clean Slate*. Font chữ đọc tiểu thuyết chuẩn typography quốc tế (*Be Vietnam Pro* cho Sans, *Literata / Merriweather* cho Serif).
2. **Luồng Công Việc Không Gián Đoạn (Frictionless Workflow):** 
   - Đọc đối chiếu song song mượt mà với tính năng **Paragraph Lock & Sync Scroll**.
   - Bôi đen từ ở nguyên tác $\rightarrow$ Capsule Popover nổi ngay tại con trỏ chuột $\rightarrow$ Lưu vào Từ Điển (Glossary) trong 1 click mà không cần rời mắt khỏi trang đọc.
3. **Phản Hồi Trạng Thái Thời Gian Thực (Living Status):** Tiến trình dịch hàng loạt (Batch translation) phải có nhịp thở (pulse), hiển thị tốc độ từ/giây, trạng thái xoay tua Key Pool trực quan, không gây cảm giác ứng dụng bị treo.

---

## 2. Hệ Thống Thiết Kế (Design System & Tokens)

### 2.1. Bảng Màu (Color Palette)

Giao diện áp dụng phong cách **Dark Modern / Cyber-Library** hiện đại:

| Token Name | Hex Code | Ứng Dụng |
| :--- | :--- | :--- |
| `--bg-base` | `#0B0F19` | Nền sâu tối nhất của toàn ứng dụng (OLED Dark) |
| `--bg-surface` | `#111827` | Nền thẻ (Card), Container, Split-View pane |
| `--bg-elevated` | `#1F2937` | Header, Modal, Popover nổi, Dropdown |
| `--border-subtle` | `rgba(255, 255, 255, 0.08)` | Đường viền ngăn cách tinh tế, không gắt mắt |
| `--border-focus` | `#38BDF8` | Viền khi focus vào ô nhập hoặc trường đang dịch |
| `--accent-cyan` | `#38BDF8` | Màu chủ đạo (Primary Accent) - Năng động, công nghệ |
| `--accent-emerald` | `#10B981` | Trạng thái "Đã dịch", Hoàn thành, Key hoạt động tốt |
| `--accent-amber` | `#F59E0B` | Cảnh báo, Đang chờ, Key Cooldown |
| `--accent-rose` | `#F43F5E` | Lỗi API, Thao tác xóa, Rate limit 429 |
| `--text-primary` | `#F9FAFB` | Tiêu đề chính, Nội dung tiểu thuyết đang đọc |
| `--text-secondary`| `#9CA3AF` | Nhãn form, Chú thích, Thời gian, Metadata |
| `--text-dim` | `#6B7280` | Placeholder, số dòng, phím tắt keyboard hint |

### 2.2. Nghệ Thuật Chữ (Typography Scale)

- **Giao diện điều khiển (UI Controls):** `font-sans` (`Inter` hoặc `Be Vietnam Pro`, `system-ui`).
- **Khung đọc truyện (Reader Text Body):** Cho phép người dùng chuyển đổi 2 chế độ:
  - *Serif (Cổ điển):* `Literata`, `Merriweather`, `Newsreader` (tăng tính văn học, đọc không mỏi mắt).
  - *Sans (Hiện đại):* `Be Vietnam Pro`, `Plus Jakarta Sans`.
- **Thước đo khoảng cách đọc (Reading Metrics):**
  - Cỡ chữ: Mặc định `18px` (hỗ trợ slider chỉnh từ `14px` đến `26px`).
  - Chiều cao dòng (`line-height`): Mặc định `1.85` (chuẩn vàng cho sách chữ dài).
  - Khoảng cách đoạn (`paragraph spacing`): `1.2em` hoặc lùi đầu dòng `2em` (Text-indent).

### 2.3. Hiệu Ứng Bề Mặt (Elevation & Surfaces)
- **Glassmorphism:** `backdrop-filter: blur(16px)` với nền `rgba(17, 24, 39, 0.75)` cho Header và Floating Action Bar.
- **Card Glow:** Viền sáng chuyển màu khi hover: `box-shadow: 0 0 25px -5px rgba(56, 189, 248, 0.15)`.

---

## 3. Kiến Trúc Thông Tin & Các Màn Hình Chi Tiết (Sitemap & Wireframes)

```
SITEMAP:
├── 1. DASHBOARD & STUDIO WORKSPACE (Trang Chủ)
│   ├── Topbar: Logo, Key Health Badge, Theme Picker, Nav
│   ├── Drag & Drop Novel Ingestion Zone (Hỗ trợ TXT / PDF / Scan)
│   ├── Thẻ chọn nhanh thể loại & Ngôn ngữ nguồn (Xianxia, Urban, Light Novel, Fantasy)
│   └── Novel Bookshelf (Lưới các bộ truyện với tiến độ % & Nút hành động nhanh)
│
├── 2. THE DUAL SPLIT-VIEW TRANSLATION STUDIO (/reader)
│   ├── Studio Control Bar: Chọn chương, Next/Prev, Sync Scroll Toggle, Single/Batch Translate
│   ├── Cột Trái (Original Pane): Văn bản gốc, số đoạn, highlight từ khóa từ điển
│   ├── Cột Phải (Translation Pane): Tiêu đề dịch, Textarea tự động co giãn, Diff Tracker
│   ├── Floating Quick-Glossary Capsule (Bôi đen từ -> Hiện popup ghim vào từ điển)
│   └── WebSocket Live Stream HUD (Drawer trượt từ đáy màn hình hiển thị tiến độ thời gian thực)
│
├── 3. LOREBOOK & LIVING GLOSSARY MATRIX (/glossary)
│   ├── Selector chọn bộ truyện
│   ├── Bộ lọc danh mục (Nhân vật, Môn phái, Pháp bảo, Chiêu thức, Địa danh)
│   ├── Bảng đối chiếu song song: Từ gốc <-> Từ dịch <-> Ghi chú quan hệ
│   └── Modal thêm/sửa hàng loạt (Import/Export JSON, CSV)
│
└── 4. API KEY POOL & ENGINE CONTROL RADAR (/settings)
    ├── Multi-Key Health Tracker (Gemini, Groq, DeepSeek, Ollama)
    ├── Radar tình trạng Key (Active, Cooldown timer, Requests per Minute)
    ├── Bộ chuyển đổi Provider & Model (Gemini 2.5 Flash, Llama 3.3 70B, DeepSeek V3)
    └── 1-Click Connection Test cho từng Key
```

---

## 4. Chi Tiết Giao Diện Từng Màn Hình (Screen Specifications)

### 4.1. Màn Hình 1: Dashboard & Workspace
```
+-----------------------------------------------------------------------------------+
| 📚 Tool Dịch   [Trang Chủ]  [Trình Đọc]  [Từ Điển]  [Cài Đặt]     ● 5 Keys Hoạt Động |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  |                           KÉO THẢ TRUYỆN VÀO ĐÂY                            |  |
|  |           [Biểu tượng đám mây] Hỗ trợ .TXT, .PDF, Ảnh Scan (đến 100MB)       |  |
|  |                                                                             |  |
|  |  Tên truyện: [__________]  Tác giả: [__________]  Ngôn ngữ: [Trung/Nhật/Anh]|  |
|  |  Thể loại: (x) Tiên Hiệp    ( ) Đô Thị    ( ) Tây Phương    ( ) Light Novel |  |
|  |                                                [ Nạp & Bóc Tách Chương ➔ ] |  |
|  +-----------------------------------------------------------------------------+  |
|                                                                                   |
|  TỦ SÁCH CỦA BẠN (3 Bộ truyện)                                     [🔄 Làm mới]   |
|  +-----------------------+ +-----------------------+ +-----------------------+    |
|  | [Tiên Hiệp] [Trung]   | | [Võng Du] [Trung]     | | [Light Novel] [Nhật]  |    |
|  | Phàm Nhân Tu Tiên     | | Toàn Chức Cao Thủ     | | Chuyển Sinh Slime     |    |
|  | Tiến độ: 850/2400 chap| | Tiến độ: 1728/1728 ✓  | | Tiến độ: 45/120 chap  |    |
|  | [=======>     ] 35%   | | [================]100%| | [===>        ] 37%    |    |
|  | [Đọc & Dịch] [Từ điển]| | [Đọc & Sửa] [Từ điển] | | [Đọc & Dịch] [Từ điển]|    |
|  | [Tải EPUB]   [Xóa ✕]  | | [Tải EPUB]  [Xóa ✕]   | | [Tải EPUB]   [Xóa ✕]  |    |
|  +-----------------------+ +-----------------------+ +-----------------------+    |
+-----------------------------------------------------------------------------------+
```

### 4.2. Màn Hình 2: The "Golden" Split-View Studio (Màn hình quan trọng nhất)
```
+-----------------------------------------------------------------------------------+
| ◀ [Chương 12: Đột Phá Trúc Cơ ▼] ▶  | [✓ Đồng bộ cuộn] [Font Serif ▼] [Cỡ: 18px]  |
| Nút: [⚡ Dịch Chương Này]  [🚀 Dịch Hàng Loạt (Batch)]  [💾 Lưu Bản Dịch (Ctrl+S)]   |
+-----------------------------------------+-----------------------------------------+
| 📜 VĂN BẢN NGUYÊN TÁC (TRUNG VĂN)       | 🇻🇳 BẢN DỊCH TIẾNG VIỆT (TỰ NHIÊN)       |
+-----------------------------------------+-----------------------------------------+
| [Đoạn 1]                                | Tiêu đề: [Chương 12: Đột Phá Trúc Cơ   ]|
| 韩立盘膝坐在石床上，深吸了一口气。      |                                         |
| 此时他体内的灵力已经积蓄到了极致...     | Hàn Lập ngồi xếp bằng trên giường đá,    |
|                                         | hít sâu một hơi. Lúc này linh lực       |
| [Đoạn 2]                                | bên trong cơ thể hắn đã tích tụ tới cực |
| 他伸手从怀中掏出那枚晶莹剔透的筑基丹，  | hạn...                                  |
| 毫不犹豫地吞入腹中。                    |                                         |
|                                         | Hắn vươn tay móc từ trong ngực ra một   |
|   +-------------------------------+     | viên Trúc Cơ Đan óng ánh long lanh,     |
|   | ✨ [筑基丹] -> [Trúc Cơ Đan]  |     | không chút do dự nuốt thẳng vào bụng.   |
|   | [Pháp bảo/Đan dược] [Lưu ↵]   |     |                                         |
|   +-------------------------------+     | Luồng dược lực bùng nổ, quét sạch mọi   |
|                                         | kinh mạch...                            |
|                                         |                                         |
+-----------------------------------------+-----------------------------------------+
| HUD TIẾN ĐỘ BATCH: Đang dịch 12/50 | Tốc độ: 1.2k từ/phút | Model: Gemini 2.5 Flash|
+-----------------------------------------------------------------------------------+
```

---

## 5. Các Vi Tương Tác & Trải Nghiệm Người Dùng (Micro-Interactions)

1. **Floating Quick-Glossary Action:**
   - Khi người dùng dùng chuột bôi đen bất kỳ từ nào (ví dụ: `青竹蜂云剑`):
   - Một **Capsule nhỏ với hiệu ứng Glassmorphism** lập tức xuất hiện ngay cạnh con trỏ chuột kèm icon lấp lánh `✨`.
   - Bấm vào capsule $\rightarrow$ Mở ô nhập nhanh: Điền nghĩa tiếng Việt (ví dụ: `Thanh Trúc Phong Vân Kiếm`) $\rightarrow$ Bấm `Enter` là lưu thẳng vào Database. Toàn bộ các câu có chứa từ này ở cả 2 cột lập tức được highlight đổi màu đồng bộ!
2. **Synchronized Paragraph Lock:**
   - Khi người dùng cuộn cột nguyên tác bên trái, cột tiếng Việt bên phải tự động cuộn tương ứng theo tỷ lệ phần trăm phân đoạn để mắt người đọc không bị lệch hàng.
   - Có nút chuyển đổi bật/tắt (Toggle `Lock Scroll`) khi muốn xem độc lập.
3. **Phím Tắt Chuyên Nghiệp Dành Cho Dịch Giả (Keyboard Shortcuts):**
   - `J` / `K` hoặc `Ctrl + ◄` / `Ctrl + ►`: Chuyển Chương trước / Chương sau.
   - `Ctrl + S`: Lưu ngay bản dịch chương hiện tại.
   - `Ctrl + D`: Kích hoạt dịch AI cho chương đang mở.
   - `Ctrl + F`: Tìm kiếm thuật ngữ trong chương.
   - `Esc`: Đóng toàn bộ Modal hoặc HUD đang mở.
4. **WebSocket Live Progress Shimmer:**
   - Trong quá trình dịch hàng loạt, mỗi chương đang dịch sẽ có hiệu ứng viền phát sáng dạng sóng xung điện (`pulse glow`), khi hoàn thành sẽ đổi sang màu ngọc lục bảo (`emerald`) kèm âm thanh thông báo nhẹ (tùy chọn bật/tắt).
