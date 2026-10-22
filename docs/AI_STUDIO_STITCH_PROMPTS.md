# BỘ PROMPT CHUẨN ĐỂ TẠO GIAO DIỆN BẰNG GOOGLE STITCH / GOOGLE AI STUDIO / V0

> **Hướng dẫn sử dụng:** Bạn chỉ cần sao chép (Copy) các đoạn Prompt dưới đây và dán (Paste) vào **Google Stitch**, **Google AI Studio** (chọn model Gemini 2.5 Pro / Flash), hoặc **v0.dev / Claude** để AI tự động sinh ra mã nguồn giao diện (HTML/Tailwind CSS hoặc React/Next.js) đẹp mắt và chuẩn chỉnh 100%.

---

## 🌟 PROMPT 0: MASTER SYSTEM PROMPT (DÁN VÀO SYSTEM INSTRUCTION CỦA AI STUDIO / STITCH)

```markdown
You are a World-Class Principal UI/UX Designer & Senior Frontend Architect specializing in literary workstations, modern reading ergonomics, and AI translation tools.

Design Aesthetic & Identity:
- Theme: "Cyber-Library Obsidian" — An ultra-clean, elegant dark palette tailored for readers and professional novel translators.
- Colors: Deep midnight background (#0B0F19), rich slate surfaces (#111827, #1F2937), electric cyan accent (#38BDF8), emerald success (#10B981), warm amber warning (#F59E0B), rose danger (#F43F5E).
- Typography: Long-form reading typography with high legibility. Support both Literary Serif (Merriweather/Literata) and Modern Clean Sans (Be Vietnam Pro/Inter). Line-height 1.85, paragraph spacing 1.2em.
- Surfaces: Glassmorphism headers (backdrop-blur-md, bg-opacity-80, subtle border-white/10), card hover glow effects, custom scrollbars.
- Micro-interactions: Paragraph-locked dual-pane scrolling, selection-based floating capsule for instant glossary capture, live WebSocket streaming progress indicators.
- Tech Stack: HTML5 / Modern ES6 / React / Tailwind CSS 3.4+ / Lucide Icons.
- Responsiveness: Flawless dual-pane split on Desktop, adaptive stacked layout on Mobile/Tablet.
```

---

## 🚀 PROMPT 1: TRÌNH ĐỌC & BIÊN TẬP ĐỐI CHIẾU SONG SONG (SPLIT-VIEW STUDIO)
*(Đây là màn hình cốt lõi và quan trọng nhất của toàn bộ hệ thống)*

```markdown
Design and build a state-of-the-art Dual Split-View Translation & Editing Studio for a web novel translation platform called "Tool Dịch".

Key Requirements & Layout:
1. Top Toolbar (Sticky Glassmorphic Header):
   - Left: Novel Title ("Phàm Nhân Tu Tiên"), Genre badge ("⚔️ Tiên Hiệp"), Chapter Selector dropdown ("Chương 12: Đột Phá Trúc Cơ"), Prev/Next chapter arrow buttons.
   - Middle: Reading controls (Typography toggle: Serif vs Sans, Font size slider: 14px to 26px, Synchronized Scroll toggle switch with lock icon).
   - Right Action Buttons: "⚡ Dịch Chương Này" (Cyan glow button), "🚀 Dịch Hàng Loạt (Batch)" (Outlined accent button), "💾 Lưu Bản Dịch" (Emerald green button, hotkey hint Ctrl+S).

2. Dual Split-View Content Area (Full height viewport minus header):
   - Left Column (Original Text):
     * Header bar: "📜 Văn Bản Nguyên Tác (Trung Văn)" with copy button and word count badge.
     * Content: Numbered paragraphs with high readability. Any word matching the novel's glossary is highlighted with a subtle cyan underline.
     * Interactive Feature: When user highlights any text with the cursor, a floating Glassmorphism capsule popover appears right at the mouse position with text: "✨ Ghim Vào Từ Điển" -> clicking it opens a mini popover to enter the Vietnamese translation and category (Nhân vật, Pháp bảo, Môn phái).
   - Right Column (Vietnamese Translation - Live Editor):
     * Header bar: "🇻🇳 Bản Dịch Tiếng Việt (Tự Nhiên)" with editable chapter title input.
     * Content: Rich auto-expanding textarea or contentEditable view formatted like a published book. Clean line-height 1.85, subtle paragraph indents. Changes are auto-saved or marked with an "Unsaved edits" dot.

3. Live WebSocket Batch Progress Drawer (Bottom HUD):
   - A collapsible floating bottom bar that pulses when batch translating:
   - Displays: Current chapter progress (e.g. "Đang dịch: Chương 15/50"), Animated progress bar with gradient shimmer, speed counter ("1,250 từ/phút"), Active AI Model badge ("Gemini 2.5 Flash - Key #2"), and a button to view real-time log drawer.

Style with Tailwind CSS, dark obsidian theme, smooth transitions, Lucide icons, and accessible focus states.
```

---

## 📚 PROMPT 2: TRANG CHỦ & TỦ SÁCH THÔNG MINH (DASHBOARD & INGESTION)

```markdown
Design an inspiring, modern Dashboard and Novel Bookshelf page for the AI Novel Translation platform "Tool Dịch".

Key Features to Include:
1. Navigation Bar:
   - Logo: "📚 Tool Dịch" with glowing cyber-cyan gradient text.
   - Links: Trang Chủ (Active), Trình Đọc, Từ Điển (Glossary), Cài Đặt (API Keys).
   - Status Indicator: A live badge showing "● 5 Keys Hoạt Động (Gemini Pool)" in emerald green.

2. Novel Ingestion Zone (Hero Section):
   - An intuitive Drag-and-Drop Dropzone with animated dashed border on hover.
   - Icon: Cloud upload with subtle floating animation.
   - Supported tags: TXT (Auto-detect GBK, Shift-JIS, UTF-8), PDF (Smart 2-column extraction), and Scan Image OCR.
   - Metadata quick-inputs below dropzone:
     * Novel Title (Auto-inferred from filename, editable).
     * Author Name.
     * Source Language selector: 🇨🇳 Tiếng Trung, 🇯🇵 Tiếng Nhật, 🇬🇧 Tiếng Anh.
     * Genre selector cards with visual icons:
       - ⚔️ Tiên Hiệp / Cổ Phong (Hán Việt chuẩn, xưng hô Sư đồ, Huynh đệ)
       - 🏙️ Đô Thị / Hiện Đại (Văn phong đời thường, Anh-Em, Tôi-Cậu)
       - 🏰 Tây Phương Huyền Huyễn (Quý tộc, Lãnh chúa, Ma pháp)
       - 🌸 Light Novel (Kính ngữ Nhật -san, -kun, -sama)
     * Primary CTA button: "🚀 Nạp Truyện & Phân Tách Chương Tự Động".

3. Novel Shelf Grid (Tủ Sách Của Bạn):
   - Section header with search bar and filter by genre.
   - Novel Cards Grid (3 cards per row on desktop):
     * Book cover placeholder or generated art with genre pill and source language flag.
     * Title, Author, Total chapters count.
     * Dual Progress Bar: Shows completed chapters / total chapters (e.g., "850/2400 chương - 35%").
     * Action Buttons Bar on card hover:
       - [Đọc & Biên Tập] (Primary Cyan)
       - [Từ Điển] (Secondary Slate)
       - [Xuất EPUB] (Success Emerald with Kindle icon)
       - [Xóa] (Ghost Red)

Build with Tailwind CSS, clean dark theme (#0B0F19), glassmorphic cards, and responsive grid.
```

---

## 📖 PROMPT 3: BẢNG QUẢN LÝ TỪ ĐIỂN THỰC THỂ (LIVING GLOSSARY MATRIX)

```markdown
Design a dedicated Glossary & Lorebook Management interface for the web application "Tool Dịch".

Purpose:
Translators need to manage hundreds of character names, martial art skills, sects, and terms to ensure AI maintains 100% naming consistency across 2,000+ chapters.

Key Interface Elements:
1. Header Bar:
   - Novel Selector Dropdown with search.
   - Search input for terms (searches both original term and Vietnamese translation).
   - Category Filter Pills: [Tất cả] [👤 Nhân vật] [📍 Địa danh] [⚔️ Pháp bảo / Chiêu thức] [🏛️ Môn phái] [🏷️ Danh xưng].
   - Action Button: "+ Thêm Thuật Ngữ Mới" and "📥 Import / Export (JSON/CSV)".

2. Interactive Data Table:
   - Clean, high-density table designed for fast editing:
     * Column 1: Nguyên Tác (Original Term, e.g., "叶修", "诛仙剑", "云岚宗").
     * Column 2: Bản Dịch Chuẩn (Translated Term, e.g., "Diệp Tu", "Tru Tiên Kiếm", "Vân Lam Tông").
     * Column 3: Phân Loại (Category badge with color coding: Characters in Blue, Skills in Purple, Sects in Amber, Locations in Green).
     * Column 4: Ghi Chú Ngữ Cảnh (Notes, e.g., "Nam chính, cựu đội trưởng Gia Thế, xưng hô Tôi-Cậu").
     * Column 5: Tần Suất Xuất Hiện (Occurrence count across novel chapters).
     * Column 6: Actions (Quick Inline Edit, Delete with confirm).

3. "Add Term" Modal Dialog:
   - Elegant modal with smooth entrance backdrop blur.
   - Fields: Original Word, Vietnamese Translation, Category dropdown, Context notes.
   - Instant live preview card showing how the prompt rule will look.

Style using Tailwind CSS, dark palette, clean table borders (`border-white/5`), responsive design.
```

---

## ⚙️ PROMPT 4: TRUNG TÂM QUẢN LÝ KEY POOL & MÔ HÌNH AI (SETTINGS RADAR)

```markdown
Design a high-tech API Key Pool & AI Provider Configuration dashboard for "Tool Dịch".

Core Concept:
The application allows users to provide multiple free API keys (e.g. 5 Gemini free tier keys) which are automatically rotated in a Round-Robin queue with 60s cooldown on Rate Limit (429), achieving infinite translation without quota exhaustion.

Components to Include:
1. Key Pool Health Monitor (Visual Cards):
   - Card 1: Google Gemini Pool
     * Status indicator: "5 Keys Hoạt Động | 0 Bị Cooldown".
     * RPM gauge: "60 Requests/phút sẵn sàng (Zero Cost)".
     * Textarea input: Multi-line / comma-separated input for pasting multiple Gemini API keys.
     * Helper link: "Lấy key miễn phí tại Google AI Studio ↗".
   - Card 2: Groq Cloud API Pool
     * High-speed backup indicator (Llama 3.3 70B - 300 token/s).
     * Key input field and test ping button.
   - Card 3: DeepSeek & Local Ollama
     * DeepSeek API Key & Local Ollama endpoint URL (`http://localhost:11434`).

2. Active Engine & Routing Selector:
   - Default Provider selector: Google Gemini (Primary) -> Fallback: Groq Cloud -> Fallback: DeepSeek.
   - Model dropdown: `gemini-2.5-flash` (Recommended), `gemini-2.0-flash`, `llama-3.3-70b-versatile`, `deepseek-chat`.
   - Temperature Slider (0.1 to 0.7, default 0.3 for consistent translation).

3. 1-Click Key Pool Health Check:
   - Button: "🔍 Kiểm Tra Kết Nối Toàn Bộ Keys".
   - Results display a visual list of keys with latency ping (e.g. "Key ...a1b2: 240ms ✓", "Key ...c3d4: 180ms ✓").

Use Tailwind CSS, cyber dark theme, glowing badges, clean toggle switches, and responsive layout.
```
