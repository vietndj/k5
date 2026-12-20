# -*- coding: utf-8 -*-
"""Phần nền dùng chung: đường dẫn, ffmpeg, đọc video, dò mặt, chỉnh màu."""
from __future__ import annotations
import hashlib, json, os, re, subprocess, sys, unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np

NHA = Path.home()
K5 = Path(os.environ.get("K5_STUDIO_HOME") or NHA / ".k5_studio")
GOI = Path(__file__).resolve().parents[1]
WIN = os.name == "nt"
DUOI_VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts", ".webm", ".3gp", ".insv", ".mpg"}
KHONG_CUA_SO = 0x08000000 if WIN else 0


def doc(p, mac_dinh=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {} if mac_dinh is None else mac_dinh


def ghi(p, d):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_name(p.name + ".tam")
    tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tam, p)


def cau_hinh(): return doc(K5 / "config.json")


def lam_viec() -> Path:
    """Thư mục người dùng nhìn thấy: video, kịch bản, kho cảnh trám."""
    p = Path(os.environ.get("K5_LAM_VIEC") or cau_hinh().get("thu_muc_lam_viec") or NHA / "K5_Studio")
    for c in ("Quay_Tho", "Video_Xong", "Kich_Ban", "Canh_Tram", "Phien"):
        (p / c).mkdir(parents=True, exist_ok=True)
    return p


def _cong_cu(ten):
    p = K5 / "bin" / (ten + (".exe" if WIN else ""))
    if p.is_file(): return str(p)
    import shutil
    return shutil.which(ten)


FF = _cong_cu("ffmpeg") or "ffmpeg"
FP = _cong_cu("ffprobe")


def chay(lenh, dau_vao=None, cwd=None, kiem=True):
    r = subprocess.run([str(x) for x in lenh], input=dau_vao, capture_output=True, cwd=cwd, creationflags=KHONG_CUA_SO)
    if kiem and r.returncode:
        raise RuntimeError(f"{Path(str(lenh[0])).name} lỗi: " + r.stderr.decode("utf-8", "replace")[-900:])
    return r


def chuoi_khong_dau(s):
    s = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def ten_file(s, dai=60): return (chuoi_khong_dau(s).replace(" ", "-") or "video")[:dai].strip("-")


def tim_video(nguon):
    ra = []
    for n in nguon:
        p = Path(n).expanduser()
        if p.is_dir():
            ra += [f for f in sorted(p.rglob("*")) if f.suffix.lower() in DUOI_VIDEO and not f.name.startswith(".")]
        elif p.is_file():
            ra.append(p)
        else:
            raise SystemExit(f"Không thấy: {p}")
    return [f.resolve() for f in dict.fromkeys(ra)]


def van_tay(f: Path):
    h = hashlib.md5(str(f.stat().st_size).encode())
    with open(f, "rb") as t:
        h.update(t.read(1 << 20)); t.seek(max(0, f.stat().st_size - (1 << 20))); h.update(t.read())
    return h.hexdigest()[:16]


def xem(f) -> dict:
    """Thông số video. Trả None nếu không phải video đọc được."""
    f = Path(f)
    if FP:
        r = chay([FP, "-v", "error", "-show_streams", "-show_format", "-of", "json", f], kiem=False)
        try: d = json.loads(r.stdout or b"{}")
        except ValueError: d = {}
        v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
        if not v: return None
        tag = {**d.get("format", {}).get("tags", {}), **v.get("tags", {})}
        xoay = int(float(next((x["rotation"] for x in v.get("side_data_list", []) if "rotation" in x), tag.get("rotate", 0)))) % 180
        a, b = (v.get("avg_frame_rate") or "30/1").split("/")
        fps = float(a) / float(b) if float(b or 0) else 30.0
        dai = float(d.get("format", {}).get("duration") or v.get("duration") or 0)
        w, h, trc = v["width"], v["height"], v.get("color_transfer", "")
        gamma = str(tag.get("com.dji.camera.ColorGammaSxS") or tag.get("com.apple.quicktime.color-gamma") or "").strip()
        tieng = any(s.get("codec_type") == "audio" for s in d["streams"])
        luc = tag.get("creation_time", "")
        may = " ".join(str(tag[k]) for k in tag if k.endswith((".make", ".model")))
    else:
        t = chay([FF, "-hide_banner", "-i", f], kiem=False).stderr.decode("utf-8", "replace")
        m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", t)
        if not m: return None
        w, h = int(m[1]), int(m[2]); fps = float((re.search(r"([\d.]+) fps", t) or [0, 30])[1])
        g = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
        dai = int(g[1]) * 3600 + int(g[2]) * 60 + float(g[3]) if g else 0
        xoay = 90 if re.search(r"rotation of -?90", t) else 0
        trc = "arib-std-b67" if "arib-std-b67" in t else "smpte2084" if "smpte2084" in t else ""
        gamma = (re.search(r"(?:ColorGammaSxS|color-gamma)\s*:\s*([^\r\n]+)", t) or ["", ""])[1].strip()
        tieng = "Audio:" in t; may = ""
        luc = (re.search(r"creation_time\s*:\s*(\S+)", t) or ["", ""])[1]
    if xoay: w, h = h, w
    if dai <= 0: return None
    try: moc = datetime.fromisoformat(luc.replace("Z", "+00:00")).timestamp()
    except ValueError: moc = 0
    if moc < 946684800 * 1.2: moc = f.stat().st_mtime - dai
    return dict(file=str(f), dai=round(dai, 3), w=w, h=h, fps=round(fps, 3), trc=trc, gamma=gamma, tieng=tieng, luc=moc, may=may)


def khung(f, t, rong=640, cao=None):
    """Một khung RGB tại giây t (đã xoay đúng chiều)."""
    co = f"scale={rong}:{cao if cao else -2}"
    tam = xem(f) if cao is None else None
    if tam: cao = int(round(rong * tam["h"] / tam["w"] / 2)) * 2; co = f"scale={rong}:{cao}"
    r = chay([FF, "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", f, "-frames:v", "1", "-vf", co,
              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], kiem=False).stdout
    if len(r) < rong * cao * 3: return None
    return np.frombuffer(r[:rong * cao * 3], np.uint8).reshape(cao, rong, 3)


_MAT = None


def do_mat(anh):
    """Danh sách mặt [(x, y, rộng, cao, tin cậy)] tính theo tỉ lệ khung, mặt lớn đứng trước."""
    global _MAT
    import cv2
    if _MAT is None:
        try: cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except Exception: pass
        dl = np.fromfile(str(GOI / "tai-nguyen" / "do_mat_yunet.onnx"), np.uint8)
        _MAT = cv2.FaceDetectorYN.create("onnx", dl, np.zeros(0, np.uint8), (320, 320), 0.7)
    h, w = anh.shape[:2]
    _MAT.setInputSize((w, h))
    _, m = _MAT.detect(np.ascontiguousarray(anh[:, :, ::-1]))
    ds = [] if m is None else [(x[0] / w, x[1] / h, x[2] / w, x[3] / h, float(x[14])) for x in m.astype(float)]
    return sorted(ds, key=lambda x: -x[2] * x[3])


# ───────────────────── màu: mọi máy quay về cùng một nền, qua bảng tra .cube ─────────────────────
def loai_mau(tt, anhs):
    trc = tt.get("trc", "")
    if trc == "arib-std-b67": return "hlg"
    if trc == "smpte2084": return "pq"
    gm = str(tt.get("gamma") or "").lower()
    if any(k in gm for k in ("d-log", "dlog", "s-log", "slog", "f-log", "v-log", "apple log")): return "nhat"
    if any(k in gm for k in ("rec.709", "rec709", "normal")): return "thuong"
    x = np.concatenate([a.reshape(-1, 3)[::7] for a in anhs]).astype(float) / 255
    y = x @ [.2126, .7152, .0722]
    p5, p95 = np.percentile(y, [5, 95])
    mx = x.max(1); s_mean = float(np.where(mx > 1e-6, (mx - x.min(1)) / np.maximum(mx, 1e-6), 0.0).mean())
    if p95 - p5 >= .59 or s_mean >= .20: return "thuong"
    lo, hi = np.percentile(y, [1, 99]); bao = np.percentile(mx - x.min(1), 80)
    return "nhat" if lo > .11 and hi < .86 and hi - lo < .66 and bao < .22 else "thuong"


def _cong(x): return np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 1e-9, None) ** (1 / 2.4) - .055)


def _goc_hdr(x, loai):
    """Tín hiệu HDR BT.2020 -> hình thường BT.709 (0..1)."""
    if loai == "hlg":
        a, b, c = .17883277, .28466892, .55991073
        s = np.where(x <= .5, x * x / 3, (np.exp((x - c) / a) + b) / 12)
        Y = np.clip(s @ [.2627, .678, .0593], 1e-6, None)[:, None]
        s = s * Y ** .2 * 1000 / 203
    else:
        p = np.clip(x, 0, 1) ** (1 / 78.84375)
        s = (np.clip(p - .8359375, 0, None) / (18.8515625 - 18.6875 * p)) ** (1 / .1593017578125) * 10000 / 203
    M = np.array([[1.6605, -.5876, -.0728], [-.1246, 1.1329, -.0083], [-.0182, -.1006, 1.1187]])
    s = np.clip(s @ M.T, 0, None)
    d = s.max(1, keepdims=True); n = np.where(d <= .75, d, .75 + .25 * (1 - np.exp(-(d - .75) / .55)))
    return np.clip(_cong(s * n / np.clip(d, 1e-6, None)), 0, 1)


SAC = {"tu_nhien": (1.0, 1.0, 1.0, 1.04), "am": (1.035, 1.0, .955, 1.05), "lanh": (.97, 1.0, 1.035, 1.0),
       "dam": (1.01, 1.0, .985, 1.16), "den_trang": (1, 1, 1, 0.0)}


def _ap(x, loai, so, sac):
    if loai in ("hlg", "pq"): x = _goc_hdr(x, loai)
    if so:
        lo, hi, g, kr, kg, kb, sat = so
        x = np.clip((x - lo) / (hi - lo), 0, 1) ** g * [kr, kg, kb]
        y = (x @ [.2126, .7152, .0722])[:, None]; x = y + (x - y) * sat
    r, gg, b, s = SAC.get(sac, SAC["tu_nhien"])
    x = np.clip(x * [r, gg, b], 0, 1); y = (x @ [.2126, .7152, .0722])[:, None]
    return np.clip(y + (x - y) * s, 0, 1)


def tinh_mau(loai, anhs):
    """Đo hình thật để kéo sáng, tương phản, cân trắng vừa phải."""
    x = np.concatenate([a.reshape(-1, 3)[::5] for a in anhs]).astype(float) / 255
    if loai in ("hlg", "pq"): x = _goc_hdr(x, loai)
    y = x @ [.2126, .7152, .0722]
    lo, hi = np.percentile(y, [.7, 99.3])
    manh = loai == "nhat"
    lo = max(0, lo - .015) * (1 if manh else .55); hi = min(1, hi + .02) if manh else max(hi, .88)
    z = np.clip((x - lo) / (hi - lo), 0, 1); giua = np.median(z @ [.2126, .7152, .0722])
    g = float(np.clip(np.log(.44) / np.log(np.clip(giua, .05, .95)), .72 if manh else .82, 1.25 if manh else 1.12))
    z = z ** g
    xam = z[(z.max(1) - z.min(1) < (.16 if manh else .1)) & (z.mean(1) > .25) & (z.mean(1) < .9)]
    k = np.ones(3)
    if len(xam) > 300: k = np.clip(xam.mean() / xam.mean(0), .93, 1.07)
    sat = 1.0
    if manh:
        bao = np.percentile(z.max(1) - z.min(1), 80); sat = float(np.clip(.35 / max(bao, .05), 1.15, 1.58))
    return [round(float(v), 4) for v in (lo, hi, g, *k, sat)]


def ghi_cube(p, loai, so, sac="tu_nhien", n=33):
    t = np.linspace(0, 1, n); b, g, r = np.meshgrid(t, t, t, indexing="ij")
    y = _ap(np.stack([r, g, b], -1).reshape(-1, 3), loai, so, sac)
    Path(p).write_text(f"LUT_3D_SIZE {n}\n" + "\n".join("%.5f %.5f %.5f" % tuple(v) for v in y) + "\n", encoding="ascii")


def vao_mau(loai):
    """Đổi YUV -> RGB đúng hệ trước khi tra bảng."""
    return "scale=in_color_matrix=bt2020:in_range=auto,format=gbrp" if loai in ("hlg", "pq") else "format=gbrp"


RA_MAU = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"


def font(co, dam=True):
    from PIL import ImageFont
    thu = GOI / "may" / "edit" / "assets" / "fonts"
    ds = ("FDOverusedGrotesk-Bold.otf", "FDOverusedGrotesk-Medium.otf", "Montserrat-Bold.ttf") if dam else (
        "FDOverusedGrotesk-Medium.otf", "FDOverusedGrotesk-Bold.otf", "Montserrat-Bold.ttf")
    for t in ds:
        p = thu / t
        if p.is_file(): return ImageFont.truetype(str(p), co)
    return ImageFont.load_default()


def luoi_anh(o, ra, cot=3, rong=300):
    """o = [(nhãn, [khung, khung...])]; mỗi ô một dòng khung cạnh nhau, ghi nhãn ở trên."""
    from PIL import Image, ImageDraw
    f = font(17); the = []
    for nhan, ks in o:
        ks = [k for k in ks if k is not None]
        if not ks: continue
        w = rong // len(ks); hs = [int(w * k.shape[0] / k.shape[1]) for k in ks]
        im = Image.new("RGB", (w * len(ks), max(hs) + 24), "#111")
        for i, k in enumerate(ks): im.paste(Image.fromarray(k).resize((w, hs[i])), (i * w, 24))
        ImageDraw.Draw(im).text((4, 2), nhan, font=f, fill="#ffd54a"); the.append(im)
    if not the: return None
    hang = [the[i:i + cot] for i in range(0, len(the), cot)]
    W = max(sum(t.width + 6 for t in h) for h in hang); H = sum(max(t.height for t in h) + 6 for h in hang)
    im = Image.new("RGB", (W, H), "#333"); y = 0
    for h in hang:
        x = 0
        for t in h: im.paste(t, (x, y)); x += t.width + 6
        y += max(t.height for t in h) + 6
    im.save(ra, quality=84); return str(ra)


def boc_loi(wav, co=None):
    """Bóc lời tiếng Việt, mốc từng chữ: [[chữ, từ giây, đến giây], ...]"""
    import logging, ctranslate2
    try: ctranslate2.set_log_level(logging.ERROR); logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
    except Exception: pass
    from faster_whisper import WhisperModel
    co = co or cau_hinh().get("bo_nghe") or "small"
    goc = {"download_root": str(K5 / "bo_nghe")}
    luong = max(2, (os.cpu_count() or 4) - 2)
    try: m = WhisperModel(co, device="cpu", compute_type="int8", cpu_threads=luong, local_files_only=True, **goc)
    except Exception:
        print(f"Tải bộ nghe tiếng Việt '{co}' (chỉ lần đầu)...", flush=True)
        m = WhisperModel(co, device="cpu", compute_type="int8", cpu_threads=luong, **goc)
    am = np.frombuffer(chay([FF, "-v", "error", "-i", wav, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], kiem=False).stdout, np.int16).astype(np.float32) / 32768
    if len(am) < 1600: return []
    ds, _ = m.transcribe(am, language="vi", word_timestamps=True, vad_filter=True, beam_size=3,
                         condition_on_previous_text=False)
    return [[unicodedata.normalize("NFC", w.word.strip()), round(w.start, 2), round(w.end, 2)] for s in ds for w in (s.words or []) if w.word.strip()]
