#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bộ kiểm định văn phong thực chiến (Voice Linter) dành cho học viên.
- Đọc động bảng từ cấm ../resources/blacklist.md + quy tắc ngữ cảnh ../resources/blacklist.yaml.
- Tự động nạp thêm từ cấm & quy tắc riêng trong $HOME/.k5_studio/gu/GU_<Ten>.md (nếu có).
- Chuẩn hóa Unicode NFC toàn trình, chống lọt dấu tiếng Việt tổ hợp.
- Hỗ trợ 4 chế độ văn phong (--mode giaima | thoai | micro | tusu).
- Không chứa bất kỳ đường dẫn cứng nào tới máy cá nhân bên ngoài.
"""

import argparse
import glob
import json
import math
import os
import re
import sys
import unicodedata

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_BLACKLIST_PATH = os.path.join(SKILL_ROOT, "resources", "blacklist.md")
DEFAULT_YAML_PATH = os.path.join(SKILL_ROOT, "resources", "blacklist.yaml")
DEFAULT_IMAGE_LEDGER_PATH = os.path.join(SKILL_ROOT, "resources", "image_ledger.json")

AMBIGUOUS_SINGLE_WORDS = {
    "chạm", "ông", "quy", "trình", "ma", "trận", "tầng", "khái", "niệm",
}

FALLBACK_SCOPED_REGEX_RULES = [
    {
        "id": "quy_trinh_n_buoc",
        "pattern": r"(?<!\w)quy\s+trình\s+\d+\s+bước(?!\w)",
        "scope": ("giaima", "thoai", "micro"),
        "suggestion": "4 bước làm tại bàn / Cách làm N bước gọn nhẹ",
    },
    {
        "id": "cham_noi_dau_cam_xuc",
        "pattern": r"(?<!\w)chạm\s+(?:đáy\s+cảm\s+xúc|vào\s+nỗi\s+đau|đúng\s+nỗi\s+đau|đến\s+trái\s+tim|tới\s+cảm\s+xúc)(?!\w)",
        "scope": ("giaima", "thoai", "micro"),
        "suggestion": "Nói trúng tim đen / Gọi đúng tên vấn đề khách đang gặp",
    },
    {
        "id": "tang_2_5_spoken",
        "pattern": r"(?<!\w)(?:tầng|khái\s+niệm)\s+2\.5(?!\w)",
        "scope": ("thoai", "micro"),
        "suggestion": "Chỗ khó nói giấu kín / Cái cớ giữ thể diện (Không dùng số thập phân 2.5 khi nói với người mới)",
    },
    {
        "id": "xung_ong_suong_sa",
        "pattern": r"(?<!đàn\s)(?<!ông\s)(?<!cụ\s)(?<!cha\s)(?<!nhà\s)(?<!mấy\s)(?<!các\s)\bông\s+(?:ơi|à|nghĩ|tưởng|bảo|xem|cứ|nào|tướng)\b",
        "scope": ("giaima", "thoai", "micro"),
        "suggestion": "Ai / Người nào / Khách nào / Bạn",
    },
    {
        "id": "ma_tran_sao_rong",
        "pattern": r"(?<!\w)ma\s+trận\s+(?:nội\s+dung|phân\s+cảnh|kịch\s+bản|bán\s+hàng|chuyển\s+đổi|ngữ\s+nghĩa|18\s+phản\s+xạ)(?!\w)",
        "scope": ("giaima", "thoai", "micro"),
        "suggestion": "Bảng đối chiếu / Bộ khung tham khảo / Bảng tra theo nghĩa",
    },
]

HEDGE_WORDS = [
    "có thể nói rằng",
    "dường như",
    "phần nào",
    "tương đối",
    "ở một mức độ",
    "nhìn chung",
]


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def _get_home_dir() -> str:
    return os.environ.get("HOME") or os.path.expanduser("~")


def _unquote_yaml_scalar(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            return json.loads(s)
        except Exception:
            return s[1:-1]
    return s


def load_yaml_scoped_rules(yaml_path=DEFAULT_YAML_PATH):
    """Đọc danh sách scoped_rules từ blacklist.yaml (hỗ trợ cả PyYAML lẫn parser stdlib thuần)."""
    if not yaml_path or not os.path.exists(yaml_path):
        return list(FALLBACK_SCOPED_REGEX_RULES)

    raw = _nfc(open(yaml_path, "r", encoding="utf-8").read())

    # Ưu tiên PyYAML nếu môi trường có cài sẵn, nếu không dùng bộ đọc stdlib
    parsed_items = None
    try:
        import yaml as _pyyaml  # type: ignore
        data = _pyyaml.safe_load(raw)
        if isinstance(data, dict) and isinstance(data.get("scoped_rules"), list):
            parsed_items = data["scoped_rules"]
    except Exception:
        parsed_items = None

    if parsed_items is None:
        parsed_items = []
        current = None
        for raw_ln in raw.splitlines():
            ln = raw_ln.strip()
            if not ln or ln.startswith("#") or ln == "scoped_rules:":
                continue
            m_id = re.match(r"^-\s+id:\s*(.+)$", ln)
            if m_id:
                if current and current.get("pattern"):
                    parsed_items.append(current)
                current = {"id": _unquote_yaml_scalar(m_id.group(1))}
                continue
            if current is None:
                continue
            m_kv = re.match(r"^([a-zA-Z_]+):\s*(.+)$", ln)
            if m_kv:
                k, v = m_kv.group(1).strip(), m_kv.group(2).strip()
                if k == "scope":
                    inner = v.strip("[]")
                    current["scope"] = [
                        _unquote_yaml_scalar(x) for x in inner.split(",") if x.strip()
                    ]
                else:
                    current[k] = _unquote_yaml_scalar(v)
        if current and current.get("pattern"):
            parsed_items.append(current)

    rules = []
    seen_ids = set()
    for it in parsed_items:
        if not isinstance(it, dict) or not it.get("pattern"):
            continue
        rid = str(it.get("id") or f"yaml_rule_{len(rules) + 1}").strip()
        if rid in seen_ids:
            continue
        seen_ids.add(rid)
        sc = it.get("scope") or ["giaima", "thoai"]
        if isinstance(sc, str):
            sc = [sc]
        rules.append({
            "id": rid,
            "pattern": str(it["pattern"]),
            "scope": tuple(str(x).strip().lower() for x in sc if str(x).strip()),
            "suggestion": str(it.get("suggestion") or "Diễn đạt lại bằng ngôn ngữ đời thường mộc mạc"),
        })

    return rules if rules else list(FALLBACK_SCOPED_REGEX_RULES)


def discover_student_gu_paths(explicit_gu_path=None):
    """Tự động tìm file GU_<Ten>.md của học viên trong $HOME/.k5_studio/gu/."""
    paths = []
    if explicit_gu_path and os.path.exists(explicit_gu_path):
        paths.append(os.path.abspath(explicit_gu_path))

    k5_dir = os.path.join(_get_home_dir(), ".k5_studio")
    gu_dir = os.path.join(k5_dir, "gu")
    profile_path = os.path.join(k5_dir, "profile.json")

    if os.path.exists(profile_path):
        try:
            prof = json.loads(open(profile_path, "r", encoding="utf-8").read())
            st_name = (prof.get("student_name") or prof.get("name") or "").strip()
            if st_name:
                safe_name = re.sub(r"[^\wÀ-ỹ\-]+", "_", st_name).strip("_")
                cand = os.path.join(gu_dir, f"GU_{safe_name}.md")
                if os.path.exists(cand) and os.path.abspath(cand) not in paths:
                    paths.append(os.path.abspath(cand))
        except Exception:
            pass

    if os.path.isdir(gu_dir):
        for p in sorted(glob.glob(os.path.join(gu_dir, "GU_*.md"))):
            ap = os.path.abspath(p)
            if ap not in paths:
                paths.append(ap)

    return paths


def is_title_case_vi(text: str, min_words: int = 4) -> bool:
    s = _nfc(text).strip()
    if not s or s.isupper():
        return False
    clean = re.sub(r"[^\w\sÀ-ỹ]", " ", s, flags=re.UNICODE).strip()
    words = [w for w in clean.split() if len(w) > 1 and not w.isupper() and not w.isdigit()]
    if len(words) < min_words:
        return False
    cap_count = sum(1 for w in words if w[0].isupper())
    return (cap_count / len(words)) >= 0.75


def strip_negative_examples_from_markdown(md_text: str) -> str:
    cleaned_lines = []
    in_ignore_block = False

    for raw_line in _nfc(md_text).splitlines():
        s = raw_line.strip()
        if s.startswith("```voice-ignore") or s.startswith("<!-- voice-ignore-start"):
            in_ignore_block = True
            continue
        if in_ignore_block:
            if s.startswith("```") or s.startswith("<!-- voice-ignore-end"):
                in_ignore_block = False
            continue

        if s.startswith("|") and "❌" in s:
            cells = [c.strip() for c in s.strip("|").split("|")]
            kept_cells = [c for c in cells if "❌" not in c and "TUYỆT ĐỐI CẤM" not in c.upper()]
            if kept_cells:
                cleaned_lines.append(" | ".join(kept_cells))
            continue

        if (
            "❌" in s
            or re.match(r"^(?:[-*•]\s*)?\*\*?(?:CẤM|TUYỆT ĐỐI CẤM|Tránh|Ví dụ sai|Không dùng|Sổ đen|Từ cấm)\b", s, flags=re.IGNORECASE)
            or "không dùng:" in s.lower()
            or "tuyệt đối cấm" in s.lower()
            or "cấm dùng" in s.lower()
            or "thay vì nói" in s.lower()
            or "thay vì viết" in s.lower()
            or "thay vì bắt" in s.lower()
        ):
            continue

        cleaned_lines.append(raw_line)

    return "\n".join(cleaned_lines)


def parse_blacklist(md_path=DEFAULT_BLACKLIST_PATH):
    if not os.path.exists(md_path):
        raise FileNotFoundError(f"Không tìm thấy file blacklist: {md_path}")

    rules = []
    with open(md_path, "r", encoding="utf-8") as f:
        for line in f:
            line = _nfc(line).strip()
            if not line.startswith("|") or ":---" in line:
                continue
            parts = [p.strip() for p in line.strip("|").split("|")]
            if len(parts) < 2:
                continue
            col_bad, col_good = parts[0], parts[1]
            u_bad = col_bad.upper()
            if "TUYỆT ĐỐI CẤM" in u_bad or "TỪ TRÁNH DÙNG" in u_bad or "TỪ CẤM RIÊNG" in u_bad:
                continue

            suggestion = re.sub(r"^[✅❌\s\*]+", "", col_good)
            suggestion = re.sub(r"[\*\s]+$", "", suggestion).strip()

            raw_bad = re.sub(r"^[❌✅\s\*]+", "", col_bad)
            raw_bad = re.sub(r"[\*\s]+$", "", raw_bad).strip()
            if not raw_bad or raw_bad in ("(chưa có)", "—", "-"):
                continue

            candidates = []
            quoted = re.findall(r'"([^"]+)"', raw_bad)
            for q in quoted:
                q_clean = q.strip()
                if q_clean:
                    candidates.append(q_clean)

            paren_match = re.match(r"^([^(]+)(?:\(([^)]*)\))?", raw_bad)
            if paren_match:
                head = paren_match.group(1).strip()
                inside = (paren_match.group(2) or "").strip()

                if "..." in inside:
                    inside_clean = inside.replace("...", "")
                    for item in inside_clean.split(","):
                        it = item.strip()
                        if it and len(it.split()) >= 2:
                            candidates.append(it)

                if not quoted:
                    head_clean = head.replace("...", "").strip()
                    for piece in head_clean.split("/"):
                        p = piece.strip()
                        if not p:
                            continue
                        p = re.sub(r"\s+X\s+bên dưới$", "", p, flags=re.IGNORECASE).strip()
                        if not p:
                            continue
                        if len(p.split()) == 1 and p.lower() in AMBIGUOUS_SINGLE_WORDS:
                            continue
                        candidates.append(p)

            seen = set()
            unique_candidates = []
            for c in sorted(candidates, key=lambda x: len(x), reverse=True):
                cl = c.lower()
                if cl not in seen:
                    seen.add(cl)
                    unique_candidates.append(c)

            if unique_candidates:
                rules.append({
                    "words": unique_candidates,
                    "suggestion": suggestion or "Dùng cách nói đời thường của người làm nghề",
                    "raw_forbidden": raw_bad,
                })

    return rules


def load_student_gu_custom_rules(gu_paths):
    """Đọc từ cấm riêng (bảng Markdown, danh sách gạch đầu dòng, hoặc JSON regex) từ GU_<Ten>.md."""
    word_rules = []
    regex_rules = []

    for gpath in gu_paths or []:
        if not os.path.exists(gpath):
            continue
        try:
            word_rules.extend(parse_blacklist(gpath))
        except Exception:
            pass

        try:
            raw = _nfc(open(gpath, "r", encoding="utf-8", errors="ignore").read())
            # 1) Khối JSON regex tùy chỉnh (nếu có)
            for m in re.finditer(r"```json\s*\n(.*?)\n```", raw, flags=re.S | re.I):
                items = json.loads(m.group(1))
                if isinstance(items, list):
                    for it in items:
                        if isinstance(it, dict) and it.get("pattern"):
                            regex_rules.append({
                                "id": it.get("id") or "gu_hoc_vien_custom",
                                "pattern": str(it["pattern"]),
                                "scope": tuple(it.get("scope") or ("giaima", "thoai", "micro", "tusu")),
                                "suggestion": str(it.get("suggestion") or f"Theo sổ văn phong {os.path.basename(gpath)}"),
                            })

            # 2) Mục "## ... Từ cấm riêng" dạng gạch đầu dòng: - ❌ từ cấm -> gợi ý
            m_sec = re.search(r"##[^\n]*Từ\s+cấm\s+riêng[^\n]*\n(.*?)(?=\n##\s|\Z)", raw, flags=re.S | re.I)
            if m_sec:
                for ln in m_sec.group(1).splitlines():
                    s = ln.strip()
                    if not s.startswith(("-", "*")):
                        continue
                    s_clean = re.sub(r"^[-*•\s❌]+", "", s).strip()
                    m_arrow = re.split(r"\s*(?:->|→|:)\s*", s_clean, maxsplit=1)
                    bad_phrase = m_arrow[0].strip(" *_\"“”")
                    good_phrase = (
                        m_arrow[1].strip(" *_")
                        if len(m_arrow) > 1 and m_arrow[1].strip()
                        else f"Tránh dùng theo sổ văn phong {os.path.basename(gpath)}"
                    )
                    if bad_phrase and bad_phrase.lower() not in AMBIGUOUS_SINGLE_WORDS and bad_phrase not in ("(chưa có)", "—"):
                        word_rules.append({
                            "words": [bad_phrase],
                            "suggestion": good_phrase,
                            "raw_forbidden": bad_phrase,
                        })
        except Exception:
            pass

    return word_rules, regex_rules


def extract_text_from_file(filepath, scan_examples=False):
    with open(filepath, "r", encoding="utf-8") as f:
        content = _nfc(f.read())

    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".html":
        content = re.sub(r"<script\b[^>]*>.*?</script>", " ", content, flags=re.DOTALL | re.IGNORECASE)
        content = re.sub(r"<style\b[^>]*>.*?</style>", " ", content, flags=re.DOTALL | re.IGNORECASE)
        content = re.sub(r"<[^>]+>", " ", content)
        content = re.sub(r"\s+", " ", content)
    elif scan_examples and ext in (".md", ".txt"):
        content = strip_negative_examples_from_markdown(content)
    return content


def get_context(text, start, end, window=45):
    s = max(0, start - window)
    e = min(len(text), end + window)
    snippet = text[s:e].replace("\n", " ").strip()
    if s > 0:
        snippet = "..." + snippet
    if e < len(text):
        snippet = snippet + "..."
    return snippet


ZERO_WARMUP_OPENER_RE = re.compile(
    r"^\s*(?:"
    r"Chào\s+(?:bạn|anh|chị|các\s+bạn|mọi\s+người|cả\s+nhà)\b|"
    r"Xin\s+chào\b|"
    r"Hôm\s+nay\s+(?:mình|tôi|em|chúng\s+ta)\s+(?:muốn|sẽ|xin|chia\s+sẻ|nói|kể|giới\s+thiệu|cùng|mang|bàn|tìm\s+hiểu)\b|"
    r"Trong\s+thời\s+đại\b|"
    r"Bạn\s+có\s+bao\s+giờ\b|"
    r"Như\s+chúng\s+ta\s+đã\s+biết\b|"
    r"Có\s+thể\s+nói(?:\s+rằng)?\b"
    r")",
    flags=re.IGNORECASE | re.UNICODE,
)

CAUSAL_CONNECTOR_RE = re.compile(
    r"\b(?:vì|bởi\s+vì|nên|nghĩa\s+là|bởi|do\s+đó|dẫn\s+đến|thực\s+chất\s+là|bản\s+chất\s+là)\b",
    flags=re.IGNORECASE | re.UNICODE,
)

CONTRAST_FORMULA_RE = re.compile(
    r"không\s+phải\b[^.!?\n]{1,120}?\bmà\s+là\b",
    flags=re.IGNORECASE | re.UNICODE,
)

TUSU_EXPLAIN_METAPHOR_RE = re.compile(
    r"(?:"
    r"giống\s+như\s+[^.!?\n]{5,70}?\b(?:mới\s+ngân|thì\s+mới|cứ\s+tự\s+nhiên)|"
    r"điều\s+đó\s+cho\s+thấy|"
    r"chứng\s+tỏ\s+rằng|"
    r"thực\s+chất\s+là\s+khi|"
    r"quy\s+luật\s+(?:đó|tự\s+nhiên)|"
    r"hệ\s+thần\s+kinh\s+sẽ|"
    r"trạng\s+thái\s+an\s+toàn|"
    r"sức\s+mạnh\s+chữa\s+lành|"
    r"đủ\s+các\s+cung\s+bậc\s+cảm\s+xúc|"
    r"vừa\s+kịp\s+chín\s+tới\s+thì\s+đã\s+đến\s+đích"
    r")",
    flags=re.IGNORECASE | re.UNICODE,
)

TUSU_EMOTION_DEFENSE_RE = re.compile(
    r"(?:"
    r"không\s+phải\s+(?:buồn|vui|khóc|tiếc|cô\s+đơn|kỹ\s+thuật)[^.!?\n]{1,90}?\bmà\s+là\b|"
    r"mắt\s+[^.!?\n]{0,20}?rưng\s+rưng\s*[.,—\-]\s*không\s+phải"
    r")",
    flags=re.IGNORECASE | re.UNICODE,
)

TUSU_COHORT_COMPARE_RE = re.compile(
    r"(?:"
    r"khóa\s+thứ\s+hai\s*,\s*khóa\s+thứ\s+ba|"
    r"lần\s+thứ\s+tư(?:\s+này)?\s*,\s*mình\s+không\s+(?:còn\s+)?giật\s+mình\s+nữa|"
    r"so\s+với\s+các\s+khóa\s+trước"
    r")",
    flags=re.IGNORECASE | re.UNICODE,
)

TUSU_CATALOG_LISTING_RE = re.compile(
    r"(?:\b(?:những|các|chiếc|cái|con|rặng|dòng|bầu|đám|ánh)\s+\w+(?:\s+\w+)?\s*,\s*){4,}",
    flags=re.IGNORECASE | re.UNICODE,
)

TUSU_LABEL_ADVERBS_RE = re.compile(
    r"\b(?:vô\s+cùng|thật\s+sự\s+biết\s+ơn|đầy\s+nhiệt\s+huyết|phần\s+nào|tương\s+đối|sâu\s+sắc|tuyệt\s+vời)\b",
    flags=re.IGNORECASE | re.UNICODE,
)

TUSU_PHYSICAL_TOKENS_RE = re.compile(
    r"\b(?:"
    r"bàn|cốc|chén|trà|cafe|cà\s+phê|ghế|sofa|khăn|bụi|hồ|xưởng|quầy|vườn|điện\s+thoại|sảnh|"
    r"cửa\s+kính|ban\s+công|khóm\s+trúc|rặng\s+cây|cây|hoa|lá|nắng|gió|mưa|sông|cầu|"
    r"màn\s+hình|bút|tờ\s+giấy|củ\s+sạc|ổ\s+cắm|đèn|xe|mũ\s+bảo\s+hiểm|máy\s+ảnh|ống\s+kính|"
    r"bắt\s+tay|chạm|ôm|rót|kéo\s+ghế|ngồi\s+xuống|đứng\s+lại|tắt\s+đèn|bước\s+vào|chạy\s+xe"
    r")\b",
    flags=re.IGNORECASE | re.UNICODE,
)


def load_image_ledger_phrases(ledger_path=DEFAULT_IMAGE_LEDGER_PATH):
    if not ledger_path or not os.path.exists(ledger_path):
        return []
    try:
        with open(ledger_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        win = int(data.get("cooldown_articles", 10))
        articles = (data.get("recent_articles") or [])[-win:]
        phrases = []
        for art in articles:
            for sig in art.get("signature_images") or []:
                s_clean = _nfc(sig).strip()
                if s_clean:
                    phrases.append((s_clean, art.get("title") or art.get("article_id") or "bài trước"))
        return phrases
    except Exception:
        return []


def compute_tusu_metrics(target_text, channel="auto", allow_ledger_reuse=False, ledger_path=DEFAULT_IMAGE_LEDGER_PATH):
    clean_body_lines = []
    for raw_ln in target_text.splitlines():
        s_ln = raw_ln.strip()
        if not s_ln or s_ln.startswith("#") or s_ln.startswith("📌") or s_ln.startswith("🧠") or s_ln.startswith("✍️"):
            continue
        clean_body_lines.append(s_ln)
    body_text = "\n".join(clean_body_lines).strip()
    words = body_text.split()
    w_cnt = len(words)

    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+|\n+", body_text) if len(s.strip().split()) >= 2]
    sent_lens = [len(s.split()) for s in sents]
    mean_l = (sum(sent_lens) / len(sent_lens)) if sent_lens else 1.0
    std_l = math.sqrt(sum((x - mean_l) ** 2 for x in sent_lens) / len(sent_lens)) if sent_lens else 0.0
    cv = std_l / max(1.0, mean_l)

    hard_violations = []
    soft_warnings = []

    for m in TUSU_EXPLAIN_METAPHOR_RE.finditer(body_text):
        s_i, e_i = m.span()
        hard_violations.append({
            "word": m.group(0),
            "rule_word": "TUSU_EXPLAIN_METAPHOR",
            "suggestion": "Trong văn Tự sự (tusu), không giải thích cơ chế hay giảng đạo lý bằng ẩn dụ sách vở. Hãy dừng lại ở cảnh thật để người đọc tự cảm!",
            "context": get_context(body_text, s_i, e_i),
        })

    for m in TUSU_EMOTION_DEFENSE_RE.finditer(body_text):
        s_i, e_i = m.span()
        hard_violations.append({
            "word": m.group(0),
            "rule_word": "TUSU_EMOTION_DEFENSE",
            "suggestion": "Tránh gọi tên và bào chữa cảm xúc ('mắt rưng rưng, không phải buồn mà là...'). Hãy tả cảnh vật hoặc cử chỉ cơ thể thay thế!",
            "context": get_context(body_text, s_i, e_i),
        })

    for m in TUSU_COHORT_COMPARE_RE.finditer(body_text):
        s_i, e_i = m.span()
        hard_violations.append({
            "word": m.group(0),
            "rule_word": "TUSU_COHORT_COMPARE",
            "suggestion": "Không đếm hay so sánh các đợt cũ làm người đối diện hiện tại thấy xa cách.",
            "context": get_context(body_text, s_i, e_i),
        })

    for m in TUSU_CATALOG_LISTING_RE.finditer(body_text):
        s_i, e_i = m.span()
        hard_violations.append({
            "word": m.group(0),
            "rule_word": "TUSU_CATALOG_LISTING",
            "suggestion": "Không liệt kê danh sách >= 4 đồ vật/cảnh vật liên tiếp bằng dấu phẩy. Mỗi chi tiết gắn với một hành động cụ thể!",
            "context": get_context(body_text, s_i, e_i),
        })

    if channel == "fb_video" and w_cnt > 260:
        hard_violations.append({
            "word": f"{w_cnt} từ (Kênh fb_video)",
            "rule_word": "TUSU_CHANNEL_OVERFLOW",
            "suggestion": f"Bài đăng kèm Video dài {w_cnt} từ (vượt trần 260 từ). Nên gói gọn trong 150-200 từ!",
            "context": body_text[:110],
        })

    if not allow_ledger_reuse:
        for sig_phrase, src_title in load_image_ledger_phrases(ledger_path):
            m_sig = re.search(rf"(?<!\w){re.escape(sig_phrase)}(?!\w)", body_text, flags=re.IGNORECASE | re.UNICODE)
            if m_sig:
                s_i, e_i = m_sig.span()
                hard_violations.append({
                    "word": m_sig.group(0),
                    "rule_word": "TUSU_IMAGE_REUSE",
                    "suggestion": f"Hình ảnh '{sig_phrase}' đã dùng trong '{src_title}'. Hãy chọn chi tiết thật của buổi mới!",
                    "context": get_context(body_text, s_i, e_i),
                })

    phys_hits = TUSU_PHYSICAL_TOKENS_RE.findall(body_text)
    phys_rate = (len(phys_hits) * 100.0) / max(1, w_cnt)
    phys_sat = min(phys_rate, 6.0) / 6.0

    label_hits = TUSU_LABEL_ADVERBS_RE.findall(body_text)
    if label_hits:
        soft_warnings.append(
            f"[TUSU_LABEL_ADVERBS] Phát hiện phó từ tô vẽ cảm xúc ({', '.join(sorted(set(label_hits)))}). Nên tả bằng động từ và vật thể thật."
        )

    if len(sents) >= 6 and cv < 0.35:
        soft_warnings.append(
            f"[TUSU_FLAT_RHYTHM] Hệ số biến thiên độ dài câu CV = {cv:.2f} (< 0.35). Hãy đan xen câu dài tả cảnh với câu ngắn 4-6 từ để tạo nhịp thở."
        )

    last_sent_phys = 1.0 if (sents and TUSU_PHYSICAL_TOKENS_RE.search(sents[-1])) else 0.0
    soft_score = round(
        0.30
        + 0.35 * phys_sat
        + 0.20 * min(cv / 0.50, 1.0)
        + 0.15 * last_sent_phys
        - 0.12 * len(label_hits)
        - 0.35 * len(hard_violations),
        3,
    )

    if w_cnt >= 30 and soft_score < 0.45 and not hard_violations:
        soft_warnings.append(
            f"[TUSU_LOW_SENSORY_SCORE] Điểm tự sự mềm = {soft_score:.2f} (< 0.45, mật độ chi tiết vật lý = {phys_rate:.1f}/100 từ). Cần thêm đồ vật/cử chỉ nhìn thấy được."
        )

    metrics = {
        "tusu_score": soft_score,
        "word_count": w_cnt,
        "sentence_count": len(sents),
        "cv_sentence_length": round(cv, 3),
        "phys_density_per_100w": round(phys_rate, 2),
        "channel": channel,
    }
    return hard_violations, soft_warnings, metrics


def check_structure(target_text, norm_mode):
    """Kiểm định cấu trúc lập luận & nhịp câu thoại (Zero Warm-up, độ dài câu thoại, mật độ nhân quả, chống lạm dụng khuôn)."""
    struct_violations = []
    struct_warnings = []

    if norm_mode in ("giaima", "thoai"):
        first_body_line = ""
        for raw_ln in target_text.splitlines():
            s_ln = raw_ln.strip()
            if (
                not s_ln
                or s_ln.startswith("#")
                or s_ln.startswith("---")
                or s_ln.startswith(">")
                or s_ln.startswith("|")
                or s_ln.startswith("📌")
                or s_ln.startswith("🧠")
            ):
                continue
            s_ln_clean = re.sub(r"^[\s>*•\-\d.)\"'“‘]+", "", s_ln).strip()
            if len(s_ln_clean) >= 8:
                first_body_line = s_ln_clean
                break

        if first_body_line:
            m_warm = ZERO_WARMUP_OPENER_RE.search(first_body_line)
            if m_warm:
                struct_violations.append({
                    "word": m_warm.group(0),
                    "rule_word": "ZERO_WARMUP",
                    "suggestion": "Vào thẳng kết luận cốt lõi hoặc lát cắt hiện trường ngay ở câu 1 (Zero Warm-up). Tránh mở bài rào đón/chào hỏi!",
                    "context": first_body_line[:110],
                })

    if norm_mode == "thoai":
        for raw_ln in target_text.splitlines():
            ln_strip = raw_ln.strip()
            if (
                not ln_strip
                or ln_strip.startswith("#")
                or ln_strip.startswith("|")
                or ln_strip.startswith(">")
                or ln_strip.startswith("```")
            ):
                continue
            for sent in re.split(r"(?<=[.!?…])\s+|→\s*", ln_strip):
                s_clean = re.sub(r"^[\s>*•\-\d.)↪❓\"'“‘]+", "", sent).strip()
                s_clean = re.sub(r"[\"*”’]+$", "", s_clean).strip()
                if not s_clean or s_clean.startswith("#"):
                    continue
                words = s_clean.split()
                if len(words) > 40:
                    struct_violations.append({
                        "word": " ".join(words[:10]) + " ...",
                        "rule_word": "THOAI_SENTENCE_TOO_LONG",
                        "suggestion": f"Câu thoại dài {len(words)} từ (> 40 từ) gây hụt hơi khi quay video. Tách mỗi dòng một ý.",
                        "context": s_clean[:120],
                    })
                elif len(words) > 32:
                    struct_warnings.append(
                        f"[THOAI_CAU_DAI] Câu {len(words)} từ: soát xem còn đúng 1 ý không, ôm 2 ý thì nên tách gọn. « {s_clean[:80]} »"
                    )

    if norm_mode == "giaima":
        all_words = target_text.split()
        word_cnt = len(all_words)
        if word_cnt >= 150:
            causal_hits = len(CAUSAL_CONNECTOR_RE.findall(target_text))
            expected_min = max(1, word_cnt // 150)
            if causal_hits < expected_min:
                struct_warnings.append(
                    f"[LOW_CAUSAL_DENSITY] Bài dài {word_cnt} từ nhưng chỉ có {causal_hits} liên từ nhân quả (vì/nên/nghĩa là/do đó). Cần giải thích cơ chế rõ hơn."
                )

        window_size = 300
        max_formula_in_win = 0
        if word_cnt <= window_size:
            max_formula_in_win = len(CONTRAST_FORMULA_RE.findall(target_text))
        else:
            for start_i in range(0, word_cnt - window_size + 1, 100):
                chunk_str = " ".join(all_words[start_i:start_i + window_size])
                cnt_f = len(CONTRAST_FORMULA_RE.findall(chunk_str))
                if cnt_f > max_formula_in_win:
                    max_formula_in_win = cnt_f
        if max_formula_in_win > 3:
            struct_warnings.append(
                f"[FORMULA_OVERUSE] Lặp cấu trúc 'Không phải... mà là...' {max_formula_in_win} lần trong 300 từ (tối đa 3 lần để tránh văn mẫu)."
            )

    return struct_violations, struct_warnings


def verify_text(
    text,
    blacklist_path=DEFAULT_BLACKLIST_PATH,
    yaml_path=DEFAULT_YAML_PATH,
    gu_path=None,
    mode="giaima",
    ignore_neg_examples=False,
    channel="auto",
    allow_ledger_reuse=False,
):
    norm_mode = (mode or "giaima").strip().lower()
    if norm_mode not in ("giaima", "thoai", "micro", "tusu"):
        norm_mode = "giaima"

    raw_text = _nfc(text or "")
    target_text = strip_negative_examples_from_markdown(raw_text) if ignore_neg_examples else raw_text

    rules = parse_blacklist(blacklist_path)
    scoped_rules = load_yaml_scoped_rules(yaml_path)

    gu_paths = discover_student_gu_paths(gu_path)
    custom_word_rules, custom_regex_rules = load_student_gu_custom_rules(gu_paths)
    if custom_word_rules:
        rules = custom_word_rules + rules
    if custom_regex_rules:
        scoped_rules = custom_regex_rules + scoped_rules

    violations = []
    warnings = []
    occupied_spans = []
    matched_rules_at_span = []

    # Bước 1: Quét các quy tắc regex có ngữ cảnh & phân vùng mode (blacklist.yaml + GU_<Ten>.md)
    for srule in scoped_rules:
        if norm_mode not in srule["scope"] and not (norm_mode == "tusu" and "giaima" in srule["scope"]):
            continue
        rx = re.compile(_nfc(srule["pattern"]), flags=re.IGNORECASE | re.UNICODE)
        for m in rx.finditer(target_text):
            start, end = m.span()
            if any(not (end <= s or start >= e) for s, e in occupied_spans):
                continue
            occupied_spans.append((start, end))
            matched_rules_at_span.append((start, {
                "word": m.group(0),
                "rule_word": srule["id"],
                "suggestion": srule["suggestion"],
                "context": get_context(target_text, start, end),
            }))

    # Bước 2: Quét danh sách cụm từ cấm từ blacklist.md + GU_<Ten>.md (ưu tiên cụm dài trước)
    flat_patterns = []
    for r_idx, rule in enumerate(rules):
        for w in rule["words"]:
            flat_patterns.append((_nfc(w), r_idx, rule["suggestion"]))

    flat_patterns.sort(key=lambda x: len(x[0]), reverse=True)

    for word, _r_idx, suggestion in flat_patterns:
        pattern = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", flags=re.IGNORECASE | re.UNICODE)
        for m in pattern.finditer(target_text):
            start, end = m.span()
            if any(not (end <= s or start >= e) for s, e in occupied_spans):
                continue
            occupied_spans.append((start, end))
            matched_rules_at_span.append((start, {
                "word": m.group(0),
                "rule_word": word,
                "suggestion": suggestion,
                "context": get_context(target_text, start, end),
            }))

    # Bước 3: Chế độ micro kiểm tra thêm lỗi Title Case
    if norm_mode == "micro":
        for line in target_text.splitlines():
            s_line = line.strip()
            if not s_line:
                continue
            if is_title_case_vi(s_line, min_words=4):
                matched_rules_at_span.append((len(target_text), {
                    "word": s_line,
                    "rule_word": "TITLE_CASE_VIOLATION",
                    "suggestion": "Dòng 1 viết IN HOA TOÀN BỘ (ALL CAPS) hoặc Dòng 2 chỉ viết hoa chữ cái đầu câu (Sentence case). Không viết hoa đầu mỗi từ!",
                    "context": s_line[:90],
                }))

    # Bước 4: Cảnh báo từ rào đón (HEDGE_WORDS)
    lower_target = target_text.lower()
    for hw in HEDGE_WORDS:
        if re.search(rf"(?<!\w){re.escape(hw)}(?!\w)", lower_target):
            warnings.append(f"Phát hiện từ rào đón '{hw}' (Nên khẳng định trực diện, chỉ rào đón bằng 'Điều kiện là...')")

    # Bước 5: Kiểm định cấu trúc câu & nhịp
    tusu_metrics = None
    if norm_mode == "tusu":
        t_hard, t_warn, tusu_metrics = compute_tusu_metrics(
            target_text,
            channel=channel,
            allow_ledger_reuse=allow_ledger_reuse,
        )
        for tv in t_hard:
            violations.append({
                "word": tv["word"],
                "rule_word": tv.get("rule_word", "TUSU_VIOLATION"),
                "suggestion": tv["suggestion"],
                "context": tv["context"],
            })
        warnings.extend(t_warn)
    else:
        struct_v, struct_w = check_structure(target_text, norm_mode)
        for sv in struct_v:
            violations.append({
                "word": sv["word"],
                "rule_word": sv.get("rule_word", "STRUCTURE_VIOLATION"),
                "suggestion": sv["suggestion"],
                "context": sv["context"],
            })
        warnings.extend(struct_w)

    matched_rules_at_span.sort(key=lambda x: x[0])
    for _, item in matched_rules_at_span:
        violations.append({
            "word": item["word"],
            "rule_word": item.get("rule_word", ""),
            "suggestion": item["suggestion"],
            "context": item["context"],
        })

    out = {
        "pass": len(violations) == 0,
        "mode": norm_mode,
        "loaded_gu_files": gu_paths,
        "violations": violations,
        "warnings": warnings,
    }
    if tusu_metrics is not None:
        out["tusu_metrics"] = tusu_metrics
    return out


def run_selftest():
    yaml_rules = load_yaml_scoped_rules(DEFAULT_YAML_PATH)
    md_rules = parse_blacklist(DEFAULT_BLACKLIST_PATH)
    bad_thoai = (
        "Xin chào mọi người, hôm nay mình muốn chia sẻ bí quyết đỉnh cao giúp tối ưu tỷ lệ chuyển đổi cho tiệm của bạn. "
        "Nhiều chủ cơ sở đang mắc kẹt ở đây vì chưa chạm vào nỗi đau khách hàng."
    )
    good_thoai = (
        "Sáng nay đứng ở quầy pha chế, mình để ý ba vị khách bước vào đều hỏi đúng một câu về lượng đường. "
        "Lúc trước mình cứ nghĩ pha đậm vị là ai cũng thích. "
        "Sau mấy hôm ngồi nghe khách kể, mình đổi lại bảng chọn ba mức ngọt rõ ngay trước tầm mắt."
    )
    r_bad = verify_text(bad_thoai, mode="thoai")
    r_good = verify_text(good_thoai, mode="thoai")
    ok = (
        len(yaml_rules) >= 40
        and len(md_rules) >= 150
        and (not r_bad["pass"])
        and len(r_bad["violations"]) >= 4
        and r_good["pass"]
    )
    print(json.dumps({
        "selftest_pass": ok,
        "yaml_rules_count": len(yaml_rules),
        "blacklist_md_rules_count": len(md_rules),
        "bad_thoai_violations": len(r_bad["violations"]),
        "good_thoai_pass": r_good["pass"],
    }, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def main():
    parser = argparse.ArgumentParser(description="Bộ kiểm định từ cấm & nhịp câu kịch bản thực chiến (verify_voice.py)")
    parser.add_argument("file", nargs="?", help="Đường dẫn file (.md, .txt, .html, .json) cần kiểm tra")
    parser.add_argument("--file", dest="file_opt", help="Đường dẫn file cần kiểm tra")
    parser.add_argument("--text", help="Chuỗi văn bản cần kiểm tra trực tiếp")
    parser.add_argument("--mode", default="thoai", choices=["giaima", "thoai", "micro", "tusu"], help="Chế độ kiểm định: giaima | thoai | micro | tusu")
    parser.add_argument("--channel", default="auto", choices=["auto", "fb_video", "web_memoir"], help="Kênh đăng (dùng cho --mode tusu)")
    parser.add_argument("--allow-ledger-reuse", action="store_true", help="Cho phép dùng lại hình ảnh trong image_ledger.json")
    parser.add_argument("--selftest", action="store_true", help="Chạy kiểm định tự động bộ quy tắc")
    parser.add_argument("--no-receipt", action="store_true", help="Tương thích tham số CLI (mặc định không yêu cầu receipt)")
    parser.add_argument("--ignore-neg-examples", action="store_true", help="Bỏ qua các dòng ghi chú từ cấm (❌) khi kiểm tra file tài liệu .md")
    parser.add_argument("--blacklist", default=DEFAULT_BLACKLIST_PATH, help="Đường dẫn tới blacklist.md")
    parser.add_argument("--yaml", default=DEFAULT_YAML_PATH, help="Đường dẫn tới blacklist.yaml")
    parser.add_argument("--gu-file", default=None, help="Đường dẫn tới file GU_<Ten>.md riêng (tự nhận diện trong ~/.k5_studio/gu/ nếu bỏ trống)")

    args = parser.parse_args()

    if args.selftest:
        sys.exit(run_selftest())

    target_file = args.file or args.file_opt
    if args.text is not None:
        text = args.text
    elif target_file:
        if not os.path.exists(target_file):
            print(json.dumps({"pass": False, "error": f"File không tồn tại: {target_file}", "violations": []}, ensure_ascii=False))
            sys.exit(1)
        text = extract_text_from_file(target_file, scan_examples=args.ignore_neg_examples)
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
    else:
        parser.print_help()
        sys.exit(1)

    result = verify_text(
        text,
        blacklist_path=args.blacklist,
        yaml_path=args.yaml,
        gu_path=args.gu_file,
        mode=args.mode,
        ignore_neg_examples=args.ignore_neg_examples,
        channel=args.channel,
        allow_ledger_reuse=args.allow_ledger_reuse,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["pass"] else 1)


if __name__ == "__main__":
    main()
