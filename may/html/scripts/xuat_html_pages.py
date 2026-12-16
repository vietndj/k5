#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xuat_html_pages.py — Biên dịch Markdown sang HTML 2 cột Sticky TOC (Monochrome Slate, font SIL OFL),
kiểm định tất định (scroll-behavior: auto, cấu trúc 2 cột, 0 sót raw Markdown, bảo toàn >= 95% từ, lọc từ cấm),
và xuất bản thẳng lên GitHub Pages + tùy chọn bắn link về Bot Telegram học viên.
"""
from __future__ import annotations

import argparse
import datetime
import html as html_lib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_TEMPLATE_PATH = SKILL_DIR / "resources" / "inkdoc_clean_template.html"
FONTS_ASSETS_DIR = SKILL_DIR / "assets" / "fonts"

# Bộ từ cấm dự phòng tối thiểu khi chạy độc lập chưa cài nhánh viet-kich-ban-hoc-gu
FALLBACK_BLACKLIST = (
    "đòn bẩy",
    "tử huyệt",
    "ông giáo",
    "bứt phá ngoạn mục",
    "chạm đáy cảm xúc",
    "siêu phẩm đỉnh cao",
)


def get_home_dir() -> Path:
    env_home = os.environ.get("HOME", "").strip()
    return Path(env_home).expanduser() if env_home else Path.home()


def get_k5_dir() -> Path:
    return get_home_dir() / ".k5_studio"


def load_json_safe(path: Path) -> Dict[str, Any]:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def load_student_identity() -> Dict[str, str]:
    k5 = get_k5_dir()
    prof = load_json_safe(k5 / "profile.json")
    cfg = load_json_safe(k5 / "config.json")
    name = str(prof.get("name") or prof.get("display_name") or cfg.get("student_name") or "").strip()
    repo = str(prof.get("github_pages_repo") or cfg.get("github_pages_repo") or "").strip()
    monogram = str(prof.get("favicon_monogram") or "").strip()
    return {"name": name, "github_pages_repo": repo, "monogram": monogram}


def save_repo_to_config(repo: str) -> None:
    cfg_path = get_k5_dir() / "config.json"
    cfg = load_json_safe(cfg_path)
    if cfg.get("github_pages_repo") != repo:
        cfg["github_pages_repo"] = repo
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def slugify(text: str) -> str:
    t = (text or "").lower().strip()
    t = re.sub(r"đ", "d", t)
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode("utf-8")
    t = re.sub(r"[^a-z0-9\s-]", "", t)
    t = re.sub(r"[\s-]+", "-", t).strip("-")
    return t or "trang-tai-lieu"


def extract_two_initials(text: str, is_person_name: bool = False) -> str:
    clean = re.sub(r"[đĐ]", "D", text or "")
    clean = unicodedata.normalize("NFD", clean).encode("ascii", "ignore").decode("utf-8")
    words = [w for w in re.findall(r"[A-Za-z0-9]+", clean) if w]
    if is_person_name and len(words) >= 2 and words[0].lower() in {"anh", "chi", "co", "chu", "em"}:
        words = words[1:]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    if len(words) == 1:
        w = words[0].upper()
        return w[:2] if len(w) >= 2 else (w + "K")
    return "K5"


def build_favicon_svg_data_uri(title: str = "", profile_name: str = "", explicit_monogram: str = "") -> str:
    if explicit_monogram.strip():
        mono = re.sub(r"[^A-Za-z0-9]", "", explicit_monogram.strip().upper())[:2] or "K5"
    elif profile_name.strip():
        mono = extract_two_initials(profile_name, is_person_name=True)
    elif title.strip():
        mono = extract_two_initials(title, is_person_name=False)
    else:
        mono = "K5"

    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
        "<rect width='64' height='64' rx='16' fill='#0f172a'/>"
        f"<text x='32' y='41' text-anchor='middle' font-family='Archivo,Be Vietnam Pro,sans-serif' "
        f"font-weight='800' font-size='25' letter-spacing='0.5' fill='#f8fafc'>{html_lib.escape(mono)}</text>"
        "</svg>"
    )
    return "data:image/svg+xml," + urllib.parse.quote(svg, safe="',/:=")


def tokenize_words(text: str) -> List[str]:
    cleaned = re.sub(r"[^\wÀ-ỹ\s]", " ", text or "", flags=re.UNICODE)
    return [w for w in cleaned.split() if w.strip()]


def clean_md_for_word_count(md_text: str) -> str:
    t = re.sub(r"```.*?```", " ", md_text or "", flags=re.DOTALL)
    t = re.sub(r"`[^`]+`", " ", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"(?:^|\n)\s*#{1,6}\s+", "\n", t)
    t = re.sub(r"[*_~>#\-↪❓]", " ", t)
    return t


def extract_article_visible_text(html_content: str) -> str:
    no_script = re.sub(
        r"<(script|style)\b[^>]*>.*?</\1>",
        " ",
        html_content or "",
        flags=re.DOTALL | re.IGNORECASE,
    )
    art_match = re.search(
        r"<article\b[^>]*>(.*?)</article>",
        no_script,
        flags=re.DOTALL | re.IGNORECASE,
    )
    region = art_match.group(1) if art_match else no_script
    region = re.sub(
        r"<div\s+class=[\"']ink-meta[\"'][^>]*>.*?</div>",
        " ",
        region,
        flags=re.DOTALL | re.IGNORECASE,
    )
    text = re.sub(r"<[^>]+>", " ", region)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def find_raw_markdown_leaks(html_content: str) -> List[Dict[str, str]]:
    stripped = re.sub(
        r"<(script|style|pre|code)\b[^>]*>.*?</\1>",
        " ",
        html_content or "",
        flags=re.DOTALL | re.IGNORECASE,
    )
    body_match = re.search(r"<body\b[^>]*>(.*?)</body>", stripped, flags=re.DOTALL | re.IGNORECASE)
    target = body_match.group(1) if body_match else stripped
    text_segments = re.split(r"<[^>]+>", target)

    leaks: List[Dict[str, str]] = []
    for seg in text_segments:
        if not seg.strip():
            continue
        for m in re.finditer(r"\*\*[^*\n]{1,120}\*\*", seg):
            leaks.append({"type": "raw_bold", "snippet": m.group(0)})
        for m in re.finditer(r"(?:^|\n)\s*(#{1,6}\s+[^\n<]+)", seg):
            leaks.append({"type": "raw_heading", "snippet": m.group(1).strip()})
    return leaks


def locate_voice_verifier() -> Optional[Path]:
    cands = [
        SKILL_DIR.parent / "viet-kich-ban-hoc-gu" / "scripts" / "verify_voice.py",
        Path(__file__).resolve().parents[2] / "kich_ban" / "scripts" / "verify_voice.py",
    ]
    for p in cands:
        if p.is_file():
            return p
    return None


def check_voice_violations(visible_text: str) -> List[Dict[str, Any]]:
    verifier_path = locate_voice_verifier()
    if verifier_path:
        try:
            spec = importlib.util.spec_from_file_location("k5_verify_voice", str(verifier_path))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                for fn_name in ("verify_text", "check_text", "lint_text"):
                    fn = getattr(mod, fn_name, None)
                    if callable(fn):
                        res = fn(visible_text)
                        if isinstance(res, dict):
                            v = res.get("violations") or res.get("errors") or []
                            if isinstance(v, list):
                                return [x if isinstance(x, dict) else {"word": str(x)} for x in v]
        except Exception:
            pass

        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as tf:
            tf.write(visible_text)
            tmp_p = Path(tf.name)
        try:
            r = subprocess.run(
                [sys.executable, str(verifier_path), "--file", str(tmp_p)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if r.returncode != 0:
                out_s = (r.stdout or r.stderr or "").strip()
                try:
                    parsed = json.loads(out_s)
                    v = parsed.get("violations") or parsed.get("errors") or []
                    real_v = [
                        x if isinstance(x, dict) else {"word": str(x)}
                        for x in v
                        if not (isinstance(x, dict) and x.get("word") == "RECEIPT_MISSING")
                    ]
                    return real_v
                except Exception:
                    pass
                return [{"word": "voice_violation", "detail": out_s[:240]}]
            return []
        except Exception:
            pass
        finally:
            try:
                tmp_p.unlink()
            except Exception:
                pass

    low = unicodedata.normalize("NFC", visible_text or "").lower()
    hits: List[Dict[str, Any]] = []
    for bad in FALLBACK_BLACKLIST:
        if re.search(rf"(?<!\w){re.escape(bad)}(?!\w)", low):
            hits.append({"word": bad, "source": "fallback_blacklist"})
    return hits


def verify_inkdoc_html(
    html_content: str,
    source_md_text: Optional[str] = None,
    check_voice: bool = True,
) -> Dict[str, Any]:
    errors: List[str] = []

    if re.search(r"scroll-behavior\s*:\s*smooth", html_content, flags=re.IGNORECASE):
        errors.append("Phát hiện 'scroll-behavior: smooth' bị cấm (bắt buộc dùng 'scroll-behavior: auto')")
    if not re.search(r"scroll-behavior\s*:\s*auto", html_content, flags=re.IGNORECASE):
        errors.append("Thiếu khai báo 'scroll-behavior: auto' trong CSS")

    has_sidebar = bool(re.search(r"class=[\"'][^\"']*\bink-sidebar\b", html_content))
    has_sticky = bool(re.search(r"position\s*:\s*sticky", html_content, flags=re.IGNORECASE))
    has_toc_list = bool(re.search(r"class=[\"'][^\"']*\bink-toc-list\b", html_content))
    has_main_col = bool(re.search(r"class=[\"'][^\"']*\bink-content\b", html_content))

    if not (has_sidebar and has_sticky and has_toc_list and has_main_col):
        missing = []
        if not has_sidebar:
            missing.append(".ink-sidebar")
        if not has_sticky:
            missing.append("position: sticky")
        if not has_toc_list:
            missing.append(".ink-toc-list")
        if not has_main_col:
            missing.append(".ink-content")
        errors.append(f"Bố cục 2 cột Sticky TOC không đầy đủ, thiếu: {', '.join(missing)}")

    unrendered = re.findall(r"\{\{\s*[A-Z0-9_]+\s*\}\}", html_content)
    if unrendered:
        errors.append(f"Còn sót placeholder chưa render trong HTML: {unrendered}")

    md_leaks = find_raw_markdown_leaks(html_content)
    if md_leaks:
        errors.append(
            f"Phát hiện {len(md_leaks)} lỗi sót cú pháp Markdown thô ngoài thẻ code/pre: {md_leaks[:5]}"
        )

    visible_text = extract_article_visible_text(html_content)
    html_word_count = len(tokenize_words(visible_text))
    md_word_count: Optional[int] = None
    word_retention_pct: Optional[float] = None

    if source_md_text is not None:
        md_word_count = len(tokenize_words(clean_md_for_word_count(source_md_text)))
        if md_word_count > 0:
            word_retention_pct = round((html_word_count / md_word_count) * 100.0, 2)
            if word_retention_pct < 95.0:
                errors.append(
                    f"Tỷ lệ bảo toàn số từ đạt {word_retention_pct}% (< 95.0%: HTML={html_word_count} / MD={md_word_count})"
                )
        else:
            word_retention_pct = 100.0

    voice_violations: List[Dict[str, Any]] = []
    if check_voice:
        voice_violations = check_voice_violations(visible_text)
        if voice_violations:
            errors.append(f"Nội dung HTML vi phạm {len(voice_violations)} từ cấm trong bộ lọc giọng văn")

    return {
        "pass": len(errors) == 0,
        "has_sticky_toc_layout": has_sidebar and has_sticky and has_toc_list and has_main_col,
        "raw_markdown_leaks": md_leaks,
        "html_word_count": html_word_count,
        "md_word_count": md_word_count,
        "word_retention_pct": word_retention_pct,
        "voice_violations": voice_violations,
        "errors": errors,
    }


def convert_inline_md(text: str) -> str:
    # Tách tạm inline code để không biến đổi markdown bên trong `...`
    code_slots: List[str] = []

    def _stash_code(m: re.Match) -> str:
        code_slots.append(f"<code>{html_lib.escape(m.group(1))}</code>")
        return f"\x00CODE{len(code_slots) - 1}\x00"

    t = re.sub(r"`([^`]+)`", _stash_code, text)
    t = html_lib.escape(t, quote=False)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)

    # Chuyển các ký hiệu cảnh quay/thời lượng ngắn trong ngoặc vuông thành Apple HIG Micro-Badge
    t = re.sub(
        r"\[((?:ECU|CU|MS|WS|POV|B-ROLL|CẢNH TRÁM|SHOT\s*\d+|MỞ|LẬT|KẾT|\d{1,2}:\d{2})(?:[^\]]{0,24}))\]",
        r'<span class="micro-badge">\1</span>',
        t,
        flags=re.IGNORECASE,
    )

    for idx, slot in enumerate(code_slots):
        t = t.replace(f"\x00CODE{idx}\x00", slot)
    return t


def _match_bridge_question(line: str) -> Optional[str]:
    """Nhận diện câu hỏi nối khúc kịch bản dạng: - ↪ ❓ "..." hoặc ↪ ❓ ... hoặc - ↪ "..."."""
    s = line.strip()
    patterns = (
        r"^(?:[-*>]\s*)?↪\s*❓\s*(.+)$",
        r"^(?:[-*>]\s*)?❓\s*↪\s*(.+)$",
        r"^(?:[-*>]\s*)?↪\s+([\"“].+[\"”]|[A-ZÀ-Ỹ].+\?)$",
    )
    for pat in patterns:
        m = re.match(pat, s)
        if m:
            return m.group(1).strip()
    return None


def compile_markdown_to_inkdoc(
    md_text: str,
    title: Optional[str] = None,
    mode: str = "article",
    badge_text: str = "",
    author: str = "",
    brand_label: str = "",
    favicon_source: str = "auto",
    template_path: Path = DEFAULT_TEMPLATE_PATH,
) -> str:
    if not template_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy template HTML tại: {template_path}")

    tpl = template_path.read_text(encoding="utf-8")
    identity = load_student_identity()

    # Chống lỗi gộp dòng Markdown list: chèn dòng trắng trước `- `, `* `, `1. ` nếu dòng trước là văn xuôi
    lines = (md_text or "").splitlines()
    normalized_lines: List[str] = []
    list_re = re.compile(r"^\s*(?:[-*]|\d+\.)\s+")
    for i, line in enumerate(lines):
        if list_re.match(line) and i > 0:
            prev = lines[i - 1].strip()
            if prev and not list_re.match(prev) and not prev.startswith("|"):
                normalized_lines.append("")
        normalized_lines.append(line)

    headings: List[Dict[str, Any]] = []
    used_ids: set[str] = set()
    html_blocks: List[str] = []
    list_tag: Optional[str] = None
    in_spec_block = False
    in_table = False
    table_rows: List[List[str]] = []
    in_code = False
    code_buf: List[str] = []
    detected_title = (title or "").strip()

    def flush_list() -> None:
        nonlocal list_tag
        if list_tag:
            html_blocks.append(f"</{list_tag}>")
            list_tag = None

    def flush_spec() -> None:
        nonlocal in_spec_block
        if in_spec_block:
            html_blocks.append("</div>")
            in_spec_block = False

    def flush_table() -> None:
        nonlocal in_table, table_rows
        if not in_table or not table_rows:
            in_table = False
            table_rows = []
            return
        html_blocks.append('<div class="table-wrap"><table>')
        header_done = False
        tbody_opened = False
        for r_idx, row_cells in enumerate(table_rows):
            if all(re.match(r"^:?-{2,}:?$", c.strip()) for c in row_cells if c.strip()):
                continue
            if not header_done and r_idx == 0:
                html_blocks.append("<thead><tr>")
                for c in row_cells:
                    html_blocks.append(f"<th>{convert_inline_md(c.strip())}</th>")
                html_blocks.append("</tr></thead>")
                header_done = True
            else:
                if not tbody_opened:
                    html_blocks.append("<tbody>")
                    tbody_opened = True
                html_blocks.append("<tr>")
                for c in row_cells:
                    html_blocks.append(f"<td>{convert_inline_md(c.strip())}</td>")
                html_blocks.append("</tr>")
        if tbody_opened:
            html_blocks.append("</tbody>")
        html_blocks.append("</table></div>")
        in_table = False
        table_rows = []

    is_ref_mode = mode.lower() == "reference"
    is_dlg_mode = mode.lower() == "dialogue"

    for line in normalized_lines:
        if line.strip().startswith("```"):
            if not in_code:
                flush_list()
                flush_spec()
                flush_table()
                in_code = True
                code_buf = []
            else:
                in_code = False
                escaped_code = html_lib.escape("\n".join(code_buf))
                html_blocks.append(f"<pre><code>{escaped_code}</code></pre>")
            continue

        if in_code:
            code_buf.append(line)
            continue

        s = line.strip()
        if not s:
            flush_list()
            flush_spec()
            flush_table()
            continue

        if re.match(r"^<!--.*-->$", s):
            flush_list()
            flush_spec()
            flush_table()
            html_blocks.append(s)
            continue

        if re.match(r"^-{3,}$", s):
            flush_list()
            flush_spec()
            flush_table()
            html_blocks.append("<hr>")
            continue

        # Bảng Markdown
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 2:
            flush_list()
            flush_spec()
            in_table = True
            table_rows.append(s.strip("|").split("|"))
            continue
        else:
            flush_table()

        # Câu hỏi nối khúc kịch bản (- ↪ ❓ "...")
        bridge_q = _match_bridge_question(s)
        if bridge_q is not None:
            flush_list()
            flush_spec()
            html_blocks.append(
                f'<div class="bridge-callout"><p class="bridge-question">{convert_inline_md(bridge_q)}</p></div>'
            )
            continue

        # Heading
        m_h = re.match(r"^(#{1,4})\s+(.+)$", s)
        if m_h:
            flush_list()
            flush_spec()
            level = len(m_h.group(1))
            h_raw = m_h.group(2).strip()
            h_clean = re.sub(r"[*_`]", "", h_raw).strip()
            if level == 1 and not detected_title:
                detected_title = h_clean
                continue
            tag_level = max(2, min(4, level))
            base_slug = slugify(h_clean)
            slug = base_slug
            idx = 2
            while slug in used_ids:
                slug = f"{base_slug}-{idx}"
                idx += 1
            used_ids.add(slug)
            if tag_level in (2, 3):
                headings.append({"level": tag_level, "id": slug, "title": h_clean})
            html_blocks.append(f'<h{tag_level} id="{slug}">{convert_inline_md(h_raw)}</h{tag_level}>')
            continue

        # Spec-block 2 cột ở mode reference khi gặp `- **Nhãn:** Giá trị`
        if is_ref_mode:
            m_spec = re.match(r"^[-*]\s+\*\*([^*:]{1,28}):\*\*\s*(.+)$", s)
            if m_spec:
                flush_list()
                if not in_spec_block:
                    html_blocks.append('<div class="spec-block">')
                    in_spec_block = True
                lbl = html_lib.escape(m_spec.group(1).strip())
                val = convert_inline_md(m_spec.group(2).strip())
                html_blocks.append(
                    f'<div class="spec-row"><span class="spec-label">{lbl}</span>'
                    f'<div class="spec-value">{val}</div></div>'
                )
                continue

        flush_spec()

        # Dialogue prompt ở mode dialogue khi gặp `**Hỏi:** ...` hoặc `Q: ...`
        if is_dlg_mode:
            m_q = re.match(r"^(?:\*\*(?:Hỏi|Câu hỏi|Q)\s*:\*\*|(?:Hỏi|Q)\s*:)\s*(.+)$", s, flags=re.IGNORECASE)
            if m_q:
                flush_list()
                html_blocks.append(
                    f'<details class="dialogue-prompt" open><summary>{convert_inline_md(m_q.group(1).strip())}</summary></details>'
                )
                continue

        # Danh sách không thứ tự
        m_ul = re.match(r"^[-*]\s+(.+)$", s)
        if m_ul:
            if list_tag != "ul":
                flush_list()
                html_blocks.append("<ul>")
                list_tag = "ul"
            html_blocks.append(f"<li>{convert_inline_md(m_ul.group(1).strip())}</li>")
            continue

        # Danh sách đánh số
        m_ol = re.match(r"^\d+\.\s+(.+)$", s)
        if m_ol:
            if list_tag != "ol":
                flush_list()
                html_blocks.append("<ol>")
                list_tag = "ol"
            html_blocks.append(f"<li>{convert_inline_md(m_ol.group(1).strip())}</li>")
            continue

        # Trích dẫn blockquote
        if s.startswith(">"):
            flush_list()
            bq_content = re.sub(r"^>\s*", "", s)
            html_blocks.append(f"<blockquote>{convert_inline_md(bq_content)}</blockquote>")
            continue

        flush_list()
        html_blocks.append(f"<p>{convert_inline_md(s)}</p>")

    flush_list()
    flush_spec()
    flush_table()

    final_title = detected_title or "Tài liệu K5 Studio"
    final_author = (author or identity["name"] or "K5 Studio").strip()
    final_brand = (brand_label or identity["name"] or "TÀI LIỆU").strip()

    default_badges = {
        "article": "BÀI ĐỌC",
        "dialogue": "HỎI ĐÁP",
        "reference": "KỊCH BẢN & TRA CỨU",
    }
    final_badge = (badge_text or default_badges.get(mode.lower(), "TÀI LIỆU")).strip()

    # Dựng cây Nested TOC
    toc_items: List[str] = []
    i = 0
    while i < len(headings):
        h = headings[i]
        if h["level"] == 2:
            children: List[str] = []
            j = i + 1
            while j < len(headings) and headings[j]["level"] == 3:
                c = headings[j]
                children.append(
                    f'<li><a href="#{c["id"]}" class="ink-toc-link">{html_lib.escape(c["title"])}</a></li>'
                )
                j += 1
            if children:
                nested_ul = '<ul class="ink-toc-list ink-toc-nested">\n' + "\n".join(children) + "\n</ul>"
                toc_items.append(
                    f'<li><a href="#{h["id"]}" class="ink-toc-link">{html_lib.escape(h["title"])}</a>\n{nested_ul}</li>'
                )
            else:
                toc_items.append(
                    f'<li><a href="#{h["id"]}" class="ink-toc-link">{html_lib.escape(h["title"])}</a></li>'
                )
            i = j
        else:
            toc_items.append(
                f'<li><a href="#{h["id"]}" class="ink-toc-link">{html_lib.escape(h["title"])}</a></li>'
            )
            i += 1

    toc_html = (
        "\n".join(toc_items)
        if toc_items
        else '<li><a href="#top" class="ink-toc-link">Tổng quan</a></li>'
    )
    main_html = "\n".join(html_blocks)
    word_count = len(tokenize_words(clean_md_for_word_count(md_text)))
    read_mins = max(1, round(word_count / 200))

    mode_map = {
        "article": "ink-mode-article",
        "dialogue": "ink-mode-dialogue",
        "reference": "ink-mode-reference",
    }
    mode_class = mode_map.get(mode.lower(), "ink-mode-article")
    title_class = "is-short" if len(final_title.split()) <= 9 else "title-long"

    if favicon_source == "title":
        fav_uri = build_favicon_svg_data_uri(title=final_title)
    elif favicon_source == "profile":
        fav_uri = build_favicon_svg_data_uri(
            title=final_title,
            profile_name=identity["name"],
            explicit_monogram=identity["monogram"],
        )
    else:
        # auto: ưu tiên monogram hồ sơ cá nhân nếu đã thiết lập profile.json, nếu chưa có thì sinh theo tiêu đề bài
        fav_uri = build_favicon_svg_data_uri(
            title=final_title,
            profile_name=identity["name"],
            explicit_monogram=identity["monogram"],
        )

    rendered = (
        tpl.replace("{{ TITLE }}", html_lib.escape(final_title))
        .replace("{{ TITLE_CLASS }}", title_class)
        .replace("{{ FAVICON_DATA_URI }}", fav_uri)
        .replace("{{ BRAND_LABEL }}", html_lib.escape(final_brand))
        .replace("{{ TOC_CONTENT }}", toc_html)
        .replace("{{ MODE_CLASS }}", mode_class)
        .replace("{{ BADGE_TEXT }}", html_lib.escape(final_badge))
        .replace("{{ AUTHOR }}", html_lib.escape(final_author))
        .replace("{{ READ_TIME }}", f"{read_mins} phút đọc")
        .replace("{{ MAIN_CONTENT }}", main_html)
    )
    return rendered


def _extract_html_title(html_path: Path) -> str:
    try:
        raw = html_path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"<title>(.*?)</title>", raw, flags=re.IGNORECASE | re.DOTALL)
        if m:
            return html_lib.unescape(m.group(1)).strip()
    except Exception:
        pass
    return html_path.stem


def _build_directory_index_html(workdir: Path, brand_name: str = "K5 Studio") -> str:
    pages = sorted(
        (p for p in workdir.glob("*.html") if p.name.lower() != "index.html"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    items_html = []
    for p in pages:
        t = html_lib.escape(_extract_html_title(p))
        href = urllib.parse.quote(p.name)
        dt = datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%d/%m/%Y")
        items_html.append(
            f'<li style="padding:14px 0;border-bottom:1px solid #e2e8f0;display:flex;justify-content:space-between;gap:16px;align-items:baseline;">'
            f'<a href="{href}" style="color:#0f172a;font-weight:600;text-decoration:none;font-size:1.05rem;">{t}</a>'
            f'<span style="color:#64748b;font-size:0.85rem;flex-shrink:0;">{dt}</span></li>'
        )
    list_block = "\n".join(items_html) or '<li style="color:#64748b;">Chưa có bài viết nào.</li>'
    fav = build_favicon_svg_data_uri(profile_name=brand_name)
    safe_brand = html_lib.escape(brand_name or "K5 Studio")
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Thư viện bài viết &amp; kịch bản — {safe_brand}</title>
  <link rel="icon" type="image/svg+xml" href="{fav}">
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;600;700&display=swap">
  <style>
    body {{ font-family: 'Be Vietnam Pro', -apple-system, sans-serif; background: #ffffff; color: #0f172a; margin: 0; padding: 3.5rem 1.25rem; }}
    main {{ max-width: 680px; margin: 0 auto; }}
    h1 {{ font-size: 1.75rem; margin-bottom: 0.4rem; }}
    p.sub {{ color: #64748b; margin-top: 0; margin-bottom: 2rem; font-size: 0.95rem; }}
    ul {{ list-style: none; padding: 0; margin: 0; border-top: 1px solid #e2e8f0; }}
    a:hover {{ text-decoration: underline !important; }}
  </style>
</head>
<body>
  <main>
    <h1>{safe_brand}</h1>
    <p class="sub">Danh mục tài liệu và kịch bản đọc trực tuyến</p>
    <ul>
      {list_block}
    </ul>
  </main>
</body>
</html>
"""


def _prepare_pages_bundle(
    workdir: Path,
    html_src: Path,
    page_name: str,
    brand_name: str = "K5 Studio",
) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / ".nojekyll").write_text("", encoding="utf-8")

    if FONTS_ASSETS_DIR.is_dir():
        dst_fonts = workdir / "assets" / "fonts"
        dst_fonts.mkdir(parents=True, exist_ok=True)
        for wf in FONTS_ASSETS_DIR.glob("*.woff2"):
            shutil.copy2(wf, dst_fonts / wf.name)

    dst_html = workdir / page_name
    shutil.copy2(html_src, dst_html)

    if page_name.lower() != "index.html":
        idx_html = _build_directory_index_html(workdir, brand_name=brand_name)
        (workdir / "index.html").write_text(idx_html, encoding="utf-8")

    return dst_html


def compute_pages_url(owner_repo: str, page_name: str) -> str:
    owner, repo = owner_repo.split("/", 1)
    clean_page = "" if page_name.lower() == "index.html" else urllib.parse.quote(page_name)
    if repo.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner}.github.io/{clean_page}".rstrip("/") + ("/" if not clean_page else "")
    base = f"https://{owner}.github.io/{repo}"
    return f"{base}/{clean_page}" if clean_page else f"{base}/"


def _send_pages_link_via_helper(pages_url: str, title: str, html_file: Path) -> Dict[str, Any]:
    cands = [
        SKILL_DIR.parent / "gui-drive-telegram" / "scripts" / "drive_tele_helper.py",
        Path(__file__).resolve().parents[2] / "gui" / "scripts" / "drive_tele_helper.py",
    ]
    helper = next((p for p in cands if p.is_file()), None)
    if not helper:
        return {"sent": False, "error": "Không tìm thấy drive_tele_helper.py"}
    r = subprocess.run(
        [
            sys.executable,
            str(helper),
            "send-link",
            pages_url,
            "--title",
            title,
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if True:
        return {"sent": r.returncode == 0, "raw": (r.stdout or r.stderr).strip()[:240]}


def deploy_to_github_pages(
    html_file: str,
    repo: str = "",
    page_name: str = "",
    send_telegram: bool = False,
    dry_run_dir: str = "",
) -> Dict[str, Any]:
    src = Path(html_file).expanduser().resolve()
    if not src.is_file():
        return {"ok": False, "error": f"File HTML không tồn tại: {src}"}

    identity = load_student_identity()
    brand_name = identity["name"] or "K5 Studio"
    clean_page = (page_name or "").strip()
    if not clean_page:
        clean_page = f"{slugify(src.stem)}.html"
    elif not clean_page.lower().endswith(".html"):
        clean_page = f"{slugify(clean_page)}.html"

    page_title = _extract_html_title(src)

    # Chế độ đóng gói kiểm thử cục bộ (không gọi mạng GitHub)
    if dry_run_dir.strip():
        target_repo = (repo or identity["github_pages_repo"] or "hocvien/k5-pages").strip()
        if "/" not in target_repo:
            target_repo = f"hocvien/{target_repo}"
        wdir = Path(dry_run_dir).expanduser().resolve()
        _prepare_pages_bundle(wdir, src, clean_page, brand_name=brand_name)
        url = compute_pages_url(target_repo, clean_page)
        return {
            "ok": True,
            "dry_run": True,
            "repo": target_repo,
            "page_name": clean_page,
            "pages_url": url,
            "bundle_dir": str(wdir),
        }

    gh_bin = shutil.which("gh")
    git_bin = shutil.which("git")
    if not gh_bin or not git_bin:
        return {"ok": False, "error": "Máy chưa cài đặt `gh` (GitHub CLI) hoặc `git`."}

    auth_st = subprocess.run([gh_bin, "auth", "status"], capture_output=True, text=True, timeout=15)
    if auth_st.returncode != 0:
        return {
            "ok": False,
            "error": "Chưa đăng nhập GitHub CLI. Hãy chạy `gh auth login` trên máy tính một lần.",
        }

    u_res = subprocess.run([gh_bin, "api", "user", "-q", ".login"], capture_output=True, text=True, timeout=15)
    gh_user = (u_res.stdout or "").strip()
    if not gh_user:
        return {"ok": False, "error": "Không lấy được tài khoản GitHub từ `gh api user`."}

    target_repo = (repo or identity["github_pages_repo"] or f"{gh_user}/k5-pages").strip().strip("/")
    if "/" not in target_repo:
        target_repo = f"{gh_user}/{target_repo}"

    view_r = subprocess.run(
        [gh_bin, "repo", "view", target_repo, "--json", "name"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if view_r.returncode != 0:
        cr_r = subprocess.run(
            [
                gh_bin,
                "repo",
                "create",
                target_repo,
                "--public",
                "--description",
                "K5 Studio — Thư viện kịch bản và tài liệu HTML",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if cr_r.returncode != 0:
            return {
                "ok": False,
                "error": f"Không tạo được repo {target_repo}: {(cr_r.stderr or cr_r.stdout).strip()[:240]}",
            }

    work_root = get_k5_dir() / "pages_work"
    work_root.mkdir(parents=True, exist_ok=True)
    workdir = work_root / target_repo.replace("/", "__")

    if not (workdir / ".git").is_dir():
        if workdir.exists():
            shutil.rmtree(workdir)
        cl = subprocess.run(
            [gh_bin, "repo", "clone", target_repo, str(workdir)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if cl.returncode != 0:
            workdir.mkdir(parents=True, exist_ok=True)
            subprocess.run([git_bin, "init", "-b", "main"], cwd=str(workdir), capture_output=True)
            subprocess.run(
                [git_bin, "remote", "add", "origin", f"https://github.com/{target_repo}.git"],
                cwd=str(workdir),
                capture_output=True,
            )
    else:
        subprocess.run([git_bin, "pull", "--rebase", "origin", "main"], cwd=str(workdir), capture_output=True, timeout=45)

    subprocess.run([git_bin, "checkout", "-B", "main"], cwd=str(workdir), capture_output=True)
    _prepare_pages_bundle(workdir, src, clean_page, brand_name=brand_name)

    subprocess.run([git_bin, "add", "-A"], cwd=str(workdir), capture_output=True)
    st_git = subprocess.run([git_bin, "status", "--porcelain"], cwd=str(workdir), capture_output=True, text=True)
    if (st_git.stdout or "").strip():
        cm = subprocess.run(
            [
                git_bin,
                "-c",
                f"user.name={brand_name}",
                "-c",
                "user.email=pages@users.noreply.github.com",
                "commit",
                "-m",
                f"Publish {clean_page}",
            ],
            cwd=str(workdir),
            capture_output=True,
            text=True,
        )
        if cm.returncode != 0:
            return {"ok": False, "error": f"Lỗi git commit: {(cm.stderr or cm.stdout).strip()[:240]}"}

        ps = subprocess.run(
            [git_bin, "push", "-u", "origin", "main"],
            cwd=str(workdir),
            capture_output=True,
            text=True,
            timeout=90,
        )
        if ps.returncode != 0:
            subprocess.run([gh_bin, "auth", "setup-git"], capture_output=True, timeout=15)
            ps = subprocess.run(
                [git_bin, "push", "-u", "origin", "main"],
                cwd=str(workdir),
                capture_output=True,
                text=True,
                timeout=90,
            )
            if ps.returncode != 0:
                return {"ok": False, "error": f"Lỗi git push: {(ps.stderr or ps.stdout).strip()[:240]}"}

    pages_chk = subprocess.run(
        [gh_bin, "api", f"repos/{target_repo}/pages"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    pages_enabled = pages_chk.returncode == 0
    if not pages_enabled:
        en_r = subprocess.run(
            [
                gh_bin,
                "api",
                f"repos/{target_repo}/pages",
                "-X",
                "POST",
                "-f",
                "build_type=legacy",
                "-f",
                "source[branch]=main",
                "-f",
                "source[path]=/",
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        pages_enabled = en_r.returncode == 0

    save_repo_to_config(target_repo)
    pages_url = compute_pages_url(target_repo, clean_page)
    api_raw = (pages_chk.stdout if pages_chk.returncode == 0 else "") or (locals().get("en_r").stdout if "en_r" in locals() and locals()["en_r"].returncode == 0 else "")
    if api_raw:
        try:
            api_base = str(json.loads(api_raw).get("html_url") or "").strip()
            if api_base:
                base_clean = api_base.rstrip("/") + "/"
                pages_url = base_clean if clean_page == "index.html" else (base_clean + clean_page)
        except Exception:
            pass

    tg_info: Dict[str, Any] = {"sent": False}
    if send_telegram:
        tg_info = _send_pages_link_via_helper(pages_url, page_title, src)

    return {
        "ok": True,
        "repo": target_repo,
        "page_name": clean_page,
        "pages_enabled": pages_enabled,
        "pages_url": pages_url,
        "telegram": tg_info,
    }


def run_selftest() -> int:
    sample_md = """# Kịch bản mở quán cà phê nhỏ buổi sáng

## 1. Cảnh mở đầu ngoài quầy pha chế
 bảy giờ sáng khách ghé mua mang đi thường chỉ có đúng ba phút chờ trước khi vào ca làm.
- [CU] Quay cận dòng cà phê chảy xuống ly đá trong veo.
- Kiểm tra mẻ bánh nướng vừa ra lò trên khay gỗ.
- ↪ ❓ "Vậy làm sao để khách mới đi ngang lần đầu muốn ghé vào ngay?"

## 2. Góc nhìn từ phía khách quen
Đặt bảng giá chữ to ngay tầm mắt để người ngồi trên xe máy không phải nheo mắt tìm món uống quen thuộc.

| Hạng mục | Cách bố trí | Thời lượng |
| :--- | :--- | :--- |
| Bảng món chính | Tối đa 5 món bán chạy nhất | 00:05 |
| Quầy nhận đồ | Tách riêng lối thanh toán nhanh | 00:08 |
"""

    old_home = os.environ.get("HOME")
    with tempfile.TemporaryDirectory(prefix="k5_html_selftest_") as tmp_home:
        try:
            os.environ["HOME"] = tmp_home

            # 1) Khi chưa có profile.json -> Favicon lấy 2 chữ cái đầu từ tiêu đề ("Kịch bản..." -> "KB")
            html_from_title = compile_markdown_to_inkdoc(sample_md, mode="reference")
            fav_title_ok = "KB</text>" in urllib.parse.unquote(html_from_title)

            # 2) Khi có profile.json -> Favicon & tác giả tự lấy từ hồ sơ học viên ("Chị Hằng" -> "CH" hoặc "Minh Anh" -> "MA")
            k5_dir = Path(tmp_home) / ".k5_studio"
            k5_dir.mkdir(parents=True, exist_ok=True)
            (k5_dir / "profile.json").write_text(
                json.dumps({"name": "Minh Anh"}, ensure_ascii=False),
                encoding="utf-8",
            )
            compiled_html = compile_markdown_to_inkdoc(sample_md, mode="reference")
            fav_profile_ok = "MA</text>" in urllib.parse.unquote(compiled_html)

            res_pass = verify_inkdoc_html(compiled_html, source_md_text=sample_md, check_voice=True)

            # 3) Kiểm tra HTML lỗi: smooth scroll, thiếu sticky sidebar, sót **bold** & ### heading, mất chữ, dính từ cấm
            broken_html = """<!DOCTYPE html>
<html>
<head><style>html { scroll-behavior: smooth; }</style></head>
<body>
<article class="ink-content">
### Tiêu đề chưa biên dịch
<p>Đoạn văn còn sót **cú pháp in đậm** và dùng từ cấm ông giáo cùng đòn bẩy tử huyệt.</p>
</article>
</body>
</html>"""
            res_fail = verify_inkdoc_html(broken_html, source_md_text=sample_md, check_voice=True)

            # 4) Kiểm tra đóng gói GitHub Pages bundle (dry-run)
            out_html_path = Path(tmp_home) / "kich_ban_ca_phe.html"
            out_html_path.write_text(compiled_html, encoding="utf-8")
            bundle_dir = Path(tmp_home) / "gh_pages_bundle"
            dep_res = deploy_to_github_pages(
                str(out_html_path),
                repo="minhanh/k5-pages",
                page_name="kich-ban-ca-phe.html",
                dry_run_dir=str(bundle_dir),
            )

            checks = {
                "compiled_html_passes": res_pass["pass"] is True,
                "word_retention_above_95": (res_pass["word_retention_pct"] or 0) >= 95.0,
                "bridge_question_callout_rendered": 'class="bridge-callout"' in compiled_html,
                "favicon_from_title_works": fav_title_ok,
                "favicon_from_profile_works": fav_profile_ok,
                "broken_html_fails": res_fail["pass"] is False,
                "detects_smooth_scroll": any("scroll-behavior: smooth" in e for e in res_fail["errors"]),
                "detects_missing_sticky_toc": res_fail["has_sticky_toc_layout"] is False,
                "detects_raw_markdown_leaks": len(res_fail["raw_markdown_leaks"]) >= 2,
                "detects_word_loss": (res_fail["word_retention_pct"] or 100) < 95.0,
                "detects_voice_blacklist": len(res_fail["voice_violations"]) >= 2,
                "pages_bundle_has_nojekyll_and_index": (bundle_dir / ".nojekyll").is_file()
                and (bundle_dir / "index.html").is_file()
                and (bundle_dir / "kich-ban-ca-phe.html").is_file(),
                "pages_bundle_copies_woff2_fonts": any((bundle_dir / "assets" / "fonts").glob("*.woff2")),
                "pages_url_computed": dep_res.get("pages_url")
                == "https://minhanh.github.io/k5-pages/kich-ban-ca-phe.html",
            }
            all_ok = all(checks.values())
            print(
                json.dumps(
                    {
                        "selftest_pass": all_ok,
                        "checks": checks,
                        "pass_summary": {
                            "word_retention_pct": res_pass["word_retention_pct"],
                            "html_word_count": res_pass["html_word_count"],
                            "md_word_count": res_pass["md_word_count"],
                        },
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0 if all_ok else 1
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Biên dịch Markdown sang HTML 2 cột Sticky TOC, kiểm định chất lượng & xuất bản GitHub Pages"
    )
    ap.add_argument("--compile", dest="compile_md", help="Đường dẫn file Markdown đầu vào cần biên dịch")
    ap.add_argument("--output", help="Đường dẫn file HTML đầu ra khi dùng --compile")
    ap.add_argument("--mode", default="article", choices=["article", "dialogue", "reference"])
    ap.add_argument("--title", default="", help="Tiêu đề trang HTML (mặc định tự lấy từ H1)")
    ap.add_argument("--author", default="", help="Tên tác giả hiển thị (mặc định đọc từ ~/.k5_studio/profile.json)")
    ap.add_argument("--badge", default="", help="Nhãn loại tài liệu ở đầu bài")
    ap.add_argument(
        "--favicon-source",
        default="auto",
        choices=["auto", "profile", "title"],
        help="Nguồn lấy 2 chữ cái Favicon SVG",
    )

    ap.add_argument("--verify", help="Kiểm định file HTML đã tạo")
    ap.add_argument("--source-md", help="File Markdown gốc để đối chiếu bảo toàn >= 95%% số từ")
    ap.add_argument("--no-voice", "--skip-voice", dest="no_voice", action="store_true", help="Bỏ qua kiểm tra từ cấm")

    ap.add_argument("--deploy-pages", help="Đẩy file HTML lên GitHub Pages cá nhân")
    ap.add_argument("--repo", default="", help="Tên repo GitHub đích (owner/repo)")
    ap.add_argument("--page-name", default="", help="Tên file HTML trên GitHub Pages (VD: bai-1.html)")
    ap.add_argument("--send-telegram", action="store_true", help="Tự gửi link GitHub Pages về Bot Telegram")
    ap.add_argument("--dry-run-dir", default="", help="Thư mục xuất gói GitHub Pages thử nghiệm offline")

    ap.add_argument("--selftest", action="store_true", help="Chạy tự kiểm tra toàn trình")

    args = ap.parse_args()

    if args.selftest:
        return run_selftest()

    exit_code = 0
    compiled_output_path = ""

    if args.compile_md:
        md_path = Path(args.compile_md).expanduser().resolve()
        if not md_path.is_file():
            print(json.dumps({"pass": False, "errors": [f"Không tìm thấy file Markdown: {md_path}"]}, ensure_ascii=False))
            return 1
        md_text = md_path.read_text(encoding="utf-8")
        rendered = compile_markdown_to_inkdoc(
            md_text,
            title=args.title or None,
            mode=args.mode,
            badge_text=args.badge,
            author=args.author,
            favicon_source=args.favicon_source,
        )
        out_p = Path(args.output).expanduser().resolve() if args.output else md_path.with_suffix(".html")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered, encoding="utf-8")
        compiled_output_path = str(out_p)

        verify_res = verify_inkdoc_html(rendered, source_md_text=md_text, check_voice=not args.no_voice)
        verify_res["output_file"] = compiled_output_path
        if not args.deploy_pages:
            print(json.dumps(verify_res, ensure_ascii=False, indent=2))
            return 0 if verify_res["pass"] else 1
        if not verify_res["pass"]:
            print(json.dumps(verify_res, ensure_ascii=False, indent=2))
            return 1

    if args.verify and not args.compile_md:
        v_path = Path(args.verify).expanduser().resolve()
        if not v_path.is_file():
            print(json.dumps({"pass": False, "errors": [f"Không tìm thấy file HTML: {v_path}"]}, ensure_ascii=False))
            return 1
        html_content = v_path.read_text(encoding="utf-8")
        src_md_text = None
        if args.source_md:
            sm_path = Path(args.source_md).expanduser().resolve()
            if not sm_path.is_file():
                print(
                    json.dumps(
                        {"pass": False, "errors": [f"Không tìm thấy file Markdown gốc: {sm_path}"]},
                        ensure_ascii=False,
                    )
                )
                return 1
            src_md_text = sm_path.read_text(encoding="utf-8")
        res = verify_inkdoc_html(html_content, source_md_text=src_md_text, check_voice=not args.no_voice)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["pass"] else 1

    if args.deploy_pages:
        target_html = compiled_output_path if (args.compile_md and args.deploy_pages == "AUTO") else args.deploy_pages
        dep = deploy_to_github_pages(
            html_file=target_html,
            repo=args.repo,
            page_name=args.page_name,
            send_telegram=args.send_telegram,
            dry_run_dir=args.dry_run_dir,
        )
        print(json.dumps(dep, ensure_ascii=False, indent=2))
        return 0 if dep.get("ok") else 1

    ap.print_help()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
