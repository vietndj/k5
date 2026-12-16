#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nén file ghi âm thành chất liệu 6 chặng cho kịch bản nói tự do (nen_bang_ghi_am.py).

1. Bóc băng tiếng Việt bằng faster-whisper (venv của gói: $HOME/.k5_studio/venv), lưu băng cạnh file ghi âm
   (<file>.bang.json) để chạy lại không phải bóc lần hai.
2. Tách câu, nhận ra câu hỏi của người bốc thẻ (câu có dấu ?) và dùng câu hỏi đó làm ngữ cảnh cho lời kể ngay sau.
3. Xếp từng câu kể vào 6 chặng: chủ đề & chỗ đứng · người/tình huống thật · thói quen sai & hệ quả ·
   cú lật & vì sao · lần tự loay hoay · dấu hiệu tự kiểm. Giữ nguyên từ ngữ thật của người nói,
   chỉ bỏ tiếng đệm (ờ, à, ừm, kiểu như là...).
4. Báo chặng nào còn trống để hỏi bổ sung đúng chặng đó (tối đa 2 câu).

Chạy riêng để xem băng đã xếp chặng:
  python3 nen_bang_ghi_am.py <file.m4a> [--model small]
  python3 nen_bang_ghi_am.py --selftest
"""

import argparse
import json
import os
import re
import sys
import unicodedata

STAGE_KEYS = [
    "chu_de_cho_dung",
    "nguoi_that",
    "thoi_quen_sai",
    "cu_lat_vi_sao",
    "tu_loay_hoay",
    "dau_hieu_tu_kiem",
]

STAGE_LABELS = [
    "Chặng 1 · Chủ đề và chỗ đứng",
    "Chặng 2 · Người hoặc tình huống thật",
    "Chặng 3 · Thói quen sai và hệ quả",
    "Chặng 4 · Cú lật và vì sao",
    "Chặng 5 · Lần tự loay hoay",
    "Chặng 6 · Dấu hiệu tự kiểm",
]

# Câu hỏi bổ sung khi chặng trống (gọi tên người nói qua {ten}).
STAGE_FOLLOWUP = [
    "{ten} muốn nói về chuyện gì, và lúc nghĩ ra chuyện này {ten} đang đứng ở đâu, tay đang làm gì?",
    "Có vị khách hay tình huống thật nào gần đây làm {ten} nhớ chuyện này không? Kể một chi tiết thấy tận mắt.",
    "Mọi người hay làm sai hoặc hiểu nhầm chỗ nào, và hệ quả thấy ngay là gì?",
    "Theo tay nghề của {ten}, làm ngược lại thế nào mới đúng, và vì sao làm vậy mới hết gốc?",
    "Có lần nào chính {ten} từng loay hoay, làm sai rồi mới sửa ra cách gọn như bây giờ không?",
    "Cuối video, người xem tự nhìn hoặc tự thử dấu hiệu nào ngay trong tay để biết mình làm đúng?",
]

# Thứ tự ưu tiên khi trống quá 2 chặng: người thật & cú lật là xương sống bài nói.
FOLLOWUP_PRIORITY = [1, 3, 2, 4, 5, 0]

# Dấu hiệu từ ngữ cho từng chặng (khớp cả câu hỏi của người bốc thẻ lẫn lời kể).
STAGE_CUES = [
    [r"chủ đề", r"muốn nói", r"nói về", r"đứng ở", r"đang đứng", r"ngồi ở", r"đang ở", r"tay đang",
     r"lúc đó", r"tiệm", r"quầy", r"xưởng", r"cửa hàng", r"chỗ làm", r"nghĩ ra", r"nảy ra"],
    [r"khách", r"vị khách", r"hôm qua", r"hôm trước", r"tuần trước", r"sáng nay", r"chiều qua",
     r"một chị", r"một anh", r"một cô", r"một chú", r"một bạn", r"bác", r"mang tới", r"mang đến",
     r"tình huống", r"nhìn thấy", r"tận mắt"],
    [r"hay làm", r"thường", r"cứ tưởng", r"tưởng là", r"nghĩ là", r"hiểu nhầm", r"nhầm", r"làm sai",
     r"thói quen", r"hậu quả", r"hệ quả", r"thế là", r"kết cục", r"bị hỏng", r"hỏng", r"tốn", r"mất tiền"],
    [r"thật ra", r"thực ra", r"ngược lại", r"bởi vì", r"vì sao", r"tại vì", r"nguyên nhân", r"cái gốc",
     r"gốc", r"lý do", r"mới đúng", r"đúng ra", r"phải làm", r"nên làm", r"cơ chế"],
    [r"hồi mới", r"hồi trước", r"ngày xưa", r"hồi đầu", r"lúc mới", r"chính mình", r"mình từng", r"từng",
     r"loay hoay", r"thử sai", r"làm lại", r"sửa lại", r"rút ra", r"bây giờ mình", r"giờ mình"],
    [r"tự kiểm", r"kiểm tra", r"dấu hiệu", r"tự nhìn", r"tự thử", r"sờ", r"nhìn vào", r"về nhà",
     r"ngày mai", r"sáng mai", r"nếu thấy", r"là đúng", r"là ổn", r"là được", r"cuối video", r"người xem"],
]
_CUE_RX = [[re.compile(rf"(?<!\w){c}(?!\w)", re.I | re.U) for c in cues] for cues in STAGE_CUES]

FILLER_RX = re.compile(
    r"(?<!\w)(?:ờ+|ừ+m*|ừm+|à+|ạ+ờ|ơ+|ư+m|hừm|ừ thì|kiểu như là|kiểu như|nói chung là)(?!\w)\s*,?\s*",
    re.I | re.U,
)

MIN_STAGE_WORDS = 6
AUDIO_EXTS = (".m4a", ".mp3", ".wav", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".caf", ".aiff", ".aif")


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


# ─────────────────────────── BÓC BĂNG ───────────────────────────
def _venv_python() -> str:
    return os.path.join(os.path.expanduser("~"), ".k5_studio", "venv", *(("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")))


def have_faster_whisper() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def sidecar_path(audio_path: str) -> str:
    return os.path.splitext(audio_path)[0] + ".bang.json"


def transcribe(audio_path: str, model_size: str = "small", use_cache: bool = True, hint: str = "") -> dict:
    """Trả về {"audio", "model", "duration", "segments": [{"start","end","text"}]}."""
    audio_path = os.path.abspath(audio_path)
    cache = sidecar_path(audio_path)
    if use_cache and os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(audio_path):
        try:
            data = json.load(open(cache, encoding="utf-8"))
            if data.get("segments"):
                return data
        except Exception:
            pass

    from faster_whisper import WhisperModel  # chỉ cần khi bóc băng thật

    try:  # có sẵn mô hình trên máy thì dùng ngay, không chờ mạng
        model = WhisperModel(model_size, device="cpu", compute_type="int8", local_files_only=True)
    except Exception:
        print(f"⬇️ Lần đầu: tải mô hình bóc băng '{model_size}' (một lần duy nhất)...", flush=True)
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        audio_path,
        language="vi",
        beam_size=5,
        vad_filter=True,
        initial_prompt=("Cuộc trò chuyện tiếng Việt về công việc hàng ngày. Có dấu chấm, dấu phẩy và dấu hỏi. " + hint).strip(),
    )
    segs = [
        {"start": round(s.start, 2), "end": round(s.end, 2), "text": _nfc(s.text).strip()}
        for s in segments
        if _nfc(s.text).strip()
    ]
    data = {
        "audio": audio_path,
        "model": model_size,
        "duration": round(getattr(info, "duration", 0.0) or 0.0, 1),
        "segments": segs,
    }
    try:
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    return data


# ─────────────────────────── TÁCH CÂU & XẾP CHẶNG ───────────────────────────
def clean_spoken(text: str) -> str:
    t = _nfc(text)
    t = FILLER_RX.sub("", t)
    t = re.sub(r"\s+([,.?!])", r"\1", t)
    t = re.sub(r"([,.?!])\1+", r"\1", t)
    t = re.sub(r"^[,.\s]+", "", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    if t:
        t = t[0].upper() + t[1:]
    return t


Q_END_RX = re.compile(r"(?<!\w)(không|gì|nào|đâu|sao|chưa|hả|nhỉ|chứ gì|thế nào|ra sao)\s*[?.!]*$", re.I | re.U)
Q_LEAD_RX = re.compile(
    r"^(thế thì|vậy thì|vậy|còn|có lần nào|có vị|có ai|cuối video|cuối cùng|hôm nay|theo |nhìn từ|lúc nghĩ ra)"
    r"|(thế nào|nào|gì|đâu|vì sao|tại sao)", re.I | re.U)


Q_OPEN_RX = re.compile(r"^(cuối video|cuối cùng|có lần nào|có vị khách|có ai|thế thì|vậy thì|hôm nay|người xem)", re.I | re.U)
Q_WORD_RX = re.compile(r"(?<!\w)(nào|gì|đâu|thế nào|vì sao|tại sao|ra sao)(?!\w)", re.I | re.U)


def _is_q_clause(c: str) -> bool:
    c = c.strip()
    if c.endswith("?") or Q_END_RX.search(c):
        return True
    # vế mở bằng lời dẫn hỏi và có từ để hỏi ở giữa ("cuối video, người xem thử dấu hiệu nào ngay...")
    return bool(Q_OPEN_RX.match(c) and Q_WORD_RX.search(c))


def split_units(segments: list) -> list:
    """Tách băng thành câu hỏi (người bốc thẻ) và câu kể (người nói), mỗi câu kèm mốc giây.

    Băng điện thoại thường dính câu hỏi vào lời kể trong cùng một đoạn và hay mất dấu hỏi, nên tách
    theo vế (dấu phẩy/chấm), nhận vế hỏi bằng từ cuối (không/gì/nào/đâu/sao...) rồi gom lại.
    """
    clauses = []
    for seg in segments:
        txt = _nfc(seg.get("text", ""))
        for sent in re.split(r"(?<=[.?!])\s+", txt):
            parts = [p.strip() for p in re.split(r",\s*", sent) if p.strip()]
            for j, p in enumerate(parts):
                end = j == len(parts) - 1
                clauses.append({"t": seg.get("start", 0.0), "c": p.rstrip(".?!"), "end": end,
                                "q": _is_q_clause(p)})
    # vế mở đầu câu hỏi nhiều vế ("thế thì theo tay nghề của chị, làm thế nào..., và vì sao")
    for i in range(len(clauses) - 2, -1, -1):
        if clauses[i + 1]["q"] and not clauses[i]["q"] and Q_LEAD_RX.search(clauses[i]["c"]) \
                and len(clauses[i]["c"].split()) <= 10:
            clauses[i]["q"] = True
    units, cur = [], None
    for cl in clauses:
        if len(cl["c"].split()) <= 1 and not cl["q"]:
            continue  # "ờ", "có", "dạ" lẻ
        if cur and cur["is_question"] == cl["q"] and (
            cl["q"] or (len(cur["raw"].split()) < 18 and not cur.get("closed"))
        ):
            cur["raw"] += ", " + cl["c"]
        else:
            if cur:
                units.append(cur)
            cur = {"t": cl["t"], "raw": cl["c"], "is_question": cl["q"]}
        cur["closed"] = cl["end"] and len(cur["raw"].split()) >= 8
    if cur:
        units.append(cur)
    out = []
    for u in units:
        u.pop("closed", None)
        u["text"] = clean_spoken(u["raw"])
        if u["text"] and not u["text"].endswith(("?", ".", "!")):
            u["text"] += "?" if u["is_question"] else "."
        if u["text"] and (u["is_question"] or len(u["text"].split()) >= 3):
            out.append(u)
    return out


def _cue_scores(text: str) -> list:
    return [sum(1 for rx in rxs if rx.search(text)) for rxs in _CUE_RX]


def classify_units(units: list) -> list:
    """Gắn chặng 0..5 cho từng câu kể; câu hỏi dùng làm ngữ cảnh (không vào kịch bản)."""
    answers = [u for u in units if not u["is_question"]]
    n = max(1, len(answers))
    ctx = None
    idx = 0
    last_stage = 0
    for u in units:
        sc = _cue_scores(u["text"])
        if u["is_question"]:
            # hòa điểm thì nghiêng về chặng sau ngữ cảnh đang có (thẻ hỏi đi tới, ít quay lui)
            base = -1 if ctx is None else ctx
            best = max(range(6), key=lambda s: (sc[s], s > base, -abs(s - base - 1)))
            ctx = best if sc[best] > 0 else ctx
            u["stage"] = None
            continue
        pos = idx / n
        idx += 1
        expected = min(5, int(pos * 6))
        score = []
        for s in range(6):
            v = sc[s] * 1.0
            if ctx is not None and s == ctx:
                v += 2.5
            v += max(0.0, 1.0 - abs(s - expected) * 0.45)
            if s < last_stage - 1:  # mạch kể ít khi quay ngược quá một chặng
                v -= 1.0
            score.append(v)
        st = max(range(6), key=lambda s: score[s])
        u["stage"] = st
        last_stage = max(last_stage, st)
    return units


def build_stages(units: list) -> list:
    stages = [{"key": STAGE_KEYS[i], "label": STAGE_LABELS[i], "sentences": [], "t": None} for i in range(6)]
    for u in units:
        if u.get("stage") is None:
            continue
        st = stages[u["stage"]]
        st["sentences"].append(u["text"])
        if st["t"] is None:
            st["t"] = u["t"]
    for st in stages:
        st["words"] = sum(len(s.split()) for s in st["sentences"])
        st["empty"] = st["words"] < MIN_STAGE_WORDS
    return stages


def stages_to_answers(stages: list):
    """Trả về (6 câu trả lời chính, 6 danh sách câu thật phụ) cho bộ dựng kịch bản."""
    answers, extras = [], []
    for st in stages:
        sents = list(st["sentences"])
        if not sents or st["empty"]:
            answers.append("")
            extras.append([])
            continue
        # Câu chính: 1–2 câu đầu (đủ chừng 12 tiếng trở lên); phần còn lại làm ý phụ thật
        main = [sents.pop(0)]
        while sents and len(" ".join(main).split()) < 12:
            main.append(sents.pop(0))
        answers.append(" ".join(main))
        extras.append(sents)
    return answers, extras


def pick_followups(stages: list, ten: str, max_q: int = 2) -> list:
    empties = [i for i in FOLLOWUP_PRIORITY if stages[i]["empty"]]
    return [
        {"chang": i + 1, "key": STAGE_KEYS[i], "label": STAGE_LABELS[i],
         "cau_hoi": STAGE_FOLLOWUP[i].format(ten=ten)}
        for i in empties[:max_q]
    ]


def nen_ban_bang(segments: list) -> dict:
    units = classify_units(split_units(segments))
    stages = build_stages(units)
    answers, extras = stages_to_answers(stages)
    return {"units": units, "stages": stages, "answers": answers, "extras": extras}


def fill_followups(result: dict, bo_sung: dict) -> dict:
    """Đổ câu trả lời bổ sung {số chặng 1..6 hoặc key: lời kể} vào chặng trống."""
    for k, v in (bo_sung or {}).items():
        v = clean_spoken(str(v))
        if not v:
            continue
        if str(k).isdigit():
            i = int(k) - 1
        elif k in STAGE_KEYS:
            i = STAGE_KEYS.index(k)
        else:
            continue
        if 0 <= i < 6:
            st = result["stages"][i]
            st["sentences"] = [v] + st["sentences"] if st["empty"] else st["sentences"] + [v]
            st["words"] = sum(len(s.split()) for s in st["sentences"])
            st["empty"] = st["words"] < MIN_STAGE_WORDS
    result["answers"], result["extras"] = stages_to_answers(result["stages"])
    return result


def tom_tat_chang(result: dict) -> str:
    out = []
    for st in result["stages"]:
        mark = "TRỐNG" if st["empty"] else f"{len(st['sentences'])} câu · {st['words']} tiếng"
        out.append(f"  • {st['label']}: {mark}")
        for s in st["sentences"][:2]:
            out.append(f"      “{s[:110]}”")
    return "\n".join(out)


# ─────────────────────────── TỰ KIỂM ───────────────────────────
SAMPLE_SEGMENTS = [
    {"start": 0.0, "text": "Hôm nay bạn muốn nói về chuyện gì, lúc nghĩ ra bạn đang đứng ở đâu?"},
    {"start": 5.0, "text": "Mình muốn nói chuyện thay nhớt xe máy. Lúc đó mình đang ngồi xổm cạnh chiếc xe số ở cửa tiệm, tay cầm cái phễu."},
    {"start": 14.0, "text": "Có vị khách nào làm bạn nhớ chuyện này không?"},
    {"start": 18.0, "text": "Có. Sáng qua một chú chạy xe ôm dắt xe vào, máy kêu lạch cạch. Mình rút que thăm ra thì nhớt đen sì, chỉ còn một chút dưới đáy."},
    {"start": 30.0, "text": "Mọi người hay làm sai chỗ nào, hậu quả là gì?"},
    {"start": 34.0, "text": "Ờ, nhiều người cứ tưởng xe còn chạy êm là chưa cần thay. Thế là để quá hai nghìn cây số, máy nóng, hao xăng, có xe phải bổ máy."},
    {"start": 46.0, "text": "Vậy thật ra phải làm sao, vì sao?"},
    {"start": 50.0, "text": "Thật ra phải nhìn số cây số chứ không nhìn tiếng máy. Vì nhớt cũ mất độ nhớt từ từ, máy vẫn chạy nhưng các chi tiết mòn dần mà mình không nghe thấy."},
    {"start": 62.0, "text": "Có lần nào chính bạn loay hoay không?"},
    {"start": 66.0, "text": "Hồi mới mở tiệm mình cũng dặn khách bằng miệng, khách quên hết. Sau mình viết số cây số lên miếng dán nhỏ, dán ngay cạnh đồng hồ xe."},
    {"start": 78.0, "text": "Cuối cùng người xem tự kiểm tra bằng dấu hiệu gì?"},
    {"start": 82.0, "text": "Về nhà rút que thăm nhớt ra, nhỏ một giọt lên tờ giấy trắng. Nếu thấy loang màu nâu trong là ổn, đen đặc là phải thay ngay."},
]


def run_selftest() -> int:
    res = nen_ban_bang(SAMPLE_SEGMENTS)
    got = [st["empty"] for st in res["stages"]]
    stage_of = {u["text"][:20]: u.get("stage") for u in res["units"]}
    ok = (
        not any(got)
        and "nhớt" in res["answers"][0]
        and "chú" in res["answers"][1]
        and "cứ tưởng" in res["answers"][2]
        and "Thật ra" in res["answers"][3]
        and "Hồi mới" in res["answers"][4]
        and "que thăm" in res["answers"][5]
        and not any("Ờ" in a for a in res["answers"])
    )
    # Chặng trống → chỉ hỏi đúng chặng đó, tối đa 2 câu
    thin = nen_ban_bang(SAMPLE_SEGMENTS[:4] + SAMPLE_SEGMENTS[10:])
    fq = pick_followups(thin["stages"], "Lan")
    ok = ok and 1 <= len(fq) <= 2 and all(thin["stages"][q["chang"] - 1]["empty"] for q in fq)
    filled = fill_followups(thin, {str(q["chang"]): "Thật ra phải nhìn số cây số trên đồng hồ chứ không nghe tiếng máy" for q in fq})
    ok = ok and all(not filled["stages"][q["chang"] - 1]["empty"] for q in fq)
    print(json.dumps({"selftest_pass": ok, "empty": got, "followups": [q["chang"] for q in fq],
                      "stage_of": stage_of}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="Bóc băng file ghi âm và xếp lời kể vào 6 chặng")
    ap.add_argument("audio", nargs="?")
    ap.add_argument("--model", default=os.environ.get("K5_WHISPER_MODEL", "small"))
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--name", default="bạn")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(run_selftest())
    if not a.audio:
        ap.error("cần đường dẫn file ghi âm")
    data = transcribe(a.audio, a.model, use_cache=not a.no_cache)
    res = nen_ban_bang(data["segments"])
    print(tom_tat_chang(res))
    print(json.dumps({"can_hoi": pick_followups(res["stages"], a.name)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
