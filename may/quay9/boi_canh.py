#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
location_prep.py — Trích xuất bản đồ không gian đa góc từ Video ngắn (5-20s) hoặc Bộ ảnh bối cảnh.
Đo độ nét (Laplacian), độ sáng (luma), tỷ lệ cháy sáng (>245), khử trùng góc (dHash)
và xuất location_sheet.jpg + location_meta.json để lên bảng 9 cảnh quay.
"""
import argparse, json, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = str(Path(__file__).resolve().parents[1] / "edit" / "assets" / "fonts" / "FDOverusedGrotesk-Bold.otf")
VID_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".3gp"}
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def dhash(bgr: np.ndarray, size: int = 8) -> int:
    gray = cv2.cvtColor(cv2.resize(bgr, (size + 1, size)), cv2.COLOR_BGR2GRAY)
    diff = gray[:, 1:] > gray[:, :-1]
    val = 0
    for b in diff.flatten():
        val = (val << 1) | int(b)
    return val


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def score_frame(bgr: np.ndarray) -> dict:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (360, int(360 * gray.shape[0] / max(1, gray.shape[1]))))
    sharp = float(cv2.Laplacian(small, cv2.CV_64F).var())
    luma = float(np.mean(small))
    clip_pct = float(np.mean(small > 245) * 100.0)
    dark_pct = float(np.mean(small < 20) * 100.0)
    return {
        "sharpness": round(sharp, 1),
        "mean_luma": round(luma, 1),
        "highlight_clip_pct": round(clip_pct, 1),
        "shadow_pct": round(dark_pct, 1),
        "hash": dhash(bgr),
    }


def sample_video(path: Path, max_samples: int = 16) -> list:
    """Lấy khung bằng ffmpeg của gói (đúng chiều xoay, chạy được đường dẫn có dấu trên Windows)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import nen
    tt = nen.xem(path)
    if not tt:
        return []
    dur = float(tt.get("dai") or 0) or 10.0
    frames = []
    for i in range(max_samples):
        ts = dur * (i + 0.5) / max_samples
        rgb = nen.khung(path, ts, rong=720)
        if rgb is None:
            continue
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])
        sc = score_frame(bgr); sc["source"] = path.name; sc["time_s"] = round(ts, 2)
        frames.append((bgr, sc))
    return frames


def select_distinct(candidates: list, max_keep: int = 4) -> list:
    # Ưu tiên lấy đại diện sắc nét nhất theo từng nguồn & từng phân đoạn thời gian (quét đủ 4 góc phòng)
    by_src = {}
    for item in candidates:
        by_src.setdefault(item[1]["source"], []).append(item)
    seeds = []
    for src, items in by_src.items():
        if len(items) == 1:
            seeds.append(items[0])
        else:
            slots = max(1, max_keep - (len(by_src) - 1))
            chunk = max(1, len(items) // slots)
            for b in range(slots):
                seg = items[b * chunk : (b + 1) * chunk if b < slots - 1 else len(items)]
                if seg:
                    seeds.append(max(seg, key=lambda x: x[1]["sharpness"]))
    ranked = seeds + sorted(candidates, key=lambda x: x[1]["sharpness"], reverse=True)
    chosen = []
    for thresh in (12, 8, 4, 0):
        for bgr, sc in ranked:
            if len(chosen) >= max_keep:
                break
            if any(sc["source"] == c[1]["source"] and abs(sc.get("time_s", -9) - c[1].get("time_s", -1)) < 1.2 for c in chosen):
                continue
            if all(hamming(sc["hash"], c[1]["hash"]) >= thresh for c in chosen):
                chosen.append((bgr, sc))
        if len(chosen) >= max_keep:
            break
    chosen.sort(key=lambda x: (x[1]["source"], x[1].get("time_s", 0.0)))
    return chosen[:max_keep]


def build_sheet(chosen: list, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    n = len(chosen)
    cols = 2 if n > 1 else 1
    rows = (n + cols - 1) // cols
    cell_w, cell_h, pad = 720, 960, 16
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * cell_h + (rows + 1) * pad), (18, 16, 14))
    try:
        font = ImageFont.truetype(FONT_BOLD, 24)
    except Exception:
        font = ImageFont.load_default()
    for i, (bgr, sc) in enumerate(chosen):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb)
        # Fit cover into cell_w x cell_h
        scale = max(cell_w / im.width, cell_h / im.height)
        nw, nh = int(im.width * scale), int(im.height * scale)
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        im = im.crop(((nw - cell_w) // 2, (nh - cell_h) // 2, (nw + cell_w) // 2, (nh + cell_h) // 2))
        single_path = out_dir / f"angle_{chr(65 + i)}.jpg"
        im.save(single_path, quality=92)
        sc["angle_id"] = chr(65 + i)
        sc["image_path"] = str(single_path)
        draw = ImageDraw.Draw(im)
        tag = f"GÓC {chr(65 + i)} · sáng {sc['mean_luma']:.0f} · cháy {sc['highlight_clip_pct']}%"
        draw.rounded_rectangle([18, 18, 430, 58], radius=10, fill=(16, 14, 12))
        draw.text((30, 24), tag, font=font, fill=(232, 198, 138))
        r, c = divmod(i, cols)
        sheet.paste(im, (pad + c * (cell_w + pad), pad + r * (cell_h + pad)))
    sheet_path = out_dir / "location_sheet.jpg"
    sheet.save(sheet_path, quality=92)
    return sheet_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", nargs="+", required=True, help="File video/ảnh hoặc thư mục bối cảnh")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--max-angles", type=int, default=4)
    args = ap.parse_args()

    cands = []
    for raw in args.input:
        p = Path(raw).expanduser().resolve()
        files = sorted(p.iterdir()) if p.is_dir() else [p]
        for f in files:
            suf = f.suffix.lower()
            if suf in VID_EXTS:
                cands.extend(sample_video(f))
            elif suf in IMG_EXTS:
                bgr = cv2.imdecode(np.fromfile(str(f), dtype=np.uint8), cv2.IMREAD_COLOR)
                if bgr is not None:
                    sc = score_frame(bgr)
                    sc["source"] = f.name
                    sc["time_s"] = 0.0
                    cands.append((bgr, sc))
    if not cands:
        print("❌ Không đọc được ảnh/video đầu vào.", file=sys.stderr)
        sys.exit(2)

    chosen = select_distinct(cands, max_keep=args.max_angles)
    out_dir = Path(args.out_dir).expanduser().resolve()
    sheet_path = build_sheet(chosen, out_dir)
    meta = {
        "input_candidates": len(cands),
        "selected_angles": len(chosen),
        "location_sheet": str(sheet_path),
        "angles": [{k: v for k, v in sc.items() if k != "hash"} for _, sc in chosen],
        "lighting_hint": (
            "Cảnh có vùng chói sáng (>8% highlight clip) — bắt buộc chạm khóa AE/AF và kéo ông mặt trời -0.7 EV."
            if any(sc["highlight_clip_pct"] > 8.0 for _, sc in chosen)
            else "Ánh sáng dịu cân bằng — khóa AE/AF và kéo nhẹ -0.5 EV để giữ độ sâu bóng đổ."
        ),
    }
    meta_path = out_dir / "location_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "sheet": str(sheet_path), "meta": str(meta_path), "angles": len(chosen)}, ensure_ascii=False))


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    main()
