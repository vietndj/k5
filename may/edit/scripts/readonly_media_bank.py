#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
readonly_media_bank.py — Bộ Đọc Kho Nhạc Nền & Kho Hiệu Ứng Âm Thanh SFX Chỉ Đọc (GET)
======================================================================================
- Chỉ kết nối HTTP GET một chiều tới danh mục nhạc (`resources/music_readonly_catalog.json`)
  và danh mục SFX (`assets/sfx`).
- Tuyệt đối KHÔNG có bất kỳ hàm ghi, sửa, đẩy hay xoá dữ liệu nào trên kho từ xa.
- Lưu bộ đệm cục bộ tại `$HOME/.k5_studio/cache/music/<id>.mp3`.
- Ghi lịch sử chống lặp 15 bài gần nhất tại `$HOME/.k5_studio/music_history.jsonl`.
- Chỉ khi mất mạng hoàn toàn mới chuyển về kho dự phòng `assets/bgm_offline/`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
MUSIC_CATALOG_PATH = SKILL_ROOT / "resources" / "music_readonly_catalog.json"
OFFLINE_SFX_DIR = SKILL_ROOT / "assets" / "sfx"  # tiếng động tự sinh, không bản quyền
OFFLINE_BGM_DIR = SKILL_ROOT / "assets" / "bgm_offline"

MIN_VALID_MUSIC_BYTES = 20 * 1024  # > 20KB theo chuẩn kiểm định
MIN_VALID_SFX_BYTES = 4 * 1024     # Chặn các mẫu rỗng < 4KB
RECENT_HISTORY_WINDOW = 15
USER_AGENT = "K5Studio-ReadonlyMediaBank/1.0"

MOOD_RULES: Dict[str, Dict[str, Any]] = {
    "chill": {
        "categories": {"29", "04", "03", "16", "22"},
        "bpm_range": (55, 98),
        "tags": {"orig_cat_21", "orig_cat_14", "orig_cat_15"},
    },
    "cine_chill": {
        "categories": {"29", "04", "03", "16", "22"},
        "bpm_range": (55, 100),
        "tags": {"orig_cat_21", "orig_cat_14"},
    },
    "focus": {
        "categories": {"16", "22", "07", "08"},
        "bpm_range": (60, 118),
        "tags": {"argon-cao", "22", "16"},
    },
    "cine_focus": {
        "categories": {"16", "22", "08", "07"},
        "bpm_range": (60, 120),
        "tags": {"argon-cao", "22"},
    },
    "energetic": {
        "categories": {"08", "07", "02", "05", "legacy-tension"},
        "bpm_range": (104, 180),
        "tags": {"08", "07", "argon-cao"},
    },
    "tension": {
        "categories": {"legacy-tension", "07", "16"},
        "bpm_range": (90, 140),
        "tags": {"deadline", "argon-cao"},
    },
    "ket": {
        "categories": {"legacy-ket", "legacy-clap", "08", "03"},
        "bpm_range": (75, 130),
        "tags": {"ket", "vo-tay"},
    },
}

MOOD_ALIASES: Dict[str, str] = {
    "am": "chill",
    "calm": "chill",
    "nhe": "chill",
    "nhẹ": "chill",
    "cine-chill": "cine_chill",
    "chuyen-gia": "focus",
    "chuyen_gia": "focus",
    "logic": "focus",
    "phan-tich": "focus",
    "talk": "focus",
    "speech": "focus",
    "vui": "energetic",
    "nhanh": "energetic",
    "soi-dong": "energetic",
    "action": "energetic",
    "epic": "energetic",
    "beat": "energetic",
    "kich-tinh": "tension",
    "dau-tri": "tension",
    "hook": "tension",
    "outro": "ket",
    "cam-xuc": "ket",
    "clap": "ket",
}


def get_studio_home() -> Path:
    custom = os.environ.get("K5_STUDIO_HOME", "").strip()
    if custom:
        return Path(custom).expanduser().resolve()
    return (Path.home() / ".k5_studio").resolve()


def _music_cache_dir() -> Path:
    d = get_studio_home() / "cache" / "music"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sfx_cache_dir() -> Path:
    d = get_studio_home() / "cache" / "sfx"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _history_file() -> Path:
    h = get_studio_home() / "music_history.jsonl"
    h.parent.mkdir(parents=True, exist_ok=True)
    return h


def load_music_catalog() -> Dict[str, Any]:
    if not MUSIC_CATALOG_PATH.is_file():
        raise FileNotFoundError(f"Thiếu danh mục nhạc chỉ đọc: {MUSIC_CATALOG_PATH}")
    data = json.loads(MUSIC_CATALOG_PATH.read_text(encoding="utf-8"))
    if data.get("mode") != "read_only" or not isinstance(data.get("tracks"), list):
        raise ValueError("Danh mục nhạc không đúng định dạng read_only")
    return data


def load_sfx_catalog() -> Dict[str, Any]:
    """Tiếng động nằm sẵn trong gói: assets/sfx/<vai>_<số>.wav"""
    items = []
    for i, p in enumerate(sorted(OFFLINE_SFX_DIR.glob("*.wav")), 1):
        items.append({"id": i, "name": p.stem, "category": p.stem.split("_")[0], "path": str(p)})
    return {"mode": "read_only", "items": items}


def inspect_catalogs() -> Dict[str, Any]:
    m_cat = load_music_catalog()
    s_cat = load_sfx_catalog()
    offline_tracks = sorted(str(p.name) for p in OFFLINE_BGM_DIR.glob("*.mp3")) if OFFLINE_BGM_DIR.is_dir() else []
    return {
        "ok": len(m_cat["tracks"]) > 0,
        "mode": "read_only",
        "music_count": len(m_cat["tracks"]),
        "sfx_count": len(s_cat["items"]),
        "offline_bgm_count": len(offline_tracks),
        "studio_home": str(get_studio_home()),
    }


def _is_valid_audio_bytes(head: bytes, total_size: int, min_bytes: int) -> bool:
    if total_size <= min_bytes or len(head) < 4:
        return False
    low = head[:256].lower()
    if b"<!doctype html" in low or b"<html" in low or b"<?xml" in low or b"accessdenied" in low:
        return False
    if head.startswith(b"ID3") or head.startswith(b"RIFF") or head.startswith(b"OggS") or head.startswith(b"fLaC"):
        return True
    if head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        return True
    # Một số file MP3 có padding 0x00 ngắn ở đầu trước khung đồng bộ MPEG
    for idx in range(min(len(head) - 1, 128)):
        if head[idx] == 0xFF and (head[idx + 1] & 0xE0) == 0xE0:
            return True
    return False


def is_valid_cached_audio(path: Path, min_bytes: int) -> bool:
    if not path.is_file():
        return False
    try:
        sz = path.stat().st_size
        if sz <= min_bytes:
            return False
        with path.open("rb") as fh:
            head = fh.read(256)
        return _is_valid_audio_bytes(head, sz, min_bytes)
    except OSError:
        return False


def _http_get_to_cache(readonly_url: str, dst_path: Path, min_bytes: int, timeout_s: float = 20.0) -> Tuple[bool, str]:
    """Tải chỉ đọc (HTTP GET thuần) về file tạm rồi đổi tên nguyên tử sang cache."""
    if not readonly_url.startswith(("https://", "http://")):
        return False, "invalid_url_scheme"
    req = urllib.request.Request(
        readonly_url,
        method="GET",
        headers={"User-Agent": USER_AGENT, "Accept": "audio/*,*/*;q=0.8"},
    )
    tmp_path = dst_path.with_suffix(dst_path.suffix + f".part_{os.getpid()}")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            if status != 200:
                return False, f"http_status_{status}"
            chunks: List[bytes] = []
            total = 0
            while True:
                blk = resp.read(65536)
                if not blk:
                    break
                chunks.append(blk)
                total += len(blk)
        data = b"".join(chunks)
        if not _is_valid_audio_bytes(data[:256], total, min_bytes):
            return False, f"invalid_audio_payload_{total}B"
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_bytes(data)
        tmp_path.replace(dst_path)
        return True, "downloaded"
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def read_recent_music_ids(window: int = RECENT_HISTORY_WINDOW) -> List[str]:
    h_file = _history_file()
    if not h_file.is_file():
        return []
    recent: List[str] = []
    try:
        lines = h_file.read_text(encoding="utf-8", errors="ignore").splitlines()
        for ln in reversed(lines):
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
                mid = str(obj.get("music_id") or obj.get("id") or "").strip()
                if mid and mid not in recent:
                    recent.append(mid)
                    if len(recent) >= window:
                        break
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return recent


def read_today_music_ids(day_prefix: str = "") -> Set[str]:
    """Tập mã bài nhạc đã dùng trong cùng ngày YYYY-MM-DD (chống lặp bài trong ngày)."""
    target_day = (day_prefix or datetime.now().strftime("%Y-%m-%d")).strip()[:10]
    h_file = _history_file()
    if not h_file.is_file():
        return set()
    used: Set[str] = set()
    try:
        for ln in h_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except json.JSONDecodeError:
                continue
            mid = str(obj.get("music_id") or obj.get("id") or "").strip()
            if not mid:
                continue
            rec_day = str(obj.get("day") or obj.get("date") or "").strip()[:10]
            if not rec_day and obj.get("ts") is not None:
                ts_val = obj.get("ts")
                try:
                    rec_day = datetime.fromtimestamp(float(ts_val)).strftime("%Y-%m-%d")
                except (TypeError, ValueError, OSError):
                    rec_day = str(ts_val).strip()[:10]
            if rec_day == target_day:
                used.add(mid)
    except OSError:
        return set()
    return used


def append_music_history(track: Dict[str, Any], mood: str = "", source: str = "readonly_catalog") -> None:
    h_file = _history_file()
    rec = {
        "ts": round(time.time(), 3),
        "day": datetime.now().strftime("%Y-%m-%d"),
        "music_id": str(track.get("id") or ""),
        "title": str(track.get("title") or ""),
        "category": str(track.get("category") or ""),
        "mood": mood,
        "source": source,
    }
    try:
        with h_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _score_music_track(
    track: Dict[str, Any],
    norm_mood: str,
    category: str,
    min_duration_s: float,
    seed_salt: str,
) -> Tuple[float, str]:
    score = 0.0
    t_cat = str(track.get("category") or "").strip().lower()
    t_tags = {str(x).strip().lower() for x in (track.get("tags") or [])}
    t_bpm = int(track.get("bpm") or 100)
    t_dur = float(track.get("duration_s") or 60.0)
    t_title = str(track.get("title") or "").lower()

    if category:
        cat_q = category.strip().lower()
        if cat_q == str(track.get("id") or "").lower():
            score += 100.0
        elif cat_q == t_cat or cat_q in t_tags or cat_q in t_title:
            score += 35.0

    rule = MOOD_RULES.get(norm_mood)
    if rule:
        if t_cat in rule["categories"]:
            score += 16.0
        lo_bpm, hi_bpm = rule["bpm_range"]
        if lo_bpm <= t_bpm <= hi_bpm:
            score += 12.0
        if t_tags & rule["tags"]:
            score += 6.0

    if min_duration_s > 0:
        if t_dur >= min_duration_s:
            score += 10.0
        elif t_dur >= min_duration_s * 0.7:
            score += 5.0

    # Ưu tiên thêm bài đã có sẵn trong cache hợp lệ nếu cùng điểm phù hợp, xoay vòng mượt
    digest = hashlib.md5(f"{seed_salt}:{track.get('id')}".encode("utf-8")).hexdigest()
    tie_jitter = (int(digest[:6], 16) % 1000) / 1000.0
    return score + tie_jitter, str(track.get("id") or "")


def _fallback_offline_music(mood: str = "") -> Dict[str, Any]:
    cands = sorted(OFFLINE_BGM_DIR.glob("*.mp3")) if OFFLINE_BGM_DIR.is_dir() else []
    if not cands:
        raise RuntimeError("Mất mạng và không tìm thấy nhạc dự phòng trong assets/bgm_offline/")
    today_ids = read_today_music_ids()
    pool = [c for c in cands if f"offline_{c.stem}" not in today_ids] or cands
    q = (mood or "").lower()
    picked = pool[0]
    if "focus" in q or "chuyen" in q or "logic" in q:
        for c in pool:
            if "focus" in c.stem.lower():
                picked = c
                break
    elif "chill" in q or "am" in q or "nhe" in q:
        for c in pool:
            if "chill" in c.stem.lower() or "calm" in c.stem.lower():
                picked = c
                break
    append_music_history({"id": f"offline_{picked.stem}", "title": picked.stem, "category": "offline"}, mood=mood, source="offline_fallback")
    return {
        "music_id": f"offline_{picked.stem}",
        "music_title": picked.stem,
        "category": "offline",
        "bpm": 96,
        "duration_s": 60.0,
        "music_source": "offline_fallback",
        "cached_path": str(picked.resolve()),
        "cache_hit": True,
    }


def _khong_dau(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


_TU_KHOA_MOOD: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("chill", ("nhe", "em", "am", "thu gian", "ca phe", "tra", "spa", "chill", "sang", "doi thuong", "nang som", "mua", "hoai niem")),
    ("focus", ("chuyen gia", "tap trung", "phan tich", "kien thuc", "ro loi", "diem tinh", "noi chuyen", "chia se", "logic", "tai chinh", "y khoa")),
    ("energetic", ("vui", "soi dong", "nhanh", "nang luong", "the thao", "boc", "hao hung", "tre trung", "ban le", "thoi trang")),
    ("tension", ("kich tinh", "cang", "gap", "mo dau", "hook", "dau tri", "hoi hop", "nhanh manh", "dem nguoc")),
    ("ket", ("ket", "cam xuc", "cao trao", "truyen lua", "sau lang", "buon", "vuot kho", "outro")),
)


def _doan_mood_tu_mo_ta(mo_ta: str) -> str:
    raw = (mo_ta or "").strip().lower()
    if raw in MOOD_RULES:
        return raw
    if raw in MOOD_ALIASES:
        return MOOD_ALIASES[raw]
    kd = f" {_khong_dau(mo_ta)} "
    best_m, best_c = "focus", 0
    for m, kws in _TU_KHOA_MOOD:
        c = sum(1 for kw in kws if f" {kw} " in kd)
        if c > best_c:
            best_m, best_c = m, c
    return best_m


def tim_nhac(mo_ta: str = "", n: int = 8) -> List[Dict[str, Any]]:
    """Tìm n bài nhạc hợp mô tả không khí (trả danh sách track từ danh mục chỉ đọc)."""
    tracks = list(load_music_catalog().get("tracks") or [])
    if not tracks:
        return []
    q_kd = _khong_dau(mo_ta)
    q_words = [w for w in q_kd.split() if len(w) > 1]
    q_pairs = set(zip(q_words, q_words[1:]))
    norm_mood = _doan_mood_tu_mo_ta(mo_ta)
    today_ids = read_today_music_ids()
    recent = set(read_recent_music_ids(RECENT_HISTORY_WINDOW))
    pool = [t for t in tracks if str(t.get("id") or "") not in today_ids]
    use_tracks = pool if len(pool) >= n else tracks
    scored: List[Tuple[float, str, Dict[str, Any]]] = []
    for t in use_tracks:
        tid = str(t.get("id") or "")
        base, _ = _score_music_track(t, norm_mood, "", 15.0, q_kd or "k5")
        van_ban = " ".join([
            str(t.get("title") or ""),
            str(t.get("category") or ""),
            str(t.get("mood_vi") or ""),
            " ".join(str(x) for x in (t.get("tags") or [])),
        ])
        t_words = _khong_dau(van_ban).split()
        t_set = set(t_words)
        t_pairs = set(zip(t_words, t_words[1:]))
        khop = sum(5.5 for w in set(q_words) if w in t_set) + 9.0 * len(q_pairs & t_pairs)
        if tid in today_ids:
            khop -= 50.0
        elif tid in recent:
            khop -= 4.0
        scored.append((base + khop, tid, t))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chon: List[Dict[str, Any]] = []
    da_ten = set()
    for _, _, t in scored:
        ten_goc = re.sub(r"\s*#\S+", "", _khong_dau(str(t.get("title") or ""))).strip()
        if ten_goc and ten_goc in da_ten and len(tracks) > n * 2:
            continue
        da_ten.add(ten_goc)
        chon.append(t)
        if len(chon) >= n:
            break
    return chon


def in_goi_y_nhac(mo_ta: str = "", n: int = 8) -> List[Dict[str, Any]]:
    ds = tim_nhac(mo_ta, n=n)
    for t in ds:
        bpm = int(t.get("bpm") or 100)
        dai = float(t.get("duration_s") or 60.0)
        print(f"{t.get('id')} | {t.get('title')} | {bpm} BPM | {dai:.0f}s")
    return ds


def select_and_fetch_music(
    mood: str = "focus",
    category: str = "",
    min_duration_s: float = 15.0,
    seed_key: str = "",
    max_attempts: int = 5,
) -> Dict[str, Any]:
    """
    Chọn bài nhạc phù hợp từ kho chỉ đọc (nhận được cả tên không khí, mô tả tự nhiên hoặc mã bài),
    tải về cache `$HOME/.k5_studio/cache/music/<id>.mp3`, kiểm tra > 20KB. Link chết tự sang bài kế.
    """
    raw_s = (mood or "").strip()
    raw_mood = raw_s.lower()
    if raw_s and os.path.isfile(raw_s):
        p = Path(raw_s).expanduser().resolve()
        return {
            "music_id": f"local_{p.stem}",
            "music_title": p.stem,
            "category": "custom_local",
            "bpm": 100,
            "duration_s": 60.0,
            "music_source": "local_file",
            "cached_path": str(p),
            "cache_hit": True,
        }

    cat_data = load_music_catalog()
    tracks: List[Dict[str, Any]] = list(cat_data.get("tracks") or [])
    if not tracks:
        return _fallback_offline_music(raw_mood)

    # Kiểm tra xem mood/category có phải là mã bài cụ thể không
    ma_chon = next((t for t in tracks if str(t.get("id")) == raw_s or (category and str(t.get("id")) == category.strip())), None)
    if ma_chon is None and len(raw_s) >= 8 and " " not in raw_s:
        khop_tien_to = [t for t in tracks if str(t.get("id", "")).lower().startswith(raw_mood)]
        if len(khop_tien_to) == 1:
            ma_chon = khop_tien_to[0]

    if ma_chon is not None:
        norm_mood = _doan_mood_tu_mo_ta(" ".join([str(ma_chon.get("category") or ""), *map(str, ma_chon.get("tags") or [])]))
        category = category or str(ma_chon.get("category") or "")
    else:
        norm_mood = MOOD_ALIASES.get(raw_mood, raw_mood if raw_mood in MOOD_RULES else _doan_mood_tu_mo_ta(raw_s))

    today_ids = read_today_music_ids()
    recent_ids = set(read_recent_music_ids(RECENT_HISTORY_WINDOW))
    blocked_ids = recent_ids | today_ids
    fresh_pool = (
        [t for t in tracks if str(t.get("id")) not in blocked_ids]
        or [t for t in tracks if str(t.get("id")) not in today_ids]
        or tracks
    )

    salt = seed_key or f"{int(time.time() // 3)}-{os.getpid()}-{len(blocked_ids)}"
    if ma_chon is None and " " in raw_s:
        uu_tien_tim = {str(t["id"]): (20.0 - idx) for idx, t in enumerate(tim_nhac(raw_s, n=16))}
    else:
        uu_tien_tim = {}
    ranked = sorted(
        fresh_pool,
        key=lambda t: (
            _score_music_track(t, norm_mood, category, min_duration_s, salt)[0] + uu_tien_tim.get(str(t.get("id")), 0.0),
            str(t.get("id") or ""),
        ),
        reverse=True,
    )
    if ma_chon is not None:
        ranked = [ma_chon] + [t for t in ranked if str(t.get("id")) != str(ma_chon.get("id"))]
        max_attempts = max(max_attempts, 6)

    cache_dir = _music_cache_dir()
    errors: List[str] = []
    for cand in ranked[: max(1, max_attempts)]:
        mid = str(cand["id"])
        dst = cache_dir / f"{mid}.mp3"
        if is_valid_cached_audio(dst, MIN_VALID_MUSIC_BYTES):
            append_music_history(cand, mood=norm_mood, source="readonly_catalog")
            return {
                "music_id": mid,
                "music_title": str(cand.get("title") or mid),
                "category": str(cand.get("category") or ""),
                "bpm": int(cand.get("bpm") or 100),
                "duration_s": float(cand.get("duration_s") or 60.0),
                "music_source": "readonly_catalog",
                "cached_path": str(dst.resolve()),
                "cache_hit": True,
            }

        ok, msg = _http_get_to_cache(str(cand.get("readonly_url") or ""), dst, MIN_VALID_MUSIC_BYTES, timeout_s=22.0)
        if ok and is_valid_cached_audio(dst, MIN_VALID_MUSIC_BYTES):
            append_music_history(cand, mood=norm_mood, source="readonly_catalog")
            return {
                "music_id": mid,
                "music_title": str(cand.get("title") or mid),
                "category": str(cand.get("category") or ""),
                "bpm": int(cand.get("bpm") or 100),
                "duration_s": float(cand.get("duration_s") or 60.0),
                "music_source": "readonly_catalog",
                "cached_path": str(dst.resolve()),
                "cache_hit": False,
            }
        errors.append(f"{mid}:{msg}")

    # Nếu mất mạng nhưng trong cache đã có bài hợp lệ từ lần chạy trước -> ưu tiên bài chưa dùng hôm nay
    cached_ready = [
        t for t in ranked
        if str(t.get("id")) not in today_ids and is_valid_cached_audio(cache_dir / f"{t['id']}.mp3", MIN_VALID_MUSIC_BYTES)
    ]
    if not cached_ready:
        cached_ready = [
            t for t in tracks
            if str(t.get("id")) not in today_ids and is_valid_cached_audio(cache_dir / f"{t['id']}.mp3", MIN_VALID_MUSIC_BYTES)
        ]
    if not cached_ready:
        cached_ready = [
            t for t in ranked
            if is_valid_cached_audio(cache_dir / f"{t['id']}.mp3", MIN_VALID_MUSIC_BYTES)
        ]
    if not cached_ready:
        cached_ready = [
            t for t in tracks
            if is_valid_cached_audio(cache_dir / f"{t['id']}.mp3", MIN_VALID_MUSIC_BYTES)
        ]
    if cached_ready:
        pick = cached_ready[0]
        dst = cache_dir / f"{pick['id']}.mp3"
        append_music_history(pick, mood=norm_mood, source="readonly_catalog")
        return {
            "music_id": str(pick["id"]),
            "music_title": str(pick.get("title") or pick["id"]),
            "category": str(pick.get("category") or ""),
            "bpm": int(pick.get("bpm") or 100),
            "duration_s": float(pick.get("duration_s") or 60.0),
            "music_source": "readonly_catalog",
            "cached_path": str(dst.resolve()),
            "cache_hit": True,
        }

    # Mất mạng hoàn toàn & cache rỗng -> fallback về assets/bgm_offline/
    fb = _fallback_offline_music(norm_mood)
    fb["network_errors"] = errors[:3]
    return fb


def select_and_fetch_sfx_pack(roles: Sequence[str] = ("opener", "transition", "accent")) -> List[Dict[str, Any]]:
    """Lấy tiếng động có sẵn trong gói, không cần mạng."""
    items = load_sfx_catalog()["items"]
    dinh = {"opener": 0.45, "transition": 0.22, "accent": 0.02}
    pack: List[Dict[str, Any]] = []
    for role in roles:
        for it in items:
            if it["category"] == role:
                pack.append({"sfx_id": it["id"], "name": it["name"], "category": role, "role": role,
                             "duration_s": 0.9 if role == "opener" else 0.5, "peak_s": dinh.get(role, 0.1),
                             "source": "tu_sinh", "cached_path": it["path"], "cache_hit": True})
                break
    return pack


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Bộ đọc kho nhạc nền & kho SFX chỉ đọc (GET)")
    ap.add_argument("--selftest", action="store_true", help="Kiểm tra danh mục chỉ đọc 120 nhạc & 156 SFX")
    ap.add_argument("--fetch-music", action="store_true", help="Tải thử 1 bài nhạc phù hợp vào cache")
    ap.add_argument("--fetch-sfx", action="store_true", help="Tải thử bộ 3 mẫu SFX vào cache")
    ap.add_argument("--mood", default="focus", help="Tâm trạng nhạc: chill, focus, energetic, tension, ket")
    ap.add_argument("--category", default="", help="Mã nhóm nhạc (vd: 08, 16, 22)")
    ap.add_argument("--duration", type=float, default=20.0, help="Thời lượng video ước tính (giây)")
    args = ap.parse_args(argv)

    if args.selftest or (not args.fetch_music and not args.fetch_sfx):
        info = inspect_catalogs()
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if info.get("ok") else 1

    out: Dict[str, Any] = {"ok": True}
    if args.fetch_music:
        out["music"] = select_and_fetch_music(mood=args.mood, category=args.category, min_duration_s=args.duration)
    if args.fetch_sfx:
        out["sfx_pack"] = select_and_fetch_sfx_pack()
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
