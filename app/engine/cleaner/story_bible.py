import re
import uuid
from collections import defaultdict
from typing import List, Dict, Optional, Tuple, Any
from app.core.logger import logger
from app.core.database import get_db_connection

# Danh sách stop words tiếng Anh & tiếng Việt thường bắt đầu bằng chữ hoa trong câu
STOP_WORDS = {
    'After', 'Before', 'Although', 'Because', 'However', 'Suddenly', 'Meanwhile', 
    'Chapter', 'Class', 'School', 'Student', 'Everyone', 'Someone', 'Nobody', 
    'Nothing', 'Everything', 'Whatever', 'Together', 'Fortunately', 'Finally', 
    'Instead', 'Therefore', 'Besides', 'Naturally', 'Honestly', 'Actually',
    'Perhaps', 'Probably', 'Maybe', 'Certainly', 'Indeed', 'Obviously',
    'Right', 'Well', 'Look', 'Listen', 'Wait', 'Hey', 'Oh', 'Ah', 'Yes', 'No',
    'Like', 'Just', 'Even', 'Still', 'Also', 'Then', 'Now', 'Here', 'There',
    'Please', 'Thank', 'Thanks', 'Sorry', 'Excuse', 'Hello', 'Good',
    'She', 'He', 'They', 'It', 'We', 'You', 'I', 'My', 'Our', 'Your', 'His', 'Her',
    'The', 'This', 'That', 'These', 'Those', 'What', 'Where', 'When', 'Why', 'How',
    'Sau', 'Trước', 'Tuy', 'Nhưng', 'Bởi', 'Vì', 'Đột', 'Bỗng', 'Lúc', 'Khi',
    'Chương', 'Lớp', 'Trường', 'Học', 'Tất', 'Mọi', 'Không', 'Có', 'Thế', 'Vậy',
    'Một', 'Hai', 'Ba', 'Nửa', 'Hắn', 'Nàng', 'Nhờ', 'Tại', 'Đa', 'Con', 'Khổ'
}

def is_proper_name(name: str) -> bool:
    """Kiểm tra xâu ký tự có phải là tên riêng hợp lệ (1-3 từ, mỗi từ viết hoa chữ đầu, không chứa stop words)"""
    words = name.strip().split()
    if not (1 <= len(words) <= 3):
        return False
    for w in words:
        if not (w and w[0].isupper() and w not in STOP_WORDS and len(w) > 1):
            return False
    return True


async def get_novel_characters(novel_id: str) -> List[Dict[str, Any]]:
    """Lấy danh sách hồ sơ nhân vật của bộ truyện từ database"""
    async with await get_db_connection() as conn:
        async with conn.execute(
            """
            SELECT id, novel_id, name, aliases, gender, role, pronoun_self, pronoun_other, notes, created_at
            FROM novel_characters
            WHERE novel_id = ?
            ORDER BY gender ASC, name ASC
            """,
            (novel_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def add_or_update_character(
    novel_id: str,
    name: str,
    gender: str = "unknown",
    aliases: str = "",
    role: str = "",
    pronoun_self: str = "tôi",
    pronoun_other: str = "cậu",
    notes: str = ""
) -> Dict[str, Any]:
    """Thêm hoặc cập nhật một nhân vật trong Story Bible"""
    char_id = f"char_{uuid.uuid4().hex[:8]}"
    clean_name = name.strip()
    clean_gender = gender.lower().strip() if gender else "unknown"
    if clean_gender not in ["female", "male", "other", "unknown"]:
        clean_gender = "unknown"

    async with await get_db_connection() as conn:
        # Kiểm tra xem nhân vật đã tồn tại chưa (theo name hoặc novel_id)
        async with conn.execute(
            "SELECT id FROM novel_characters WHERE novel_id = ? AND LOWER(name) = LOWER(?)",
            (novel_id, clean_name)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                char_id = row["id"]
                await conn.execute(
                    """
                    UPDATE novel_characters 
                    SET gender = ?, aliases = ?, role = ?, pronoun_self = ?, pronoun_other = ?, notes = ?
                    WHERE id = ?
                    """,
                    (clean_gender, aliases, role, pronoun_self, pronoun_other, notes, char_id)
                )
            else:
                await conn.execute(
                    """
                    INSERT INTO novel_characters (id, novel_id, name, aliases, gender, role, pronoun_self, pronoun_other, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (char_id, novel_id, clean_name, aliases, clean_gender, role, pronoun_self, pronoun_other, notes)
                )
        await conn.commit()

    return {
        "id": char_id,
        "novel_id": novel_id,
        "name": clean_name,
        "gender": clean_gender,
        "aliases": aliases,
        "role": role,
        "pronoun_self": pronoun_self,
        "pronoun_other": pronoun_other,
        "notes": notes
    }


async def delete_character(char_id: str) -> bool:
    """Xóa nhân vật khỏi Story Bible"""
    async with await get_db_connection() as conn:
        await conn.execute("DELETE FROM novel_characters WHERE id = ?", (char_id,))
        await conn.commit()
    return True


async def get_character_relations(novel_id: str) -> List[Dict[str, Any]]:
    """Lấy danh sách quan hệ nhân vật và ma trận xưng hô của bộ truyện"""
    async with await get_db_connection() as conn:
        async with conn.execute(
            """
            SELECT id, novel_id, char_a, char_b, relation_type, affinity_score,
                   pronoun_a_to_b, pronoun_b_to_a, context_note
            FROM character_relations
            WHERE novel_id = ?
            ORDER BY id ASC
            """,
            (novel_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def add_or_update_character_relation(
    novel_id: str,
    char_a: str,
    char_b: str,
    relation_type: str,
    pronoun_a_to_b: str = "",
    pronoun_b_to_a: str = "",
    context_note: str = ""
) -> Dict[str, Any]:
    """Thêm hoặc cập nhật một quan hệ xưng hô giữa hai nhân vật"""
    clean_a = char_a.strip()
    clean_b = char_b.strip()
    async with await get_db_connection() as conn:
        async with conn.execute(
            """
            SELECT id FROM character_relations
            WHERE novel_id = ? AND ((char_a = ? AND char_b = ?) OR (char_a = ? AND char_b = ?))
            """,
            (novel_id, clean_a, clean_b, clean_b, clean_a)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                rel_id = row["id"]
                await conn.execute(
                    """
                    UPDATE character_relations
                    SET relation_type = ?, pronoun_a_to_b = ?, pronoun_b_to_a = ?, context_note = ?
                    WHERE id = ?
                    """,
                    (relation_type, pronoun_a_to_b, pronoun_b_to_a, context_note, rel_id)
                )
            else:
                cursor_ins = await conn.execute(
                    """
                    INSERT INTO character_relations (novel_id, char_a, char_b, relation_type, pronoun_a_to_b, pronoun_b_to_a, context_note)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (novel_id, clean_a, clean_b, relation_type, pronoun_a_to_b, pronoun_b_to_a, context_note)
                )
                rel_id = cursor_ins.lastrowid
        await conn.commit()

    return {
        "id": rel_id,
        "novel_id": novel_id,
        "char_a": clean_a,
        "char_b": clean_b,
        "relation_type": relation_type,
        "pronoun_a_to_b": pronoun_a_to_b,
        "pronoun_b_to_a": pronoun_b_to_a,
        "context_note": context_note
    }


async def delete_character_relation(relation_id: int) -> bool:
    """Xóa một quan hệ nhân vật"""
    async with await get_db_connection() as conn:
        await conn.execute("DELETE FROM character_relations WHERE id = ?", (relation_id,))
        await conn.commit()
    return True


async def get_novel_context(novel_id: str) -> Dict[str, Any]:
    """Lấy thông tin ngữ cảnh tổng quan (Non-Spoil Dossier) của bộ truyện"""
    async with await get_db_connection() as conn:
        async with conn.execute(
            """
            SELECT id, title, author, source_lang, genre, description, world_setting, default_pronoun_pair
            FROM novels
            WHERE id = ?
            """,
            (novel_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return {}
            novel_info = dict(row)

    characters = await get_novel_characters(novel_id)
    relations = await get_character_relations(novel_id)
    novel_info["characters"] = characters
    novel_info["relations"] = relations
    novel_info["female_characters"] = [c["name"] for c in characters if c["gender"] == "female"]
    novel_info["male_characters"] = [c["name"] for c in characters if c["gender"] == "male"]
    return novel_info


async def update_novel_context(
    novel_id: str,
    genre: Optional[str] = None,
    world_setting: Optional[str] = None,
    default_pronoun_pair: Optional[str] = None
) -> None:
    """Cập nhật ngữ cảnh tổng quan của bộ truyện"""
    updates = []
    params = []
    if genre is not None:
        updates.append("genre = ?")
        params.append(genre)
    if world_setting is not None:
        updates.append("world_setting = ?")
        params.append(world_setting)
    if default_pronoun_pair is not None:
        updates.append("default_pronoun_pair = ?")
        params.append(default_pronoun_pair)

    if not updates:
        return

    params.append(novel_id)
    sql = f"UPDATE novels SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?"
    async with await get_db_connection() as conn:
        await conn.execute(sql, tuple(params))
        await conn.commit()


async def scan_and_enrich_story_bible(novel_id: str, sample_text: Optional[str] = None) -> Dict[str, Any]:
    """
    TỰ ĐỘNG BÓC TÁCH STORY BIBLE (HỒ SƠ TỰ THÂN):
    - Quét nội dung văn bản (hoặc 3 chương đầu tiên).
    - Tự động nhận diện danh sách nhân vật và suy luận giới tính (Nam / Nữ / Chưa rõ).
    - Phân tích thể loại và đề xuất cặp xưng hô phù hợp.
    - Hoạt động 100% độc lập, không phụ thuộc internet hay Fandom bên ngoài.
    """
    texts_to_analyze: List[str] = []

    if sample_text:
        texts_to_analyze.append(sample_text)
    else:
        async with await get_db_connection() as conn:
            # Lấy 3 chương đầu tiên làm mẫu trích xuất ngữ cảnh
            async with conn.execute(
                "SELECT original_text FROM chapters WHERE novel_id = ? ORDER BY chapter_index ASC LIMIT 5",
                (novel_id,)
            ) as cursor:
                rows = await cursor.fetchall()
                for r in rows:
                    if r["original_text"]:
                        texts_to_analyze.append(r["original_text"])

    if not texts_to_analyze:
        logger.warning(f"Không có nội dung để quét Story Bible cho truyện {novel_id}")
        return {"discovered_characters": [], "genre": "lightnovel", "pronoun_pair": "tôi - cậu"}

    full_sample = "\n\n".join(texts_to_analyze)

    # 1. Thu thập tên ứng viên nhân vật
    candidates = defaultdict(lambda: {
        'count': 0,
        'female_score': 0,
        'male_score': 0,
        'honorifics': set(),
        'aliases': set()
    })

    # a. Tìm kiếm qua hậu tố danh xưng tiếng Nhật (Romanized: X-san, X-kun...)
    for m in re.finditer(r'\b([A-Z][a-z]{2,15})-(san|kun|chan|sama|sensei|senpai)\b', full_sample):
        name, hon = m.group(1), m.group(2).lower()
        if name not in STOP_WORDS:
            candidates[name]['count'] += 1
            candidates[name]['honorifics'].add(hon)
            if hon in ['chan']:
                candidates[name]['female_score'] += 3
            elif hon in ['kun']:
                candidates[name]['male_score'] += 3

    # a2. Tìm kiếm tên tiếng Nhật nguyên bản + kính ngữ (綾小路くん, 堀北さん, 茶柱先生...)
    jp_hon_map = {
        'さん': 'san', 'くん': 'kun', 'ちゃん': 'chan',
        '先輩': 'senpai', '先生': 'sensei', '様': 'sama'
    }
    jp_stop_prefixes = {'お兄', 'お姉', 'お父', 'お母', 'みな', 'みんな', '誰', '皆', 'お嬢', 'ご主', 'お客'}
    for m in re.finditer(r'([\u4E00-\u9FFF\u30A0-\u30FF]{1,6})(さん|くん|ちゃん|先輩|先生|様)', full_sample):
        name, raw_hon = m.group(1), m.group(2)
        if name in jp_stop_prefixes or len(name) < 2:
            continue
        hon = jp_hon_map.get(raw_hon, raw_hon)
        candidates[name]['count'] += 1
        candidates[name]['honorifics'].add(hon)
        if hon == 'chan':
            candidates[name]['female_score'] += 3
        elif hon == 'kun':
            candidates[name]['male_score'] += 3

    # a3. Tìm kiếm tên & danh xưng tiếng Trung nguyên bản (林动师兄, 萧炎, 仙子...)
    zh_titles = [
        ('仙子', 'female'), ('师姐', 'female'), ('师妹', 'female'), ('小姐', 'female'), ('姑娘', 'female'),
        ('师兄', 'male'), ('师弟', 'male'), ('公子', 'male'), ('少爷', 'male'),
        ('前辈', 'unknown'), ('长老', 'male'), ('宗主', 'male'), ('掌门', 'male')
    ]
    for zt, zg in zh_titles:
        for m in re.finditer(rf'([\u4E00-\u9FFF]{{2,3}}){re.escape(zt)}', full_sample):
            name = m.group(1)
            candidates[name]['count'] += 2
            if zg == 'female':
                candidates[name]['female_score'] += 3
            elif zg == 'male':
                candidates[name]['male_score'] += 3

    # b. Tìm kiếm qua lời dẫn thoại trong tiếng Anh (said X, X said, replied X...)
    dialogue_patterns = [
        r'([A-Z][a-z]{2,15})\s+(?:said|replied|asked|added|whispered|murmured|laughed|sighed|nodded|smiled|frowned|glanced)',
        r'(?:said|replied|asked|added|whispered|murmured|laughed|sighed)\s+([A-Z][a-z]{2,15})'
    ]
    for p in dialogue_patterns:
        for m in re.finditer(p, full_sample):
            name = m.group(1)
            if name not in STOP_WORDS:
                candidates[name]['count'] += 1

    # c. Tìm kiếm qua tiếng Trung / Tiên hiệp (sư huynh, sư tỷ, sư muội, Senior Brother, Junior Sister...)
    cn_titles = [
        ('tiên tử', 'female'), ('sư muội', 'female'), ('tiểu thư', 'female'), ('sư tỷ', 'female'), ('đạo cô', 'female'),
        ('sư huynh', 'male'), ('sư đệ', 'male'), ('đại phu', 'male'), ('công tử', 'male'),
        ('chưởng môn', 'male'), ('tông chủ', 'male'), ('trưởng lão', 'male'), ('đạo huynh', 'male'),
        ('Junior Sister', 'female'), ('Senior Sister', 'female'), ('Martial Sister', 'female'), ('Fairy', 'female'),
        ('Senior Brother', 'male'), ('Junior Brother', 'male'), ('Martial Brother', 'male'), ('Elder', 'male'), ('Sect Leader', 'male'), ('Doctor', 'male')
    ]
    for title, g in cn_titles:
        # Sau tên: [Tên] [Title]
        for m in re.finditer(rf'([A-ZÀ-Ỹ][\w]+(?:\s+[A-ZÀ-Ỹ][\w]+){{0,2}})\s+{re.escape(title)}\b', full_sample):
            name = m.group(1).strip()
            if is_proper_name(name):
                candidates[name]['count'] += 2
                if g == 'female':
                    candidates[name]['female_score'] += 3
                else:
                    candidates[name]['male_score'] += 3
        # Trước tên: [Title] [Tên]
        for m in re.finditer(rf'\b{re.escape(title)}\s+([A-ZÀ-Ỹ][\w]+(?:\s+[A-ZÀ-Ỹ][\w]+){{0,2}})', full_sample):
            name = m.group(1).strip()
            if is_proper_name(name):
                candidates[name]['count'] += 2
                if g == 'female':
                    candidates[name]['female_score'] += 3
                else:
                    candidates[name]['male_score'] += 3

    # d. Tìm kiếm danh từ riêng viết hoa 2-3 từ (Proper Names) xuất hiện lặp lại
    for m in re.finditer(r'\b([A-ZÀ-Ỹ][\w]+(?:\s+[A-ZÀ-Ỹ][\w]+){1,2})\b', full_sample):
        name = m.group(1).strip()
        if is_proper_name(name):
            candidates[name]['count'] += 1

    # 2. Suy luận giới tính qua đại từ ngữ nghĩa lân cận (tiếng Anh & tiếng Việt)
    for name in list(candidates.keys()):
        # Chỉ xét các tên xuất hiện từ 2 lần trở lên
        if candidates[name]['count'] < 2:
            continue

        # Quét ngữ cảnh lân cận chứa tên để đếm đại từ (tránh nhảy qua một tên riêng khác)
        for m in re.finditer(rf'\b{re.escape(name)}\b(.{{1,160}}?)\b(she|her|he|his|him|hắn|chàng|nàng|huynh|muội)\b', full_sample, flags=re.IGNORECASE):
            intervening = m.group(1)
            words_in_between = [w for w in re.findall(r'\b[^\W\d_]+\b', intervening) if w and w[0].isupper() and w not in STOP_WORDS]
            if words_in_between:
                continue
            pron = m.group(2).lower()
            if pron in ['she', 'her', 'nàng', 'muội']:
                candidates[name]['female_score'] += 1
            elif pron in ['he', 'his', 'him', 'hắn', 'chàng', 'huynh']:
                candidates[name]['male_score'] += 1

    # 3. Phân tích thể loại và đề xuất cặp xưng hô chủ đạo
    lower_sample = full_sample.lower()
    detected_genre = "lightnovel"
    detected_pronoun_pair = "tôi - cậu"
    world_setting = ""

    if any(k in lower_sample for k in ['cultivator', 'qi', 'sect', 'dantian', 'linh khí', 'đan điền', 'tu tiên', 'tông môn', 'chưởng môn', 'sư huynh', 'sư đệ', 'sư muội', 'tiên tử', 'trúc cơ', 'kim đan']):
        detected_genre = "xianxia"
        detected_pronoun_pair = "huynh - muội"
        world_setting = "Bối cảnh thế giới Tu Tiên / Tiên Hiệp. Xưng hô tôn trọng thứ bậc: huynh - muội, ta - ngươi, đạo hữu, tiền bối."
    elif any(k in lower_sample for k in ['class d', 'student', 'school', 'points', 'homeroom', 'lớp học', 'học sinh', 'điểm số']):
        detected_genre = "modern_school"
        detected_pronoun_pair = "tôi - cậu"
        world_setting = "Bối cảnh học đường Nhật Bản hiện đại. Xưng hô bạn bè lịch sự cùng trang lứa: tôi - cậu, cậu - tớ. Tránh xưng 'anh' với nữ sinh."
    elif any(k in lower_sample for k in ['kingdom', 'magic', 'sword', 'emperor', 'dragon', 'guild', 'vương quốc', 'ma pháp', 'hiệp sĩ']):
        detected_genre = "western_fantasy"
        detected_pronoun_pair = "tôi - cô"
        world_setting = "Bối cảnh thần thoại / Tây huyễn phương Tây. Xưng hô trang trọng: tôi - ngài, tôi - cô, ngươi - ta."

    # 4. Lưu các nhân vật thỏa mãn điều kiện vào database
    discovered_list = []
    for name, data in candidates.items():
        if data['count'] >= 2:
            f = data['female_score']
            m = data['male_score']
            gender = 'female' if f > m else 'male' if m > f else 'unknown'
            hons = ', '.join(data['honorifics']) if data['honorifics'] else ""
            notes = f"Tần suất xuất hiện: {data['count']} lần. Hậu tố: {hons}" if hons else f"Tần suất: {data['count']} lần."
            
            # Đề xuất xưng hô thích ứng theo thể loại và giới tính
            if detected_genre == "xianxia":
                if gender == "female":
                    p_self = "muội"
                    p_other = "huynh"
                elif gender == "male":
                    p_self = "huynh"
                    p_other = "muội"
                else:
                    p_self = "ta"
                    p_other = "ngươi"
            elif detected_genre == "western_fantasy":
                if gender == "female":
                    p_self = "tôi"
                    p_other = "cô"
                elif gender == "male":
                    p_self = "tôi"
                    p_other = "anh"
                else:
                    p_self = "tôi"
                    p_other = "ngài"
            else:
                p_self = "tôi"
                p_other = "cậu"

            saved_char = await add_or_update_character(
                novel_id=novel_id,
                name=name,
                gender=gender,
                aliases="",
                role="Nhân vật",
                pronoun_self=p_self,
                pronoun_other=p_other,
                notes=notes
            )
            discovered_list.append(saved_char)

    # 5. Cập nhật thông tin bối cảnh vào novel
    await update_novel_context(
        novel_id=novel_id,
        genre=detected_genre,
        world_setting=world_setting,
        default_pronoun_pair=detected_pronoun_pair
    )

    logger.info(f"Đã hoàn thành phân tích Story Bible cho novel {novel_id}: phát hiện {len(discovered_list)} nhân vật, thể loại '{detected_genre}'.")
    return {
        "novel_id": novel_id,
        "genre": detected_genre,
        "pronoun_pair": detected_pronoun_pair,
        "world_setting": world_setting,
        "discovered_characters": discovered_list
    }


async def enrich_story_bible_with_llm(novel_id: str, max_chapters: int = 2) -> Dict[str, Any]:
    """
    Dùng AI LLM (bao gồm Free Mode) bóc tách sâu Nhân vật, Giới tính, Đại từ xưng hô
    và Thuật ngữ Từ Điển từ các chương đầu tiên (hỗ trợ cả Tiếng Nhật, Trung, Anh).
    Tự động fallback an toàn về Heuristic nếu không có LLM khả dụng.
    """
    import json
    from app.engine.router.llm_router import router as llm_router

    # Chạy heuristic nền trước
    base_res = await scan_and_enrich_story_bible(novel_id)

    ctx = await get_novel_context(novel_id)
    if not ctx:
        return base_res

    texts: List[str] = []
    async with await get_db_connection() as conn:
        async with conn.execute(
            "SELECT title, original_text FROM chapters WHERE novel_id = ? ORDER BY chapter_index ASC LIMIT ?",
            (novel_id, max_chapters)
        ) as cursor:
            for row in await cursor.fetchall():
                if row["original_text"]:
                    texts.append(f"[{row['title']}]\n{row['original_text'][:3000]}")

    if not texts:
        return base_res

    sample_blob = "\n\n".join(texts)[:5500]
    source_lang = ctx.get("source_lang", "ja")
    genre = ctx.get("genre", "lightnovel")

    sys_prompt = (
        "Bạn là chuyên gia phân tích văn học & biên tập tiểu thuyết đa ngôn ngữ (Nhật/Trung/Anh -> Việt).\n"
        "Hãy đọc trích đoạn truyện và trả về JSON thuần (KHÔNG markdown ```json, KHÔNG giải thích) theo cấu trúc:\n"
        '{"world_setting": "tóm tắt bối cảnh 1-2 câu tiếng Việt", '
        '"default_pronoun_pair": "tôi - cậu", '
        '"characters": [{"name": "Tên chuẩn (Latin/Hán Việt)", "aliases": "Tên gốc nếu có", "gender": "female|male|unknown", "role": "vai trò ngắn", "pronoun_self": "tôi", "pronoun_other": "cậu"}], '
        '"glossary": [{"original_term": "từ gốc", "translated_term": "từ dịch chuẩn tiếng Việt", "category": "character|location|skill|item"}]}'
    )
    user_prompt = f"Ngôn ngữ gốc: {source_lang} | Thể loại: {genre}\n\nTrích đoạn:\n{sample_blob}"

    ok, raw_resp, meta = await llm_router.translate(
        system_prompt=sys_prompt,
        user_content=user_prompt,
        temperature=0.1,
        run_post_editor=False,
        allow_google_fallback=False,
    )
    if not ok or not raw_resp:
        return base_res

    cleaned = raw_resp.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not m:
        return base_res

    try:
        data = json.loads(m.group(0))
    except Exception:
        return base_res

    if data.get("world_setting") or data.get("default_pronoun_pair"):
        await update_novel_context(
            novel_id=novel_id,
            world_setting=data.get("world_setting") or None,
            default_pronoun_pair=data.get("default_pronoun_pair") or None,
        )

    added_chars = []
    for ch in data.get("characters", [])[:20]:
        name = str(ch.get("name", "")).strip()
        if not name:
            continue
        saved = await add_or_update_character(
            novel_id=novel_id,
            name=name,
            gender=str(ch.get("gender", "unknown")),
            aliases=str(ch.get("aliases", "")),
            role=str(ch.get("role", "Nhân vật")),
            pronoun_self=str(ch.get("pronoun_self", "tôi")),
            pronoun_other=str(ch.get("pronoun_other", "cậu")),
            notes=f"AI Extracted ({meta.get('provider', 'llm')})",
        )
        added_chars.append(saved)

    added_glossary = 0
    glossary_items = data.get("glossary", [])[:30]
    if glossary_items:
        async with await get_db_connection() as conn:
            for item in glossary_items:
                orig = str(item.get("original_term", "")).strip()
                trans = str(item.get("translated_term", "")).strip()
                cat = str(item.get("category", "character")).strip() or "character"
                if not orig or not trans:
                    continue
                async with conn.execute(
                    "SELECT id FROM glossaries WHERE novel_id = ? AND LOWER(original_term) = LOWER(?)",
                    (novel_id, orig)
                ) as cur:
                    if not await cur.fetchone():
                        await conn.execute(
                            "INSERT INTO glossaries (id, novel_id, original_term, translated_term, category, notes) VALUES (?, ?, ?, ?, ?, ?)",
                            (f"glo_{uuid.uuid4().hex[:8]}", novel_id, orig, trans, cat, "AI Extracted")
                        )
                        added_glossary += 1
            await conn.commit()

    logger.info(f"[Story Bible AI] Đã làm giàu {len(added_chars)} nhân vật & {added_glossary} thuật ngữ cho {novel_id}.")
    return {
        "novel_id": novel_id,
        "ai_enriched": True,
        "provider": meta.get("provider"),
        "discovered_characters": added_chars or base_res.get("discovered_characters", []),
        "added_glossary": added_glossary,
    }
