#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI tương tác Viết Kịch Bản Nói Tự Do & Tự Học Văn Phong Học Viên (kich_ban_hoc_gu.py).
Chức năng:
1. Đọc/khởi tạo hồ sơ học viên tại $HOME/.k5_studio/profile.json (đồng bộ student_name vào config.json nếu có)
   và tự nạp sổ văn phong cũ $HOME/.k5_studio/gu/GU_<Ten>.md đầu phiên.
2. Hỏi lần lượt 6 câu hỏi gợi mở theo đúng 5 chặng tâm lý (gọi đúng tên & xưng hô của học viên).
3. Tự lọc sạch từ cấm theo resources/blacklist.md + blacklist.yaml + GU_<Ten>.md, sinh kịch bản Khung Câu Hỏi Nối 8 khúc
   kèm 6 chữ khóa, Chuỗi câu hỏi nối, Khối lựa chọn M/L/K và Bảng gợi ý cảnh trám quay đắp vào.
4. Tự kiểm bằng soat_khung.py (ĐẠT) và verify_voice.py --mode thoai (PASS).
5. Xuất file .md + file .html Monochrome 2 cột Sticky TOC (scroll-behavior: auto) để in/đọc khi quay.
   Nén kịch bản từ file ghi âm (--audio): bóc băng faster-whisper, xếp lời kể vào 6 chặng, chặng trống chỉ hỏi
   bổ sung đúng chặng đó (tối đa 2 câu), ý phụ giữ nguyên từ ngữ thật của người nói (scripts/nen_bang_ghi_am.py).
6. Hỏi lưu văn phong cuối phiên: "Có lưu cách viết này vào văn phong của <Tên> không? (c/k): "
   -> Sinh/cập nhật $HOME/.k5_studio/gu/GU_<Tên>.md và chép ra thư mục output.
"""

import argparse
import datetime
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(SCRIPT_DIR)
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import nen_bang_ghi_am  # noqa: E402
import soat_khung  # noqa: E402
import verify_voice  # noqa: E402


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def get_home_dir() -> str:
    return os.environ.get("HOME") or os.path.expanduser("~")


def slugify_vi(text: str, max_len: int = 48) -> str:
    s = _nfc(text).replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    no_acc = "".join(c for c in nfd if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", no_acc.lower()).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rsplit("-", 1)[0] or slug[:max_len]
    return slug or "kich-ban-noi-tu-do"


def sanitize_name_token(name: str) -> str:
    clean = re.sub(r"[^\wÀ-ỹ\-]+", "_", _nfc(name).strip()).strip("_")
    return clean or "HocVien"


def parse_pronoun_pair(pronoun_raw: str):
    raw = _nfc(pronoun_raw).strip()
    if not raw:
        return "mình - mọi người", "mình", "mọi người"
    parts = [p.strip() for p in re.split(r"\s*[-–—/]\s*", raw) if p.strip()]
    if len(parts) >= 2:
        self_p, aud_p = parts[0], parts[1]
        return f"{self_p} - {aud_p}", self_p, aud_p
    return raw, raw, "mọi người"


def prompt_line(prompt_text: str, default: str = "") -> str:
    sys.stdout.write(prompt_text)
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        sys.stdout.write("\n")
        return default
    val = _nfc(line).strip()
    return val if val else default


def load_or_init_profile(reset_profile: bool = False, cli_name=None, cli_pronoun=None, cli_industry=None):
    home = get_home_dir()
    k5_dir = os.path.join(home, ".k5_studio")
    os.makedirs(k5_dir, exist_ok=True)
    profile_path = os.path.join(k5_dir, "profile.json")
    config_path = os.path.join(k5_dir, "config.json")

    profile = {}
    if os.path.exists(profile_path) and not reset_profile:
        try:
            profile = json.loads(open(profile_path, "r", encoding="utf-8").read())
            if not isinstance(profile, dict):
                profile = {}
        except Exception:
            profile = {}

    if cli_name:
        profile["student_name"] = _nfc(cli_name).strip()
        profile["name"] = profile["student_name"]
    if cli_pronoun:
        pair, sp, ap = parse_pronoun_pair(cli_pronoun)
        profile["pronoun"] = pair
        profile["self_pronoun"] = sp
        profile["audience_pronoun"] = ap
    if cli_industry:
        profile["industry"] = _nfc(cli_industry).strip()

    st_name = _nfc(profile.get("student_name") or profile.get("name") or "").strip()
    need_ask = reset_profile or (not st_name)

    if need_ask:
        print("────────────────────────────────────────────────────────────")
        print("👋 Thiết lập nhanh hồ sơ người nói (chỉ hỏi 1 lần đầu tiên)")
        print("────────────────────────────────────────────────────────────")
        st_name = prompt_line(
            "1. Bạn tên là gì để mình gọi cho thân thuộc? ",
            default="Bạn",
        )
        raw_pronoun = prompt_line(
            f"2. Khi quay video nói chuyện, {st_name} muốn xưng hô thế nào? (mặc định: mình - mọi người): ",
            default="mình - mọi người",
        )
        industry = prompt_line(
            f"3. {st_name} đang làm nghề hay kinh doanh dịch vụ cụ thể gì? ",
            default="dịch vụ tư vấn thực tế",
        )
        pair, sp, ap = parse_pronoun_pair(raw_pronoun)
        profile.update({
            "student_name": st_name,
            "name": st_name,
            "pronoun": pair,
            "self_pronoun": sp,
            "audience_pronoun": ap,
            "industry": industry,
            "updated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        })
        with open(profile_path, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False, indent=2)
    else:
        pair, sp, ap = parse_pronoun_pair(profile.get("pronoun") or "mình - mọi người")
        profile["student_name"] = st_name
        profile["name"] = st_name
        profile["pronoun"] = pair
        profile["self_pronoun"] = profile.get("self_pronoun") or sp
        profile["audience_pronoun"] = profile.get("audience_pronoun") or ap
        profile["industry"] = _nfc(profile.get("industry") or "làm nghề dịch vụ").strip()
        if cli_name or cli_pronoun or cli_industry:
            profile["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            with open(profile_path, "w", encoding="utf-8") as f:
                json.dump(profile, f, ensure_ascii=False, indent=2)

    # Đồng bộ student_name vào $HOME/.k5_studio/config.json nếu file config.json tồn tại
    if os.path.exists(config_path):
        try:
            cfg = json.loads(open(config_path, "r", encoding="utf-8").read())
            if isinstance(cfg, dict):
                cfg["student_name"] = profile["student_name"]
                with open(config_path, "w", encoding="utf-8") as cf:
                    json.dump(cfg, cf, ensure_ascii=False, indent=2)
        except Exception:
            pass

    return profile, profile_path


def load_existing_gu_summary(student_name: str):
    home = get_home_dir()
    gu_dir = os.path.join(home, ".k5_studio", "gu")
    safe_name = sanitize_name_token(student_name)
    gu_path = os.path.join(gu_dir, f"GU_{safe_name}.md")
    if not os.path.exists(gu_path):
        return gu_path, None

    raw = _nfc(open(gu_path, "r", encoding="utf-8", errors="ignore").read())
    approved_count = len(re.findall(r"^- \*\*\d{4}-\d{2}-\d{2}", raw, flags=re.M))
    fav_open = ""
    m_open = re.search(r"Mẫu mở bài quen nhịp:\s*`([^`]+)`", raw)
    if m_open:
        fav_open = m_open.group(1).strip()
    return gu_path, {
        "approved_count": approved_count,
        "fav_open": fav_open,
        "raw": raw,
    }


# ─────────────────────────── BỘ KHỬ TỪ CẤM TỰ ĐỘNG ───────────────────────────
REGEX_PRE_CLEANERS = [
    (
        re.compile(
            r"^\s*(?:xin\s+chào[^.,!?\n]*[.,!?]?\s*|chào\s+(?:bạn|anh|chị|các\s+bạn|mọi\s+người|cả\s+nhà)[^.,!?\n]*[.,!?]?\s*)",
            flags=re.I | re.U,
        ),
        "",
    ),
    (
        re.compile(
            r"^\s*hôm\s+nay\s+(?:mình|tôi|em|chúng\s+ta)\s+(?:muốn|sẽ|xin)\s+(?:chia\s+sẻ|nói|kể|giới\s+thiệu)\s+(?:về\s+)?",
            flags=re.I | re.U,
        ),
        "",
    ),
    (re.compile(r"(?<!\w)quy\s+trình\s+(\d+)\s+bước(?!\w)", flags=re.I | re.U), r"cách làm \1 bước gọn nhẹ"),
    (
        re.compile(
            r"(?<!\w)chạm\s+(?:đáy\s+cảm\s+xúc|vào\s+nỗi\s+đau|đúng\s+nỗi\s+đau|đến\s+trái\s+tim|tới\s+cảm\s+xúc)(?!\w)",
            flags=re.I | re.U,
        ),
        "nói trúng chỗ đang lo",
    ),
    (re.compile(r"(?<!\w)(?:tầng|khái\s+niệm)\s+2\.5(?!\w)", flags=re.I | re.U), "chỗ khó nói giấu kín"),
    (re.compile(r"(?<!\w)(?:mắc\s+kẹt|kẹt\s+lại|kẹt)(?!\w)", flags=re.I | re.U), "loay hoay"),
    (re.compile(r"(?<!\w)(?:cửa\s+tiệm|chủ\s+tiệm|ra\s+tiệm|tiệm)(?!\w)", flags=re.I | re.U), "cơ sở"),
    (re.compile(r"(?<!\w)chủ\s+xưởng(?!\w)", flags=re.I | re.U), "chủ cơ sở"),
    (re.compile(r"(?<!\w)tiểu\s+phẩm\s+hài(?!\w)", flags=re.I | re.U), "clip vui theo trào lưu"),
    (re.compile(r"(?<!rơi\s)(?<!\w)rớt(?!\s+(?:mồng\s+tơi|nước\s+mắt))(?!\w)", flags=re.I | re.U), "mất"),
    (re.compile(r"(?<!\w)rà(?:\s+lại)?(?!\w)", flags=re.I | re.U), "xem lại"),
    (re.compile(r"(?<!\w)tặng\s+thêm(?!\w)", flags=re.I | re.U), "gửi kèm rõ ràng"),
    (re.compile(r"(?<!\w)ma\s+sát(?!\w)", flags=re.I | re.U), "chỗ khách còn ngại"),
    (re.compile(r"(?<!\w)mặt\s+hàng(?!\w)", flags=re.I | re.U), "dịch vụ"),
    (re.compile(r"(?<!\w)bạn\s+chỉ\s+cần(?!\w)", flags=re.I | re.U), "mình chỉ việc"),
    (
        re.compile(r"(?<!\w)không\s+phải\s+(?:là\s+)?bạn\s+(?:kém|sai|dở|lười|thiếu)(?:\s+đâu)?", flags=re.I | re.U),
        "chỗ này người mới rất dễ gặp",
    ),
    (re.compile(r"(?<!\w)chính\s+mình\s+(?:cũng\s+)?từng(?!\w)", flags=re.I | re.U), "hồi đầu mới làm mình cũng"),
    (re.compile(r"(?<!\w)nhìn\s+lại\s+chính\s+mình(?!\w)", flags=re.I | re.U), "nhìn lại việc hàng ngày"),
    (re.compile(r"(?<!\w)(?:điểm|cái|thứ|điều)\s+(?:đáng\s+giá|đáng|đắt)\s+nhất(?!\w)", flags=re.I | re.U), "điểm rõ nhất"),
    (re.compile(r"(?<!\w)(?:tài\s+sản|điểm|chi\s+tiết)\s+ăn\s+tiền(?!\w)", flags=re.I | re.U), "điểm làm tốt"),
    (re.compile(r"(?<!\w)xuống\s+tiền(?!\w)", flags=re.I | re.U), "quyết định mua"),
    (re.compile(r"(?<!\w)quay\s+tay(?!\w)", flags=re.I | re.U), "tự cầm máy quay"),
    (re.compile(r"(?<!\w)b[\s-]?rolls?(?!\w)", flags=re.I | re.U), "cảnh trám"),
    (re.compile(r"(?<!\w)(?:rồi\s+sau\s+đó|tiếp\s+theo\s+là|đến\s+khóa\s+sau)(?!\w)", flags=re.I | re.U), "từ chỗ đó"),
    (
        re.compile(r"(?<!\w)(?:có\s+thể\s+nói\s+rằng|dường\s+như|phần\s+nào|tương\s+đối|ở\s+một\s+mức\s+độ|nhìn\s+chung)(?!\w)", flags=re.I | re.U),
        "",
    ),
]


def _pick_first_clean_suggestion(suggestion: str) -> str:
    s = _nfc(suggestion or "").strip()
    if not s:
        return "cách làm thực tế"
    s = re.sub(r"\([^)]*\)", "", s).strip()
    s = re.sub(r"`[^`]*`", "", s).strip()
    # Nếu có dấu ":" như "Đổi thành: 'loay hoay', ..." thì lấy phần sau dấu ":"
    if ":" in s:
        after = s.split(":", 1)[1].strip()
        quoted = re.findall(r"[\"“']([^\"”']+)[\"”']", after)
        if quoted:
            return quoted[0].strip()
        if after:
            s = after
    first = re.split(r"\s*/\s*|\s*;\s*|\s*,\s*", s)[0].strip(" .*_\"“”'")
    if not first or len(first.split()) > 8:
        return "việc thực tế"
    return first


def build_blacklist_replacer(gu_path=None):
    rules = verify_voice.parse_blacklist(verify_voice.DEFAULT_BLACKLIST_PATH)
    if gu_path and os.path.exists(gu_path):
        c_words, _ = verify_voice.load_student_gu_custom_rules([gu_path])
        rules = c_words + rules

    pairs = []
    for r in rules:
        rep = _pick_first_clean_suggestion(r.get("suggestion", ""))
        for w in r.get("words", []):
            w_nfc = _nfc(w).strip()
            if w_nfc:
                pairs.append((w_nfc, rep))
    pairs.sort(key=lambda x: len(x[0]), reverse=True)
    return pairs


def clean_text_segment(raw_text: str, replacer_pairs, cleaned_log: list) -> str:
    t = _nfc(raw_text or "").strip()
    if not t:
        return ""

    for rx, rep in REGEX_PRE_CLEANERS:
        m = rx.search(t)
        if m:
            hit = m.group(0).strip()
            t = rx.sub(rep, t)
            if hit:
                cleaned_log.append((hit, rep or "(lược bỏ cụm rào đón)"))

    for bad_w, good_w in replacer_pairs:
        pat = re.compile(rf"(?<!\w){re.escape(bad_w)}(?!\w)", flags=re.I | re.U)
        m = pat.search(t)
        if m:
            hit = m.group(0)
            rep_val = good_w
            if hit and hit[0].isupper() and rep_val:
                rep_val = rep_val[0].upper() + rep_val[1:]
            else:
                rep_val = rep_val.lower()
            t = pat.sub(rep_val, t)
            cleaned_log.append((hit, rep_val))

    t = re.sub(r"\s{2,}", " ", t).strip(" ,;:-")
    return t


TRAILING_DANGLING_WORDS = {
    "tại", "ở", "và", "mà", "của", "với", "cho", "đang", "rồi",
    "thấy", "ai", "cũng", "nhưng", "vì", "nên", "là", "thì", "để",
}


def _strip_dangling_tail(words: list, min_keep: int = 4) -> list:
    out = list(words)
    while len(out) > min_keep and out[-1].lower().strip(".,;:-") in TRAILING_DANGLING_WORDS:
        out.pop()
    return out


def trim_words(text: str, max_words: int = 23, ensure_end_punct: str = ".") -> str:
    s = _nfc(text or "").strip()
    s = re.sub(r"[\"*“”]+", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    if not s:
        return ""
    words = s.split()
    if len(words) > max_words:
        sub = " ".join(words[:max_words])
        cut_match = list(re.finditer(r"[,;.]", sub))
        chosen = None
        for cm in reversed(cut_match):
            prefix = sub[:cm.start()].strip()
            if len(prefix.split()) >= 9:
                chosen = prefix
                break
        if chosen:
            s = chosen
        else:
            s = " ".join(_strip_dangling_tail(words[:max_words])).strip(" ,;:-")

    s = s.strip(" ,;:-")
    if s:
        s = s[0].upper() + s[1:]
    if ensure_end_punct and s and s[-1] not in ".!?":
        s += ensure_end_punct
    return s


def trim_bullet(text: str, max_words: int = 26) -> str:
    s = _nfc(text or "").strip()
    s = re.sub(r"^[-*•\s]+", "", s)
    s = re.sub(r"[❓↪]+", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    if not s:
        return "giữ thao tác gọn gàng ngay tại bàn làm việc"
    words = s.split()
    if len(words) > max_words:
        sub = " ".join(words[:max_words])
        cut_match = list(re.finditer(r"[,;.]", sub))
        chosen = None
        for cm in reversed(cut_match):
            prefix = sub[:cm.start()].strip()
            if len(prefix.split()) >= 8:
                chosen = prefix
                break
        s = chosen if chosen else sub.strip(" ,;:-")
    s = s.strip(" .!?,;:-")
    if s:
        s = s[0].lower() + s[1:]
    return s


def extract_short_keyword(text: str, fallback: str, max_words: int = 6) -> str:
    s = re.sub(r"[^\w\sÀ-ỹ]", " ", _nfc(text or "")).strip()
    words = _strip_dangling_tail([w for w in s.split() if w], min_keep=3)
    if not words:
        return fallback
    chunk = " ".join(_strip_dangling_tail(words[:max_words], min_keep=3))
    return chunk[0].upper() + chunk[1:]


def split_two_clauses(text: str, fallback_a: str, fallback_b: str):
    s = _nfc(text or "").strip()
    if not s:
        return fallback_a, fallback_b
    parts = [
        p.strip()
        for p in re.split(r"(?:[.;!?]\s+|,\s+(?:nhưng|nên|vì|mà|khiến|làm|rồi|còn)\s+|;\s*)", s)
        if len(p.strip().split()) >= 5
    ]
    if len(parts) >= 2 and len(parts[0].split()) >= 8:
        return parts[0], parts[1]
    comma_parts = [p.strip() for p in s.split(",") if len(p.strip().split()) >= 4]
    if len(comma_parts) >= 2 and len(comma_parts[0].split()) >= 8:
        return comma_parts[0], " ".join(comma_parts[1:])
    return s, fallback_b


def ask_6_psych_questions(profile: dict, preset_answers=None):
    st_name = profile["student_name"]
    industry = profile["industry"]

    questions = [
        (
            "chang_1_cho_dung",
            f"\n[Câu 1/6 · Chặng 1 - Chủ đề & Chỗ đứng thật]\n"
            f"Hôm nay {st_name} muốn làm kịch bản về chủ đề gì, và lúc nghĩ ra chuyện này {st_name} đang đứng ở đâu, tay đang làm việc gì?\n> ",
            f"Đứng ở bàn làm việc {industry}, kiểm tra lại lịch hẹn và nhận ra chỗ khách hay hiểu nhầm lúc mới bắt đầu",
        ),
        (
            "chang_1_khach_that",
            f"\n[Câu 2/6 · Chặng 1→2 - Tình huống hoặc vị khách thật đối diện]\n"
            f"Gần đây có vị khách thật hay tình huống cụ thể nào ngồi đối diện khiến {st_name} nhớ mãi chuyện này không? (Kể 1 chi tiết nhìn thấy tận mắt)\n> ",
            f"Sáng qua một vị khách cầm theo túi đồ cũ đến bàn tư vấn {industry}, loay hoay mãi vì làm nhiều bước mà chưa thấy đỡ",
        ),
        (
            "chang_2_hieu_nham",
            f"\n[Câu 3/6 · Chặng 2 - Thói quen cũ & Hệ quả nhìn thấy ngay]\n"
            f"Trong chuyện này, mọi người hay giữ thói quen cũ hoặc hiểu nhầm nào, và hệ quả nhìn thấy ngay trước mắt là gì?\n> ",
            "Cứ tưởng càng ôm nhiều bước phức tạp càng nhanh có kết quả, làm vài hôm mệt quá đành bỏ dở giữa chừng",
        ),
        (
            "chang_3_cu_lat",
            f"\n[Câu 4/6 · Chặng 3 - Cú lật góc nhìn từ nghề thật & Cơ chế vì sao]\n"
            f"Nhìn từ tay nghề {industry} thật của {st_name}, sự thật ngược lại nằm ở đâu và vì sao làm vậy mới tháo được gốc?\n> ",
            "Lúc đang quá tải thì bớt bước thừa quan trọng hơn thêm món mới, vì nền tảng có khoảng nghỉ mới tự phục hồi ổn định được",
        ),
        (
            "chang_4_doi_thuong",
            f"\n[Câu 5/6 · Chặng 4 - Chi tiết đời thường / Lần tự loay hoay sửa lại]\n"
            f"Có chi tiết đời thường nào ở chỗ làm hoặc lần nào {st_name} từng loay hoay thử sai rồi mới rút gọn được như bây giờ không?\n> ",
            f"Hồi mới làm {industry} mình cũng từng hướng dẫn năm bước dài trên giấy, sau thấy khách quên hết nên rút xuống còn hai bước đặt vừa tầm tay",
        ),
        (
            "chang_5_nam_chac",
            f"\n[Câu 6/6 · Chặng 5 - Một điều nắm chắc trong tay ở cuối bài]\n"
            f"Khép lại video, một dấu hiệu hoặc thao tác cụ thể nào người xem tự nhìn, tự kiểm tra được ngay trong tay?\n> ",
            "Sáng mai tự nhìn lại đúng hai bước cốt lõi đang dùng hàng ngày, thấy nhẹ tay và giữ đều được bảy ngày liên tiếp là đi đúng hướng",
        ),
    ]

    if preset_answers and isinstance(preset_answers, list) and len(preset_answers) >= 6:
        return [_nfc(str(x)).strip() or questions[i][2] for i, x in enumerate(preset_answers[:6])]

    print(f"\n🎬 Bắt đầu lên kịch bản nói tự do cùng {st_name} ({industry} · xưng hô: {profile['pronoun']})")
    print("Chỉ cần trả lời tự nhiên như đang kể chuyện ngoài đời, câu chữ sáo mình sẽ tự lọc sạch giúp bạn.")

    answers = []
    for _key, q_prompt, fallback_val in questions:
        ans = prompt_line(q_prompt, default=fallback_val)
        answers.append(ans)
    return answers


def heal_voice_violations(md_text: str, gu_path=None) -> str:
    """Tự động kiểm tra bằng verify_voice.py --mode thoai và sửa nốt mọi cụm bị đánh dấu (tối đa 4 vòng)."""
    cur = md_text
    for _ in range(4):
        res = verify_voice.verify_text(cur, gu_path=gu_path, mode="thoai")
        if res["pass"]:
            return cur
        changed = False
        for v in res["violations"]:
            bad_word = v.get("word") or ""
            rule_id = v.get("rule_word") or ""
            if not bad_word or rule_id in ("THOAI_SENTENCE_TOO_LONG", "ZERO_WARMUP"):
                continue
            rep = _pick_first_clean_suggestion(v.get("suggestion", ""))
            pat = re.compile(re.escape(bad_word), flags=re.I | re.U)
            if pat.search(cur):
                cur = pat.sub(rep, cur)
                changed = True
        if not changed:
            break
    return cur


def generate_script_markdown(profile: dict, raw_answers: list, gu_path=None, extras=None):
    st_name = profile["student_name"]
    self_p = profile["self_pronoun"]
    aud_p = profile["audience_pronoun"]
    industry = profile["industry"]

    # Giữ xưng hô trong thoại an toàn với chuẩn khẩu ngữ
    sp = self_p if self_p.lower() not in ("tôi",) else "mình"
    ap = aud_p if aud_p.lower() not in ("anh chị", "các bạn") else "mọi người"

    replacer_pairs = build_blacklist_replacer(gu_path=gu_path)
    cleaned_log = []

    cleaned = [clean_text_segment(a, replacer_pairs, cleaned_log) for a in raw_answers]
    ind_clean = clean_text_segment(industry, replacer_pairs, cleaned_log) or "làm nghề"

    a1, a2, a3, a4, a5, a6 = (cleaned + [""] * 6)[:6]

    # Câu thật phụ lấy từ băng ghi âm (nén kịch bản): mỗi chặng một hàng đợi, dùng thay ý phụ mẫu.
    real_q = [
        [c for c in (clean_text_segment(x, replacer_pairs, cleaned_log) for x in (lst or [])) if len(c.split()) >= 4]
        for lst in ((list(extras) if extras else []) + [[]] * 6)[:6]
    ]

    def real_or(stage_idxs, fallback_text):
        for si in stage_idxs:
            if real_q[si]:
                return real_q[si].pop(0)
        return fallback_text

    def split2(text, fb_a, fb_b, si):
        x_a, x_b = split_two_clauses(text, fb_a, fb_b)
        if x_b == fb_b and real_q[si]:
            x_b = real_q[si].pop(0)
        return x_a, x_b

    c1_a, c1_b = split2(
        a1,
        f"Đứng tại chỗ làm {ind_clean}, {sp} gặp lại đúng câu hỏi quen thuộc",
        f"nhiều người hỏi nên bắt đầu chỉnh từ đâu cho đỡ rối",
        0,
    )
    c2_a, c2_b = split2(
        a2,
        f"Vị khách ngồi đối diện kể đã thử đủ cách tại nhà",
        f"nhìn tận mắt mới thấy mỗi thứ đang làm lệch một chút",
        1,
    )
    c3_a, c3_b = split2(
        a3,
        f"Thói quen quen tay là cố làm thật nhiều bước cùng lúc",
        f"làm vài bữa mệt quá lại bỏ dở giữa chừng",
        2,
    )
    c4_a, c4_b = split2(
        a4,
        f"Nhìn từ việc làm {ind_clean} hàng ngày thì bớt cái thừa quan trọng hơn thêm cái mới",
        f"khi bỏ bớt bước chồng chéo thì phần cốt lõi mới phát huy tác dụng thật",
        3,
    )
    c5_a, c5_b = split2(
        a5,
        f"Hồi trước tại chỗ làm {sp} cũng từng xếp nhiều bước cầu kỳ",
        f"sau phải tự rút gọn lại cho vừa đúng nhịp sinh hoạt thật",
        4,
    )
    c6_a, c6_b = split2(
        a6,
        f"Tự nhìn lại kết quả ngay trong tay sau vài ngày giữ đúng một nhịp gọn",
        f"thấy nhẹ việc và giữ đều được hàng ngày là đã đi đúng hướng",
        5,
    )

    topic_title = extract_short_keyword(c1_a, f"Chuyện làm nghề {ind_clean}", max_words=8)

    # 6 chữ khóa theo thứ tự nói
    kw1 = extract_short_keyword(c1_a, f"Chỗ đứng tại bàn {ind_clean}", 6)
    kw2 = extract_short_keyword(c2_a, "Vị khách ngồi đối diện", 6)
    kw3 = extract_short_keyword(c3_a, "Thói quen ôm nhiều bước", 6)
    kw4 = extract_short_keyword(c4_a, "Cú lật từ nghề thật", 6)
    kw5 = extract_short_keyword(c5_a, "Lần tự tay rút gọn lại", 6)
    kw6 = extract_short_keyword(c6_a, "Dấu hiệu tự kiểm trong tay", 6)

    # 7 câu hỏi chuyển khúc (tất cả đều có chữ vặn trong nhưng/thế thì/vậy/sao/còn + dấu ?)
    q1 = "Vậy ngoài đời khách tìm đến đang gặp cảnh cụ thể ra sao?"
    q2 = "Nhưng vì sao nhiều người chịu khó làm kỹ mà vẫn vấp đúng chỗ đó?"
    q3 = f"Thế thì nhìn từ việc làm {ind_clean} thật, chỗ cần đổi nằm ở đâu?"
    q4 = "Vậy sao làm ngược lại theo hướng gọn hơn mới tháo được gốc việc?"
    q5 = "Nhưng lúc bắt tay làm hàng ngày thì người ta dễ loay hoay ở khúc nào?"
    q6 = "Thế thì rút gọn mấy bước thế nào cho vừa sức giữ đều mỗi ngày?"
    q7 = "Còn ngay hôm nay, tự kiểm tra trong tay bằng dấu hiệu nào rõ nhất?"

    chain_line = " → ".join([q1, q2, q3, q4, q5, q6, q7])

    # Đảm bảo câu mở đầu Khúc 1 tuyệt đối không dính ZERO_WARMUP ("Hôm nay mình nói/chia sẻ...")
    h1_raw = c1_a
    if verify_voice.ZERO_WARMUP_OPENER_RE.search(h1_raw):
        h1_raw = f"Đứng ngay tại chỗ làm {ind_clean}, {sp} để ý đúng một việc khiến {ap} hay lăn tăn"

    h1 = trim_words(h1_raw, max_words=22)
    h2 = trim_words(c2_a, max_words=22)
    h3 = trim_words(c3_a, max_words=22)
    h4 = trim_words(c4_a, max_words=22)
    h5 = trim_words(c4_b, max_words=22)
    h6 = trim_words(c5_a, max_words=22)
    h7 = trim_words(
        f"Bỏ phần rườm rà, {sp} chỉ giữ lại đúng thao tác cốt lõi vừa tầm tay",
        max_words=22,
    )
    h8 = trim_words(c6_a, max_words=22)

    khuc_blocks = [
        (
            "1 · Mở trực diện từ chỗ đứng thật",
            h1,
            [
                trim_bullet(c1_b),
                trim_bullet(real_or([0], f"chuyện này {sp} gặp trực tiếp lúc đang làm {ind_clean} hàng ngày")),
            ],
            q1,
        ),
        (
            "2 · Tình huống đối diện ngoài đời",
            h2,
            [
                trim_bullet(c2_b),
                trim_bullet(real_or([1], f"ngồi nghe trực tiếp mới thấy chỗ khách thật sự lo nằm ngay trước mắt")),
            ],
            q2,
        ),
        (
            "3 · Thói quen cũ và hệ quả thấy ngay",
            h3,
            [
                trim_bullet(c3_b),
                trim_bullet(real_or([2], f"càng ôm đồm nhiều thứ một lúc thì {ap} càng nhanh nản giữa chừng")),
            ],
            q3,
        ),
        (
            "4 · Cú lật từ tay nghề thực tế",
            h4,
            [
                trim_bullet(real_or([3], f"làm {ind_clean} thực tế mỗi ngày, {sp} nhìn kết quả qua việc khách giữ được lâu")),
                trim_bullet(real_or([3], "xử lý đúng một gốc đang lệch hiệu quả hơn bày thêm nhiều món phụ")),
            ],
            q4,
        ),
        (
            "5 · Cơ chế nhân quả phía sau",
            h5,
            [
                trim_bullet(real_or([3], "giống việc dọn bàn làm việc, cất bớt đồ thừa mới thấy rõ món cần dùng")),
                trim_bullet(real_or([3], "từng bước có đủ thời gian phát huy đúng tác dụng mà không dẫm lên nhau")),
            ],
            q5,
        ),
        (
            "6 · Lát cắt đời thường và lần tự sửa",
            h6,
            [
                trim_bullet(c5_b),
                trim_bullet(real_or([4], f"nhờ lần tự sửa đó mà {sp} bỏ hẳn những dặn dò dài dòng trên giấy")),
            ],
            q6,
        ),
        (
            "7 · Đổi sang cách làm gọn vừa sức",
            h7,
            [
                trim_bullet(real_or([4], f"đặt đúng việc quan trọng nhất vào khung giờ cố định để tay làm không phải nghĩ")),
                trim_bullet(real_or([4], "khi thao tác đủ nhẹ thì ngày bận mấy cũng giữ được nhịp đều đặn")),
            ],
            q7,
        ),
        (
            "8 · Kết bằng điều nắm chắc trong tay",
            h8,
            [
                trim_bullet(c6_b),
                trim_bullet(real_or([5], f"{sp} chọn làm kỹ từng bước nhỏ có thật thay vì chạy theo lời hứa nhanh")),
            ],
            None,
        ),
    ]

    lines = [
        f"# Kịch bản nói tự do · {topic_title}",
        "",
        f"> **Người nói:** {st_name} · **Ngành nghề:** {ind_clean} · **Xưng hô:** {sp} – {ap} · **Khung:** Câu Hỏi Nối 8 khúc (5 chặng tâm lý).",
        "",
        "## 1. 6 chữ khóa",
        f"1. {kw1}",
        f"2. {kw2}",
        f"3. {kw3}",
        f"4. {kw4}",
        f"5. {kw5}",
        f"6. {kw6}",
        "",
        "## 2. Chuỗi câu hỏi nối",
        chain_line,
        "",
        "## 3. Bản nháp Khung Câu Hỏi Nối (8 khúc)",
        "",
    ]

    for label, headline, bullets, q_next in khuc_blocks:
        lines.append(f"**{label}**")
        lines.append(f"**{headline}**")
        for b in bullets:
            lines.append(f"- {b}")
        if q_next:
            lines.append(f'- ↪ ❓ "{q_next}"')
        lines.append("")

    # Khối M / L / K
    m1 = trim_words(c1_a, 19)
    m2 = trim_words("Vừa đặt đồ nghề xuống bàn thì gặp đúng câu khách hỏi làm sao cho đỡ rối", 19)
    m3 = trim_words(f"Có một việc trong nghề {ind_clean} nhìn qua tưởng phức tạp mà tháo ra rất gọn", 19)

    l1 = trim_words(c2_a, 19)
    l2 = trim_words(c5_a, 19)
    l3 = trim_words("Đặt hai dụng cụ quen tay lên mặt bàn để khách nhìn thấy ngay sự khác nhau", 19)

    k1 = trim_words(c6_a, 19)
    k2 = trim_words(f"Làm {ind_clean} lâu dài, {sp} chọn giữ đúng hai bước thật sự hiệu quả thay vì bày vẽ", 19)
    k3 = trim_words("Giữ đều đúng một tuần rồi tự đối chiếu lại, kết quả hiện ra rõ ngay trước mắt", 19)
    k4 = trim_words(f"Ai đang gặp đúng tình huống vừa kể cứ nhắn thẳng việc đang vướng cho {sp}", 19)

    lines.extend([
        "## 4. Bộ lựa chọn M / L / K",
        "",
        "### Phương án Mở bài (M1 – M3)",
        f"- **M1 (Mở từ chỗ đang đứng):** {m1}",
        f"- **M2 (Mở từ tình huống vừa chạm tay):** {m2}",
        f"- **M3 (Mở từ điều dễ hiểu nhầm):** {m3}",
        "",
        "### Phương án Ví dụ & Đời thường (L1 – L3)",
        f"- **L1 (Kể qua vị khách đối diện):** {l1}",
        f"- **L2 (Kể qua lần tự tay rút gọn lại):** {l2}",
        f"- **L3 (So sánh bằng đồ nghề trên bàn):** {l3}",
        "",
        "### Phương án Kết bài (K1 – K4)",
        f"- **K1 (Tiêu chuẩn tự kiểm trong tay):** {k1}",
        f"- **K2 (Lựa chọn làm nghề của riêng mình):** {k2}",
        f"- **K3 (Dấu hiệu đối chiếu sau 7 ngày):** {k3}",
        f"- **K4 (Nhắn thẳng cho người đang cần hỏi việc):** {k4}",
        "",
        "## 5. Gợi ý cảnh trám quay đắp vào từng khúc",
        "",
        "| Khúc | Cỡ cảnh | Thao tác tay & Vật thể thật tại chỗ làm | Thời lượng |",
        "| :--- | :--- | :--- | :--- |",
        f"| Khúc 1 | Toàn | Bước vào không gian làm việc {ind_clean}, tay đặt đồ nghề lên mặt bàn sáng | ~3 giây |",
        f"| Khúc 2 | Trung | Hai ghế ngồi đối diện tại bàn tư vấn, tay mở sổ ghi hoặc xem đồ khách mang tới | ~3 giây |",
        "| Khúc 3 | Cận | Bàn tay xếp nhiều món đồ chồng lên nhau trên mặt bàn tạo cảm giác chật chội | ~3 giây |",
        f"| Khúc 4 | Trung | Tay gạt gọn những món phụ sang bên, giữ lại đúng dụng cụ chính của nghề {ind_clean} | ~3 giây |",
        "| Khúc 5 | Cận | Cận cảnh thao tác tay thực hiện chậm rãi, dứt khoát trên vật mẫu thật dưới ánh sáng | ~3 giây |",
        f"| Khúc 6 | Trung | Góc nghiêng lúc {st_name} đang ghi chú lại hai gạch đầu dòng ngắn gọn vào sổ tay | ~3 giây |",
        "| Khúc 7 | Cận | Hai món đồ cốt lõi đặt ngay ngắn vừa tầm tay với, nhìn thoáng và dễ lấy | ~3 giây |",
        "| Khúc 8 | Toàn | Khung hình thoáng lúc hoàn tất công việc, mặt bàn gọn gàng dưới nắng tự nhiên | ~3 giây |",
        "",
    ])

    md_raw = "\n".join(lines)
    md_clean = heal_voice_violations(md_raw, gu_path=gu_path)
    return md_clean, {
        "topic_title": topic_title,
        "keywords": [kw1, kw2, kw3, kw4, kw5, kw6],
        "open_headline": h1,
        "close_headline": h8,
        "cleaned_log": cleaned_log,
        "cleaned_answers": cleaned,
    }


# ─────────────────────────── BỘ XUẤT HTML MONOCHROME 2 CỘT STICKY TOC ───────────────────────────
def render_builtin_sticky_toc_html(md_text: str, title: str, profile: dict, html_path: str):
    """Render HTML Monochrome 2 cột Sticky TOC (scroll-behavior: auto) tối ưu đọc khi quay & in A4."""
    esc = html_lib.escape
    lines = _nfc(md_text).splitlines()

    toc_items = []  # [{"id": ..., "label": ..., "children": [{"id": ..., "label": ...}]}]
    body_parts = []

    in_list = False
    in_table = False
    table_rows = []
    in_khuc_card = False

    def close_open_blocks():
        nonlocal in_list, in_table, table_rows, in_khuc_card
        if in_list:
            body_parts.append("</ul>")
            in_list = False
        if in_table and table_rows:
            body_parts.append('<div class="table-wrap"><table class="spec-table">')
            for r_idx, row in enumerate(table_rows):
                tag = "th" if r_idx == 0 else "td"
                row_tag = "thead" if r_idx == 0 else None
                if r_idx == 0:
                    body_parts.append("<thead>")
                elif r_idx == 1:
                    body_parts.append("<tbody>")
                cells_html = []
                for c_idx, cell in enumerate(row):
                    c_esc = esc(cell)
                    if r_idx > 0 and c_idx in (1, 3):
                        cells_html.append(f'<{tag}><span class="hig-badge">{c_esc}</span></{tag}>')
                    else:
                        cells_html.append(f"<{tag}>{c_esc}</{tag}>")
                body_parts.append("<tr>" + "".join(cells_html) + "</tr>")
                if row_tag == "thead":
                    body_parts.append("</thead>")
            if len(table_rows) > 1:
                body_parts.append("</tbody>")
            body_parts.append("</table></div>")
            table_rows = []
            in_table = False
        if in_khuc_card:
            body_parts.append("</div>")
            in_khuc_card = False

    def format_inline(txt: str) -> str:
        s = esc(txt)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return s

    sec_counter = 0
    for raw_ln in lines:
        s = raw_ln.strip()
        if not s:
            if in_list:
                body_parts.append("</ul>")
                in_list = False
            continue

        if s.startswith("# "):
            continue

        if s.startswith("> "):
            close_open_blocks()
            body_parts.append(f'<blockquote class="meta-quote">{format_inline(s[2:].strip())}</blockquote>')
            continue

        if s.startswith("## "):
            close_open_blocks()
            sec_counter += 1
            h2_text = s[3:].strip()
            h2_id = f"sec-{sec_counter}-{slugify_vi(h2_text, 32)}"
            toc_items.append({"id": h2_id, "label": h2_text, "children": []})
            body_parts.append(f'<h2 id="{esc(h2_id)}">{esc(h2_text)}</h2>')
            continue

        if s.startswith("### "):
            close_open_blocks()
            sec_counter += 1
            h3_text = s[4:].strip()
            h3_id = f"sub-{sec_counter}-{slugify_vi(h3_text, 32)}"
            if toc_items:
                toc_items[-1]["children"].append({"id": h3_id, "label": h3_text})
            body_parts.append(f'<h3 id="{esc(h3_id)}">{esc(h3_text)}</h3>')
            continue

        # Nhãn khúc: **1 · ...**
        m_khuc = re.match(r"^\*\*(\d+\s*·\s*[^*]+)\*\*$", s)
        if m_khuc:
            close_open_blocks()
            sec_counter += 1
            k_title = m_khuc.group(1).strip()
            k_id = f"khuc-{sec_counter}-{slugify_vi(k_title, 28)}"
            if toc_items:
                toc_items[-1]["children"].append({"id": k_id, "label": k_title})
            in_khuc_card = True
            k_num, k_name = [x.strip() for x in k_title.split("·", 1)]
            body_parts.append(
                f'<div class="khuc-card" id="{esc(k_id)}">'
                f'<div class="khuc-header"><span class="hig-badge">KHÚC {esc(k_num)}</span>'
                f'<span class="khuc-title">{esc(k_name)}</span></div>'
            )
            continue

        # Ý chính in đậm trong thẻ khúc
        if in_khuc_card and s.startswith("**") and s.endswith("**"):
            inner_h = s.strip("*").strip()
            body_parts.append(f'<p class="khuc-main-idea">{esc(inner_h)}</p>')
            continue

        # Thanh cầu nối câu hỏi ❓
        if s.startswith("- ↪ ❓"):
            if in_list:
                body_parts.append("</ul>")
                in_list = False
            q_txt = s[len("- ↪ ❓"):].strip()
            body_parts.append(
                f'<div class="bridge-question"><span class="hig-badge">CẦU NỐI ❓</span> '
                f'<span>{esc(q_txt)}</span></div>'
            )
            continue

        # Bảng Markdown
        if s.startswith("|") and s.endswith("|"):
            if ":---" in s:
                continue
            if in_list:
                body_parts.append("</ul>")
                in_list = False
            in_table = True
            cells = [c.strip() for c in s.strip("|").split("|")]
            table_rows.append(cells)
            continue
        elif in_table:
            close_open_blocks()

        # Danh sách đánh số (6 chữ khóa) hoặc gạch đầu dòng
        m_num = re.match(r"^(\d+)\.\s+(.+)$", s)
        if m_num:
            if not in_list:
                body_parts.append('<ul class="key-list">')
                in_list = True
            body_parts.append(
                f'<li><span class="hig-badge">0{esc(m_num.group(1))}</span> '
                f'<span>{format_inline(m_num.group(2))}</span></li>'
            )
            continue

        if s.startswith("- "):
            if not in_list:
                body_parts.append('<ul class="bullet-list">')
                in_list = True
            body_parts.append(f"<li>{format_inline(s[2:].strip())}</li>")
            continue

        close_open_blocks()
        if " → " in s and "?" in s:
            q_pills = [esc(x.strip()) for x in s.split("→") if x.strip()]
            chain_html = ' <span class="chain-arrow">→</span> '.join(
                f'<span class="chain-step">{qp}</span>' for qp in q_pills
            )
            body_parts.append(f'<div class="question-chain-box">{chain_html}</div>')
        else:
            body_parts.append(f"<p>{format_inline(s)}</p>")

    close_open_blocks()

    # Dựng Nested Semantic TOC
    toc_html_parts = ['<ul class="toc-root">']
    for item in toc_items:
        toc_html_parts.append(f'<li><a href="#{esc(item["id"])}" class="toc-link">{esc(item["label"])}</a>')
        if item["children"]:
            toc_html_parts.append('<ul class="toc-sub">')
            for ch in item["children"]:
                toc_html_parts.append(
                    f'<li><a href="#{esc(ch["id"])}" class="toc-link toc-sub-link">{esc(ch["label"])}</a></li>'
                )
            toc_html_parts.append("</ul>")
        toc_html_parts.append("</li>")
    toc_html_parts.append("</ul>")
    toc_html = "\n".join(toc_html_parts)

    st_name = esc(profile.get("student_name", ""))
    ind = esc(profile.get("industry", ""))
    pron = esc(profile.get("pronoun", "mình - mọi người"))
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")

    doc = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title)} · Bản cầm quay</title>
  <style>
    html {{
      scroll-behavior: auto;
      box-sizing: border-box;
    }}
    *, *::before, *::after {{
      box-sizing: inherit;
    }}
    body {{
      margin: 0;
      padding: 0;
      background: #ffffff;
      color: #0f172a;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      font-size: 17px;
      line-height: 1.68;
      -webkit-font-smoothing: antialiased;
    }}
    .page-shell {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 32px 24px 72px;
      display: grid;
      grid-template-columns: 268px minmax(0, 760px);
      gap: 44px;
      align-items: start;
    }}
    .toc-sidebar {{
      position: sticky;
      top: 24px;
      max-height: calc(100vh - 48px);
      overflow-y: auto;
      padding: 18px 16px;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
    }}
    .toc-heading {{
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: #475569;
      margin: 0 0 12px;
    }}
    .toc-root, .toc-sub {{
      list-style: none;
      margin: 0;
      padding: 0;
    }}
    .toc-sub {{
      padding-left: 12px;
      margin: 4px 0 8px;
      border-left: 1px solid #cbd5e1;
    }}
    .toc-link {{
      display: block;
      padding: 5px 8px;
      font-size: 13.5px;
      line-height: 1.4;
      color: #334155;
      text-decoration: none;
      border-radius: 6px;
    }}
    .toc-sub-link {{
      font-size: 12.5px;
      color: #475569;
    }}
    .toc-link:hover, .toc-link.active {{
      background: #e2e8f0;
      color: #0f172a;
      font-weight: 600;
    }}
    .print-btn {{
      margin-top: 14px;
      width: 100%;
      padding: 9px 12px;
      background: #0f172a;
      color: #ffffff;
      border: none;
      border-radius: 7px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }}
    .doc-header {{
      border-bottom: 2px solid #0f172a;
      padding-bottom: 18px;
      margin-bottom: 24px;
    }}
    .doc-kicker {{
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: #475569;
      margin-bottom: 8px;
    }}
    .doc-title {{
      font-size: 28px;
      line-height: 1.25;
      font-weight: 700;
      margin: 0 0 10px;
      color: #0f172a;
    }}
    .doc-meta {{
      font-size: 13.5px;
      color: #475569;
    }}
    .meta-quote {{
      margin: 0 0 22px;
      padding: 12px 16px;
      background: #f8fafc;
      border-left: 3px solid #334155;
      color: #334155;
      font-size: 15px;
      border-radius: 0 8px 8px 0;
    }}
    h2 {{
      font-size: 20px;
      font-weight: 700;
      margin: 34px 0 14px;
      padding-top: 8px;
      color: #0f172a;
      border-top: 1px solid #e2e8f0;
    }}
    h3 {{
      font-size: 16px;
      font-weight: 700;
      margin: 20px 0 10px;
      color: #1e293b;
    }}
    .hig-badge {{
      display: inline-block;
      position: relative;
      top: -1px;
      vertical-align: baseline;
      padding: 2px 8px;
      background: #f1f5f9;
      color: #0f172a;
      border: 1px solid #cbd5e1;
      border-radius: 5px;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      line-height: 1.4;
      white-space: nowrap;
    }}
    .key-list {{
      list-style: none;
      padding: 14px 16px;
      margin: 0 0 20px;
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 10px 16px;
    }}
    .key-list li {{
      display: flex;
      align-items: baseline;
      gap: 8px;
      font-weight: 600;
      font-size: 15.5px;
    }}
    .question-chain-box {{
      padding: 14px 16px;
      background: #f8fafc;
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      font-size: 15px;
      line-height: 1.65;
    }}
    .chain-step {{
      font-weight: 500;
      color: #0f172a;
    }}
    .chain-arrow {{
      color: #64748b;
      font-weight: 700;
      padding: 0 3px;
    }}
    .khuc-card {{
      margin: 0 0 18px;
      padding: 18px 20px;
      background: #ffffff;
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      page-break-inside: avoid;
    }}
    .khuc-header {{
      display: flex;
      align-items: baseline;
      gap: 10px;
      margin-bottom: 8px;
    }}
    .khuc-title {{
      font-size: 13.5px;
      font-weight: 600;
      color: #475569;
    }}
    .khuc-main-idea {{
      font-size: 19px;
      font-weight: 700;
      line-height: 1.45;
      color: #0f172a;
      margin: 6px 0 10px;
    }}
    .bullet-list {{
      margin: 0 0 12px;
      padding-left: 20px;
    }}
    .bullet-list li {{
      margin-bottom: 6px;
      color: #1e293b;
    }}
    .bridge-question {{
      margin-top: 10px;
      padding: 10px 12px;
      background: #f8fafc;
      border-left: 3px solid #0f172a;
      border-radius: 0 6px 6px 0;
      font-size: 15.5px;
      font-weight: 600;
      color: #0f172a;
    }}
    .table-wrap {{
      overflow-x: auto;
      margin-top: 12px;
    }}
    .spec-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 15px;
    }}
    .spec-table th, .spec-table td {{
      padding: 10px 12px;
      border: 1px solid #e2e8f0;
      text-align: left;
      vertical-align: top;
    }}
    .spec-table th {{
      background: #f8fafc;
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #334155;
    }}
    @media (max-width: 860px) {{
      .page-shell {{
        grid-template-columns: 1fr;
        gap: 20px;
      }}
      .toc-sidebar {{
        position: static;
        max-height: none;
      }}
    }}
    @media print {{
      .toc-sidebar {{
        display: none !important;
      }}
      .page-shell {{
        display: block;
        max-width: 100%;
        padding: 0;
      }}
      body {{
        font-size: 14pt;
      }}
      .khuc-main-idea {{
        font-size: 15.5pt;
      }}
    }}
  </style>
</head>
<body>
  <div class="page-shell">
    <aside class="toc-sidebar" aria-label="Mục lục kịch bản">
      <p class="toc-heading">Mục lục cầm quay</p>
      {toc_html}
      <button type="button" class="print-btn" onclick="window.print()">In / Lưu PDF cầm quay</button>
    </aside>
    <main class="content-col">
      <header class="doc-header">
        <div class="doc-kicker">Thẻ Kịch Bản Nói Tự Do · Khung Câu Hỏi Nối</div>
        <h1 class="doc-title">{esc(title)}</h1>
        <div class="doc-meta">Người nói: <strong>{st_name}</strong> · Nghề: <strong>{ind}</strong> · Xưng hô: <strong>{pron}</strong> · Xuất lúc {esc(now_str)}</div>
      </header>
      {"".join(body_parts)}
    </main>
  </div>
  <script>
    (function () {{
      var links = Array.prototype.slice.call(document.querySelectorAll('.toc-link'));
      var targets = links.map(function (a) {{
        var id = a.getAttribute('href').slice(1);
        return document.getElementById(id);
      }});
      function onScroll() {{
        var y = window.scrollY + 90;
        var activeIdx = 0;
        for (var i = 0; i < targets.length; i++) {{
          if (targets[i] && targets[i].offsetTop <= y) activeIdx = i;
        }}
        links.forEach(function (a, idx) {{
          if (idx === activeIdx) a.classList.add('active');
          else a.classList.remove('active');
        }});
      }}
      window.addEventListener('scroll', onScroll, {{ passive: true }});
      onScroll();
    }})();
  </script>
</body>
</html>
"""
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(doc)


def export_html_for_script(md_path: str, html_path: str, md_text: str, title: str, profile: dict) -> str:
    """Ưu tiên gọi ../../trinh-bay-html/scripts/xuat_html_pages.py nếu có, fallback sang bộ render tích hợp sẵn."""
    ext_script = os.path.abspath(
        os.path.join(SKILL_ROOT, "..", "trinh-bay-html", "scripts", "xuat_html_pages.py")
    )
    if os.path.exists(ext_script):
        candidate_cmds = [
            [sys.executable, ext_script, "--input", md_path, "--output", html_path],
            [sys.executable, ext_script, "--compile", md_path, "--output", html_path],
            [sys.executable, ext_script, md_path, "--out", html_path],
            [sys.executable, ext_script, md_path, html_path],
        ]
        for cmd in candidate_cmds:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
                if proc.returncode == 0 and os.path.exists(html_path) and os.path.getsize(html_path) > 400:
                    return "xuat_html_pages.py"
            except Exception:
                continue

    render_builtin_sticky_toc_html(md_text, title, profile, html_path)
    return "builtin_monochrome_sticky_toc"


# ─────────────────────────── LƯU & CẬP NHẬT SỔ VĂN PHONG GU_<TÊN>.MD ───────────────────────────
def extract_real_vocabulary(cleaned_answers: list, industry: str) -> list:
    stop = {
        "mình", "bạn", "mọi", "người", "những", "trong", "ngoài", "đang", "được",
        "không", "nhưng", "hoặc", "cùng", "nhiều", "thấy", "rằng", "việc", "chuyện",
    }
    tokens = []
    seen = set()
    for ans in [industry] + list(cleaned_answers or []):
        for phrase in re.findall(r"[A-Za-zÀ-ỹ]+(?:\s+[A-Za-zÀ-ỹ]+){1,2}", _nfc(ans)):
            pl = phrase.lower().strip()
            w0 = pl.split()[0]
            if w0 in stop or len(pl) < 5 or pl in seen:
                continue
            seen.add(pl)
            tokens.append(phrase.strip())
            if len(tokens) >= 10:
                return tokens
    return tokens or [industry, "bàn làm việc", "khách đối diện"]


def save_or_update_student_gu(profile: dict, meta: dict, md_path: str, html_path: str, out_dir: str):
    st_name = profile["student_name"]
    safe_name = sanitize_name_token(st_name)
    home = get_home_dir()
    gu_dir = os.path.join(home, ".k5_studio", "gu")
    os.makedirs(gu_dir, exist_ok=True)
    gu_home_path = os.path.join(gu_dir, f"GU_{safe_name}.md")

    existing_history = []
    existing_custom_table_rows = []
    if os.path.exists(gu_home_path):
        old_raw = _nfc(open(gu_home_path, "r", encoding="utf-8", errors="ignore").read())
        m_hist = re.search(r"## 5\. Lịch sử kịch bản đã duyệt\s*\n(.*)\Z", old_raw, flags=re.S)
        if m_hist:
            for ln in m_hist.group(1).splitlines():
                if ln.strip().startswith("- **"):
                    existing_history.append(ln.strip())
        for ln in old_raw.splitlines():
            s = ln.strip()
            if s.startswith("|") and "❌" in s and "TỪ TRÁNH DÙNG" not in s.upper():
                existing_custom_table_rows.append(s)

    vocab_list = extract_real_vocabulary(meta.get("cleaned_answers", []), profile["industry"])
    now_date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    new_hist_entry = (
        f"- **{now_date}** · `{meta['topic_title']}` "
        f"(6 chữ khóa: *{', '.join(meta['keywords'])}*) → `{os.path.basename(md_path)}`"
    )
    all_history = [new_hist_entry] + existing_history[:19]

    custom_rows_block = (
        "\n".join(existing_custom_table_rows)
        if existing_custom_table_rows
        else "| *(chưa có)* | *(thêm các từ riêng bạn không muốn xuất hiện trên kênh của mình tại đây)* |"
    )

    cleaned_notes = ""
    if meta.get("cleaned_log"):
        uniq_pairs = []
        seen_b = set()
        for b, g in meta["cleaned_log"]:
            if b.lower() not in seen_b:
                seen_b.add(b.lower())
                uniq_pairs.append(f"`{b}` → `{g}`")
        if uniq_pairs:
            cleaned_notes = f"- Các chữ sáo đã tự động lọc sạch ở phiên gần nhất: {', '.join(uniq_pairs[:8])}."

    gu_content = f"""# Sổ Văn Phong Thực Chiến Của {st_name} (`GU_{safe_name}.md`)

> Hồ sơ tự động học và cập nhật sau mỗi kịch bản được {st_name} duyệt. Hệ thống kiểm định giọng văn sẽ tự nạp file này ở đầu mọi phiên viết tiếp theo.

## 1. Hồ sơ người nói & Chỗ đứng trên kênh
- **Tên người nói:** {st_name}
- **Cách xưng hô chuẩn trên video:** `{profile['pronoun']}` (Người nói: `{profile['self_pronoun']}` · Người nghe: `{profile['audience_pronoun']}`)
- **Ngành nghề / Dịch vụ thực tế:** {profile['industry']}
- **Cập nhật lần cuối:** {now_date}

## 2. Nhịp mở bài & kết bài hợp gu của {st_name}
- **Mẫu mở bài quen nhịp:** `{meta['open_headline']}`
  *(Vào thẳng từ chỗ đứng làm nghề thật, không chào hỏi rào đón, không mượn người khác làm gậy mở đầu).*
- **Mẫu kết bài quen nhịp:** `{meta['close_headline']}`
  *(Khép lại bằng dấu hiệu người xem tự kiểm tra được ngay trong tay, không xin bấm theo dõi, không giao bài tập vụn).*

## 3. Từ vựng thực tế & Chất liệu hiện trường của {st_name}
- **Cụm từ & đồ nghề quen tay:** {", ".join(f"`{v}`" for v in vocab_list)}
{cleaned_notes if cleaned_notes else "- Ưu tiên tả bằng thao tác tay, bàn làm việc và câu chuyện khách ngồi đối diện."}

## 4. Từ cấm riêng của {st_name}
*(Bộ kiểm định `verify_voice.py` tự động đọc bảng dưới đây để chặn thêm các từ {st_name} không thích dùng)*

| ❌ Từ tránh dùng riêng | ✅ Cách nói đúng gu của {st_name} |
| :--- | :--- |
{custom_rows_block}

## 5. Lịch sử kịch bản đã duyệt
{chr(10).join(all_history)}
"""

    with open(gu_home_path, "w", encoding="utf-8") as f:
        f.write(gu_content)

    os.makedirs(out_dir, exist_ok=True)
    gu_out_copy = os.path.join(out_dir, f"GU_{safe_name}.md")
    if os.path.abspath(gu_home_path) != os.path.abspath(gu_out_copy):
        shutil.copyfile(gu_home_path, gu_out_copy)

    return gu_home_path, gu_out_copy


def run_selftest() -> int:
    old_home = os.environ.get("HOME")
    with tempfile.TemporaryDirectory(prefix="k5_kb_selftest_") as tmp_home:
        try:
            os.environ["HOME"] = tmp_home
            out_dir = os.path.join(tmp_home, "Desktop", "K5_Studio", "04_Kich_Ban_HTML")
            prof, prof_path = load_or_init_profile(
                reset_profile=False,
                cli_name="Minh",
                cli_pronoun="mình - mọi người",
                cli_industry="tư vấn dinh dưỡng",
            )
            sample_answers = [
                "Xin chào mọi người, hôm nay mình muốn chia sẻ bí quyết ăn sáng tại tiệm tư vấn dinh dưỡng lúc đang soạn thực đơn",
                "Chiều qua một chị khách ngồi đối diện bị mắc kẹt cân nặng dù nhịn tinh bột suốt ba tuần",
                "Cứ cắt sạch cơm sáng để tối ưu cân nặng làm buổi chiều đói lả rồi ăn bù gấp đôi",
                "Làm tư vấn dinh dưỡng thật thì ăn đủ đạm buổi sáng mới giữ đường huyết êm, vì cơ thể không bị báo động thiếu chất",
                "Chính mình từng lập bảng năm bữa cầu kỳ cho khách rồi thấy ai cũng bỏ cuộc sau bốn ngày",
                "Sáng mai ăn đủ một bữa sáng có trứng hoặc sữa hạt rồi để ý tới bốn giờ chiều bụng vẫn êm không thèm đồ ngọt",
            ]
            md_text, meta = generate_script_markdown(prof, sample_answers)
            khung_res = soat_khung.check_khung_markdown(md_text)
            voice_res = verify_voice.verify_text(md_text, mode="thoai")

            os.makedirs(out_dir, exist_ok=True)
            md_path = os.path.join(out_dir, "test_kich_ban.md")
            html_path = os.path.join(out_dir, "test_kich_ban.html")
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(md_text)
            renderer_used = export_html_for_script(md_path, html_path, md_text, meta["topic_title"], prof)
            gu_home, gu_copy = save_or_update_student_gu(prof, meta, md_path, html_path, out_dir)

            # Nén kịch bản từ băng mẫu (không cần faster-whisper: dùng băng đã bóc sẵn)
            nen = nen_bang_ghi_am.nen_ban_bang(nen_bang_ghi_am.SAMPLE_SEGMENTS)
            md_nen, _meta_nen = generate_script_markdown(prof, nen["answers"], extras=nen["extras"])
            nen_khung = soat_khung.check_khung_markdown(md_nen)
            nen_voice = verify_voice.verify_text(md_nen, mode="thoai")
            nen_ok = (
                nen_khung["pass"] and nen_voice["pass"]
                and "que thăm" in md_nen and "miếng dán" in md_nen and "cứ tưởng" in md_nen
            )

            ok = (
                nen_ok
                and os.path.exists(prof_path)
                and khung_res["pass"]
                and khung_res["khuc_count"] == 8
                and voice_res["pass"]
                and os.path.exists(html_path)
                and "scroll-behavior: auto" in open(html_path, encoding="utf-8").read()
                and os.path.exists(gu_home)
                and os.path.exists(gu_copy)
            )
            print(json.dumps({
                "selftest_pass": ok,
                "nen_kich_ban_tu_bang": {"pass": nen_ok, "khung": nen_khung["pass"], "voice": nen_voice["pass"]},
                "khung": khung_res,
                "voice_pass": voice_res["pass"],
                "cleaned_count": len(meta["cleaned_log"]),
                "renderer": renderer_used,
                "gu_saved": os.path.basename(gu_home),
            }, ensure_ascii=False, indent=2))
            return 0 if ok else 1
        finally:
            if old_home is not None:
                os.environ["HOME"] = old_home
            else:
                os.environ.pop("HOME", None)


def _load_json_arg(val):
    if not val:
        return None
    if os.path.exists(val):
        return json.loads(open(val, "r", encoding="utf-8").read())
    return json.loads(val)


def _reexec_in_venv_if_needed():
    """--audio cần faster-whisper: nếu python đang chạy chưa có, tự chạy lại bằng venv của gói."""
    if nen_bang_ghi_am.have_faster_whisper():
        return
    venv_py = nen_bang_ghi_am._venv_python()
    if os.path.exists(venv_py) and os.path.realpath(sys.executable) != os.path.realpath(venv_py) \
            and not os.environ.get("K5_REEXEC"):
        os.environ["K5_REEXEC"] = "1"
        os.execv(venv_py, [venv_py, os.path.abspath(__file__)] + sys.argv[1:])
    print(
        "❌ Máy chưa có faster-whisper để bóc băng. Chạy lại bộ cài: bash cai_dat.sh --update "
        f"(cài vào {venv_py}).",
        file=sys.stderr,
    )
    sys.exit(2)


def nen_kich_ban_tu_audio(args, profile: dict, out_dir: str):
    """Nén file ghi âm: bóc băng → 6 chặng → hỏi bổ sung chặng trống (tối đa 2 câu)."""
    audio = os.path.abspath(os.path.expanduser(args.audio))
    if not os.path.exists(audio):
        print(f"❌ Không thấy file ghi âm: {audio}", file=sys.stderr)
        sys.exit(2)
    st_name = profile["student_name"]
    cache = nen_bang_ghi_am.sidecar_path(audio)
    if not (os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(audio)):
        _reexec_in_venv_if_needed()
        print(f"🎧 Đang bóc băng {os.path.basename(audio)} (faster-whisper · {args.whisper_model}) ...", flush=True)
    hint = f"Người nói làm nghề {profile['industry']}, xưng {profile['self_pronoun']}, gọi người nghe là {profile['audience_pronoun']}."
    data = nen_bang_ghi_am.transcribe(audio, args.whisper_model, hint=hint)
    res = nen_bang_ghi_am.nen_ban_bang(data["segments"])
    print(f"🗜️ Nén kịch bản từ băng ({data.get('duration', 0)} giây · {len(res['units'])} câu) — xếp vào 6 chặng:")
    print(nen_bang_ghi_am.tom_tat_chang(res))

    bo_sung = _load_json_arg(args.bo_sung_json) or {}
    if bo_sung:
        res = nen_bang_ghi_am.fill_followups(res, bo_sung)

    can_hoi = nen_bang_ghi_am.pick_followups(res["stages"], st_name, max_q=2)
    if can_hoi and not bo_sung:  # hỏi bổ sung đúng một lượt, tối đa 2 câu
        interactive = sys.stdin is not None and sys.stdin.isatty()
        if interactive:
            print(f"\nBăng còn thiếu {len(can_hoi)} chặng — {st_name} kể thêm giúp mình đúng chỗ này:")
            more = {}
            for q in can_hoi:
                ans = prompt_line(f"\n[{q['label']}]\n{q['cau_hoi']}\n> ", default="")
                if ans.strip():
                    more[str(q["chang"])] = ans
            res = nen_bang_ghi_am.fill_followups(res, more)
        else:
            # AI Agent (Antigravity / Gemini CLI / Claude Code): hỏi học viên rồi chạy lại kèm --bo-sung-json
            state_path = os.path.join(out_dir, os.path.splitext(os.path.basename(audio))[0] + ".can_hoi.json")
            payload = {
                "trang_thai": "CAN_HOI_BO_SUNG",
                "audio": audio,
                "can_hoi": can_hoi,
                "chay_lai": (
                    f'python3 "{os.path.abspath(__file__)}" --audio "{audio}" '
                    "--bo-sung-json '{" + ", ".join(f'"{q["chang"]}": "<lời kể>"' for q in can_hoi) + "}'"
                ),
            }
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
            print(json.dumps(payload, ensure_ascii=False, indent=1))
            sys.exit(3)

    still_empty = [st["label"] for st in res["stages"] if st["empty"]]
    if still_empty:
        print(f"ℹ️ Chặng còn trống sẽ dùng ý mẫu, nên sửa tay sau: {', '.join(still_empty)}")
    return res["answers"], res["extras"], {"audio": audio, "bang": nen_bang_ghi_am.sidecar_path(audio)}


def main():
    parser = argparse.ArgumentParser(
        description="Trợ lý Viết Kịch Bản Nói Tự Do 8 Khúc & Tự Học Văn Phong Học Viên"
    )
    parser.add_argument("--reset-profile", action="store_true", help="Hỏi và thiết lập lại tên, xưng hô, ngành nghề")
    parser.add_argument("--name", help="Tên học viên (tùy chọn khi gọi từ AI Agent)")
    parser.add_argument("--pronoun", help="Cách xưng hô, ví dụ: 'mình - mọi người'")
    parser.add_argument("--industry", help="Ngành nghề của học viên")
    parser.add_argument("--answers-json", help="Chuỗi JSON mảng 6 câu trả lời hoặc đường dẫn file .json")
    parser.add_argument("--out-dir", default=None, help="Thư mục xuất kịch bản (.md, .html, GU_<Ten>.md)")
    parser.add_argument("--slug", default=None, help="Tên file gợi ý (không kèm đuôi)")
    parser.add_argument("--save-gu", choices=["ask", "yes", "no"], default="ask", help="Chế độ lưu GU_<Ten>.md cuối phiên")
    parser.add_argument("--selftest", action="store_true", help="Chạy tự kiểm toàn luồng trong thư mục tạm")
    parser.add_argument("--audio", help="Nén kịch bản từ file ghi âm (.m4a/.mp3/.wav...): bóc băng rồi xếp vào 6 chặng")
    parser.add_argument("--whisper-model", default=os.environ.get("K5_WHISPER_MODEL", "small"),
                        help="Cỡ mô hình faster-whisper (tiny/base/small/medium), mặc định small")
    parser.add_argument("--bo-sung-json", help='Lời kể bổ sung cho chặng trống, JSON {"<số chặng 1-6>": "..."} hoặc đường dẫn .json')

    args = parser.parse_args()

    if args.selftest:
        sys.exit(run_selftest())

    home = get_home_dir()
    out_dir = args.out_dir or os.path.join(home, "Desktop", "K5_Studio", "04_Kich_Ban_HTML")
    os.makedirs(out_dir, exist_ok=True)

    profile, _profile_path = load_or_init_profile(
        reset_profile=args.reset_profile,
        cli_name=args.name,
        cli_pronoun=args.pronoun,
        cli_industry=args.industry,
    )
    st_name = profile["student_name"]

    gu_path, gu_info = load_existing_gu_summary(st_name)
    if gu_info:
        print(
            f"📚 Đã nạp văn phong cũ từ {os.path.basename(gu_path)} "
            f"({gu_info['approved_count']} kịch bản đã lưu) — giữ đúng nhịp nói của {st_name}."
        )

    preset_answers = None
    if args.answers_json:
        if os.path.exists(args.answers_json):
            preset_answers = json.loads(open(args.answers_json, "r", encoding="utf-8").read())
        else:
            preset_answers = json.loads(args.answers_json)

    extras = None
    nen_info = None
    if args.audio:
        raw_answers, extras, nen_info = nen_kich_ban_tu_audio(args, profile, out_dir)
    else:
        raw_answers = ask_6_psych_questions(profile, preset_answers=preset_answers)
    md_text, meta = generate_script_markdown(
        profile, raw_answers, gu_path=gu_path if gu_info else None, extras=extras
    )

    # Tự kiểm định qua soat_khung.py & verify_voice.py --mode thoai
    khung_res = soat_khung.check_khung_markdown(md_text)
    voice_res = verify_voice.verify_text(md_text, gu_path=gu_path if gu_info else None, mode="thoai")

    date_prefix = datetime.datetime.now().strftime("%Y%m%d")
    base_slug = args.slug or f"{date_prefix}_{slugify_vi(meta['topic_title'])}"
    if nen_info and not args.slug:
        base_slug = f"{date_prefix}_nen_{slugify_vi(meta['topic_title'])}"
    md_path = os.path.join(out_dir, f"{base_slug}.md")
    html_path = os.path.join(out_dir, f"{base_slug}.html")

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_text)

    renderer_used = export_html_for_script(md_path, html_path, md_text, meta["topic_title"], profile)

    print("\n════════════════════════════════════════════════════════════")
    print(md_text)
    print("════════════════════════════════════════════════════════════")
    print(
        f"🔎 Soát Khung Câu Hỏi Nối: {'ĐẠT' if khung_res['pass'] else 'TRƯỢT'} "
        f"({khung_res['khuc_count']} khúc · {len(khung_res['errors'])} lỗi · {len(khung_res['warnings'])} cảnh báo)"
    )
    print(
        f"🔎 Kiểm định Văn Phong (thoai): {'PASS' if voice_res['pass'] else 'FAIL'} "
        f"({len(voice_res['violations'])} từ cấm)"
    )
    print(f"📄 File kịch bản Markdown : {md_path}")
    print(f"🌐 Bản HTML in/cầm đi quay: {html_path} (engine: {renderer_used})")
    if nen_info:
        print(f"🎧 Băng đã bóc (giữ để chạy lại nhanh): {nen_info['bang']}")

    should_save = False
    if args.save_gu == "yes":
        should_save = True
    elif args.save_gu == "no":
        should_save = False
    else:
        ans_save = prompt_line(
            f"\nCó lưu cách viết này vào văn phong của {st_name} không? (c/k): ",
            default="k",
        )
        if ans_save.strip().lower() in ("c", "co", "có", "y", "yes", "1", "ok"):
            should_save = True

    if should_save:
        gu_home, gu_copy = save_or_update_student_gu(profile, meta, md_path, html_path, out_dir)
        print(f"✅ Đã lưu sổ văn phong của {st_name} tại: {gu_home}")
        if os.path.abspath(gu_home) != os.path.abspath(gu_copy):
            print(f"✅ Bản sao tại thư mục kịch bản: {gu_copy}")
    else:
        print(f"ℹ️ Chưa lưu vào sổ văn phong riêng của {st_name} ở lượt này.")

    if not khung_res["pass"] or not voice_res["pass"]:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
