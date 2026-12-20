# -*- coding: utf-8 -*-
"""Kho cảnh trám: nhập từ thư mục hoặc link, cắt cảnh tốt, gắn nhãn, tìm, trang xem, sao lưu."""
from __future__ import annotations
import html, json, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import nen
from nen import FF, chay, chuoi_khong_dau


def goc(): return nen.lam_viec() / "Canh_Tram"
def so_file(): return goc() / "so_canh_tram.json"
def so(): return nen.doc(so_file(), {"canh": [], "da_quet": {}})
def dung_duoc(s): return [c for c in s["canh"] if not c.get("bo")]


def tinh_trang():
    s = so(); c = dung_duoc(s); cho = [x for x in c if not x.get("mo_ta")]
    if not c:
        print("KHO CẢNH TRÁM: ĐANG TRỐNG (0 cảnh).\n"
              "Nhập được từ: thư mục video cũ trên máy, link video Facebook/Reel, link TikTok (cả kênh), link YouTube (cả kênh).")
        return
    print(f"KHO CẢNH TRÁM: {len(c)} cảnh, {sum(x['dai'] for x in c) / 60:.1f} phút, từ {len({x['nguon'] for x in c})} video gốc. "
          f"Chờ gắn nhãn: {len(cho)}. Đã dùng vào video: {sum(bool(x.get('da_dung')) for x in c)}.")
    dem = {}
    for x in c: dem[x.get("loai") or "chưa xếp loại"] = dem.get(x.get("loai") or "chưa xếp loại", 0) + 1
    print("Theo loại: " + ", ".join(f"{k} {v}" for k, v in sorted(dem.items(), key=lambda t: -t[1])))
    for f in sorted((goc() / "Cho_Nhan").glob("*.jpg")) if cho else []: print("Lưới ảnh chờ nhãn:", f)


# ───────── tải từ link ─────────
def tai_link(links, toi_da=30, trinh_duyet=None):
    import yt_dlp
    ra, loi = [], []
    thu = goc() / "Nguon_Tai_Ve"; thu.mkdir(parents=True, exist_ok=True)
    for l in links:
        tep = []
        def xong(d, tep=tep):
            if d["status"] == "finished" and d.get("postprocessor") == "MoveFiles":
                i = d["info_dict"]; tep.append((i.get("filepath"), i.get("webpage_url") or l, i.get("title") or ""))
        o = dict(outtmpl=str(thu / "%(extractor_key)s_%(id).60s.%(ext)s"), format="bv*[vcodec^=avc1]+ba[ext=m4a]/bv*+ba/b",
                 format_sort=["res:1080"], merge_output_format="mp4", playlistend=toi_da, ignoreerrors="only_download",
                 ffmpeg_location=str(nen.K5 / "bin") if (nen.K5 / "bin" / Path(FF).name).exists() else None,
                 quiet=True, noprogress=True, no_warnings=True, retries=3, windowsfilenames=True, postprocessor_hooks=[xong],
                 match_filter=yt_dlp.utils.match_filter_func("!is_live & duration <? 5400"))
        if trinh_duyet: o["cookiesfrombrowser"] = (trinh_duyet,)
        ly = []
        class Ghi:
            def debug(self, m): pass
            def info(self, m): pass
            def warning(self, m): pass
            def error(self, m): ly.append(str(m))
        o["logger"] = Ghi()
        try:
            with yt_dlp.YoutubeDL(o) as y: y.extract_info(l)
        except Exception as e: ly.append(str(e))
        if tep:
            ra += tep; print(f"Đã tải {len(tep)} video từ {l}", flush=True)
        else:
            t = " ".join(ly)[-260:] or "link không có video"
            loi.append(l); print(f"KHÔNG TẢI ĐƯỢC {l}: {t}", flush=True)
            if "facebook" in l and not any(k in l for k in ("/reel/", "/videos/", "/watch", "/share/", "fb.watch")):
                print("  → Đây là link cả trang/hồ sơ Facebook. Mở trang bằng trình duyệt, gom link từng reel/video rồi đưa vào lệnh nhap.")
    return ra, loi


# ───────── chọn đoạn đẹp ─────────
def _do_hinh(f, tt):
    import cv2
    nang = tt["w"] * tt["h"] > 2200000 and tt["dai"] > 90
    fps = 2 if nang else 4
    rong = 256; cao = int(round(rong * tt["h"] / tt["w"] / 2)) * 2
    r = chay([FF, "-v", "error", *(["-skip_frame", "nokey"] if nang else []), "-hwaccel", "auto", "-i", f, "-an", "-vf",
              f"fps={fps},scale={rong}:{cao}:flags=area,format=gray", "-f", "rawvideo", "-"], kiem=False).stdout
    a = np.frombuffer(r[:len(r) // (rong * cao) * rong * cao], np.uint8).reshape(-1, cao, rong)
    if len(a) < 2: return None
    net = np.array([cv2.Laplacian(x, cv2.CV_32F).var() for x in a])
    nho = np.stack([cv2.resize(x, (32, 32), interpolation=cv2.INTER_AREA) for x in a]).astype(np.float32)
    nhay = np.r_[0, np.abs(np.diff(nho, axis=0)).mean((1, 2))]
    return fps, net, a.mean((1, 2)), nhay, nho


def _dau(n):  # dấu vân 64 bit của khung 32x32
    x = n.reshape(8, 4, 8, 4).mean((1, 3)); return (x > np.median(x)).ravel()


_VIEN32 = np.ones((32, 32), dtype=bool); _VIEN32[6:26, 7:25] = False
_VIEN8 = np.ones((8, 8), dtype=bool); _VIEN8[1:7, 1:7] = False


def _tuong_quan(a, b):
    x = a.ravel().astype(np.float64); y = b.ravel().astype(np.float64)
    x -= x.mean(); y -= y.mean(); m = np.linalg.norm(x) * np.linalg.norm(y)
    return float((x @ y) / m) if m > 1e-6 else 1.0


def _doc_luong_tach(f, tt):
    import cv2
    cv2.setNumThreads(1)
    dai = tt["dai"]; lon = tt["w"] * tt["h"] >= 900000
    fps = 8 if dai < 4.0 else (5 if dai <= 150 else 2)
    co = 224
    buoc_k = 45.0 if dai <= 150 else 75.0
    khucs = [(0.0, dai)] if dai <= 70 else [(float(t0), float(min(buoc_k, dai - t0))) for t0 in np.arange(0.0, dai - 0.2, buoc_k)]

    def giai_khuc(td):
        import time
        t0, dt = td; ss = ["-ss", f"{t0:.3f}", "-t", f"{dt:.3f}"] if len(khucs) > 1 else []
        du_b = max(1, int((dt - 0.35) * fps * 0.80)) * co * co
        b = b""
        if sys.platform == "darwin" and lon:
            fmts = ("p010le", "nv12") if tt.get("trc") in ("arib-std-b67", "smpte2084") else ("nv12", "p010le")
            for lan_thu in range(3):
                for pfmt in fmts:
                    b = chay([FF, "-v", "error", "-hwaccel", "videotoolbox", "-hwaccel_output_format", "videotoolbox_vld",
                              *ss, "-i", f, "-an", "-vf", f"fps={fps},scale_vt=w={co}:h={co},hwdownload,format={pfmt},format=gray",
                              "-f", "rawvideo", "-"], kiem=False).stdout
                    if len(b) >= du_b: break
                if len(b) >= du_b: break
                if lan_thu < 2: time.sleep(0.15 * (lan_thu + 1))
        if len(b) < du_b:
            b = chay([FF, "-v", "error", "-threads", "2", *ss, "-i", f, "-an",
                      "-vf", f"fps={fps},scale={co}:{co}:flags=fast_bilinear,format=gray",
                      "-f", "rawvideo", "-"], kiem=False).stdout
        b = b[:len(b) // (co * co) * (co * co)]
        if len(khucs) > 1 and len(b) >= co * co:
            can = max(1, int(round(dt * fps))) * co * co
            if len(b) > can: b = b[:can]
            elif len(b) < can: b += b[-(co * co):] * ((can - len(b)) // (co * co))
        return b

    if len(khucs) == 1:
        r = giai_khuc(khucs[0])
    else:
        with ThreadPoolExecutor(min(2, len(khucs))) as ex:
            r = b"".join(ex.map(giai_khuc, khucs))
    n = len(r) // (co * co)
    if n < 2: return None
    a = np.frombuffer(r[:n * co * co], np.uint8).reshape(n, co, co)
    net = np.array([cv2.Laplacian(x, cv2.CV_32F).var() for x in a])
    nho = np.stack([cv2.resize(x, (32, 32), interpolation=cv2.INTER_AREA) for x in a]).astype(np.float32)
    nhay = np.r_[0.0, np.abs(np.diff(nho, axis=0)).mean((1, 2))]
    return fps, a, net, nhay, nho


def _theo_doi_lk(g1, g2, luoi):
    import cv2
    co = g1.shape[0]
    goc_them = cv2.goodFeaturesToTrack(g1, maxCorners=110, qualityLevel=0.015, minDistance=9)
    p0 = luoi if goc_them is None else np.vstack([luoi, goc_them.reshape(-1, 2)]).astype(np.float32)
    ix = np.clip(np.round(p0[:, 0]).astype(int), 2, co - 3)
    iy = np.clip(np.round(p0[:, 1]).astype(int), 2, co - 3)
    g1i = g1.astype(np.int16)
    grad = np.maximum(np.abs(g1i[iy, ix + 1] - g1i[iy, ix - 1]), np.abs(g1i[iy + 1, ix] - g1i[iy - 1, ix]))
    p0 = p0[grad >= 9]
    if len(p0) < 4: return np.empty((0, 2), np.float32), np.empty((0, 2), np.float32)
    p1, st1, _ = cv2.calcOpticalFlowPyrLK(g1, g2, p0, None, winSize=(21, 21), maxLevel=3)
    if p1 is None: return np.empty((0, 2), np.float32), np.empty((0, 2), np.float32)
    p0r, st2, _ = cv2.calcOpticalFlowPyrLK(g2, g1, p1, None, winSize=(21, 21), maxLevel=3)
    ok = ((st1.ravel() == 1) & (st2.ravel() == 1) &
          (p1[:, 0] >= 4) & (p1[:, 0] <= co - 5) & (p1[:, 1] >= 4) & (p1[:, 1] <= co - 5) &
          (np.hypot(p0[:, 0] - p0r[:, 0], p0[:, 1] - p0r[:, 1]) < 1.75))
    if not ok.any(): return np.empty((0, 2), np.float32), np.empty((0, 2), np.float32)
    q0, q1 = p0[ok], p1[ok]
    x0 = np.clip(np.round(q0[:, 0]).astype(int), 2, co - 3); y0 = np.clip(np.round(q0[:, 1]).astype(int), 2, co - 3)
    x1 = np.clip(np.round(q1[:, 0]).astype(int), 2, co - 3); y1 = np.clip(np.round(q1[:, 1]).astype(int), 2, co - 3)
    d_cuc_bo = np.abs(g1[y0, x0].astype(np.float32) - g2[y1, x1].astype(np.float32))
    giu = d_cuc_bo <= 26.0
    return q0[giu], q1[giu]


def _vien_dung_im(n1, n2, tol=3.6, ty_le=0.56):
    if float(n1[_VIEN32].std()) < 4.5 or float(n2[_VIEN32].std()) < 4.5:
        return False
    dv = n2[_VIEN32] - n1[_VIEN32]
    dc = float(np.clip(np.median(dv), -16.0, 16.0))
    return float((np.abs(dv - dc) <= tol).mean()) >= ty_le


def _khop_nen(g1, g2, n1, n2, orb, bf, luoi, doi_toi_da=0.165, la_mep=False):
    import cv2, math
    sdiff = float(np.abs(n2 - n1).mean()); vdiff_m = np.abs(n2[_VIEN32] - n1[_VIEN32]); bdiff = float(vdiff_m.mean())
    if (not la_mep) and sdiff < 7.0 and bdiff < 7.0 and (_tuong_quan(n1, n2) >= 0.86 or float(n1.std()) < 18.0):
        return True
    if la_mep and sdiff < 4.5 and bdiff < 4.5 and _tuong_quan(n1, n2) >= 0.94:
        return True
    if (not la_mep) and _vien_dung_im(n1, n2, 3.8, 0.56):
        z1 = cv2.resize(n1[8:24, 8:24], (32, 32), interpolation=cv2.INTER_LINEAR)
        z2 = cv2.resize(n2[8:24, 8:24], (32, 32), interpolation=cv2.INTER_LINEAR)
        if max(_tuong_quan(z1, n2), _tuong_quan(n1, z2)) < _tuong_quan(n1, n2) + 0.12:
            return True
    co = g1.shape[0]
    q0, q1 = _theo_doi_lk(g1, g2, luoi)
    kp1, des1 = orb.detectAndCompute(g1, None)
    kp2, des2 = orb.detectAndCompute(g2, None)
    if des1 is not None and des2 is not None and len(kp1) >= 4 and len(kp2) >= 4:
        ms = [m for m in bf.match(des1, des2) if m.distance <= 52]
        if ms:
            o0 = np.float32([kp1[m.queryIdx].pt for m in ms])
            o1 = np.float32([kp2[m.trainIdx].pt for m in ms])
            q0 = np.vstack([q0, o0]) if len(q0) else o0
            q1 = np.vstack([q1, o1]) if len(q1) else o1
    if len(q0) >= 6:
        dich = np.hypot(q1[:, 0] - q0[:, 0], q1[:, 1] - q0[:, 1])
        if not la_mep:
            im = dich < 2.2
            so_im = int(im.sum())
            if so_im >= 7:
                pts_im = q0[im]
                span_im = float(np.hypot(pts_im[:, None, 0] - pts_im[None, :, 0], pts_im[:, None, 1] - pts_im[None, :, 1]).max())
                so_vung_im = len({(int(p[0] * 4 // co), int(p[1] * 4 // co)) for p in pts_im})
                if so_im >= 18 and so_vung_im >= 3:
                    return True
                if so_im >= 7 and span_im >= co * 0.42 and so_vung_im >= 3:
                    zn_ok = 0
                    for p_i, q_i in zip(pts_im, q1[im]):
                        px, py = int(round(float(p_i[0]))), int(round(float(p_i[1])))
                        qx, qy = int(round(float(q_i[0]))), int(round(float(q_i[1])))
                        if 7 <= px < co - 7 and 7 <= py < co - 7 and 7 <= qx < co - 7 and 7 <= qy < co - 7:
                            pa = g1[py - 6:py + 7, px - 6:px + 7]; pb = g2[qy - 6:qy + 7, qx - 6:qx + 7]
                            if float(pa.std()) >= 4.2 and _tuong_quan(pa, pb) >= 0.76:
                                zn_ok += 1
                    if zn_ok >= 6:
                        return True
        tran_doi = doi_toi_da if (la_mep or doi_toi_da < 0.14) else max(doi_toi_da, 0.28)
        giu_goc = dich <= co * (max(0.11, doi_toi_da * 2.0) if la_mep else max(0.23, tran_doi + 0.08))
        if int(giu_goc.sum()) >= 6:
            s0, s1 = q0[giu_goc], q1[giu_goc]
            cv2.setRNGSeed(202605)
            M, inl = cv2.estimateAffine2D(s0, s1, method=cv2.RANSAC, ransacReprojThreshold=3.6 if la_mep else 4.2, maxIters=240)
            if M is not None and inl is not None:
                inl_m = inl.ravel().astype(bool); nin = int(inl_m.sum())
                det = float(M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0])
                if det > 0.0 and nin >= 6:
                    sc = math.sqrt(det)
                    sv = np.linalg.svd(M[:, :2], compute_uv=False)
                    meo = float(sv[0] / max(sv[1], 1e-6))
                    c1 = M @ np.array([co * 0.5, co * 0.5, 1.0])
                    doi_tam = float(math.hypot(c1[0] - co * 0.5, c1[1] - co * 0.5)) / co
                    sc_ok = (0.92 <= sc <= 1.09) if la_mep else (0.76 <= sc <= 1.32)
                    if sc_ok and meo <= (1.16 if la_mep else 1.24) and doi_tam <= tran_doi:
                        pts_in = s0[inl_m]
                        vung = len({(int(p[0] * 4 // co), int(p[1] * 4 // co)) for p in pts_in})
                        w1 = cv2.warpAffine(g1, M, (co, co), borderMode=cv2.BORDER_REPLICATE)
                        b1 = w1.reshape(8, co // 8, 8, co // 8).transpose(0, 2, 1, 3).reshape(64, -1).astype(np.float32)
                        b2 = g2.reshape(8, co // 8, 8, co // 8).transpose(0, 2, 1, 3).reshape(64, -1).astype(np.float32)
                        mad = np.abs(b1 - b2).mean(1)
                        sd1, sd2 = b1.std(1), b2.std(1); sdm = np.maximum(sd1, sd2)
                        b1c = b1 - b1.mean(1, keepdims=True); b2c = b2 - b2.mean(1, keepdims=True)
                        zn = (b1c * b2c).sum(1) / np.maximum(np.linalg.norm(b1c, axis=1) * np.linalg.norm(b2c, axis=1), 1e-5)
                        o_khop = ((sdm >= 4.5) & ((mad <= 9.0) | ((mad <= 14.5) & (zn >= 0.75)))) | ((sdm < 4.5) & (mad <= 7.0))
                        o_khop8 = o_khop.reshape(8, 8)
                        tl_vien = float(o_khop8[_VIEN8].mean()); tl_all = float(o_khop.mean())
                        if doi_tam > doi_toi_da or not (0.87 <= sc <= 1.15):
                            if 0.76 <= sc <= 1.32 and meo <= 1.16 and nin >= 20 and vung >= 5 and (tl_vien >= 0.32 or tl_all >= 0.36):
                                return True
                        else:
                            if la_mep and nin >= 12 and vung >= 3 and (tl_vien >= 0.28 or tl_all >= 0.30):
                                return True
                            if (nin >= 13 and vung >= 3 and (tl_vien >= 0.30 or tl_all >= 0.33)) or (
                                nin >= 6 and vung >= 2 and tl_vien >= 0.46 and tl_all >= 0.42):
                                return True
    it_diem = (kp1 is None or len(kp1) < 12) and (kp2 is None or len(kp2) < 12)
    if it_diem:
        bdiff = float(np.abs(n2[_VIEN32] - n1[_VIEN32]).mean()); sdiff = float(np.abs(n2 - n1).mean())
        if bdiff < 8.5 and _tuong_quan(n1[_VIEN32], n2[_VIEN32]) >= 0.90 and sdiff < 12.0:
            return True
    return False


def _cung_hau_canh_ae(g1, g2, orb, bf, luoi, doi_toi_da=0.155):
    import cv2, math
    co = g1.shape[0]
    q0, q1 = _theo_doi_lk(g1, g2, luoi)
    kp1, des1 = orb.detectAndCompute(g1, None)
    kp2, des2 = orb.detectAndCompute(g2, None)
    if des1 is not None and des2 is not None and len(kp1) >= 4 and len(kp2) >= 4:
        ms = [m for m in bf.match(des1, des2) if m.distance <= 52]
        if ms:
            o0 = np.float32([kp1[m.queryIdx].pt for m in ms])
            o1 = np.float32([kp2[m.trainIdx].pt for m in ms])
            q0 = np.vstack([q0, o0]) if len(q0) else o0
            q1 = np.vstack([q1, o1]) if len(q1) else o1
    if len(q0) < 14: return False
    giu = np.hypot(q1[:, 0] - q0[:, 0], q1[:, 1] - q0[:, 1]) <= co * 0.36
    if int(giu.sum()) < 14: return False
    s0, s1 = q0[giu], q1[giu]
    cv2.setRNGSeed(202605)
    M, inl = cv2.estimateAffine2D(s0, s1, method=cv2.RANSAC, ransacReprojThreshold=4.2, maxIters=240)
    if M is None or inl is None: return False
    inl_m = inl.ravel().astype(bool); nin = int(inl_m.sum())
    det = float(M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0])
    if det <= 0.0: return False
    sc = math.sqrt(det); sv = np.linalg.svd(M[:, :2], compute_uv=False)
    if float(sv[0] / max(sv[1], 1e-6)) > 1.18: return False
    c1 = M @ np.array([co * 0.5, co * 0.5, 1.0])
    doi_tam = float(math.hypot(c1[0] - co * 0.5, c1[1] - co * 0.5)) / co
    if doi_tam > doi_toi_da: return False
    may_tinh = doi_tam <= 0.065 and 0.93 <= sc <= 1.07
    if not (may_tinh and nin >= max(16, int(0.45 * len(s0)))) and not (
            0.88 <= sc <= 1.14 and nin >= max(20, int(0.62 * len(s0)))):
        return False
    w1s = cv2.GaussianBlur(cv2.warpAffine(g1, M, (co, co), borderMode=cv2.BORDER_REPLICATE), (3, 3), 0.9)
    g2s = cv2.GaussianBlur(g2, (3, 3), 0.9)
    zn_pts = []; o_in = set(); ng_zn = 0.70 if may_tinh else 0.72
    for q_i in s1[inl_m]:
        qx, qy = int(round(float(q_i[0]))), int(round(float(q_i[1])))
        if 8 <= qx < co - 8 and 8 <= qy < co - 8:
            pa = w1s[qy - 7:qy + 8, qx - 7:qx + 8]; pb = g2s[qy - 7:qy + 8, qx - 7:qx + 8]
            if float(pa.std()) >= 4.0 and float(pb.std()) >= 4.0 and _tuong_quan(pa, pb) >= ng_zn:
                zn_pts.append((qx, qy)); o_in.add((qx * 4 // co, qy * 4 // co))
    if len(zn_pts) < (14 if may_tinh else 18) or len(o_in) < (1 if may_tinh else 3): return False
    zp = np.array(zn_pts, dtype=np.float32)
    return float(np.hypot(zp[:, None, 0] - zp[None, :, 0], zp[:, None, 1] - zp[None, :, 1]).max()) >= co * (0.14 if may_tinh else 0.30)


def _con_goc_chan_may(g_ung, g_goc, orb, bf, luoi):
    co = g_ung.shape[0]
    q0, q1 = _theo_doi_lk(g_ung, g_goc, luoi)
    kp1, des1 = orb.detectAndCompute(g_ung, None)
    kp2, des2 = orb.detectAndCompute(g_goc, None)
    if des1 is not None and des2 is not None and len(kp1) >= 4 and len(kp2) >= 4:
        ms = [m for m in bf.match(des1, des2) if m.distance <= 50]
        if ms:
            o0 = np.float32([kp1[m.queryIdx].pt for m in ms])
            o1 = np.float32([kp2[m.trainIdx].pt for m in ms])
            q0 = np.vstack([q0, o0]) if len(q0) else o0
            q1 = np.vstack([q1, o1]) if len(q1) else o1
    if len(q0) < 7: return False
    im = np.hypot(q1[:, 0] - q0[:, 0], q1[:, 1] - q0[:, 1]) < 2.5
    if int(im.sum()) < 7: return False
    p_im, q_im = q0[im], q1[im]
    if len({(int(p[0] * 4 // co), int(p[1] * 4 // co)) for p in p_im}) < 2: return False
    pts_ok = []; o_zn = set()
    for p_i, q_i in zip(p_im, q_im):
        px, py = int(round(float(p_i[0]))), int(round(float(p_i[1])))
        qx, qy = int(round(float(q_i[0]))), int(round(float(q_i[1])))
        if 7 <= px < co - 7 and 7 <= py < co - 7 and 7 <= qx < co - 7 and 7 <= qy < co - 7:
            pa = g_ung[py - 6:py + 7, px - 6:px + 7]; pb = g_goc[qy - 6:qy + 7, qx - 6:qx + 7]
            if float(pa.std()) >= 4.2 and float(pb.std()) >= 4.2 and _tuong_quan(pa, pb) >= 0.76:
                pts_ok.append((px, py)); o_zn.add((px * 4 // co, py * 4 // co))
    if len(pts_ok) < 6 or len(o_zn) < 2: return False
    pa_m = np.array(pts_ok, dtype=np.float32)
    return float(np.hypot(pa_m[:, None, 0] - pa_m[None, :, 0], pa_m[:, None, 1] - pa_m[None, :, 1]).max()) >= co * 0.30


def _do_min_moc(f, t_tu, t_den, la_lia=False):
    """Dò mịn trong đoạn [t_tu, t_den] ở 25 hình/giây để sai số mốc cắt <= 0,1 giây."""
    import cv2
    fps_m = 25; t0 = max(0.0, t_tu); dt = max(0.25, t_den - t0)
    r = chay([FF, "-v", "error", "-threads", "2", "-ss", f"{t0:.3f}", "-t", f"{dt:.3f}", "-i", f, "-an",
              "-vf", f"fps={fps_m},scale=64:64:flags=fast_bilinear,format=gray", "-f", "rawvideo", "-"], kiem=False).stdout
    n = len(r) // 4096
    if n < 3: return round((t_tu + t_den) / 2, 2)
    a = np.frombuffer(r[:n * 4096], np.uint8).reshape(n, 64, 64).astype(np.float32)
    nhay = np.r_[0.0, np.abs(np.diff(a, axis=0)).mean((1, 2))]
    if not la_lia:
        m = max(2, min(4, n // 5))
        trai = np.median(a[:m], axis=0); phai = np.median(a[n - m:], axis=0)
        hieu = np.abs(a - trai).mean((1, 2)) - np.abs(a - phai).mean((1, 2))
        diem_bac = np.array([0.0] + [float(hieu[k:].mean() - hieu[:k].mean()) for k in range(1, n)], dtype=np.float32)
        nhay_max = max(float(nhay.max()), 1e-5)
        k_bac = int(np.argmax(np.maximum(0.0, diem_bac) * (0.35 + 0.65 * (nhay / nhay_max))))
        if diem_bac[k_bac] >= 6.0 and nhay[k_bac] >= max(6.0, float(np.median(nhay)) * 1.25):
            return round(t0 + k_bac / fps_m, 2)
        k = int(np.argmax(nhay))
        if nhay[k] > max(11.0, float(np.median(nhay)) * 2.8): return round(t0 + k / fps_m, 2)
    net = np.array([cv2.Laplacian(x, cv2.CV_32F).var() for x in a])
    return round(t0 + int(np.argmax(nhay / np.sqrt(np.maximum(net, 16.0)))) / fps_m, 2)


def tach_canh(f, tt=None, ma="s", ngan_nhat=0.6):
    """Tự nhận diện và tách các cảnh trong một file (cắt cứng, lia/cầm máy đổi góc, hoặc góc đổi từ từ)."""
    import cv2, math
    cv2.setNumThreads(1); cv2.setRNGSeed(202605)
    tt = tt or nen.xem(f)
    if not tt: return []
    cid0 = f"{ma}@0.00" if ma != "s" else "s01"
    if tt["dai"] < max(1.2, ngan_nhat * 2):
        return [dict(id=cid0, tu=0.0, den=round(tt["dai"], 2), net=0.0)]
    d = _doc_luong_tach(f, tt)
    if d is None: return [dict(id=cid0, tu=0.0, den=round(tt["dai"], 2), net=0.0)]
    fps, a, net, nhay, nho = d; n = len(net); co = a.shape[1]
    med_nhay = float(np.median(nhay[1:])) if n > 2 else 0.0; med_net = float(np.median(net))
    gy, gx = np.meshgrid(np.linspace(16, co - 17, 9), np.linspace(16, co - 17, 9))
    luoi = np.column_stack([gx.ravel(), gy.ravel()]).astype(np.float32)
    orb = cv2.ORB_create(nfeatures=260, scaleFactor=1.2, nlevels=4, edgeThreshold=10, patchSize=19, fastThreshold=8)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)

    nho_o = nho.reshape(n, 8, 4, 8, 4).mean((2, 4))
    odiff = np.abs(np.diff(nho_o, axis=0))
    tinh_vien = np.r_[1.0, (odiff[:, _VIEN8] < 3.6).mean(1)]
    tinh_all = np.r_[1.0, (odiff.reshape(n - 1, 64) < 3.6).mean(1)]
    v_cam = np.zeros(n, np.float32); zoom_b = np.zeros(n, np.float32); khop_b = np.ones(n, np.float32)

    for i in range(1, n):
        if tinh_vien[i] >= 0.44 and tinh_all[i] >= 0.40 and nhay[i] < max(11.0, med_nhay * 2.8):
            continue
        if nhay[i] < 20.0 and _vien_dung_im(nho[i - 1], nho[i], 2.6, 0.62):
            continue
        q0, q1 = _theo_doi_lk(a[i - 1], a[i], luoi)
        if len(q0) < 8:
            khop_b[i] = 0.0; continue
        dich = np.hypot(q1[:, 0] - q0[:, 0], q1[:, 1] - q0[:, 1])
        dung_im = dich < 2.1
        if int(dung_im.sum()) >= 10:
            vung_im = len({(int(p[0] * 4 // co), int(p[1] * 4 // co)) for p in q0[dung_im]})
            if vung_im >= 3: continue
        cv2.setRNGSeed(202605)
        M, inl = cv2.estimateAffine2D(q0, q1, method=cv2.RANSAC, ransacReprojThreshold=3.8, maxIters=180)
        if M is None or inl is None or int(inl.sum()) < 6:
            khop_b[i] = 0.0; continue
        det = float(M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0])
        if det <= 0.0:
            khop_b[i] = 0.0; continue
        sc = math.sqrt(det); zm = abs(math.log(max(sc, 1e-3)))
        c1 = M @ np.array([co * 0.5, co * 0.5, 1.0])
        sh = float(math.hypot(c1[0] - co * 0.5, c1[1] - co * 0.5)) / co
        v_cam[i] = sh + 0.65 * zm; zoom_b[i] = zm; khop_b[i] = float(inl.sum()) / max(len(q0), 1)

    toc_s = v_cam * fps
    hat_cat = np.zeros(n, dtype=bool); hat_lia = np.zeros(n, dtype=bool); keo = np.zeros(n, dtype=bool)
    for i in range(1, n):
        net_tr = float(net[max(0, i - 3):i].max()) if i > 0 else float(net[i])
        net_sa = float(net[i + 1:min(n, i + 4)].max()) if i + 1 < n else float(net[i])
        nhoe_cuc_bo = net[i] < min(net_tr, net_sa) * 0.52
        whip_nhoe = khop_b[i] < 0.22 and nhay[i] >= max(22.0, med_nhay * 3.2) and nhoe_cuc_bo
        cat_cung = (not whip_nhoe) and khop_b[i] < 0.22 and nhay[i] >= max(10.5, med_nhay * 2.5) and tinh_vien[i] < 0.45
        nhay_zoom = zoom_b[i] >= 0.13 and toc_s[i] < 0.30
        lia_manh = toc_s[i] >= 0.32 or whip_nhoe
        lia_nhoe = toc_s[i] >= 0.22 and (nhoe_cuc_bo or khop_b[i] < 0.36)
        if lia_manh or lia_nhoe:
            hat_lia[i] = True
        elif cat_cung or nhay_zoom:
            hat_cat[i] = True
        if hat_lia[i] or toc_s[i] >= 0.075:
            keo[i] = True

    cum_tho = []; i = 1
    while i < n:
        if hat_lia[i]:
            ha = hb = i
            while hb + 1 < n:
                nxt_hl = next((j for j in range(hb + 1, min(n, hb + max(1, int(round(0.42 * fps))) + 1)) if hat_lia[j]), None)
                if nxt_hl is not None: hb = nxt_hl
                else: break
            ca, cb = ha, hb
            while ca > 1 and (keo[ca - 1] or hat_cat[ca - 1]): ca -= 1
            if ca > 2 and keo[ca - 2] and not keo[ca - 1] and toc_s[ca - 2] >= 0.11: ca -= 2
            if cb + 1 < n and (toc_s[cb + 1] >= 0.18 or hat_cat[cb + 1]): cb += 1
            if (cb - ca + 1) <= max(2, int(round(0.50 * fps))) and float(v_cam[ca:cb + 1].sum()) < 0.22 and not hat_cat[ca:cb + 1].any():
                i = cb + 1; continue
            cum_tho.append((ca, cb, ha, hb)); i = cb + 1
        elif hat_cat[i]:
            cb = i
            while cb + 1 < n and hat_cat[cb + 1]: cb += 1
            cum_tho.append((i, cb, i, cb)); i = cb + 1
        else:
            i += 1

    # Gộp hai nhịp dời máy gần nhau (khoảng tạm <= 2.8s) nếu giữa chúng chưa phải một cảnh tĩnh độc lập và chưa khớp góc đích
    gop_nghi = max(2, int(round(2.80 * fps)))
    cum = []
    for idx_t, (ca, cb, ha, hb) in enumerate(cum_tho):
        if cum and ca - cum[-1][1] - 1 <= gop_nghi:
            prev_a, prev_b = cum[-1]
            la_doi_may = (prev_b > prev_a or hat_lia[prev_a]) and (cb > ca or hat_lia[ca])
            nx_lim = cum_tho[idx_t + 1][0] if idx_t + 1 < len(cum_tho) else n
            post_i = min(n - 1, cb + max(2, min(int(round(1.5 * fps)), max(1, nx_lim - cb - 1))))
            if ha <= prev_b + 1:
                cum[-1] = (prev_a, max(prev_b, cb)); continue
            khoang_tinh = ha - prev_b - 1
            canh_doc_lap = (khoang_tinh >= max(5, int(round(1.15 * fps))) and
                            float(np.median(toc_s[prev_b + 1:ha])) < 0.11 and
                            float(toc_s[prev_b + 1:ha].max()) < 0.23)
            if not canh_doc_lap:
                mid_i = (prev_b + 1 + max(prev_b + 1, ca if ca > prev_b + 1 else ha)) // 2
                pre_st = cum[-2][1] + 1 if len(cum) >= 2 else 0
                van_goc_cu = False
                if ca - prev_b - 1 >= 2 and prev_a - pre_st >= 2 and float(v_cam[prev_a:prev_b + 1].sum()) < 1.10:
                    pre_i = max(pre_st, prev_a - max(2, int(round(1.0 * fps))))
                    van_goc_cu = (_khop_nen(a[pre_i], a[mid_i], nho[pre_i], nho[mid_i], orb, bf, luoi, 0.14) or
                                  _con_goc_chan_may(a[pre_i], a[mid_i], orb, bf, luoi))
                if not van_goc_cu:
                    if ca - prev_b - 1 <= max(1, int(round(0.40 * fps))):
                        if (hb - ha + 1) > max(2, int(round(0.50 * fps))) or not _khop_nen(
                                a[mid_i], a[post_i], nho[mid_i], nho[post_i], orb, bf, luoi, 0.14):
                            cum[-1] = (prev_a, max(prev_b, cb)); continue
                    elif la_doi_may:
                        if not _khop_nen(a[mid_i], a[post_i], nho[mid_i], nho[post_i], orb, bf, luoi, 0.14):
                            cum[-1] = (prev_a, max(prev_b, cb)); continue
        cum.append((ca, cb))

    # Quét bổ sung góc đổi từ từ giữa hai cửa sổ máy đứng yên bền vững (>= 1 giây)
    them = []; r_truoc = 0; w_tinh = max(2, int(round(0.5 * fps)))
    for ca, cb in [*cum, (n, n)]:
        if ca - r_truoc >= int(4.0 * fps):
            buoc_q = max(2, int(round(1.0 * fps)))
            neo = [k for k in range(r_truoc + w_tinh, ca - w_tinh, buoc_q)
                   if float(toc_s[k - w_tinh:k + w_tinh + 1].mean()) < 0.028]
            j = 0
            while j + 1 < len(neo):
                u = neo[j]
                m_idx = next((m for m in range(j + 1, len(neo))
                              if not _khop_nen(a[u], a[neo[m]], nho[u], nho[neo[m]], orb, bf, luoi, 0.155)), None)
                if m_idx is None: break
                while m_idx + 1 < len(neo) and not _khop_nen(
                        a[neo[m_idx]], a[neo[m_idx + 1]], nho[neo[m_idx]], nho[neo[m_idx + 1]], orb, bf, luoi, 0.10):
                    m_idx += 1
                v = neo[m_idx]
                giua_max = float(toc_s[u + 1:v + 1].max()) if v > u else 0.0
                quang_giua = float(v_cam[u + 1:v + 1].sum()) if v > u else 0.0
                if giua_max >= 0.18 or (giua_max >= 0.055 and quang_giua >= 0.16):
                    p_mid = u + 1 + int(np.argmax(toc_s[u + 1:v + 1]))
                    la = lb = p_mid
                    nguong_keo_cham = 0.065 if giua_max >= 0.18 else 0.035
                    while la > u + 1 and toc_s[la - 1] >= nguong_keo_cham: la -= 1
                    while lb < v and toc_s[lb + 1] >= nguong_keo_cham: lb += 1
                    them.append((la, lb))
                j = m_idx
        r_truoc = cb + 1
    if them:
        tat_ca = sorted(cum + them)
        cum = []
        for ca, cb in tat_ca:
            if cum and ca <= cum[-1][1] + max(1, int(round(0.45 * fps))):
                cum[-1] = (cum[-1][0], max(cum[-1][1], cb))
            else:
                cum.append((ca, cb))

    # Tách đôi cụm chuyển quá dài nếu bên trong có một cảnh cầm tay (hậu cảnh nhất quán >= 1.5s) kẹp giữa hai cú lia/lật mạnh
    toc_hd = np.where(hat_lia & (khop_b < 0.28), np.maximum(toc_s, np.minimum(2.0, nhay / 22.0)), toc_s)
    bo_tl_phai = set()
    cum_tach = []
    w_tl = max(5, int(round(1.55 * fps)))
    for ca, cb in cum:
        if cb - ca >= int(round(2.8 * fps)) and bool(hat_lia[ca:cb + 1].any()):
            tot_nhat = None
            for va in range(ca + 2, cb - w_tl):
                for vb in range(va + w_tl - 1, cb - 1):
                    doan_tl = toc_hd[va:vb + 1]
                    if float(np.percentile(doan_tl, 80)) >= 0.54 or float(doan_tl.max()) >= 0.78: continue
                    d_tr = float(toc_hd[ca:va].max()); d_ph = float(toc_hd[vb + 1:cb + 1].max())
                    med_tl = max(float(np.median(doan_tl)), 1e-3)
                    if d_tr >= 0.62 and d_ph >= 0.58 and min(d_tr, d_ph) >= max(0.52, med_tl * 1.65):
                        diem_tl = (vb - va + 1) - med_tl * 5.0
                        if tot_nhat is None or diem_tl > tot_nhat[0]:
                            tot_nhat = (diem_tl, va, vb)
            if tot_nhat is not None:
                _, va, vb = tot_nhat
                vm = (va + vb) // 2
                i_t0 = max(0, ca - 2); i_s0 = min(n - 1, cb + 2)
                cung_tl = (_khop_nen(a[va + 1], a[vm], nho[va + 1], nho[vm], orb, bf, luoi, 0.28) and
                           _khop_nen(a[vm], a[max(va + 1, vb - 1)], nho[vm], nho[max(va + 1, vb - 1)], orb, bf, luoi, 0.28))
                if cung_tl and (not _khop_nen(a[i_t0], a[vm], nho[i_t0], nho[vm], orb, bf, luoi, 0.22)) and (
                    not _khop_nen(a[vm], a[i_s0], nho[vm], nho[i_s0], orb, bf, luoi, 0.22)):
                    cum_tach.append((ca, va - 1))
                    bo_tl_phai.add(va - 1)
                    cum_tach.append((vb + 1, cb))
                    continue
        cum_tach.append((ca, cb))
    cum = cum_tach

    dong_m = np.zeros(n, dtype=bool)
    for ca, cb in cum: dong_m[ca:cb + 1] = True

    def chon_khung_sach(tu_i, den_i):
        tu_i = max(0, min(n - 1, tu_i)); den_i = max(tu_i + 1, min(n, den_i))
        ung = [k for k in range(tu_i, den_i) if not dong_m[k]] or list(range(tu_i, den_i))
        return max(ung, key=lambda k: float(net[k]) - float(toc_s[k]) * 45.0)

    mocs = [0.0]; so_goi_min = 0
    for idx_c, (ca, cb) in enumerate(cum):
        p_end = cum[idx_c - 1][1] + 1 if idx_c > 0 else 0
        nx_st = cum[idx_c + 1][0] if idx_c + 1 < len(cum) else n
        w_span = max(2, int(round(1.6 * fps)))

        if (ca - 1) / fps < max(0.85, ngan_nhat) and idx_c == 0:
            if nx_st - cb >= 2:
                ip = chon_khung_sach(min(n - 1, cb + 1), min(nx_st, cb + 1 + w_span))
                if not _khop_nen(a[0], a[ip], nho[0], nho[ip], orb, bf, luoi):
                    tm = round((cb + 0.5) / fps, 2)
                    if ngan_nhat <= tm < tt["dai"] - ngan_nhat and tm > mocs[-1] + 0.12: mocs.append(tm)
            continue

        dung_cuoi_k = None
        if (tt["dai"] - (cb + 2.5) / fps) < ngan_nhat and idx_c == len(cum) - 1:
            lia_dai_cuoi = (cb - ca) >= int(round(2.5 * fps))
            if (cb - ca) >= int(round(1.0 * fps)) and n >= 4:
                k_cuoi = n - 1
                nua_tren = slice(0, co // 2)
                cuoi_tinh = float(toc_s[-1]) < 0.20
                while k_cuoi > ca + 2 and (
                        (toc_s[k_cuoi] < 0.26 and _khop_nen(a[k_cuoi - 1], a[-1], nho[k_cuoi - 1], nho[-1], orb, bf, luoi, 0.13)) or
                        (cuoi_tinh and toc_s[k_cuoi] < 0.72 and _cung_hau_canh_ae(a[k_cuoi - 1], a[-1], orb, bf, luoi, 0.22)) or
                        (lia_dai_cuoi and toc_s[k_cuoi] < (0.72 if cuoi_tinh else 0.42) and _tuong_quan(a[k_cuoi - 1][nua_tren], a[-1][nua_tren]) >= 0.82)):
                    k_cuoi -= 1
                net_ok = float(net[k_cuoi:n].mean()) >= 0.55 * med_net
                toc_trong = toc_s[min(n - 1, k_cuoi + 1):n]
                toc_ok = float(toc_trong.max()) < 0.20 or ((lia_dai_cuoi or cuoi_tinh) and net_ok and float(np.median(toc_trong)) < 0.38)
                if tt["dai"] - (k_cuoi - 0.5) / fps >= ngan_nhat and toc_ok:
                    ipr_chk = chon_khung_sach(max(p_end, ca - w_span), max(p_end + 1, ca))
                    if float(v_cam[ca:k_cuoi].sum()) >= 0.85 or not _khop_nen(a[ipr_chk], a[-1], nho[ipr_chk], nho[-1], orb, bf, luoi, 0.16):
                        cb = max(ca + 1, k_cuoi - 1)
                        dung_cuoi_k = k_cuoi
            if dung_cuoi_k is None:
                if ca - p_end >= 2:
                    ipr = chon_khung_sach(max(p_end, ca - w_span), max(p_end + 1, ca))
                    if not _khop_nen(a[ipr], a[-1], nho[ipr], nho[-1], orb, bf, luoi):
                        il_c = max(p_end, ca - 1)
                        ipr_xa_c = chon_khung_sach(max(p_end, ca - int(round(4.5 * fps))), max(p_end + 1, ca - max(1, int(round(1.5 * fps)))))
                        if ca - p_end >= int(round(3.0 * fps)):
                            while il_c + 1 < cb and (_khop_nen(a[il_c + 1], a[ipr_xa_c], nho[il_c + 1], nho[ipr_xa_c], orb, bf, luoi, 0.135) or
                                                     _con_goc_chan_may(a[il_c + 1], a[ipr_xa_c], orb, bf, luoi)):
                                il_c += 1
                        tm = round((il_c + 0.5) / fps, 2)
                        duoi_tat_may = (tt["dai"] - tm < 0.85) and (tm - mocs[-1] < 1.25) and (mocs[-1] > 0.0)
                        if (not duoi_tat_may) and ngan_nhat <= tm <= tt["dai"] - ngan_nhat and tm > mocs[-1] + 0.12:
                            mocs.append(tm)
                continue

        ipr = chon_khung_sach(max(p_end, ca - w_span), max(p_end + 1, ca))
        ipo = chon_khung_sach(min(n - 1, cb + 1), min(nx_st, cb + 1 + w_span))
        tu_pr_xa = max(p_end, ca - int(round(3.6 * fps)))
        ipr_xa = chon_khung_sach(tu_pr_xa, max(tu_pr_xa + 1, max(p_end + 1, ca - max(1, int(round(1.2 * fps))))))
        tu_po_xa = min(max(cb + 1, nx_st - 1), cb + max(2, int(round(1.6 * fps))))
        ipo_xa = chon_khung_sach(tu_po_xa, max(tu_po_xa + 1, min(nx_st, cb + int(round(3.6 * fps)))))
        nguong_doi = 0.155
        cung = _khop_nen(a[ipr], a[ipo], nho[ipr], nho[ipo], orb, bf, luoi, nguong_doi)
        dai_cum_s = (cb - ca + 1) / fps
        quang_cum = float(v_cam[ca:cb + 1].sum())
        if (not cung) and (ca - p_end >= max(2, int(round(0.8 * fps)))) and (nx_st - cb >= max(2, int(round(0.8 * fps)))):
            if dai_cum_s <= 1.85 and quang_cum < 0.75:
                cung = (_con_goc_chan_may(a[ipr], a[ipo], orb, bf, luoi) or
                        _cung_hau_canh_ae(a[ipr], a[ipo], orb, bf, luoi, nguong_doi))
            if (not cung) and (ca - p_end >= int(round(1.6 * fps))) and (nx_st - cb >= int(round(1.6 * fps))):
                cung = (_khop_nen(a[ipr_xa], a[ipo_xa], nho[ipr_xa], nho[ipo_xa], orb, bf, luoi, 0.14) or
                        (dai_cum_s <= 1.85 and quang_cum < 0.75 and (
                            _con_goc_chan_may(a[ipr_xa], a[ipo_xa], orb, bf, luoi) or
                            _cung_hau_canh_ae(a[ipr_xa], a[ipo_xa], orb, bf, luoi, 0.14))))
        if cung:
            dai_c = (cb - ca + 1) / fps
            quang_lia = float(v_cam[ca:cb + 1].sum())
            i_giua = (ca + cb) // 2
            roi_goc = not _khop_nen(a[ipr], a[i_giua], nho[ipr], nho[i_giua], orb, bf, luoi, 0.24)
            xoay_vong = dai_c >= 1.20 and quang_lia >= 1.15 and roi_goc
            if not xoay_vong: continue

        il = max(p_end, ca - 1)
        if ca - p_end >= int(round(3.0 * fps)):
            buoc_toi_da = int(round(2.0 * fps)) if (ca - p_end >= int(round(20.0 * fps))) else 1
            da_b = 0
            while da_b < buoc_toi_da and il + 1 < cb and (
                    _khop_nen(a[il + 1], a[ipr_xa], nho[il + 1], nho[ipr_xa], orb, bf, luoi, 0.135) or
                    (buoc_toi_da > 1 and _con_goc_chan_may(a[il + 1], a[ipr_xa], orb, bf, luoi))):
                il += 1; da_b += 1
        ie = min(nx_st - 1, cb + 1)
        gioi_tien = ie if cb in bo_tl_phai else min(nx_st - 1, cb + int(round(2.0 * fps)))
        if dung_cuoi_k is not None:
            ie = dung_cuoi_k; gioi_tien = ie
        elif nx_st == n and tt["dai"] - (cb + 0.5) / fps >= ngan_nhat and (
                float(toc_s[min(n - 1, cb + 1):n].max()) < max(0.38, 0.48 * float(toc_s[ca:cb + 1].max())) or
                _khop_nen(a[min(n - 1, cb + 1)], a[-1], nho[min(n - 1, cb + 1)], nho[-1], orb, bf, luoi, 0.16)):
            gioi_tien = min(gioi_tien, max(cb + 1, int(math.floor((tt["dai"] - ngan_nhat) * fps))))
        da_tien = False; dung_som = False
        while ie < gioi_tien and (keo[ie] or (ie + 1 < n and keo[ie + 1])):
            if float(np.abs(nho[ie][_VIEN32] - nho[ipo_xa][_VIEN32]).mean()) < 16.0:
                dung_som = True; break
            if _khop_nen(a[ie], a[ipo_xa], nho[ie], nho[ipo_xa], orb, bf, luoi, 0.085):
                break
            ie += 1; da_tien = True
        if da_tien and not dung_som and float(np.abs(nho[ie][_VIEN32] - nho[ipo_xa][_VIEN32]).mean()) > 22.0:
            ie = min(gioi_tien, ie + max(1, int(round(0.35 * fps))))
        if not da_tien and (cb - ca) >= int(round(1.2 * fps)):
            gioi_lui = max(ca + max(2, int(round(0.8 * fps))), cb + 1 - int(round(1.6 * fps)))
            for k_lui in range(gioi_lui, ie):
                if toc_s[k_lui] >= 0.25: continue
                q0_l, q1_l = _theo_doi_lk(a[k_lui], a[ipo_xa], luoi)
                if len(q0_l) < 36: continue
                cv2.setRNGSeed(202605)
                M_l, inl_l = cv2.estimateAffine2D(q0_l, q1_l, method=cv2.RANSAC, ransacReprojThreshold=4.0, maxIters=180)
                if M_l is None or inl_l is None: continue
                inl_lm = inl_l.ravel().astype(bool); nin_l = int(inl_lm.sum())
                det_l = float(M_l[0, 0] * M_l[1, 1] - M_l[0, 1] * M_l[1, 0])
                if det_l <= 0.0 or nin_l < 40 or nin_l < int(0.62 * len(q0_l)): continue
                sc_l = math.sqrt(det_l); sv_l = np.linalg.svd(M_l[:, :2], compute_uv=False)
                c1_l = M_l @ np.array([co * 0.5, co * 0.5, 1.0])
                dt_l = float(math.hypot(c1_l[0] - co * 0.5, c1_l[1] - co * 0.5)) / co
                vung_l = len({(int(p[0] * 4 // co), int(p[1] * 4 // co)) for p in q0_l[inl_lm]})
                if 0.90 <= sc_l <= 1.11 and float(sv_l[0] / max(sv_l[1], 1e-6)) <= 1.10 and dt_l <= 0.085 and vung_l >= 9:
                    ie = k_lui; break
        t_di = round((il + 0.5) / fps, 2)
        if dung_cuoi_k is not None:
            t_vao = round(max(t_di, min(tt["dai"] - ngan_nhat - 0.02, (dung_cuoi_k - 0.5) / fps)), 2)
        else:
            t_vao = round(max(t_di, (ie - (0.0 if da_tien and not dung_som else 0.5)) / fps), 2)
        la_cat_cung = not bool(hat_lia[ca:cb + 1].any())
        lia_lon = float(toc_s[ca:cb + 1].max()) >= 0.45
        if (not la_cat_cung) and lia_lon and (t_vao - t_di >= max(1.08, ngan_nhat * 1.65)):
            for tm in (t_di, t_vao):
                if 0.08 < tm < tt["dai"] - 0.08 and tm > mocs[-1] + 0.12: mocs.append(tm)
        else:
            la_cat_nhanh = la_cat_cung or ((cb - ca <= 1) and (khop_b[ca] < 0.25 or zoom_b[ca] >= 0.13))
            if la_cat_nhanh and (tt["w"] * tt["h"] <= 2500000 or tt["dai"] <= 45 or so_goi_min < 6):
                so_goi_min += 1
                kp = ca + int(np.argmax(nhay[ca:cb + 1]))
                tm = _do_min_moc(f, max(mocs[-1] + 0.08, (kp - 1) / fps - 0.25), min(tt["dai"] - 0.05, kp / fps + 0.28), la_lia=False)
            else:
                tm = round((t_di + t_vao) * 0.5, 2)
            if 0.08 < tm < tt["dai"] - 0.08 and tm > mocs[-1] + 0.12: mocs.append(tm)

    mocs.append(round(tt["dai"], 2))
    while len(mocs) > 2:
        dais = [mocs[k + 1] - mocs[k] for k in range(len(mocs) - 1)]
        ngan = min(range(len(dais)), key=lambda k: dais[k])
        if dais[ngan] >= ngan_nhat: break
        if ngan == 0: mocs.pop(1)
        elif ngan == len(dais) - 1: mocs.pop(-2)
        else:
            i0 = min(n - 1, max(0, int(((mocs[ngan - 1] + mocs[ngan]) / 2) * fps)))
            im = min(n - 1, max(0, int(((mocs[ngan] + mocs[ngan + 1]) / 2) * fps)))
            i1 = min(n - 1, max(0, int(((mocs[ngan + 1] + mocs[ngan + 2]) / 2) * fps)))
            mocs.pop(ngan if np.abs(nho[im] - nho[i0]).mean() <= np.abs(nho[im] - nho[i1]).mean() else ngan + 1)
    ra = []
    for k, (tu, den) in enumerate(zip(mocs, mocs[1:]), 1):
        tu_r, den_r = round(tu, 2), round(den, 2)
        i0 = max(0, int(tu_r * fps)); i1 = max(i0 + 1, min(n, int(np.ceil(den_r * fps))))
        net_tb = round(float(np.median(net[i0:i1])), 1) if i1 > i0 else 0.0
        ra.append(dict(id=f"{ma}@{tu_r:.2f}" if ma != "s" else f"s{k:02d}", tu=tu_r, den=den_r, net=net_tb))
    return ra


def chon_doan(f, tt, toi_da=None, dai=4.0):
    d = _do_hinh(f, tt)
    if d is None: return []
    fps, net, sang, nhay, nho = d; n = len(net)
    if tt["dai"] < 1.5: return []
    L = min(dai, tt["dai"] - .1); k = max(2, int(L * fps)); toi_da = toi_da or int(np.clip(np.ceil(tt["dai"] / 12), 1, 14))
    cat = nhay > max(18, np.median(nhay) * 6); diem = []
    nguong = max(12, np.percentile(net, 25) * .7)
    for i in range(0, max(1, n - k + 1), max(1, fps // 2)):
        o = slice(i, i + k)
        if cat[i + 1:i + k].any() or net[o].min() < nguong or not 28 < sang[o].mean() < 225: continue
        dong = float(np.abs(nho[min(n - 1, i + k - 1)] - nho[i]).mean()); rung = float(nhay[i + 1:i + k].max(initial=0))
        diem.append((np.log(net[o].mean()) + min(dong, 25) / 25 - max(0, rung - 9) / 9, i))
    chon = []
    for s, i in sorted(diem, reverse=True):
        v = _dau(nho[min(n - 1, i + k // 2)])
        if any(abs(i - j) < k + fps or (v != w).sum() < 12 for j, w in chon): continue
        chon.append((i, v))
        if len(chon) >= toi_da: break
    return [(i / fps, L, v) for i, v in sorted(chon, key=lambda t: t[0])]


# ───────── đo hành động (chuyển động của chủ thể, đã trừ chuyển động máy) ─────────
_DONG_CACHE = {}
NGUONG_IM = 5.0   # dưới mức này (% bề ngang khung mỗi giây) coi như đứng im


def do_dong(f, tt=None):
    """(fps, mảng năng lượng hành động theo thời gian). Phần tử i = chuyển động giữa khung i-1 và i,
    tính bằng % bề ngang khung mỗi giây, đã trừ phần máy lia/rung. Lỗi thì trả None. Có cache theo file."""
    import os
    try:
        st = os.stat(f); khoa = (str(f), st.st_mtime, st.st_size)
    except OSError:
        return None
    if khoa in _DONG_CACHE: return _DONG_CACHE[khoa]
    try:
        import cv2
        cv2.setNumThreads(2)
        tt = tt or nen.xem(f)
        dai = float(tt["dai"]); w0, h0 = int(tt["w"]), int(tt["h"])
        fps = 10 if dai <= 150 else (6 if dai <= 600 else 3)
        W = 192; H = max(2, int(round(W * h0 / max(1, w0) / 2)) * 2)
        if H > 352: H = 352; W = max(2, int(round(H * w0 / max(1, h0) / 2)) * 2)
        can = int(dai * fps * .8) * W * H; r = b""
        if sys.platform == "darwin" and w0 * h0 >= 900000:   # Mac: giải mã bằng phần cứng, lỗi thì xuống phần mềm
            for pf in ("nv12", "p010le"):
                r = chay([FF, "-nostdin", "-v", "error", "-hwaccel", "videotoolbox", "-hwaccel_output_format", "videotoolbox_vld", "-i", str(f), "-an", "-sn",
                          "-vf", f"fps={fps},scale_vt=w={W}:h={H},hwdownload,format={pf},format=gray", "-f", "rawvideo", "-"], kiem=False).stdout
                if len(r) >= can: break
        if len(r) < can:
            r = chay([FF, "-nostdin", "-v", "error", "-threads", "0", "-i", str(f), "-an", "-sn",
                      "-vf", f"fps={fps},scale={W}:{H}:flags=fast_bilinear,format=gray", "-f", "rawvideo", "-"], kiem=False).stdout
        n = len(r) // (W * H)
        if n < 3: _DONG_CACHE[khoa] = None; return None
        a = np.frombuffer(r[:n * W * H], np.uint8).reshape(n, H, W)
        # lưới điểm để ước lượng chuyển động máy (affine) từ trường flow
        bx = max(4, W // 24); ys, xs = np.mgrid[bx // 2:H:bx, bx // 2:W:bx]
        X = np.stack([xs.ravel(), ys.ravel(), np.ones(xs.size)], 1).astype(np.float64)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        e = np.zeros(n, np.float32); trc = cv2.GaussianBlur(a[0], (3, 3), 0)
        for i in range(1, n):
            sau = cv2.GaussianBlur(a[i], (3, 3), 0)
            fl = cv2.calcOpticalFlowFarneback(trc, sau, None, 0.5, 3, 13, 3, 5, 1.1, 0); trc = sau
            V = fl[ys, xs].reshape(-1, 2).astype(np.float64)
            # khớp affine 2 lượt: lượt 2 bỏ 35% điểm lệch nhiều nhất (thường là chủ thể đang động)
            M, *_ = np.linalg.lstsq(X, V, rcond=None)
            du = np.linalg.norm(V - X @ M, axis=1); giu = du <= np.percentile(du, 65)
            if giu.sum() >= 6: M, *_ = np.linalg.lstsq(X[giu], V[giu], rcond=None)
            mx = fl[..., 0] - (M[0, 0] * xx + M[1, 0] * yy + M[2, 0]); my = fl[..., 1] - (M[0, 1] * xx + M[1, 1] * yy + M[2, 1])
            cl = np.sqrt(mx * mx + my * my)
            # năng lượng = trung bình 8% điểm động mạnh nhất: bàn tay nhỏ vẫn hiện rõ, nhiễu toàn khung không thổi phồng
            k = max(20, int(cl.size * .08)); e[i] = float(np.partition(cl.ravel(), -k)[-k:].mean()) * fps / W * 100
        e[0] = e[1]
        kq = (fps, e); _DONG_CACHE[khoa] = kq; return kq
    except Exception as loi:
        print("Không đo được chuyển động:", loi, flush=True); _DONG_CACHE[khoa] = None; return None


def chon_hanh_dong(dong, fps, tu, den, dai, tranh=()):
    """Trong cảnh [tu, den] chọn cửa sổ dài `dai` có hành động mạnh nhất.
    Trả (giây vào, điểm hành động trung bình, tỉ lệ khung đứng im). `tranh`: các khoảng (a, b) không được chồng lên."""
    e = np.convolve(np.asarray(dong, np.float64), np.ones(3) / 3, mode="same")
    k = max(1, int(round(dai * fps)))
    lo = int(np.ceil((tu + .1) * fps)); hi = int(np.floor((den - .1 - dai) * fps))
    def _do(i):
        w = e[i:i + k]
        return (float(w.mean()), float((w < NGUONG_IM).mean())) if len(w) else (0.0, 1.0)
    if hi < lo or lo >= len(e):
        g = max(tu, (tu + den - dai) / 2); i = min(len(e) - 1, max(0, int(round(g * fps)))); return (g, *_do(i))
    hi = min(hi, len(e) - k)
    canh = e[lo:min(len(e), int((den - .1) * fps) + 1)]
    if hi < lo or not len(canh) or canh.max() < NGUONG_IM:   # cảnh tĩnh hoàn toàn → lùi về giữa cảnh
        g = max(tu, (tu + den - dai) / 2); i = min(len(e) - 1, max(0, int(round(g * fps)))); return (g, *_do(i))
    tot = None
    for i in range(lo, hi + 1):
        t0 = i / fps
        if any(t0 < b and t0 + dai > a for a, b in tranh): continue
        w = e[i:i + k]; tb = w.mean(); dinh = w.max(); im = (w < NGUONG_IM).mean()
        vao = e[i:i + 2].mean()                       # động tác phải đang chạy lúc vào
        phat_vao = 1.0 if vao >= .5 * dinh else .55 + .45 * vao / max(1e-6, .5 * dinh)
        phat_ra = 1.0 if e[i + k - 1] >= .25 * dinh else .9   # không kết thúc ở chỗ đã dừng hẳn
        d = tb * (1 - .6 * im) * phat_vao * phat_ra
        if tot is None or d > tot[0]: tot = (d, i)
    if tot is None:
        g = max(tu, (tu + den - dai) / 2); i = min(len(e) - 1, max(0, int(round(g * fps)))); return (g, *_do(i))
    return (tot[1] / fps, *_do(tot[1]))


# ───────── đo khoảng máy đứng yên (cắt bỏ khúc đặt máy & người đứng dậy bê máy) ─────────
_ON_DINH_CACHE = {}


def _dich_khung(a, b, win):
    fa = np.fft.fft2((a - a.mean()) * win)
    fb = np.fft.fft2((b - b.mean()) * win)
    r = fa * np.conj(fb); r /= np.abs(r) + 1e-9
    c = np.abs(np.fft.ifft2(r))
    y, x = np.unravel_index(np.argmax(c), c.shape)
    if y > a.shape[0] // 2: y -= a.shape[0]
    if x > a.shape[1] // 2: x -= a.shape[1]
    return float(np.hypot(x, y))


def khoang_on_dinh(f, tt=None):
    """Danh sách khoảng máy đứng yên [{'tu', 'den', 'tho': [a, b]}], đã trừ lề đặt máy (0.6s) và đứng dậy bê máy (1.5s)."""
    import os
    try:
        st = os.stat(f); khoa = (str(f), st.st_mtime, st.st_size)
    except OSError:
        return []
    if khoa in _ON_DINH_CACHE: return _ON_DINH_CACHE[khoa]
    try:
        tt = tt or nen.xem(f)
        if not tt or float(tt["dai"]) < 1.2:
            _ON_DINH_CACHE[khoa] = []; return []
        dur = float(tt["dai"]); w0, h0 = int(tt["w"]), int(tt["h"])
        fps_m = 8.0; W = 96; hh = max(16, int(round(W * h0 / max(1, w0) / 2)) * 2)
        r = chay([FF, "-nostdin", "-v", "error", "-i", str(f), "-an", "-sn",
                  "-vf", f"fps=8,scale={W}:{hh}:flags=area,format=gray", "-f", "rawvideo", "-"], kiem=False).stdout
        n = len(r) // (W * hh)
        if n < 4:
            _ON_DINH_CACHE[khoa] = []; return []
        fr = np.frombuffer(r[:n * W * hh], np.uint8).reshape(n, hh, W).astype(np.float32)
        win = np.outer(np.hanning(hh), np.hanning(W))
        shifts = [0.0] + [_dich_khung(fr[i - 1], fr[i], win) for i in range(1, n)]
        diffs = [0.0] + [float(np.abs(fr[i] - fr[i - 1]).mean()) for i in range(1, n)]
        moving = np.array([(s > 0.9) or (d > 40.0) for s, d in zip(shifts, diffs)], dtype=bool)
        k = moving.copy()
        for i in range(1, len(k) - 1):
            if moving[i] and not moving[i - 1] and not moving[i + 1] and shifts[i] < 3.0 and diffs[i] <= 40.0:
                k[i] = False
        grow = k.copy()
        grow[1:] |= k[:-1]; grow[:-1] |= k[1:]
        dt = 1.0 / fps_m; raw_wins, i = [], 0
        while i < len(grow):
            if grow[i]: i += 1; continue
            j = i
            while j < len(grow) and not grow[j]: j += 1
            raw_wins.append((i * dt, min(dur, j * dt)))
            i = j
        wins = []
        for a, b in raw_wins:
            L = b - a
            a2 = a + ((0.6 if L >= 5.0 else 0.1 * L) if a > 0.05 else 0.0)
            b2 = b - ((1.5 if L >= 5.0 else 0.1 * L) if b < dur - 0.05 else 0.0)
            if b2 - a2 >= 1.2 - 1e-6:
                wins.append({"tu": round(a2, 2), "den": round(b2, 2), "tho": [round(a, 2), round(b, 2)]})
        _ON_DINH_CACHE[khoa] = wins
        return wins
    except Exception:
        _ON_DINH_CACHE[khoa] = []; return []


def kiem_on_dinh(f, tu, den, tt=None):
    """None nếu [tu, den] nằm gọn trong 1 khoảng máy đứng yên; ngược lại trả câu báo khoảng dùng được."""
    wins = khoang_on_dinh(f, tt)
    for w in wins:
        if tu >= w["tu"] - 0.05 and den <= w["den"] + 0.05:
            return None
    goi_y = ", ".join(f"[{w['tu']:.2f}-{w['den']:.2f}s]" for w in wins) or "không có"
    return f"[{tu:.2f}-{den:.2f}s] chạm đoạn máy di chuyển / đặt nhấc máy. Khoảng máy yên: {goi_y}"


def _hex(v): return np.packbits(v).tobytes().hex()
def _bit(h): return np.unpackbits(np.frombuffer(bytes.fromhex(h), np.uint8)).astype(bool)


def nhap(nguon, toi_da_clip=30, moi_video=None, giu_mat=False, trinh_duyet=None, ten_nguon=None):
    links = [n for n in nguon if str(n).startswith("http")]; tep = [n for n in nguon if not str(n).startswith("http")]
    ds = [(str(f), str(f), f.stem) for f in nen.tim_video(tep)]
    if links: ds += tai_link(links, toi_da_clip, trinh_duyet)[0]
    if not ds: print("Chưa có video nào để nhập."); return []
    s = so(); co = [_bit(c["dau"]) for c in s["canh"] if c.get("dau")]
    so_thu = max([int(c["id"][2:]) for c in s["canh"]] or [0]); moi = []; bo_qua = 0
    for t in ("Canh", "Cho_Nhan"): (goc() / t).mkdir(parents=True, exist_ok=True)
    tam = goc() / ".tam"; tam.mkdir(exist_ok=True)
    for i, (f, tu, tieu_de) in enumerate(ds, 1):
        vt = nen.van_tay(Path(f))
        if vt in s["da_quet"]: bo_qua += 1; continue
        tt = nen.xem(f)
        if not tt: print(f"[{i}/{len(ds)}] không đọc được hình: {Path(f).name}"); continue
        doan = chon_doan(f, tt, moi_video); lay = 0
        anhs = [k for k in (nen.khung(f, tt["dai"] * p, 320, int(round(320 * tt["h"] / tt["w"] / 2)) * 2) for p in (.15, .4, .65, .9)) if k is not None]
        if doan and anhs:
            loai = nen.loai_mau(tt, anhs); lut = loai != "thuong"
            if lut: nen.ghi_cube(tam / "m.cube", loai, nen.tinh_mau(loai, anhs))
        for (bd, dai, v) in doan:
            if any((v != w).sum() < 5 for w in co): continue
            ks = [nen.khung(f, bd + dai * p, 480, int(round(480 * tt["h"] / tt["w"] / 2)) * 2) for p in (.08, .5, .92)]
            ks = [k for k in ks if k is not None]
            if not ks: continue
            mat = [nen.do_mat(k) for k in ks]; mat_lon = all(m and m[0][3] > .2 for m in mat)
            if mat_lon and tt["tieng"] and not giu_mat: continue   # người đang nói vào máy, không phải cảnh trám
            so_thu += 1; ma = f"ct{so_thu:04d}"; ra = goc() / "Canh" / f"{ma}.mp4"
            co1 = "scale=w='if(gt(iw,ih),-2,min(1080,iw))':h='if(gt(iw,ih),min(1080,ih),-2)'"
            vf = co1 + (f",{nen.vao_mau(loai)},lut3d=m.cube,{nen.RA_MAU}" if lut else ",format=yuv420p")
            chay([FF, "-y", "-v", "error", "-ss", f"{bd:.3f}", "-t", f"{dai:.3f}", "-i", f, "-an", "-vf", vf, "-r", f"{min(60, tt['fps']):.3f}",
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-movflags", "+faststart", "-map_metadata", "-1", ra], cwd=tam)
            giua = nen.khung(ra, dai / 2, 480)
            if giua is None: continue
            from PIL import Image
            Image.fromarray(giua).save(ra.with_suffix(".jpg"), quality=82)
            c = dict(id=ma, file=f"Canh/{ma}.mp4", anh=f"Canh/{ma}.jpg", dai=round(dai, 2), w=tt["w"], h=tt["h"], chieu="dọc" if tt["h"] > tt["w"] else "ngang",
                     nguon=tu, tieu_de_nguon=tieu_de, giay=round(bd, 2), ngay_quay=datetime.fromtimestamp(tt["luc"]).strftime("%Y-%m-%d"),
                     ngay_nhap=datetime.now().strftime("%Y-%m-%d"), may=tt["may"], co_mat=any(bool(m) for m in mat), dau=_hex(v),
                     mo_ta="", hop_cau=[], cam_xuc=[], loai="", co_chu=False, da_dung=[])
            s["canh"].append(c); co.append(v); moi.append(c); lay += 1
        s["da_quet"][vt] = dict(nguon=tu, ngay=datetime.now().strftime("%Y-%m-%d"), canh=lay); nen.ghi(so_file(), s)
        print(f"[{i}/{len(ds)}] {Path(f).name}: {tt['dai']:.0f} giây, lấy {lay} cảnh", flush=True)
    shutil.rmtree(tam, ignore_errors=True)
    if bo_qua: print(f"Bỏ qua {bo_qua} video đã nhập từ trước.")
    lam_luoi(); trang(); tinh_trang()
    if moi: print("VIỆC TIẾP: mở từng lưới ảnh chờ nhãn, viết nhãn rồi chạy: gan-nhan <file.json>")
    return moi


def lam_luoi():
    """Lưới ảnh cho các cảnh chưa có nhãn: mỗi ô 3 khung đầu-giữa-cuối."""
    c = [x for x in dung_duoc(so()) if not x.get("mo_ta")]; thu = goc() / "Cho_Nhan"; thu.mkdir(parents=True, exist_ok=True)
    for f in thu.glob("luoi_*.jpg"): f.unlink()
    def o(x):
        ti = int(round(240 * x["h"] / x["w"] / 2)) * 2
        with ThreadPoolExecutor(3) as e:
            return f"{x['id']}  {x['dai']:.0f}s", list(e.map(lambda p: nen.khung(goc() / x["file"], x["dai"] * p, 240, ti), (.05, .5, .93)))
    for i in range(0, len(c), 12): nen.luoi_anh([o(x) for x in c[i:i + 12]], thu / f"luoi_{i // 12 + 1:02d}.jpg", 3, 480)


def gan_nhan(d):
    s = so(); theo = {c["id"]: c for c in s["canh"]}; n = b = 0
    if isinstance(d, list): d = {x["id"]: x for x in d}
    for ma, x in d.items():
        c = theo.get(ma)
        if not c: print("Không có mã", ma); continue
        if x.get("bo"):
            c["bo"] = True; c["ly_do_bo"] = x.get("ly_do", ""); b += 1
            thung = goc() / "Da_Bo"; thung.mkdir(exist_ok=True)
            for k in ("file", "anh"):
                if (goc() / c[k]).exists(): shutil.move(goc() / c[k], thung / Path(c[k]).name)
            continue
        for k in ("mo_ta", "loai"): c[k] = str(x.get(k, c[k])).strip()
        for k in ("hop_cau", "cam_xuc"):
            v = x.get(k, c[k]); c[k] = [v] if isinstance(v, str) else list(v)
        c["co_chu"] = bool(x.get("co_chu", c["co_chu"])); n += 1
    nen.ghi(so_file(), s); lam_luoi(); trang(); print(f"Đã gắn nhãn {n} cảnh, bỏ {b} cảnh (cất ở Da_Bo).")


BO_CHU = set("la va cua cho thi ma co khong nhung mot cac khi nay do di voi trong ra vao duoc toi minh anh chi em ban nguoi rat cung se da dang o".split())


def tim(cau, n=8, chieu=None, cam_xuc=None):
    q = [t for t in chuoi_khong_dau(cau).split() if t not in BO_CHU]; doi = set(zip(q, q[1:])); kq = []
    for c in dung_duoc(so()):
        if chieu and c["chieu"] != chieu: continue
        d = 0.0
        for k, he in (("mo_ta", 2), ("hop_cau", 2.2), ("loai", 1.5), ("cam_xuc", 1.2), ("tieu_de_nguon", .4)):
            v = c.get(k) or ""; t = chuoi_khong_dau(" ".join(v) if isinstance(v, list) else v).split(); bo = set(t)
            d += he * (sum(x in bo for x in set(q)) + 1.5 * len(doi & set(zip(t, t[1:]))))
        if cam_xuc and chuoi_khong_dau(cam_xuc) in chuoi_khong_dau(" ".join(c["cam_xuc"])): d += 3
        d /= (1 + .35 * len(c.get("da_dung", []))) * (1.6 if c.get("co_chu") else 1)
        if d > 0: kq.append((d, c))
    kq.sort(key=lambda t: -t[0])
    for d, c in kq[:n]:
        print(f"{c['id']} | {d:.1f} điểm | {c['chieu']} {c['dai']}s | {c['mo_ta']} | hợp: {'; '.join(c['hop_cau'])} | {', '.join(c['cam_xuc'])}"
              + (f" | đã dùng: {', '.join(c['da_dung'])}" if c.get("da_dung") else "") + (" | CÓ CHỮ trên hình" if c.get("co_chu") else ""))
    if not kq: print("Không có cảnh khớp chữ. Chạy `kho --liet-ke` để đọc cả sổ rồi tự chọn theo nghĩa.")
    return [c for _, c in kq[:n]]


def liet_ke():
    for c in dung_duoc(so()):
        print(f"{c['id']}|{c['chieu']}|{c['dai']}s|{c.get('loai')}|{c.get('mo_ta') or 'CHƯA NHÃN'}|{'; '.join(c['hop_cau'])}|{','.join(c['cam_xuc'])}|dùng {len(c.get('da_dung', []))}")


def danh_dau_dung(ma, ten):
    s = so()
    for c in s["canh"]:
        if c["id"] in ma and ten not in c.setdefault("da_dung", []): c["da_dung"].append(ten)
    nen.ghi(so_file(), s); trang()


def trang():
    c = dung_duoc(so()); e = html.escape
    def loc(k):
        d = {}
        for x in c:
            for v in ([x[k]] if isinstance(x[k], str) else x[k]):
                if v: d[v] = d.get(v, 0) + 1
        return "".join(f'<button data-l="{e(chuoi_khong_dau(v))}">{e(v)} <i>{m}</i></button>' for v, m in sorted(d.items(), key=lambda t: -t[1])[:14])
    the = "".join(
        f'<article data-t="{e(chuoi_khong_dau(" ".join([x["id"], x["mo_ta"], x["loai"], *x["hop_cau"], *x["cam_xuc"], str(x["tieu_de_nguon"])])))}">'
        f'<video src="{e(x["file"])}" poster="{e(x["anh"])}" muted loop playsinline preload="none" style="aspect-ratio:{"9/16" if x["chieu"] == "dọc" else "16/9"}"></video>'
        f'<div><b>{x["id"]}</b><span>{x["dai"]:.0f} giây · {e(x["loai"] or "chưa xếp loại")}{" · có chữ" if x["co_chu"] else ""}</span>'
        f'<p>{e(x["mo_ta"] or "Chưa gắn nhãn")}</p>'
        + (f'<p class="h">Hợp câu: {e("; ".join(x["hop_cau"]))}</p>' if x["hop_cau"] else "")
        + (f'<p class="c">{e(" · ".join(x["cam_xuc"]))}</p>' if x["cam_xuc"] else "")
        + (f'<p class="d">Đã dùng: {e(", ".join(x["da_dung"]))}</p>' if x.get("da_dung") else "") + "</div></article>" for x in reversed(c))
    if not c:
        the = ('<section class="trong"><h2>Kho đang trống</h2><p>Nói với Claude một trong các câu này:</p><ul><li>“Nhập kho từ thư mục video cũ của tôi” rồi kéo thư mục vào khung chat</li>'
               '<li>“Nhập kho từ link này” rồi dán link TikTok, Facebook, YouTube</li></ul></section>')
    t = (nen.GOI / "may" / "trang_kho.html").read_text(encoding="utf-8")
    ra = goc() / "XEM_KHO.html"
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text(t.replace("{{SO}}", str(len(c))).replace("{{LOC}}", loc("loai") + loc("cam_xuc")).replace("{{THE}}", the), encoding="utf-8")
    return ra
