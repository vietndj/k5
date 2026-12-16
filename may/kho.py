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
