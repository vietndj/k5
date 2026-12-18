#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_9canh.py — Cổng kiểm định tất định 7 nguyên lý cho Bài Tập Quay 9 Cảnh + Ảnh Lưới 3x3.
"""
import argparse, json, sys
from pathlib import Path
import cv2
import numpy as np


def clock_diff_deg(h1: float, h2: float) -> float:
    d = abs((h1 - h2) * 30.0) % 360.0
    return min(d, 360.0 - d)


def verify(spec_path: Path, board_path: Path = None) -> dict:
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    shots = data.get("shots", [])
    errors, warnings = [], []

    # Cổng 1: Đủ 9 cảnh & cơ cấu R / T / C / QV
    if len(shots) != 9:
        errors.append(f"G1_COUNT: Phải có đúng 9 cảnh, hiện có {len(shots)}.")
    sizes = [s.get("size", "").upper() for s in shots]
    cnt = {k: sizes.count(k) for k in ("R", "T", "C", "QV")}
    if cnt["R"] < 2 or cnt["T"] < 3 or cnt["C"] < 2 or cnt["QV"] < 1:
        errors.append(f"G1_SIZES: Sai tỷ lệ cỡ cảnh {cnt} (yêu cầu R>=2, T>=3, C>=2, QV>=1).")

    # Cổng 2: Kỷ luật tiêu cự 2x / 3x (cấm 0.5x, >=7 cảnh dùng 2x/3x)
    lenses = [str(s.get("lens", "")).lower() for s in shots]
    if any("0.5" in ln for ln in lenses):
        errors.append("G2_LENS_05X: Vi phạm cấm dùng ống kính 0.5x.")
    tele_cnt = sum(1 for ln in lenses if ("2x" in ln or "3x" in ln or "5x" in ln))
    if tele_cnt < 7:
        warnings.append(f"G2_TELE: Chỉ có {tele_cnt}/9 cảnh dùng 2x/3x (nên >= 7/9; máy không có ống 2x thì đứng lùi xa rồi phóng nhẹ).")

    # Cổng 3: Hai cảnh kề nhau đổi cỡ cảnh VÀ đổi góc đồng hồ >= 30°
    for i in range(len(shots) - 1):
        s1, s2 = shots[i], shots[i + 1]
        if s1.get("size") == s2.get("size") and not s2.get("is_match_cut", False):
            errors.append(f"G3_ADJ_SIZE: Cảnh {i+1} và {i+2} trùng cỡ cảnh ({s1.get('size')}) mà không phải Match-Cut.")
        c1, c2 = float(s1.get("clock_h", 0)), float(s2.get("clock_h", 0))
        if clock_diff_deg(c1, c2) < 30.0 - 1e-3:
            errors.append(f"G3_ANGLE_30: Cảnh {i+1} ({c1}h) -> {i+2} ({c2}h) đổi góc < 30°.")

    # Cổng 4: Nhịp thở Không Gian <-> Hành Động (không > 3 Hành động liền nhau)
    roles = [s.get("role", "").upper() for s in shots]
    kg_cnt = sum(1 for r in roles if "KHONG" in r or "KHÔNG" in r)
    if kg_cnt < 2:
        errors.append(f"G4_BREATH_TOTAL: Chỉ có {kg_cnt} cảnh KHÔNG GIAN (yêu cầu >= 2).")
    streak = 0
    for idx, r in enumerate(roles):
        if "KHONG" in r or "KHÔNG" in r:
            streak = 0
        else:
            streak += 1
            if streak > 3:
                errors.append(f"G4_BREATH_STREAK: Quá 3 cảnh HÀNH ĐỘNG liên tiếp tại cảnh #{idx+1}.")

    # Cổng 5: Phủ đủ 6 quy tắc Giờ · Sáng · Đường · Tĩnh · Động · Vào & >=3 tiền cảnh
    all_rules = " ".join(s.get("rules", "").upper() for s in shots)
    for kw in ("GIỜ", "SÁNG", "ĐƯỜNG", "TĨNH", "ĐỘNG", "VÀO"):
        if kw not in all_rules:
            errors.append(f"G5_MISSING_RULE: Bảng 9 cảnh thiếu quy tắc '{kw}'.")
    fg_cnt = sum(1 for s in shots if s.get("foreground", "").strip() and s.get("foreground", "").strip().lower() not in ("không", "none", "-"))
    if fg_cnt < 3:
        errors.append(f"G5_FOREGROUND: Chỉ có {fg_cnt} cảnh có tiền cảnh mờ (yêu cầu >= 3).")

    # Cổng 6: Trục 180° & Câu chuyện 3 hồi
    if not data.get("axis_180", "").strip():
        errors.append("G6_AXIS: Thiếu mô tả Trục 180°.")
    if not data.get("story_one_liner", "").strip():
        errors.append("G6_STORY: Thiếu câu chuyện 1 câu.")

    # Cổng 7: Kiểm định ảnh bảng Storyboard 3x3 trên đĩa (nếu có)
    img_metrics = {}
    if board_path and board_path.exists():
        bgr = cv2.imdecode(np.fromfile(str(board_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            errors.append("G7_IMAGE_READ: Không đọc được ảnh bảng 3x3.")
        else:
            h, w = bgr.shape[:2]
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            luma = float(np.mean(gray))
            img_metrics = {"width": w, "height": h, "sharpness": round(sharp, 1), "mean_luma": round(luma, 1)}
            if w < 1080 or h < 1350:
                errors.append(f"G7_RES: Ảnh bảng 3x3 quá nhỏ ({w}x{h}, cần >= 1080x1350).")
            if sharp < 80.0:
                errors.append(f"G7_BLUR: Ảnh bảng 3x3 bị mờ (sharpness={sharp:.1f} < 80).")

    ok = len(errors) == 0
    return {
        "ok": ok,
        "size_counts": cnt,
        "tele_2x3x_count": tele_cnt,
        "khong_gian_count": kg_cnt,
        "foreground_count": fg_cnt,
        "image_metrics": img_metrics,
        "errors": errors,
        "warnings": warnings,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--board", default=None)
    args = ap.parse_args()
    res = verify(Path(args.spec), Path(args.board) if args.board else None)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        try: s.reconfigure(encoding="utf-8", errors="replace")
        except Exception: pass
    main()
