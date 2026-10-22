# 4. CẨM NANG TINH CHỈNH PROMPT & VĂN PHONG DỊCH (PROMPT ENGINEERING GUIDE)

Tài liệu này giải thích các nguyên tắc ngôn ngữ học và cấu trúc Prompt giúp hệ thống đạt chất lượng dịch tự nhiên như dịch giả người thật, khắc phục hoàn toàn nhược điểm "dịch convert" máy móc.

---

## 4.1. Cấu Trúc Tổng Thể Của Prompt Dịch

Mỗi lượt gửi yêu cầu dịch đến LLM được tổ chức gồm 4 khối thành phần:

```
[SYSTEM INSTRUCTION]
  ├── Vai trò: Dịch giả tiểu thuyết chuyên nghiệp có 15 năm kinh nghiệm
  ├── Thể loại chỉ định: (Tiên hiệp / Đô thị / Huyền huyễn / Light Novel)
  ├── Ma trận xưng hô (Pronoun Matrix)
  └── Bảng từ điển thực thể ghim sẵn (Enforced Glossary)

[CONTEXT MEMORY]
  ├── Tóm tắt 1-2 chương trước (Nhân vật đang ở đâu, trạng thái cảm xúc, sự kiện)
  └── Thiết lập bối cảnh hiện tại

[FEW-SHOT EXAMPLES]
  └── 1 cặp mẫu [Đoạn gốc -> Bản dịch mẫu chuẩn văn phong]

[CHAPTER INPUT]
  └── Tiêu đề & Nội dung chương cần dịch
```

---

## 4.2. Ma Trận Đại Từ Nhân Xưng (Pronoun Matrix) Theo Thể Loại

### 1. Thể Loại Tiên Hiệp / Kiếm Hiệp / Cổ Phong (Trung -> Việt)
- **Sư môn:**
  - Sư phụ $\leftrightarrow$ Đồ nhi / Đồ đệ.
  - Sư huynh / Sư tỷ $\leftrightarrow$ Sư đệ / Sư muội.
  - Chưởng môn, Trưởng lão $\leftrightarrow$ Đệ tử.
- **Thế hệ & Giới tu chân:**
  - Tiền bối $\leftrightarrow$ Vãn bối (khiêm tốn).
  - Đạo hữu $\leftrightarrow$ Đạo hữu (ngang hàng).
  - Lão quái, Lão phu, Lão hủ (người già tự xưng).
  - Bản tọa, Bổn quân (kẻ mạnh/chủ môn phái tự xưng).
  - Ta $\leftrightarrow$ Ngươi / Mi (chiến đấu, đối địch).
- **Hán Việt chuẩn:**
  - Cảnh giới: Luyện Khí, Trúc Cơ, Kim Đan, Nguyên Anh, Hóa Thần.
  - Pháp bảo, Công pháp: Giữ nguyên âm Hán Việt chuẩn, không dịch nghĩa nôm na (ví dụ: *Trảm Thiên Bạt Kiếm Thuật*, không dịch là *Kỹ năng rút kiếm chém trời*).

### 2. Thể Loại Đô Thị / Hiện Đại (Trung/Anh -> Việt)
- **Quan hệ bạn bè / Đồng nghiệp:**
  - Tôi $\leftrightarrow$ Cậu / Bạn / Cậu ấy.
  - Anh $\leftrightarrow$ Tôi / Cậu.
- **Quan hệ tình cảm:**
  - Anh $\leftrightarrow$ Em.
- **Gia đình:**
  - Bố / Mẹ $\leftrightarrow$ Con.
  - Chú, Bác, Cô, Dì.
- **Tuyệt đối tránh:** Lạm dụng từ Hán Việt cổ trong bối cảnh hiện đại (tránh dùng "tiêu thất", "hướng về phía trước cất bước", mà dùng "biến mất", "bước lên phía trước").

### 3. Thể Loại Tây Phương Huyền Huyễn / Light Novel (Anh/Nhật -> Việt)
- **Quý tộc & Hiệp sĩ:**
  - Ngài (My Lord / Your Grace) $\leftrightarrow$ Tôi.
  - Bệ hạ (Your Majesty), Điện hạ (Your Highness).
  - Kỵ sĩ, Ma pháp sư, Đại tế tư.
- **Light Novel Nhật Bản:**
  - Xử lý kính ngữ: `-san` $\rightarrow$ anh/chị/cậu, `-kun` $\rightarrow$ cậu/em, `-chan` $\rightarrow$ bé/bé con/cậu, `-sama` $\rightarrow$ đại nhân/ngài, `-sensei` $\rightarrow$ thầy/cô/bác sĩ.

---

## 4.3. Kỹ Thuật Tiêm Từ Điển Thực Thể (Dynamic Glossary Injection)

Để LLM không bị dịch nhầm tên riêng nhân vật hoặc mỗi chương dịch một kiểu:

```markdown
### QUY TẮC THUẬT NGỮ BẮT BUỘC (GLOSSARY RULES):
Dưới đây là bảng từ điển cố định cho bộ truyện này. Bạn BẮT BUỘC phải dùng đúng các thuật ngữ này trong bản dịch, KHÔNG ĐƯỢC tự ý sáng tạo hay dịch khác:
- "叶修" -> "Diệp Tu" (Nhân vật chính, nam)
- "苏沐橙" -> "Tô Mộc Tranh" (Nhân vật nữ, bạn thân)
- "一叶之秋" -> "Nhất Diệp Chi Thu" (Tên tài khoản Pháp Sư Chiến Đấu)
- "千机伞" -> "Ô Thiên Cơ" (Vũ khí bạc tự chế)
- "荣耀" -> "Vinh Quang" (Tên tựa game)
- "十区" -> "Khu 10" (Máy chủ mới)
```

---

## 4.4. Quy Trình Dịch 2 Pha (Two-Pass Translation)

Hệ thống cung cấp tùy chọn chế độ dịch nâng cao:
1. **Pass 1 (Drafting):** LLM dịch toàn bộ câu văn bám sát cấu trúc nghĩa của tác giả, đảm bảo không bỏ sót bất kỳ chi tiết hay ẩn ý nào.
2. **Pass 2 (Polishing):** Một lượt prompt ngắn gọn làm nhiệm vụ của một **Biên Tập Viên Văn Học**:
   - Gọt giũa các cấu trúc câu lặp từ ("không khỏi", "có chút", "thở dài một hơi").
   - Đảo trật tự từ cho đúng ngữ pháp tiếng Việt tự nhiên nhất.
   - Thêm nhịp điệu và độ giàu cảm xúc cho các phân cảnh miêu tả tâm lý hoặc hành động võ thuật.
