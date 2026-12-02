import re
import json
from typing import List, Dict, Optional, Any, Tuple
from app.core.logger import logger
from app.engine.cleaner.entity_annotator import annotate_text_sync
from app.engine.cleaner.literary_auditor import SafeVietnamesePostEditor, LiteraryQualityAuditor, LiteraryAuditReport

# ==============================================================================
# 1. BẢNG QUY CHUẨN TỪ MƯỢN HIỆN ĐẠI & BẪY DỊCH MÁY THÔ LỐ (SYSTEMIC LOANWORDS)
# ==============================================================================
LOANWORD_AND_IDIOM_RULES = [
    # Compa (tránh bị dịch thành la bàn toán học hay thước xoay)
    (r"\bkim\s+la\s+bàn\s+toán\s+học\b", "đầu kim compa"),
    (r"\bla\s+bàn\s+toán\s+học\b", "cây compa"),
    (r"\bthước\s+xoay\s+toán\s+học\b", "compa"),
    (r"\bthước\s+xoay\b", "compa"),
    (r"\bla\s+bàn\s+vẽ\b", "compa"),
    (r"\bđinh\s+bấm\s+và\s+la\s+bàn\b", "đinh bấm và đầu kim compa"),
    (r"\bla\s+bàn\s+và\s+đinh\s+bấm\b", "đầu kim compa và đinh bấm"),
    (r"\bkim\s+la\s+bàn\b(?=.*(?:đâm|châm|chích|vẽ|bàn\s+học|cặp\s+sách|hộp\s+bút))", "đầu kim compa"),
    (r"\b(cây|chiếc|dùng|lấy|cầm)\s+la\s+bàn\b(?=.*(?:vẽ|đâm|châm))", r"\1 compa"),

    # Hakase / Sotomura Hideo (Classroom of the Elite) - Biệt danh Tiến Sĩ / Giáo Sư (không phải bác sĩ y khoa)
    (r"\b(gọi\s+[^\.,\n]+?\s+là|biệt\s+danh\s+là|biệt\s+hiệu\s+là)\s+[\"“\x27]?Bác\s+sĩ[\"”\x27]?", r"\1 “Tiến Sĩ”"),
    (r"\b(?:Chào|Này|Này\s+này)\s+[Bb]ác\s+sĩ\b", "Này Tiến Sĩ"),
    (r"\bchào\s+bác\s+sĩ\b", "chào Tiến Sĩ"),
    (r"(?:^|(?<=[“\"\s]))[Bb]ác\s+sĩ,\s*(vui\s+lòng|ghi\s+lại|hãy|cậu|xếp\s+hạng|giúp)\b", r"Tiến Sĩ, \1"),
    (r"[\"“\x27][Bb]ác\s+sĩ[\"”\x27]\s*,\s*(vui\s+lòng|ghi\s+lại|hãy|cậu|xếp\s+hạng|giúp)\b", r"“Tiến Sĩ”, \1"),
    (r"\bBác\s+sĩ\s+lấy\s+máy\s+tính\s+bảng\b", "Tiến Sĩ lấy máy tính bảng"),
    (r"\b(với|nhóm|vai|phía\s+sau)\s+bác\s+sĩ\b", r"\1 Tiến Sĩ"),
    (r"\bở\s+phía\s+sau\s+bác\s+sĩ\b", "ở phía sau cậu, Tiến Sĩ"),
    (r"\b(hỏi|bảo|nhờ)\s+bác\s+sĩ\b", r"\1 Tiến Sĩ"),
    (r"\bÝ\s+(?:anh|cậu)\s+là\s+sao!\?\s*Bác\s+sĩ!", "Ý cậu là sao!? Tiến Sĩ!"),
    (r"\b[Bb]ác\s+sĩ\s+lắc\s+đầu\b", "Tiến Sĩ lắc đầu"),
    (r"\bở\s+cùng\s+nhóm(?:\s+du\s+lịch)?\s+với\s+bác\s+sĩ\b", "ở cùng nhóm với Tiến Sĩ"),
    (r"\bbác\s+sĩ\s+nói\s+cô\s+ấy\s+thực\s+sự\s+khác\s+thường\b", "tôi cũng thấy cô ấy quả thực rất khác người"),

    # Lỗi thế chỗ đại từ bạn bè (friend vs you) gây ra 'cậu của cậu'
    (r"\b(?:trở\s+thành|làm|coi\s+tôi\s+là|là)\s+cậu\s+của\s+cậu\b", "trở thành bạn của cậu"),
    (r"\bcậu\s+bé\s+này\s+là\s+cậu\s+của\s+cậu\s+à\b", "cậu bạn này là bạn của em à"),
    (r"\bcậu\s+của\s+cậu\b", "bạn của cậu"),
    (r"\bbạn\s+của\s+bạn\b", "bạn của cậu"),
    (r"\bkết\s+bạn\s+với\s+bạn\b", "kết bạn với cậu"),
    (r"\bngười\s+bạn\s+của\s+bạn\b", "người bạn của cậu"),

    # Sắc thái tâm lý thất vọng / ủ rũ / ngột ngạt thay cho 'chán nản' thô cứng
    (r"\b(?:đây\s+)?không\s+phải\s+(?:là\s+)?lúc\s+để\s+chán\s+nản(?:\s+đâu)?\b", "đây không phải lúc để ủ rũ đâu"),
    (r"\bkhông\s+phải\s+lúc\s+để\s+chán\s+nản(?:\s+đâu)?\b", "không phải lúc để nản lòng"),
    (r"\bdù\s+có\s+chán\s+nản\s+đến\s+đâu\b", "dù có xuống tinh thần đến đâu"),
    (r"\bchán\s+nản\s+rút\s+lui\b", "ủ rũ rút lui"),
    (r"\btỏ\s+ra\s+chán\s+nản\b", "trông vô cùng ủ rũ"),
    (r"\bngười\s+chán\s+nản\s+rút\s+lui\b", "người ủ rũ rút lui"),
    (r"\bnhanh\s+chóng\s+chán\s+nản\s+và\s+đứng\s+dậy\b", "cảm thấy tẻ nhạt nên đứng dậy"),
    (r"\btâm\s+trạng\s+chán\s+nản\b", "tâm trạng ủ rũ"),
    (r"\bcảm\s+thấy\s+chán\s+nản\b", "cảm thấy ngán ngẩm"),
    (r"\bnghiến\s+chặt\s+răng\s+chán\s+nản\b", "nghiến chặt răng tức tối"),
    (r"\bnhân\s+viên\s+làm\s+công\s+ăn\s+lương\s+chán\s+nản\b", "nhân viên văn phòng uể oải"),
    (r"\bthật\s+là\s+chán\s+nản\b", "thật là nản lòng"),

    # Sửa lỗi lệch giới tính và tiền tố xưng hô thô cứng với nhân vật nữ (Horikita)
    (r"([“\"‘])\s*(?:cô\s+bạn|cậu)\s+Horikita\s*[\.,]", r"\1Horikita à,"),
    (r"([“\"‘])\s*(?:cô\s+bạn|cậu)\s+Horikita\b", r"\1Horikita"),
    (r"\b(?:cô\s+bạn|cậu)\s+(Horikita|Kushida|Sakura|Hasebe|Ibuki|Ichinose|Karuizawa)\b", r"\1"),
    (r"\bHorikita\s+(?:hiện\s+tại\s+)?là\s+một\s+chàng\s+trai\s+tốt\b", "Horikita là một cô gái tốt"),
    (r"\bMặc\s+dù\s+anh\s+ấy\s+là\s+phụ\s+nữ\b", "Mặc dù cô ấy là con gái"),
    (r"\bThật\s+tốt\s+khi\s+anh\s+ấy\s+là\s+một\s+người\s+lạc\s+hậu\b", "Thật tốt khi cô ấy lại là người mù mờ công nghệ"),

    # Khử bẫy dịch máy liên từ logic tiếng Nhật (〜から / 〜からだ -> "Bởi vì...")
    (r"([“\"‘])\s*Bởi\s+vì\s+tôi\s+không\s+(?:hề\s+)?có\s+hứng\s+thú(?:\s+gì)?\b", r"\1Tôi không có hứng thú"),
    (r"([“\"‘])\s*Bởi\s+vì\s+tôi\s+không\b", r"\1Tôi không"),
    (r"([“\"‘])\s*Bởi\s+vì\s+cậu\s+không\s+thể\b", r"\1Chính vì cậu không thể"),
    (r"([“\"‘])\s*Bởi\s+vì\b", r"\1Vì"),
    (r"\b(?:Đó\s+là\s+)?bởi\s+vì\s+tôi\s+không\s+có\s+hứng\s+thú\b", "chẳng qua tôi không có chút hứng thú nào"),
    (r"\bĐó\s+là\s+bởi\s+vì\b", "Chẳng qua là vì"),
    (r"\bđó\s+là\s+bởi\s+vì\b", "chẳng qua là vì"),
    (r"\bBởi\s+vì\s+tôi\s+bắt\s+đầu\s+cảm\s+thấy\b", "Bởi lẽ tôi bắt đầu cảm thấy"),
    (r"\bbởi\s+vì\s+đó\s+là\s+một\s+nơi\s+làm\s+việc\s+giản\s+dị\b", "chỉ vì cái mác môi trường làm việc thân thiện"),
    (r"\bbởi\s+vì\s+học\s+sinh\s+không\s+nói\s+một\s+lời\b", "bởi vì người bạn học đó chẳng hề mở miệng nói lấy một lời"),

    # Sửa lỗi rụng chữ Hán nguyên tác khiến Kushida (櫛田) bị dịch thành Den / Ta / Tadashi
    (r"\bvới\s+Tadashi\b", "với Kushida"),
    (r"\bNhưng\s+Ta\s+không\s+(?:mất|hề\s+mất)\b", "Nhưng Kushida không hề mất"),
    (r"\b(?:lời\s+mời|gọi|nói\s+chuyện)\s+của\s+Ta\b", lambda m: m.group(0).replace("Ta", "Kushida")),
    (r"\bTa\s+(?:nắm\s+lấy|bất\s+ngờ)\b", lambda m: m.group(0).replace("Ta", "Kushida")),
    (r"\bDen\b", "Kushida"),

    # Đồ dùng hàng ngày & từ mượn thông dụng
    (r"\bghế\s+dài\s+sô\s*pha\b", "ghế sofa"),
    (r"\bghế\s+bành\s+sô\s*pha\b", "ghế sofa"),
    (r"\bdải\s+thắt\s+cổ\s+áo\b", "cà vạt"),
    (r"\bdây\s+buộc\s+cổ\b(?=.*(?:áo|đồng\s+phục|thắt))", "cà vạt"),
    (r"\bcái\s+ban\s+công\s+ngoài\s+trời\b", "ban công"),
    (r"\bđiện\s+thoại\s+thông\s+minh\s+cầm\s+tay\b", "smartphone"),
    (r"\bbức\s+ảnh\s+tự\s+chụp\b", "ảnh selfie"),
]

# ==============================================================================
# 2. THÀNH NGỮ VĂN HỌC & DIỄN ĐẠT TỰ NHIÊN (SYSTEMIC IDIOMS)
# ==============================================================================
SYSTEMIC_IDIOM_RULES = [
    # 'thoughts are like an open book' -> lộ rõ mồn một trên mặt
    (r"Suy\s+nghĩ\s+của\s+([^\.,\n]+)\s+giống\s+như\s+một\s+cuốn\s+sách\s+mở", r"Suy nghĩ của \1 lộ rõ mồn một trên mặt"),
    (r"suy\s+nghĩ\s+của\s+([^\.,\n]+)\s+như\s+một\s+cuốn\s+sách\s+mở", r"suy nghĩ của \1 lộ rõ mồn một trên mặt"),
    (r"\bnhư\s+một\s+cuốn\s+sách\s+mở\b", "lộ rõ mồn một trên mặt"),
    (r"\bgiống\s+như\s+một\s+cuốn\s+sách\s+mở\b", "lộ rõ mồn một trên mặt"),

    # 'have a good relationship with' -> thân thiết với
    (r"\bcó\s+quan\s+hệ\s+tốt\s+với\b", "thân thiết với"),

    # 'her business was with ... rather than me' -> chuyện cô ấy cần là với ... chứ không phải tôi
    (r"\bcông\s+việc\s+của\s+([A-Za-zÀ-Ỹà-ỹ\s]+)\s+là\s+với\s+([A-Za-zÀ-Ỹà-ỹ\s\-]+)\s+chứ\s+không\s+phải\s+tôi\b", r"người \1 muốn tìm là \2 chứ không phải tôi"),
    (r"\bcông\s+việc\s+của\s+([A-Za-zÀ-Ỹà-ỹ\s]+)\s+là\s+với\s+([A-Za-zÀ-Ỹà-ỹ\s\-]+)\b", r"người \1 cần gặp là \2"),

    # 'throw me a bone' -> chừa cho tôi chút cơ hội / giúp tôi một tay
    (r"\bném\s+cho\s+tôi\s+một\s+cục\s+xương\b", "chừa cho tôi chút cơ hội"),
    (r"\bném\s+(?:cho\s+ai\s+đó|người\s+khác)\s+một\s+cục\s+xương\b", "chừa cho chút cơ hội"),

    # 'spelling trouble' -> báo hiệu rắc rối / đồng nghĩa với rắc rối
    (r"\bđánh\s+vần\s+rắc\s+rối\b", "báo hiệu rắc rối"),
    (r"\bđánh\s+vần\s+thảm\s+họa\b", "báo hiệu thảm họa"),

    # 'draw a blank' -> đầu óc trống rỗng / chẳng nghĩ ra được gì
    (r"\bvẽ\s+một\s+khoảng\s+trống\b", "đầu óc hoàn toàn trống rỗng"),

    # 'on the same page' -> có cùng suy nghĩ / đồng quan điểm
    (r"\bở\s+trên\s+cùng\s+một\s+trang\b", "có cùng suy nghĩ"),

    # 'give someone the cold shoulder' -> ngó lơ / tỏ ra lạnh nhạt
    (r"\bcho\s+[^\.,\n]+\s+bờ\s+vai\s+lạnh\b", "tỏ ra lạnh nhạt"),

    # 'throw me her contact info' -> chia sẻ cho tôi thông tin liên lạc
    (r"\bném\s+cho\s+tôi\s+(thông\s+tin[^\n\.,]+)", r"chia sẻ cho tôi \1"),
    (r"\bném\s+cho\s+tôi\s+một\s+(cái\s+nhìn|ánh\s+mắt)\b", r"liếc nhìn tôi bằng ánh mắt"),

    # 'couldn't help but feel / wonder' -> không khỏi cảm thấy / tự hỏi
    (r"\bkhông\s+thể\s+không\s+cảm\s+thấy\b", "không khỏi cảm thấy"),
    (r"\bkhông\s+thể\s+không\s+tự\s+hỏi\b", "không khỏi tự hỏi"),
    (r"\bkhông\s+thể\s+không\s+nghĩ\b", "không khỏi nghĩ"),

    # 'made a spectacle of himself' -> làm trò cười cho cả lớp / tự biến mình thành tâm điểm
    (r"\btạo\s+ra\s+một\s+cảnh\s+tượng\s+của\s+chính\s+mình\b", "làm trò cười cho cả lớp"),
    (r"\btự\s+biến\s+mình\s+thành\s+một\s+cảnh\s+tượng\b", "tự biến mình thành tâm điểm chú ý"),

    # 'leave me alone' -> để mặc tôi một mình / bỏ lại tôi một mình
    (r"\bđể\s+tôi\s+ở\s+lại\s+một\s+mình\b", "để mặc tôi một mình"),
    (r"\bđể\s+tôi\s+một\s+mình\b", "để mặc tôi một mình"),
    (r"\bở\s+lại\s+một\s+mình\s+với\s+cánh\s+tay\s+dang\s+rộng\b", "đứng trơ trọi một mình với cánh tay giơ lơ lửng"),

    # 'at the end of the day' -> xét cho cùng
    (r"\bvào\s+cuối\s+ngày,\s*chúng\s+ta\b", "xét cho cùng, chúng ta"),

    # Phrasing chương 2 & 3 tự nhiên hóa
    (r"\bgây\s+ấn\s+tượng\s+với\s+chính\s+mình\b", "tạo ấn tượng mạnh mẽ"),
    (r"\bđón\s+nhận\s+nỗi\s+đau\s+của\s+tôi\s+bằng\s+tiếng\s+cười\s+chế\s+nhạo\b", "đáp lại sự cay đắng của tôi bằng một tràng cười chế nhạo"),
    (r"\btại\s+sao\s+những\s+cô\s+gái\s+đó\s+phải\s+nhận\s+lời\s+đề\s+nghị\s+của\s+anh\b", "tại sao những cô gái đó lại đồng ý với cậu ấy"),
    (r"\bnhận\s+lời\s+đề\s+nghị\s+của\s+anh\b(?=.*(?:Hirata|bạn\s+cùng\s+lớp))", "đồng ý đi cùng cậu ấy"),
    (r"\bmắt\s+anh\s+ấy\s+chạm\s+mắt\s+tôi\b", "ánh mắt cậu ấy chạm phải ánh mắt tôi"),
    (r"\bAnh\s+ấy\s+hiểu\s+lời\s+kêu\s+gọi\s+của\s+tôi\b", "Cậu ấy đã hiểu được tín hiệu của tôi"),
    (r"\bngả\s+mũ\s+chào\s+(?:anh|cậu)\s+ấy\b", "thầm khâm phục cậu ấy"),
    (r"\bỜ\.\s*Horikita\s+đã\s+quá\s+quên\s+mất\b", "Horikita quả nhiên đã quên bẵng mất"),
    (r"\bđồ\s+dùng\s+từ\s+cửa\s+hàng\s+tiện\s+lợi\b", "đồ ăn từ cửa hàng tiện lợi"),
    (r"\bmột\s+người\s+đàn\s+ông\s+trẻ\s+tuổi\b", "một chàng trai trẻ"),
    (r"\bnhững\s+người\s+đàn\s+ông\s+trẻ\s+tuổi\b", "những chàng trai trẻ"),

    # Khử văn phong dịch thô máy móc phổ quát (Universal Anti-MT Phrasing)
    (r"\bý\s+kiến\s+trung\s+thực\s+của\s+(?:bạn|cậu)\b", "suy nghĩ thật lòng của cậu"),
    (r"\bLàm\s+người\s+là\s+không\s+bình\s+đẳng\b", "Đã là con người thì vốn dĩ bất bình đẳng"),
    (r"\blàm\s+người\s+là\s+không\s+bình\s+đẳng\b", "đã là con người thì vốn dĩ bất bình đẳng"),
    (r"\bBình\s+đẳng\s+không\s+tồn\s+tại\b", "Bình đẳng là điều không tồn tại"),
    (r"\bbình\s+đẳng\s+không\s+tồn\s+tại\b", "bình đẳng là điều không tồn tại"),
    (r"\btránh\s+mắt\s+đi\b", "lảng tránh ánh nhìn"),
    (r"\bthức\s+tỉnh\s+trong\s+vòng\b", "thức dậy trong vòng"),
    (r"\bban\s+hành\s+hình\s+phạt\s+bổ\s+sung\b", "tăng thêm hình phạt"),
    (r"\b(các|những)\s+sinh\s+viên\s+đứng\s+dậy\b", r"\1 học sinh đứng dậy"),
    (r"\bsinh\s+viên\s+lớp\s+([A-D0-9]+)\b", r"học sinh lớp \1"),

    # Bẫy dịch máy Light Novel & Action Scene Thô Lố
    (r"\bĐiều\s+này\s+thực\s+sự\s+nguy\s+hiểm\b", "Phen này nguy to rồi"),
    (r"\bđiều\s+này\s+thực\s+sự\s+nguy\s+hiểm\b", "phen này nguy to rồi"),
    (r"\bmuốn\s+cắt\s+cổ\s+mình\b", "muốn cào xé cuống họng"),
    (r"\bmuốn\s+cắt\s+cổ\s+bản\s+thân\b", "muốn cào xé cuống họng"),
    (r"\bđây\s+là\s+máu\s+của\s+tôi\s+hết\b", "hóa ra đống này toàn là máu của mình sao"),
    (r"\btoàn\s+bộ\s+là\s+máu\s+của\s+tôi\b", "toàn là máu của mình"),
    (r"\bnguồn\s+sống\s+đang\s+dâng\s+lên\s+trong\s+cổ\s+họng\b", "nguồn sinh mệnh đang dâng trào nơi cuống họng"),
    (r"\bnguồn\s+sống\s+trong\s+cổ\s+họng\b", "nguồn sinh mệnh nơi cuống họng"),
    (r"\btôi\s+ho\s+và\s+khạc\s+ra\s+nguồn\s+sống\b", "tôi sặc sụa nôn ra từng ngụm sinh mệnh"),
    (r"\bTôi\s+ho\s+và\s+khạc\s+ra\s+nguồn\s+sống\b", "Tôi sặc sụa nôn ra từng ngụm sinh mệnh"),
    (r"\bbụng\s+(?:bị\s+)?rách\s+rồi\s+à\b", "bụng bị toác ra rồi à"),
    (r"\bTôi\s+có\s+thể\s+dành\s+thời\s+gian\s+cho\s+tôi\s+không\b", "Cậu có thể dành cho tôi chút thời gian không"),
    (r"\btôi\s+có\s+thể\s+dành\s+thời\s+gian\s+cho\s+tôi\s+không\b", "cậu có thể dành cho tôi chút thời gian không"),
    (r"\bngười\s+ta\s+nói\s+rằng\s+nếu\s+một\s+phần\s+ba\s+lượng\s+máu\s+đó\s+tràn\s+ra\s+ngoài\s+có\s+thể\s+nguy\s+hiểm\b", "nghe nói nếu mất đi một phần ba lượng máu đó là nguy hiểm đến tính mạng"),
    (r"\bTôi\s+có\s+thể\s+nghe\s+thấy\b", "Tôi nghe thấy"),
    (r"\btôi\s+có\s+thể\s+nghe\s+thấy\b", "tôi nghe thấy"),
    (r"\bTôi\s+có\s+thể\s+nhìn\s+thấy\b", "Tôi nhìn thấy"),
    (r"\btôi\s+có\s+thể\s+nhìn\s+thấy\b", "tôi nhìn thấy"),
    (r"\bTôi\s+có\s+thể\s+cảm\s+thấy\b", "Tôi cảm nhận được"),
    (r"\btôi\s+có\s+thể\s+cảm\s+thấy\b", "tôi cảm nhận được"),
    (r"\bkhông\s+có\s+cách\s+nào\s+khác\s+ngoài\s+việc\b", "chẳng còn cách nào khác ngoài"),
    (r"\bkhông\s+có\s+cách\s+nào\s+khác\b", "chẳng còn cách nào khác"),
    (r"\bkhông\s+thể\s+giúp\s+được\s+gì\b", "chẳng thể làm gì hơn"),
    (r"\bĐiều\s+đó\s+không\s+thể\s+giúp\s+được\b", "Đành chịu thôi"),
    (r"\bđiều\s+đó\s+không\s+thể\s+giúp\s+được\b", "đành chịu thôi"),
    (r"\bThật\s+là\s+một\s+sự\s+cứu\s+rỗi\b", "Thật may quá"),
    (r"\bthật\s+là\s+một\s+sự\s+cứu\s+rỗi\b", "thật may quá"),
    (r"\blàm\s+cho\s+một\s+người\s+cảm\s+thấy\b", "khiến người ta cảm thấy"),
    (r"\bnhư\s+thể\s+đang\s+nói\s+rằng\b", "như muốn nói rằng"),
    (r"\bvới\s+một\s+nụ\s+cười\s+khổ\b", "nở nụ cười gượng"),
    (r"\bcười\s+khổ\b", "cười gượng"),
    (r"\bgật\s+đầu\s+một\s+cách\s+hài\s+lòng\b", "hài lòng gật đầu"),
    (r"\bnhún\s+vai\s+một\s+cách\s+bất\s+lực\b", "bất lực nhún vai"),
    (r"\blắc\s+đầu\s+một\s+cách\s+yếu\s+ớt\b", "uể oải lắc đầu"),
    (r"\bkhông\s+khỏi\s+rùng\s+mình\b", "bất giác rùng mình"),
    (r"\blưng\s+ướt\s+đẫm\s+mồ\s+hôi\s+lạnh\b", "sau lưng toát mồ hôi lạnh"),
    (r"\btrái\s+tim\s+đập\s+thình\s+thịch\b", "tim đập loạn nhịp"),
    (r"\bthở\s+phào\s+nhẹ\s+nhõm\b", "thở phào một hơi"),
    (r"\bthở\s+dài\s+một\s+hơi\b", "thở dài thườn thượt"),
    (r"\btầm\s+nhìn\s+dần\s+trở\s+nên\s+tối\s+sầm\b", "thị giác dần chìm vào bóng tối"),
    (r"\bý\s+thức\s+dần\s+trôi\s+xa\b", "ý thức dần trôi vào hư vô"),
    (r"\bkhóe\s+miệng\s+co\s+giật\b", "khóe môi giật giật"),
    (r"\bkhông\s+biết\s+phải\s+làm\s+sao\b", "chẳng biết phải làm sao"),

    # Bẫy dịch thành ngữ Ateji tiếng Nhật thô lố
    (r"\b[Cc]ả\s+thỏ\s+và\s+sừng\b", "Dù sao đi nữa"),
    (r"\bcuốn\s+[“\"']Nghiên\s+cứu\s+(?:về\s+)?học\s+thuật[”\"']\b", "tác phẩm 'Khuyến Học'"),
    (r"\b[''\"“]Nghiên\s+cứu\s+về\s+học\s+thuật[''\"”]\b", "tác phẩm 'Khuyến Học'"),
    (r"\bnhững\s+phương\s+tiện\s+đặc\s+biệt\b(?=.*(?:phụ\s+nữ|nữ\s+giới|chuyến\s+xe))", "các toa xe dành riêng cho phụ nữ"),
    (r"\bkeo\s+kiệt\s+với\s+thứ\s+tự\s+tên\s+gọi\b", "soi xét từng thứ tự họ tên"),

    # Thành ngữ tiếng Nhật & Tên Light Novel (助け船, 腰を落とす, Ayakoji)
    (r"\bAyakoji\b", "Ayanokouji"),
    (r"\b(?:gửi|đưa)\s+một\s+chiếc\s+tàu\s+cứu\s+hộ\b", "chìa tay giúp đỡ"),
    (r"\bchiếc\s+tàu\s+cứu\s+hộ\b", "sự trợ giúp giải vây"),
    (r"\btàu\s+cứu\s+hộ\b(?=.*(?:Horikita|Kushida|cố gắng|không thể|ra tay))", "sự giải vây"),
    (r"\blặng\s+lẽ\s+hạ\s+hông\s+xuống\b", "lặng lẽ ngồi phịch xuống"),
    (r"\bhạ\s+hông\s+xuống\b", "ngồi xuống"),

    # Bẫy dịch Tiên Hiệp / Cổ Phong Thô Lố
    (r"\bnhững\s+người\s+bạn\s+đạo\b", "các vị đạo hữu"),
    (r"\bngười\s+bạn\s+đạo\b", "đạo hữu"),
    (r"\btúi\s+chứa\s+đồ\b", "túi trữ vật"),
    (r"\bnhẫn\s+chứa\s+đồ\b", "nhẫn trữ vật"),
    (r"\bvũ\s+khí\s+ma\s+thuật\b", "pháp bảo"),
    (r"\bcấp\s+bậc\s+tu\s+luyện\b", "cảnh giới tu luyện"),
    (r"\bđá\s+ma\s+thuật\b", "linh thạch"),
    (r"\bcây\s+cỏ\s+linh\s+hồn\b", "linh thảo"),
    (r"\bđộng\s+vật\s+quái\s+dị\b", "yêu thú"),
    (r"\bsuy\s+nghĩ\s+tâm\s+linh\b", "thần thức"),
    (r"\bý\s+thức\s+tinh\s+thần\b", "thần thức"),
]

# ==============================================================================
# 3. BẢNG TINH CHỈNH TỪ ĐA NGHĨA THEO NGỮ CẢNH (POLYSEMY)
# ==============================================================================
POLYSEMY_RULES = [
    # Bẫy dịch trùng lặp 'position and status' -> 'vị thế và địa vị'
    (r"\bđịa\s+vị,\s*địa\s+vị\b", "vị thế và địa vị"),
    (r"\bđịa\s+vị\s+và\s+địa\s+vị\b", "vị thế và địa vị"),
    (r"\bkhác\s+biệt\s+về\s+địa\s+vị,\s*địa\s+vị\b", "khác biệt về vị thế và địa vị"),

    # 'position' trong học đường / tổ chức / xếp hạng
    (r"\bđịa\s+vị\s+của\s+lớp\s+([A-D\d]+)\b", r"thứ hạng của lớp \1"),
    (r"\bđịa\s+vị\s+lớp\s+([A-D\d]+)\b", r"thứ hạng lớp \1"),
    (r"\bđịa\s+vị\s+của\s+Lớp\s+([A-D\d]+)\b", r"thứ hạng của Lớp \1"),
    (r"\bđịa\s+vị\s+trong\s+cuộc\s+tranh\s+luận\b", "lập trường trong cuộc tranh luận"),
    (r"\bở\s+địa\s+vị\s+của\s+tôi\b", "ở vị trí của tôi"),
    (r"\bở\s+địa\s+vị\s+của\s+cậu\b", "ở vị trí của cậu"),
    (r"\bở\s+địa\s+vị\s+của\s+bạn\b", "ở vị trí của bạn"),

    # 'status'
    (r"\bđịa\s+vị\s+học\s+sinh\b", "thân phận học sinh"),
    (r"\bđịa\s+vị\s+điểm\s+số\b", "tình trạng điểm số"),
    (r"\bbảng\s+địa\s+vị\b", "bảng trạng thái"),
    (r"\bđịa\s+vị\s+sức\s+khỏe\b", "tình trạng sức khỏe"),

    # 'point' trong hệ thống điểm số
    (r"\bquan\s+điểm\s+cá\s+nhân\s+được\s+cấp\b", "điểm cá nhân được cấp"),
    (r"\bchỉ\s+điểm\s+hàng\s+tháng\b", "điểm hàng tháng"),
]

# ==============================================================================
# 4. KHO DANH TÁC VĂN HỌC & ĐIỂN TÍCH LỊCH SỬ KÈM CHÚ THÍCH TỰ ĐỘNG
# ==============================================================================
CLASSIC_LITERARY_WORKS = [
    {
        "patterns": [
            r"\bGakumon\s+no\s+Su(?:su)?me\b",
            r"\bAn\s+Encouragement\s+of\s+Learning\b",
            r"\btác\s+phẩm\s+Khuyến\s+[Hh]ọc\b"
        ],
        "title": "Khuyến Học",
        "annotation": "Tác phẩm kinh điển 'Khuyến Học' (Gakumon no Susume - 1872) của Fukuzawa Yukichi, nhà tư tưởng khai sáng vĩ đại của Nhật Bản thời Minh Trị. Tác phẩm mở đầu bằng tư tưởng bình đẳng nổi tiếng: 'Trời không tạo ra người đứng trên người, cũng không tạo ra người đứng dưới người.'"
    },
    {
        "patterns": [
            r"\bThe\s+Art\s+of\s+War\b",
            r"\bSun\s+Tzu'?s?\s+Art\s+of\s+War\b",
            r"\bBinh\s+[Pp]háp\s+Tôn\s+Tử\b"
        ],
        "title": "Binh Pháp Tôn Tử",
        "annotation": "Kiệt tác quân sự kinh điển thời Xuân Thu của Tôn Vũ, gồm 13 thiên triết lý sâu sắc về chiến lược, tâm lý và thế cục binh gia."
    },
    {
        "patterns": [
            r"\bCrime\s+and\s+Punishment\b",
            r"\bTội\s+[Áá]c\s+và\s+Trừng\s+[Pp]hạt\b"
        ],
        "title": "Tội Ác và Trừng Phạt",
        "annotation": "Đại kiệt tác văn học hiện thực tâm lý của Fyodor Dostoevsky (1866), khám phá sâu sắc về đạo đức, sự cắn rứt lương tâm và con đường cứu rỗi linh hồn."
    },
    {
        "patterns": [
            r"\bNo\s+Longer\s+Human\b",
            r"\bThất\s+[Ll]ạc\s+Cõi\s+[Nn]gười\b"
        ],
        "title": "Thất Lạc Cõi Người",
        "annotation": "Tác phẩm bán tự truyện nổi tiếng của Dazai Osamu (1948), khắc họa nỗi cô độc, sự lạc lõng và hoang mang hiện sinh của con người trước xã hội."
    },
    {
        "patterns": [
            r"\bThe\s+Metamorphosis\b",
            r"\bHóa\s+[Tt]hân\s+của\s+Kafka\b"
        ],
        "title": "Hóa Thân",
        "annotation": "Truyện vừa kinh điển của Franz Kafka (1915), kể về Gregor Samsa một sáng thức dậy thấy mình biến thành một con bọ khổng lồ, ẩn dụ cho sự tha hóa và cô độc tột cùng."
    },
    {
        "patterns": [
            r"\bDemian\b"
        ],
        "title": "Demian: Tuổi Trẻ Băn Khoăn",
        "annotation": "Tiểu thuyết tâm lý triết học của Hermann Hesse (1919), hành trình khám phá bản ngã, sự giao tranh giữa thiện - ác và ánh sáng nội tâm của tuổi trẻ."
    }
]

# ==============================================================================
# 5. DANH SÁCH NHÂN VẬT NỮ ĐỂ SỬA ĐẠI TỪ GIỚI TÍNH
# ==============================================================================
FEMALE_IDENTIFIERS = [
    "Horikita", "Suzune", "Kushida", "Kikyou", "Sakayanagi", "Arisu",
    "Karuizawa", "Kei", "Ichinose", "Honami", "Ibuki", "Mio",
    "Chabashira", "Sae", "Hasebe", "Haruka", "Satou", "Maya",
    "Sakura", "Airi", "Shinohara", "Satsuki", "Matsushita", "Chiaki",
    "Kamuro", "Masumi", "Hiyori", "Shiina", "Asahina", "Nazuna",
    "Kiryuuin", "Fuuka", "Nanase", "Tsubasa", "Amasawa", "Ichika"
]


def refiner_clean_loanwords_and_polysemy(text: str) -> str:
    """Sửa lỗi từ mượn và từ đa nghĩa cứng nhắc"""
    for pattern, replacement in LOANWORD_AND_IDIOM_RULES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    for pattern, replacement in SYSTEMIC_IDIOM_RULES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    for pattern, replacement in POLYSEMY_RULES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    return text


def refiner_fix_japanese_suffixes(text: str) -> str:
    """
    Chuẩn hóa danh xưng tiếng Nhật toàn diện, bảo toàn hậu tố và dấu luyến âm (~ / ～).
    Ví dụ: Horikitasan -> Horikita-san, Horikitasan~ -> Horikita-san~, Horikita - san ~ -> Horikita-san~
    """
    # Chuẩn hóa các loại wave dash unicode (〜 \u301c, ～ \uff5e) về dấu tilde chuẩn '~'
    text = re.sub(r'[\u301c\uff5e]', '~', text)

    pattern = r'\b([A-ZÀ-Ỹ][a-zà-ỹ]{1,})\s*[-–—]?\s*(san|kun|chan|sama|sensei|senpai|dono|kouhai)\b(?:\s*(~+))?'

    def replace_suffix(m):
        name = m.group(1)
        suf = m.group(2)
        tilde = m.group(3) or ""
        # Bỏ qua các từ tiếng Anh bình thường trùng đuôi
        if name.lower() in ["human", "organ", "urban", "main"]:
            return m.group(0)
        return f"{name}-{suf}{tilde}"

    text = re.sub(pattern, replace_suffix, text, flags=re.IGNORECASE)
    # Khử lỗi trùng lặp dấu gạch nối (--)
    text = re.sub(r'--+', '-', text)
    return text


def refiner_inject_annotations(text: str) -> str:
    """Nhận diện tác phẩm kinh điển và tự động đính kèm chú thích dịch giả chuẩn văn học"""
    for item in CLASSIC_LITERARY_WORKS:
        title = item["title"]
        annotation = item["annotation"]
        note_str = f"*{title}* [Chú thích: {annotation}]"
        
        for pattern in item["patterns"]:
            if f"[Chú thích:" in text and title in text:
                continue
            if re.search(pattern, text, flags=re.IGNORECASE):
                text = re.sub(pattern, note_str, text, count=1, flags=re.IGNORECASE)
                break

    return text


def refiner_fix_dialogue_pronoun_gender(
    text: str,
    female_names: Optional[List[str]] = None,
    pronoun_pair: Optional[str] = None
) -> str:
    """
    Sửa lỗi đại từ giới tính máy dịch ('you' bị dịch thành 'anh' khi nói với nhân vật nữ).
    Ví dụ: 'lần anh đâm tôi' -> 'lần cậu đâm tôi'
           'anh có chịu trách nhiệm' -> 'cậu có chịu trách nhiệm'
           'bởi vì trước đây anh đã từng đâm tôi' -> 'bởi vì trước đây cậu đã từng đâm tôi'
    Tự động mở rộng danh sách nhân vật nữ động từ Story Bible của bộ truyện.
    """
    target_females = set(FEMALE_IDENTIFIERS)
    if female_names:
        for fn in female_names:
            if fn and len(fn.strip()) > 1:
                target_females.add(fn.strip())

    text = re.sub(r'bởi\s+vì\s+trước\s+đây\s+anh\s+đã\s+từng\b', 'bởi vì trước đây cậu đã từng', text, flags=re.IGNORECASE)
    text = re.sub(r'\bAnh\s+đâm\s+tôi\b', 'Cậu đâm tôi', text)
    text = re.sub(r'\banh\s+đâm\s+tôi\b', 'cậu đâm tôi', text)
    text = re.sub(r'lần\s+anh\s+đâm\s+tôi\b', 'lần cậu đâm tôi', text, flags=re.IGNORECASE)
    text = re.sub(r'khi\s+anh\s+đâm\s+tôi\b', 'khi cậu đâm tôi', text, flags=re.IGNORECASE)
    text = re.sub(r'vết\s+sẹo\s+mà\s+anh\s+đã\s+để\s+lại\b', 'vết sẹo mà cậu đã để lại', text, flags=re.IGNORECASE)
    text = re.sub(r'Anh\s+có\s+chịu\s+trách\s+nhiệm\b', 'Cậu có chịu trách nhiệm', text)
    text = re.sub(r'anh\s+có\s+chịu\s+trách\s+nhiệm\b', 'cậu có chịu trách nhiệm', text)

    # Khử lỗi nhầm 'anh' trong đối thoại đời thường / học đường
    text = re.sub(r'\b(sợ\s+làm|sợ|làm|khiến|để)\s+anh\s+(tức\s+giận|giận|phật\s+ý|bực)\b', r'\1 cậu \2', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(?:nói|bảo|hỏi)\s+với\s+anh\b', 'nói với cậu', text, flags=re.IGNORECASE)
    text = re.sub(r'\b(?:trách|đổ\s+lỗi\s+cho)\s+anh\b', 'trách cậu', text, flags=re.IGNORECASE)

    for fname in target_females:
        text = re.sub(rf'\banh\s+{re.escape(fname)}\b', rf'{fname}', text, flags=re.IGNORECASE)
        text = re.sub(rf'\bAnh\s+{re.escape(fname)}\b', rf'{fname}', text)
        text = re.sub(rf'\bcậu\s+{re.escape(fname)}\b', rf'{fname}', text, flags=re.IGNORECASE)
        text = re.sub(rf'\bCậu\s+{re.escape(fname)}\b', rf'{fname}', text)
        text = re.sub(rf'\bcô\s+bạn\s+{re.escape(fname)}\b', rf'{fname}', text, flags=re.IGNORECASE)
        text = re.sub(rf'\bCô\s+bạn\s+{re.escape(fname)}\b', rf'{fname}', text)

    return text


def refiner_fix_narrative_female_pronouns(text: str, female_names: Optional[List[str]] = None) -> str:
    """
    Chuẩn hóa đại từ ngôi thứ ba trong lời kể khi ngữ cảnh đang đề cập tới nhân vật nữ.
    Tránh lỗi Google Translate dịch 'cô ấy' thành 'anh ấy', 'cậu Horikita', 'chàng trai tốt'.
    """
    target_females = set(FEMALE_IDENTIFIERS)
    if female_names:
        for fn in female_names:
            if fn and len(fn.strip()) > 1:
                target_females.add(fn.strip())

    for name in target_females:
        if name not in text:
            continue
        text = re.sub(rf"({re.escape(name)}[^.!?;\n]{{0,120}}?\btai\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        text = re.sub(rf"({re.escape(name)}[^.!?;\n]{{0,120}}?\b(?:nói\s+chuyện\s+với|thích|ghét|nhìn|nghe)\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]*[.!?][^.!?\n]*?\btai\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]*[.!?]\s*(?:Có\s+vẻ\s+như|Dường\s+như|Hình\s+như|Tôi\s+đoán|Có\s+lẽ|Thực\s+ra|Hay\s+đúng\s+hơn)?\s*)Anh\s+ấy\b", r"\1Cô ấy", text)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]*[.!?]\s*(?:Có\s+vẻ\s+như|Dường\s+như|Hình\s+như|Tôi\s+đoán|Có\s+lẽ|Thực\s+ra|Hay\s+đúng\s+hơn)?\s*)anh\s+ấy\b", r"\1cô ấy", text)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]*[.!?]\s*)Anh\s+ấy\b", r"\1Cô ấy", text)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]*[.!?]\s*)anh\s+ấy\b", r"\1cô ấy", text)
        text = re.sub(rf"\b(?:không\s+thích|chẳng\s+ưa)\s+anh\s+ấy(,\s*nhưng\s+(?:có\s+lẽ|biết\s+đâu)?\s*{re.escape(name)})\b", r"không thích cô ấy\1", text, flags=re.IGNORECASE)
        text = re.sub(rf"({re.escape(name)}\s+(?:hiện\s+tại\s+)?là\s+một\s+)chàng\s+trai\s+tốt\b", r"\1cô gái tốt", text, flags=re.IGNORECASE)
        # của anh ấy -> của cô ấy
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,150}}?\b(?:của|đồ dùng|sách|vở|đồ đạc|tư trang|túi xách|bàn tay|khuôn mặt|đôi mắt|nụ cười|sự hiện diện)\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        # mà anh ấy nhặt được / có được / chọn
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,150}}?\bmà\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        # Đôi mắt của Kushida... và anh ấy -> và cô ấy
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,150}}?\bvà\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        # mặc dù anh ấy có chút dè dặt / nghĩ rằng / không cần
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,150}}?\bmặc\s+dù\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,150}}?\brằng\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        # Horikita ... anh ấy (động từ)
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,150}}?\s+)anh\s+ấy(\s+(?:bước\s+đi|ngồi|nói|nhìn|dường\s+như|nhận\s+ra|không\s+quan\s+tâm|trả\s+lời|nghĩ|bắt\s+đầu|lại\s+nở|nở|đang|đã|sẽ|có\s+thể|vẫn|không\s+nghĩ|cần|biết|ra\s+hiệu|mỉm\s+cười))\b", r"\1cô ấy\2", text, flags=re.IGNORECASE)
        # Khi Kushida chú ý... anh ấy -> cô ấy
        text = re.sub(rf"((?:Khi|Lúc)\s+{re.escape(name)}[^.!?\n]{{0,100}}?,\s*)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        text = re.sub(rf"({re.escape(name)},\s*người[^.!?\n]{{0,100}}?,\s*)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        # đợi Kushida / Horikita -> đợi cô ấy
        text = re.sub(rf"({re.escape(name)}[^.!?\n]{{0,100}}?\b(?:đợi|chờ|mời|can thiệp vào|giúp|ở bên)\s+)anh\s+ấy\b", r"\1cô ấy", text, flags=re.IGNORECASE)
        # chấp nhận lời mời của Kushida
        text = re.sub(rf"\bAnh\s+ấy\s+cũng\s+đã\s+chấp\s+nhận\s+lời\s+mời\s+của\s+{re.escape(name)}\b", f"Cô ấy cũng đã chấp nhận lời mời của {name}", text, flags=re.IGNORECASE)
        text = re.sub(rf"\banh\s+ấy\s+cũng\s+đã\s+chấp\s+nhận\s+lời\s+mời\s+của\s+{re.escape(name)}\b", f"cô ấy cũng đã chấp nhận lời mời của {name}", text, flags=re.IGNORECASE)

    # Khử lỗi nhầm giới tính ngôi thứ ba theo ngữ cảnh cụ thể
    text = re.sub(r'\bTôi\s+đoán\s+cô\s+ấy\s+thấy\s+khó\s+chịu\s+khi\s+tôi\s+nói\s+chuyện\s+với\s+anh\s+ấy\b', 'Tôi đoán cô ấy thấy phiền khi tôi bắt chuyện với cô ấy', text)
    text = re.sub(r'(\bKushida[^.!?\n]*(?:[.!?][^.!?\n]*?)?)\banh\s+ấy(\s+(?:lại\s+)?nở\s+nụ\s+cười)\b', r'\1cô ấy\2', text)
    text = re.sub(r'([“\"‘][^\"”]*?)\bAnh\s+ấy\s+đã\s+quá\s+quen\s+với\s+việc\s+ở\s+một\s+mình\b', r'\1Cô ấy đã quá quen với việc ở một mình rồi', text)
    text = re.sub(r'(\bHorikita[^.!?\n]*?khiến\s+)anh\s+ấy(\s+ghét)\b', r'\1cô ấy\2', text)
    text = re.sub(r'\bAnh\s+ấy\s+liếc\s+nhìn\s+tôi\s+và\s+Kushida\b', 'Cô ấy liếc nhìn tôi và Kushida', text)
    text = re.sub(r'\bTôi\s+tưởng\s+anh\s+ấy\s+đang\s+nói\s+chuyện\s+một\s+mình,\s*nhưng\s+Horikita\b', 'Tôi tưởng cô ấy đang nói chuyện một mình, nhưng Horikita', text)

    return text


def refiner_harmonize_dialogue_pronouns(text: str, pronoun_pair: Optional[str] = "tôi - cậu") -> str:
    """
    Đồng bộ hóa đại từ nhân xưng trong hội thoại bạn bè cùng trang lứa.
    Chuyển đại từ 'bạn' cứng nhắc của máy dịch sang 'cậu' tự nhiên trong đối thoại.
    Bảo vệ nguyên vẹn các cụm danh từ mang nghĩa 'friend' như: kết bạn, người bạn, làm bạn, bạn bè...
    """
    noun_placeholders = [
        (r'\bkết\s+bạn\b', '___KET_BAN___'),
        (r'\bngười\s+bạn\b', '___NGUOI_BAN___'),
        (r'\bnhững\s+người\s+bạn\b', '___NHUNG_NGUOI_BAN___'),
        (r'\blàm\s+bạn\b', '___LAM_BAN___'),
        (r'\btình\s+bạn\b', '___TINH_BAN___'),
        (r'\bbạn\s+bè\b', '___BAN_BE___'),
        (r'\bbạn\s+học\b', '___BAN_HOC___'),
        (r'\bbạn\s+thân\b(?!\s+thiết)', '___BAN_THAN___'),
        (r'\bbạn\s+cùng\s+lớp\b', '___BAN_CUNG_LOP___'),
        (r'\bbạn\s+của\s+(?:bạn|cậu)\b', '___BAN_CUA_CAU___'),
        (r'\bcậu\s+của\s+cậu\b', '___BAN_CUA_CAU___'),
        (r'\bbạn\s+của\s+em\b', '___BAN_CUA_EM___'),
        (r'\bcô\s+bạn\b', '___CO_BAN___'),
        (r'\bcậu\s+bạn\b', '___CAU_BAN___'),
        (r'\bbạn\s+của\s+(?:tôi|mình)\b', '___BAN_CUA_TOI___'),
        (r'\bbạn\s+của\s+chúng\s+ta\b', '___BAN_CUA_CHUNG_TA___'),
        (r'\bbạn\s+gái\b', '___BAN_GAI___'),
        (r'\bbạn\s+trai\b', '___BAN_TRAI___'),
        (r'\bbạn\s+cũ\b', '___BAN_CU___'),
        (r'\bkết\s+thân\s+bạn\b', '___KET_THAN_BAN___')
    ]

    def convert_pronouns(d: str) -> str:
        # Bảo vệ các cụm danh từ
        for pattern, ph in noun_placeholders:
            d = re.sub(pattern, ph, d, flags=re.IGNORECASE)

        # Chuyển đổi đại từ xưng hô bạn -> cậu
        d = re.sub(r'\bhai\s+bạn\b', 'hai cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bcác\s+bạn\b', 'các cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bvới\s+bạn\b', 'với cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bcho\s+bạn\b', 'cho cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bcủa\s+bạn\b', 'của cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bhỏi\s+bạn\b', 'hỏi cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bgặp\s+bạn\b', 'gặp cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bgiúp\s+bạn\b', 'giúp cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bchờ\s+bạn\b', 'chờ cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bbảo\s+bạn\b', 'bảo cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bnhờ\s+bạn\b', 'nhờ cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bnhìn\s+bạn\b', 'nhìn cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bnghe\s+bạn\b', 'nghe cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bgặp\s+lại\s+bạn\b', 'gặp lại cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bthân\s+thiết\s+với\s+bạn\b', 'thân thiết với cậu', d, flags=re.IGNORECASE)
        d = re.sub(r'\bBạn\b', 'Cậu', d)
        d = re.sub(r'\bbạn\b', 'cậu', d)

        # Khôi phục các cụm danh từ
        for orig, ph in [
            ('kết bạn', '___KET_BAN___'),
            ('người bạn', '___NGUOI_BAN___'),
            ('những người bạn', '___NHUNG_NGUOI_BAN___'),
            ('làm bạn', '___LAM_BAN___'),
            ('tình bạn', '___TINH_BAN___'),
            ('bạn bè', '___BAN_BE___'),
            ('bạn học', '___BAN_HOC___'),
            ('bạn thân', '___BAN_THAN___'),
            ('bạn cùng lớp', '___BAN_CUNG_LOP___'),
            ('bạn của cậu', '___BAN_CUA_CAU___'),
            ('bạn của em', '___BAN_CUA_EM___'),
            ('cô bạn', '___CO_BAN___'),
            ('cậu bạn', '___CAU_BAN___'),
            ('bạn của tôi', '___BAN_CUA_TOI___'),
            ('bạn của chúng ta', '___BAN_CUA_CHUNG_TA___'),
            ('bạn gái', '___BAN_GAI___'),
            ('bạn trai', '___BAN_TRAI___'),
            ('bạn cũ', '___BAN_CU___'),
            ('kết thân bạn', '___KET_THAN_BAN___')
        ]:
            d = d.replace(ph, orig)
        return d

    # 1. Quét tất cả các đoạn thoại trong ngoặc kép
    text = re.sub(r'[“\"][^”\"\n]+[”\"]', lambda m: convert_pronouns(m.group(0)), text)

    # 2. Xử lý các câu thoại bị mất ngoặc kép mở trước lời dẫn thoại
    text = re.sub(r'([A-Za-zÀ-Ỹà-ỹ\s]+[,\.][”"’\']\s+[A-ZÀ-Ỹa-zà-ỹ\s\-]+ (?:nói|hỏi|đáp|tiếp tục|lên tiếng))', lambda m: convert_pronouns(m.group(0)), text)

    # 3. Đại từ xưng hô trong lời tự sự hướng về bạn bè
    text = re.sub(r'\b(tôi|mình)\s+sẽ\s+([^\.,\n]{1,30})\s+cùng\s+bạn\b', r'\1 sẽ \2 cùng cậu', text, flags=re.IGNORECASE)
    text = re.sub(r'\bngười\s+bạn\s+cùng\s+lớp\b', 'người bạn cùng lớp', text, flags=re.IGNORECASE)

    return text


def refiner_merge_orphan_dialogue_tags(text: str) -> str:
    """
    Ghép các lời dẫn thoại bị tách dòng đơn côi vào câu thoại liền trước.
    Ví dụ:
        Suy nghĩ của cậu lộ rõ mồn một trên mặt,”
        Horikita nói.
    ->  Suy nghĩ của cậu lộ rõ mồn một trên mặt,” Horikita nói.
    """
    paras = text.split("\n\n")
    merged = []
    i = 0
    tag_pattern = re.compile(
        r'^[A-ZÀ-Ỹa-zà-ỹ\s\-]+ (?:nói|hỏi|đáp|tiếp tục|lên tiếng|thì thầm|bình luận|cười|chêm vào|nhận xét|trả lời)[\.,]?',
        re.IGNORECASE
    )

    while i < len(paras):
        curr = paras[i].strip()
        if i + 1 < len(paras):
            nxt = paras[i + 1].strip()
            # Nếu dòng hiện tại kết thúc bằng dấu phẩy trong ngoặc kép và dòng sau là tag thoại ngắn
            if re.search(r'[,，][”"’\']\s*$', curr) and tag_pattern.match(nxt) and len(nxt) < 80:
                merged.append(f"{curr} {nxt}")
                i += 2
                continue
        merged.append(curr)
        i += 1

    return "\n\n".join(merged)


def apply_only_outside_quotes(text: str, fixes: List[Tuple[Any, str]]) -> str:
    """
    Áp dụng danh sách regex fixes CHỈ trên phần dẫn truyện (narration prose),
    bảo vệ 100% lời thoại bên trong dấu ngoặc kép / ngoặc thoại («...», “...”, 「...», 『...』, "...")
    để không làm biến dạng lời nói trực tiếp của nhân vật.
    """
    quote_pattern = r'(「[^」]*」|『[^』]*』|“[^”]*”|"[^"\n]*"|«[^»]*»)'
    parts = re.split(quote_pattern, text)
    processed_parts = []
    for part in parts:
        if not part:
            continue
        is_quote = (
            (part.startswith("「") and part.endswith("」")) or
            (part.startswith("『") and part.endswith("』")) or
            (part.startswith("“") and part.endswith("”")) or
            (part.startswith('"') and part.endswith('"')) or
            (part.startswith("«") and part.endswith("»"))
        )
        if is_quote:
            processed_parts.append(part)
        else:
            subbed = part
            for pat, repl in fixes:
                if isinstance(pat, str):
                    subbed = re.sub(pat, repl, subbed)
                else:
                    subbed = pat.sub(repl, subbed)
            processed_parts.append(subbed)
    return "".join(processed_parts)


def harmonize_narrative_pov(text: str, dominant_pov: Optional[str] = None) -> str:
    """
    Chuẩn hóa ngôi kể (Point of View), giải quyết triệt để lỗi loạn ngôi kể
    (lúc 'tôi', lúc 'anh ta' trong cùng một đoạn độc thoại nội tâm hoặc miêu tả thể xác).
    Nếu văn bản có dấu hiệu rõ ràng là ngôi kể thứ nhất ('tôi' hoặc 'mình' xuất hiện nhiều,
    hoặc đã được phát hiện dominant_pov='first_person' từ bản gốc),
    các câu miêu tả trạng thái sinh học / cảm giác của nhân vật chính bị máy dịch nhầm thành 'anh ta'
    sẽ được đồng bộ về ngôi thứ nhất.
    ĐẶC BIỆT: Áp dụng qua apply_only_outside_quotes để bảo vệ 100% lời thoại trong ngoặc kép.
    """
    first_person_count = len(re.findall(r'\b(?:tôi|mình|tớ)\b', text, flags=re.IGNORECASE))
    if dominant_pov != "first_person" and first_person_count < 3:
        return text

    pov_fixes = [
        (re.compile(r'\bAnh\s+cảm\s+thấy\s+mặt\s+đất\b'), 'Tôi cảm thấy mặt đất'),
        (re.compile(r'\banh\s+cảm\s+thấy\s+mặt\s+đất\b'), 'tôi cảm thấy mặt đất'),
        (re.compile(r'\bAnh\s+ta\s+ho\s+ra\b'), 'Tôi ho ra'),
        (re.compile(r'\banh\s+ta\s+ho\s+ra\b'), 'tôi ho ra'),
        (re.compile(r'\bAnh\s+ta\s+chảy\s+máu\b'), 'Máu chảy ra từ người tôi'),
        (re.compile(r'\banh\s+ta\s+chảy\s+máu\b'), 'máu chảy ra từ người tôi'),
        (re.compile(r'\bcơ\s+thể\s+gục\s+xuống\s+của\s+anh\s+ta\b'), 'cơ thể đang gục xuống của tôi'),
        (re.compile(r'\bcủa\s+anh\s+ta\s+ướt\s+sũng\b'), 'của tôi ướt sũng'),
        (re.compile(r'\bTrong\s+tầm\s+nhìn\s+mờ\s+ảo\s+của\s+anh\s+ta\b'), 'Trong tầm nhìn mờ ảo của tôi'),
        (re.compile(r'\bAnh\s+ta\s+nhận\s+ra\b'), 'Tôi nhận ra'),
        (re.compile(r'\banh\s+ta\s+nhận\s+ra\b'), 'tôi nhận ra'),
        (re.compile(r'\bAnh\s+ta\s+cố\s+gắng\b'), 'Tôi cố gắng'),
        (re.compile(r'\banh\s+ta\s+cố\s+gắng\b'), 'tôi cố gắng'),
        (re.compile(r'\bAnh\s+ta\s+không\s+thể\b'), 'Tôi không thể'),
        (re.compile(r'\banh\s+ta\s+không\s+thể\b'), 'tôi không thể'),
        (re.compile(r'\bTrong\s+đầu\s+anh\s+ta\b'), 'Trong đầu tôi'),
        (re.compile(r'\bSuy\s+nghĩ\s+của\s+anh\s+ta\b'), 'Suy nghĩ của tôi'),
        (re.compile(r'\bÁnh\s+mắt\s+của\s+anh\s+ta\b'), 'Ánh mắt của tôi'),
        (re.compile(r'\bBàn\s+tay\s+của\s+anh\s+ta\b'), 'Bàn tay tôi'),
        (re.compile(r'\bbàn\s+tay\s+của\s+anh\s+ta\b'), 'bàn tay tôi'),
        (re.compile(r'\bĐôi\s+chân\s+của\s+anh\s+ta\b'), 'Đôi chân tôi'),
        (re.compile(r'\bđôi\s+chân\s+của\s+anh\s+ta\b'), 'đôi chân tôi'),
        (re.compile(r'\bTrước\s+mắt\s+anh\s+ta\b'), 'Trước mắt tôi'),
        (re.compile(r'\btrước\s+mắt\s+anh\s+ta\b'), 'trước mắt tôi'),
    ]
    return apply_only_outside_quotes(text, pov_fixes)


def smooth_vietnamese_flow(text: str) -> str:
    """
    Làm mượt câu văn tiếng Việt, gọt giũa cấu trúc bị động và các cụm từ máy móc
    thường gặp trong Google Translate / MT.
    """
    flow_rules = [
        # Gọt bớt 'một cách...'
        (r'\bmột\s+cách\s+nhanh\s+chóng\b', 'nhanh chóng'),
        (r'\bmột\s+cách\s+chậm\s+rãi\b', 'chậm rãi'),
        (r'\bmột\s+cách\s+cẩn\s+thận\b', 'cẩn thận'),
        (r'\bmột\s+cách\s+lặng\s+lẽ\b', 'lặng lẽ'),
        (r'\bmột\s+cách\s+tự\s+nhiên\b', 'tự nhiên'),
        (r'\bmột\s+cách\s+đột\s+ngột\b', 'đột ngột'),
        (r'\bmột\s+cách\s+kỳ\s+lạ\b', 'kỳ lạ'),
        (r'\bmột\s+cách\s+khó\s+khăn\b', 'khó nhọc'),
        (r'\bmột\s+cách\s+dễ\s+dàng\b', 'dễ dàng'),
        (r'\bmột\s+cách\s+bất\s+lực\b', 'bất lực'),
        (r'\bmột\s+cách\s+bình\s+thản\b', 'thản nhiên'),
        (r'\bmột\s+cách\s+chua\s+chát\b', 'chua chát'),
        (r'\bmột\s+cách\s+mỉa\s+mai\b', 'mỉa mai'),

        # Gọt bớt 'được cho là / được coi là'
        (r'\bđược\s+cho\s+là\s+đã\b', 'nghe nói đã'),
        (r'\bđược\s+cho\s+là\b', 'vốn được xem là'),
        (r'\bđược\s+coi\s+là\b', 'được xem là'),

        # Chuẩn hóa chính tả, nói lắp tiếng Nhật & cụm từ Hán-Nhật gượng gạo
        (r'\bxiết\s+cổ\b', 'siết cổ'),
        (r'\bxiết\s+chặt\b', 'siết chặt'),
        (r'\bđang\s+xiết\b', 'đang siết'),
        (r'\bxiết\s+rồi\b', 'siết rồi'),
        (r'\bchế\s+độ\s+thực\s+lực\s+vi\s+tôn\b', 'chủ nghĩa thực lực'),
        (r'\bthực\s+lực\s+vi\s+tôn\b', 'thực lực là trên hết'),

        # Khử văn phong VietPhrase / Convert tiếng Trung thô cứng
        (r'\bbên\s+trong\s+nội\s+tâm\b', 'trong lòng'),
        (r'\btrong\s+lòng\s+nội\s+tâm\b', 'trong lòng'),
        (r'\btiến\s+hành\s+(công\s+kích|tấn\s+công|điều\s+tra|thảo\s+luận|trao\s+đổi|quan\s+sát|giải\s+thích|kiểm\s+tra)\b', r'\1'),
        (r'\bvô\s+pháp\s+(lý\s+giải|tin\s+nổi|chấp\s+nhận|cử\s+động|ngăn\s+cản)\b', r'không thể \1'),
        (r'\bvô\s+pháp\s+nào\b', 'không tài nào'),
        (r'\btại\s+dưới\s+tình\s+huống\s+(?:này|đó)\b', 'trong hoàn cảnh này'),
        (r'\bdưới\s+tình\s+huống\s+như\s+vậy\b', 'trong tình huống ấy'),
        (r'\bthân\s+thể\s+run\s+rẩy\s+một\s+cái\b', 'khẽ rùng mình'),
        (r'\bhướng\s+về\s+phía\s+([^\.,\n]+?)\s+nhìn\s+lại\b', r'ngoái nhìn về phía \1'),
        (r'\bmột\s+bộ\s+dáng\b', 'vẻ mặt'),
        (r'\bcảm\s+thấy\s+bản\s+thân\s+mình\b', 'cảm thấy mình'),

        # Khử bị động / calque tiếng Anh
        (r'\bđược\s+nhìn\s+thấy\s+bởi\b', 'lọt vào tầm mắt của'),
        (r'\bbị\s+ép\s+buộc\s+bởi\b', 'bị ép bởi'),
        (r'\bmột\s+cách\s+vô\s+thức\b', 'trong vô thức'),
        (r'\bmột\s+cách\s+nghiêm\s+túc\b', 'nghiêm túc'),
        (r'\bmột\s+cách\s+rõ\s+ràng\b', 'rõ ràng'),
        (r'\bmột\s+cách\s+dịu\s+dàng\b', 'dịu dàng'),

        # Tinh chỉnh khẩu khí và liên từ
        (r'\bvào\s+thời\s+điểm\s+này\b', 'lúc này'),
        (r'\bvào\s+thời\s+điểm\s+đó\b', 'lúc bấy giờ'),
        (r'\bngay\s+tại\s+thời\s+điểm\s+này\b', 'ngay lúc này'),
        (r'\bở\s+thời\s+điểm\s+hiện\s+tại\b', 'hiện tại'),
        (r'\btrên\s+thực\s+tế\b', 'thực ra'),
        (r'\bnhư\s+là\s+một\s+kết\s+quả\b', 'hậu quả là'),
        (r'\bcó\s+khả\s+năng\s+để\b', 'có thể'),
        (r'\bđối\s+với\s+tôi\b', 'với tôi'),
        (r'\bđối\s+với\s+cậu\b', 'với cậu'),
    ]
    for pattern, replacement in flow_rules:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    # Chuẩn hóa nói lắp đầu thoại: “Đ, Đang... -> “Đ-đang... / “D, dừng... -> “D-dừng...
    text = re.sub(
        r'([“"\'‘])\s*([A-ZÀ-Ỹ]),\s*([A-ZÀ-Ỹa-zà-ỹ])([a-zà-ỹ]+)',
        lambda m: f"{m.group(1)}{m.group(2)}-{m.group(3).lower()}{m.group(4)}"
        if m.group(2).lower() == m.group(3).lower()
        else m.group(0),
        text,
    )
    return text


def deduplicate_consecutive_words(text: str) -> str:
    """
    Khử triệt để từ đơn chức năng hoặc cụm 2-5 từ bị lặp cơ học liên tiếp
    (vd: 'phải phải' -> 'phải', 'đến tính mạng đến tính mạng' -> 'đến tính mạng'),
    nhưng giữ nguyên điệp từ văn học hợp lệ ('từng bước từng bước', 'mỗi ngày mỗi ngày').
    """
    word_pattern = r'\b(phải|là|đã|rất|những|các|sẽ|vẫn|đang|vừa|cũng|thì|mà|rằng|và)\s+\1\b'
    text = re.sub(word_pattern, r'\1', text, flags=re.IGNORECASE)
    text = re.sub(word_pattern, r'\1', text, flags=re.IGNORECASE)
    return SafeVietnamesePostEditor.deduplicate_phrases_and_colons(text)


def post_edit_translation(
    text: str,
    glossary_items: Optional[List[Dict[str, str]]] = None,
    novel_characters: Optional[List[Dict[str, Any]]] = None,
    character_relations: Optional[List[Dict[str, Any]]] = None,
    pronoun_pair: Optional[str] = "tôi - cậu"
) -> str:
    """
    Hàm tổng điều phối Hậu Kỳ Văn Phong Mô Phỏng Não Bộ Dịch Giả Con Người (5 Giai Đoạn).
    Được gọi tự động sau mỗi lượt dịch của bất kỳ engine nào (Google, DeepL, Pollinations, Gemini).
    """
    if not text:
        return ""

    # GIAI ĐOẠN 1: TIỀN XỬ LÝ & LÀM SẠCH KÝ TỰ VÔ HÌNH (PRE-PROCESSING)
    text = (
        text.replace('\u200b', '')
            .replace('\u200c', '')
            .replace('\u200d', '')
            .replace('\ufeff', '')
            .replace('\xa0', ' ')
    )

    if text.strip().startswith("{") and ('"role":' in text or '"reasoning":' in text):
        try:
            parsed = json.loads(text.strip())
            if isinstance(parsed, dict) and parsed.get("content"):
                text = str(parsed["content"])
        except Exception:
            pass

    female_names = []
    if novel_characters:
        for c in novel_characters:
            name = c.get("name", "").strip()
            if not name:
                continue
            if c.get("gender") == "female":
                female_names.append(name)
                if c.get("aliases"):
                    for a in str(c["aliases"]).split(","):
                        if a.strip():
                            female_names.append(a.strip())

    # GIAI ĐOẠN 2: ĐỒNG BỘ THỰC THỂ & XƯNG HÔ (PERSONA & HONORIFIC BINDING)
    # 2.1 Sửa danh xưng dính chữ tiếng Nhật (Horikitasan -> Horikita-san)
    text = refiner_fix_japanese_suffixes(text)

    # 2.2 Sửa lỗi đại từ nhân xưng giới tính trong đối thoại dựa theo Story Bible
    text = refiner_fix_dialogue_pronoun_gender(text, female_names=female_names, pronoun_pair=pronoun_pair)

    # 2.3 Đồng bộ hóa đại từ trong hội thoại bạn bè (cậu vs bạn)
    text = refiner_harmonize_dialogue_pronouns(text, pronoun_pair=pronoun_pair)

    # 2.4 Chuẩn hóa đại từ ngôi thứ ba trong lời kể cho nhân vật nữ
    text = refiner_fix_narrative_female_pronouns(text, female_names=female_names)

    # 2.5 Đồng bộ hóa quan hệ nhân vật & xưng hô gia đình/vai vế từ Bảng Quan Hệ (character_relations)
    if character_relations:
        for r in character_relations:
            ca = r.get("char_a", "").strip()
            cb = r.get("char_b", "").strip()
            rel = r.get("relation_type", "").lower()
            p_ab = r.get("pronoun_a_to_b", "").strip()
            p_ba = r.get("pronoun_b_to_a", "").strip()
            if ca and cb:
                name_variants = [ca]
                parts = ca.split()
                if len(parts) > 1:
                    name_variants.append(parts[-1])
                for nv in name_variants:
                    # Nếu là quan hệ anh - em ruột
                    if "anh_em" in rel or (p_ab == "anh" and p_ba == "em"):
                        text = re.sub(rf'\b(?:cậu|bạn)\s+{re.escape(nv)}\b', rf'anh {nv}', text, flags=re.IGNORECASE)
                    elif "thay_tro" in rel or "thầy_trò" in rel or p_ab == "cô":
                        text = re.sub(rf'\b(?:cậu|bạn)\s+{re.escape(nv)}\b', rf'cô {nv}', text, flags=re.IGNORECASE)

    # GIAI ĐOẠN 3: THOÁT Ý NGHĨA HÌNH TƯỢNG (DE-VERBALIZATION & IDIOMATIC POLISH)
    # Sửa từ mượn, thành ngữ, từ đa nghĩa và biểu đạt kịch tính Light Novel / Tiên Hiệp
    text = refiner_clean_loanwords_and_polysemy(text)

    # GIAI ĐOẠN 4: ĐỒNG BỘ NGÔI KỂ CHỦ ĐẠO (POV HARMONIZATION) & CHE CHẮN TỪ GHÉP (SPAN MASKING)
    # Khử triệt để lỗi loạn ngôi kể (lúc xưng 'tôi', lúc kể 'anh ta' trong cùng một dòng cảm giác)
    text = harmonize_narrative_pov(text)
    safe_editor = SafeVietnamesePostEditor()
    text = safe_editor.post_edit(text, dominant_pov="first_person")

    # GIAI ĐOẠN 5: GỌT GIŨA NHẠC ĐIỆU & THẨM ĐỊNH TOÀN VẸN (CADENCE & AUDIT)
    # 5.1 Làm mượt câu văn tiếng Việt, khử cấu trúc bị động máy móc
    text = smooth_vietnamese_flow(text)

    # 5.2 Ghép các lời dẫn thoại bị rớt dòng
    text = refiner_merge_orphan_dialogue_tags(text)

    # 5.3 Nhận diện tác phẩm kinh điển & gắn chú thích dịch giả qua Entity Annotator
    text = annotate_text_sync(text)

    # 5.4 Bắt buộc áp dụng Từ Điển (Glossary Enforcement) nếu có
    if glossary_items:
        for item in glossary_items:
            orig = item.get("original_term", "")
            trans = item.get("translated_term", "")
            if orig and trans and orig.lower() in text.lower():
                pattern = re.compile(re.escape(orig), re.IGNORECASE)
                text = pattern.sub(trans, text)

    # 5.5 Khử từ lặp cơ học sau toàn bộ các khâu thế chỗ
    text = deduplicate_consecutive_words(text)

    return text
