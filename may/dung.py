# -*- coding: utf-8 -*-
"""Quét footage nhiều máy quay (khớp bằng tiếng) và dựng theo ke_hoach.json."""
from __future__ import annotations
import hashlib, json, math, os, re, shutil, subprocess, sys, threading, unicodedata, wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import nen, kho
from nen import FF, chay

FPS = 30
KHUNG = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
# ───────────────────────────── QUÉT ─────────────────────────────


def _tieng(f, sr=16000, ss=0.0, dai=None):
    r = chay([FF, "-v", "error", "-ss", f"{max(0, ss):.3f}", *(["-t", f"{dai:.3f}"] if dai else []), "-i", f, "-vn", "-ac", "1", "-ar", sr, "-f", "s16le", "-"], kiem=False).stdout
    return np.frombuffer(r[:len(r) // 2 * 2], np.int16)


def _bao(x, sr=16000):
    """Đường bao tiếng 100 điểm/giây, lấy độ thay đổi nên không phụ thuộc mic to hay nhỏ."""
    n = sr // 100; a = np.abs(x[:len(x) // n * n].astype(np.float32)).reshape(-1, n).mean(1)
    return np.diff(np.log1p(a), prepend=np.log1p(a[:1])), a


def _khop(a, b):
    """Độ lệch b so với a (giây), độ chắc. Dương: b bắt đầu sau a."""
    na, nb = len(a), len(b); N = 1 << int(np.ceil(np.log2(na + nb)))
    a = (a - a.mean()) / (a.std() + 1e-6); b = (b - b.mean()) / (b.std() + 1e-6)
    a, b = np.clip(a, -4, 4), np.clip(b, -4, 4)
    c = np.fft.irfft(np.fft.rfft(a, N) * np.conj(np.fft.rfft(b, N)), N)
    lech = np.arange(-nb + 1, na); z = np.concatenate([c[-nb + 1:] if nb > 1 else c[:0], c[:na]])
    chung = np.minimum(na, lech + nb) - np.maximum(0, lech)
    it = min(800, .7 * min(na, nb)); z = np.where(chung >= it, z / np.sqrt(np.maximum(chung, 1)), -9)
    j = int(z.argmax()); d = float(z[j]); r = d / math.sqrt(max(1, chung[j]))
    z[max(0, j - 60):j + 60] = -9
    return lech[j] / 100, d, r, d / max(1e-6, float(z.max())), chung[j] / 100


def _may_quay(f, tt):
    t = Path(f).stem; dau = re.split(r"[_\-\s]?\d", t)[0][:14] or t[:6]
    return f"{dau or 'cam'} {tt['w']}x{tt['h']}" + (f" {tt['may']}" if tt["may"] else "")


def quet(nguon, ten=None, bo_nghe=None, khong_loi=False):
    tep = nen.tim_video(nguon)
    if not tep: raise SystemExit("Không thấy video nào trong chỗ vừa đưa.")
    ten = nen.ten_file(ten or Path(nguon[0]).expanduser().stem); ph = nen.lam_viec() / "Phien" / ten; ph.mkdir(parents=True, exist_ok=True)
    nho = ph / ".nho"; nho.mkdir(exist_ok=True)
    print(f"Đọc {len(tep)} file...", flush=True)
    with ThreadPoolExecutor(6) as e: tts = list(e.map(nen.xem, tep))
    clip = []
    for f, t in sorted(((f, t) for f, t in zip(tep, tts) if t), key=lambda x: x[1]["luc"]):
        clip.append(dict(id=f"c{len(clip) + 1:02d}", may_quay=_may_quay(f, t), **t))
    hong = [f.name for f, t in zip(tep, tts) if not t]
    if hong: print("Bỏ qua file không đọc được:", ", ".join(hong))
    print("Dò các cảnh bên trong từng file...", flush=True)
    with ThreadPoolExecutor(3) as e:
        for c, (cs, od) in zip(clip, e.map(lambda c: (kho.tach_canh(c["file"], c, c["id"]), kho.khoang_on_dinh(c["file"], c)), clip)):
            c["canh"] = cs; c["on_dinh"] = od

    def am(c):
        if not c["tieng"]: return None
        p = nho / (nen.van_tay(Path(c["file"])) + ".npy")
        if not p.exists(): np.save(p, _tieng(c["file"]))
        return p
    print("Nghe tiếng để khớp các máy...", flush=True)
    with ThreadPoolExecutor(3) as e: wav = dict(zip([c["id"] for c in clip], e.map(am, clip)))
    bao = {}; to = {}
    for c in clip:
        if wav[c["id"]] is not None:
            x = np.load(wav[c["id"]], mmap_mode="r")
            if len(x) > 16000 * 3:
                bao[c["id"]], a = _bao(np.asarray(x)); lo, hi = np.percentile(a, [15, 92]); to[c["id"]] = round(20 * math.log10((hi + 1) / (lo + 1)), 1)
    canh = []
    ds = [c for c in clip if c["id"] in bao]
    for i, a in enumerate(ds):
        for b in ds[i + 1:]:
            if a["may_quay"] == b["may_quay"] and a["luc"] + a["dai"] <= b["luc"] + 2: continue
            lech, d, r, hon, chung = _khop(bao[a["id"]], bao[b["id"]])
            gan = abs((b["luc"] - a["luc"]) - lech) < 5
            if (d > 8 and hon > 1.35) or (gan and d > 6 and hon > 1.2): canh.append((d * min(hon, 3), a["id"], b["id"], lech, d, hon))
    # gộp nhóm, cạnh chắc nhất trước
    nhom = {c["id"]: {c["id"]: 0.0} for c in clip}
    for _, a, b, lech, d, hon in sorted(canh, reverse=True):
        A, B = nhom[a], nhom[b]
        if A is B: continue
        do = A[a] + lech - B[b]
        for k, v in B.items(): A[k] = v + do; nhom[k] = A
    ra, da = [], set(); theo = {c["id"]: c for c in clip}
    for c in clip:
        g = nhom[c["id"]]
        if id(g) in da: continue
        da.add(id(g)); m = min(g.values()); g2 = {k: round(v - m, 3) for k, v in sorted(g.items(), key=lambda t: t[1])}
        ra.append(dict(id=f"n{len(ra) + 1}", clip=g2, dai=round(max(v + theo[k]["dai"] for k, v in g2.items()), 2)))
    # bóc lời: mỗi nhóm chỉ nghe máy có tiếng rõ nhất, chỗ nào máy đó không thu thì nghe máy khác
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    import wave as _w
    dong = []
    for n in ra:
        n["tieng"], n["chu"] = [], []
        phu = []
        for k in sorted((k for k in n["clip"] if k in to), key=lambda k: -(to[k] + 4 * min(1, theo[k]["dai"] / n["dai"]))):
            o = n["clip"][k]; doan = [(o, o + theo[k]["dai"])]
            for a, b in phu: doan = [x for s, t in doan for x in ((s, min(t, a)), (max(s, b), t)) if x[1] - x[0] > 3]
            for s, t in doan:
                n["tieng"].append(dict(clip=k, tu=round(s, 3), den=round(t, 3))); phu.append((s, t))
                if khong_loi: continue
                x = np.asarray(np.load(wav[k], mmap_mode="r")[int((s - o) * 16000):int((t - o) * 16000)])
                noi = get_speech_timestamps(x.astype(np.float32) / 32768, VadOptions(min_silence_duration_ms=400))
                if sum(v["end"] - v["start"] for v in noi) < 16000 * 1.5: continue
                p = nho / f"{wav[k].stem}_{int((s - o) * 100)}_{int((t - o) * 100)}_{bo_nghe or 'mac-dinh'}.json"
                if not p.exists():
                    print(f"Bóc lời {n['id']} ({(t - s) / 60:.1f} phút)...", flush=True)
                    w = nho / "t.wav"
                    with _w.open(str(w), "wb") as h: h.setnchannels(1); h.setsampwidth(2); h.setframerate(16000); h.writeframes(x.tobytes())
                    nen.ghi(p, nen.boc_loi(w, bo_nghe)); w.unlink()
                n["chu"] += [[c, round(a + s, 2), round(b + s, 2)] for c, a, b in nen.doc(p, [])]
        n["chu"].sort(key=lambda c: c[1]); n["tieng"].sort(key=lambda c: c["tu"])
        dong.append(f"\n=== {n['id']} · dài {n['dai'] / 60:.1f} phút · " + ("KHỚP " + str(len(n['clip'])) + " máy: " if len(n["clip"]) > 1 else "1 máy: ")
                    + ", ".join(f"{k} ({theo[k]['may_quay']}" + (f", {len(theo[k]['canh'])} cảnh" if len(theo[k].get("canh", ())) > 1 else "") + ")" for k in n["clip"]))
        for k in n["clip"]:
            if len(theo[k].get("canh", ())) > 1:
                o_k = n["clip"][k]
                dong.append("  Cảnh " + k + ": " + ", ".join(f"{sc['id']} [{o_k + sc['tu']:.2f}-{o_k + sc['den']:.2f}s]" for sc in theo[k]["canh"]))
            if theo[k].get("on_dinh"):
                dong.append("  Khoảng máy yên " + k + ": " + ", ".join(f"[{w['tu']:.2f}-{w['den']:.2f}s]" for w in theo[k]["on_dinh"]))
        dong += [f"[{a:.2f}-{b:.2f}] {t}" for t, a, b in _cau(n["chu"])] or ["(không có lời nói)"]
    nen.ghi(ph / "quet.json", dict(ten=ten, luc=datetime.now().isoformat(timespec="seconds"), clip=clip, nhom=ra))
    (ph / "loi.txt").write_text("\n".join(dong).strip(), encoding="utf-8")
    for f in ph.glob("luoi_*.jpg"): f.unlink()

    def o_clip(c):
        cao = int(round(260 * c["h"] / c["w"] / 2)) * 2
        cs = c.get("canh") or []
        if len(cs) >= 2:
            ra_o = []
            for sc in cs:
                d_sc = max(0.1, sc["den"] - sc["tu"])
                ks = [nen.khung(c["file"], sc["tu"] + d_sc * p, 260, cao) for p in (.12, .5, .88)]
                ra_o.append((f"{sc['id']}  {d_sc:.1f}s", ks))
            return ra_o
        ks = [nen.khung(c["file"], c["dai"] * p, 260, cao) for p in (.06, .35, .65, .93)]
        return [(f"{c['id']} {Path(c['file']).name[:26]} {c['dai']:.0f}s", ks)]
    with ThreadPoolExecutor(4) as e: o = [x for ds_o in e.map(o_clip, clip) for x in ds_o]
    luoi = [nen.luoi_anh(o[i:i + 12], ph / f"luoi_{i // 12 + 1:02d}.jpg", 3, 520) for i in range(0, len(o), 12)]
    so_canh = sum(len(c.get("canh") or [1]) for c in clip)
    print(f"\nPHIÊN: {ph}\n{len(clip)} clip ({so_canh} cảnh), {sum(c['dai'] for c in clip) / 60:.1f} phút, {len({c['may_quay'] for c in clip})} loại máy quay.")
    for n in ra:
        tu = len(n["chu"]); print(f"  {n['id']}: {n['dai']:.0f}s, {len(n['clip'])} máy ({', '.join(n['clip'])}), {tu} chữ")
    le = [n for n in ra if len(n["clip"]) == 1]
    if len(le) < len(ra): print(f"{len(le)} clip đứng riêng (không trùng tiếng với máy khác): dùng làm cảnh trám hoặc đoạn riêng.")
    print("Đọc lời:", ph / "loi.txt"); [print("Xem hình:", l) for l in luoi if l]
    return ph


def _cau(chu, nghi=.55, dai=170):
    ra = []
    for c, a, b in chu:
        if ra and a - ra[-1][2] < nghi and len(ra[-1][0]) < dai and not re.search(r"[.?!…]$", ra[-1][0]): ra[-1][0] += " " + c; ra[-1][2] = b
        else: ra.append([c, a, b])
    return ra


# ───────────────────────────── DỰNG ─────────────────────────────
def _sua(chu, bang):
    g = lambda s: re.sub(r"[^\w]", "", unicodedata.normalize("NFC", s).lower())
    for sai, dung in (bang or {}).items():
        dung = unicodedata.normalize("NFC", dung)
        s = [g(x) for x in sai.split()]; d = dung.split(); i = 0
        if not s: continue
        while i + len(s) <= len(chu):
            if [g(c[0]) for c in chu[i:i + len(s)]] == s:
                a, b = chu[i][1], chu[i + len(s) - 1][2]; duoi = re.search(r"[.,?!…]*$", chu[i + len(s) - 1][0])[0]; q = (b - a) / max(1, len(d))
                chu[i:i + len(s)] = [[w, a + q * j, a + q * (j + 1)] for j, w in enumerate(d)]
                if d and not re.search(r"[.,?!…]$", d[-1]): chu[i + len(d) - 1][0] += duoi
                i += max(1, len(d))
            else: i += 1
    return chu


_KHOA = threading.Lock()


def _kiem_tam(v, nhan="tam"):
    if v is None: return None
    if not isinstance(v, (list, tuple)) or len(v) != 2 or any(isinstance(z, bool) or not isinstance(z, (int, float)) for z in v):
        raise SystemExit(f"{nhan}: 'tam' phải là mảng 2 số [x, y] trong khoảng 0..1 (nhận {v!r}).")
    tx, ty = float(v[0]), float(v[1])
    if not (math.isfinite(tx) and math.isfinite(ty) and 0.0 <= tx <= 1.0 and 0.0 <= ty <= 1.0):
        raise SystemExit(f"{nhan}: 'tam' phải nằm trong khoảng 0..1 (nhận [{tx}, {ty}]).")
    return (tx, ty)


def _cat_khung(w, h, W, H, mats, zoom, tam=None):
    """Ô cắt trong hình gốc, giữ mặt ở giữa ngang và khoảng 38% từ trên xuống (hoặc theo tâm chỉ định)."""
    s = max(W / w, H / h) * zoom; cw, ch = W / s, H / s; cx, cy = .5, .5
    if tam is not None:
        cx, cy = _kiem_tam(tam)
    elif mats:
        M = [m for m in mats if m[2] * m[3] > .4 * mats[0][2] * mats[0][3]]
        x0, x1 = min(m[0] for m in M), max(m[0] + m[2] for m in M)
        if (x1 - x0) * w > cw * .92: M = mats[:1]; x0, x1 = M[0][0], M[0][0] + M[0][2]
        cx = (x0 + x1) / 2; my = M[0][1] + M[0][3] / 2; cy = my + .12 * ch / h
    x = min(max(cx * w - cw / 2, 0), w - cw); y = min(max(cy * h - ch / 2, 0), h - ch)
    e = lambda v: int(v // 2 * 2)
    return e(cw), e(ch), e(x), e(y)


def dung(kh_file, nhap=False):
    kh = nen.doc(kh_file) if not isinstance(kh_file, dict) else kh_file
    if not kh.get("doan"): raise SystemExit("ke_hoach.json thiếu mục 'doan'.")
    W, H = KHUNG.get(kh.get("khung", "9:16"), KHUNG["9:16"])
    ph = Path(kh["phien"]) if kh.get("phien") and Path(kh["phien"]).is_dir() else nen.lam_viec() / "Phien" / str(kh.get("phien", ""))
    q = nen.doc(ph / "quet.json") if kh.get("phien") else {"clip": [], "nhom": []}
    theo = {c["id"]: c for c in q["clip"]}; nhom = {n["id"]: n for n in q["nhom"]}; sokho = {c["id"]: c for c in kho.so()["canh"]}
    ten = kh.get("ten") or "video"; sac = kh.get("sac", "tu_nhien"); nhip = float(kh.get("nhip", 5)); nghi = float(kh.get("nghi_toi_da", .6))
    tam = nen.lam_viec() / "Phien" / f".dung_{nen.ten_file(ten)}"; tam.mkdir(parents=True, exist_ok=True)
    for f in tam.glob("*"): f.unlink()
    kc = nen.lam_viec() / "Phien" / f".cache_{nen.ten_file(ten)}"; kc.mkdir(parents=True, exist_ok=True)   # khúc đã dựng, sửa 1 chỗ chỉ dựng lại khúc đổi

    nen_hinh, tram, loi, chu_ra = [], [], [], []   # nen_hinh: [khung đầu, số khung, nguồn, giây nguồn, zoom, tam]
    vt = 0; xoay = {}

    def nguon(ma):
        """'c07' | 'c07@35.5' | 'ct0012' -> (thông tin clip, giây bắt đầu, là kho)"""
        ma, _, g = str(ma).partition("@")
        if ma in theo: return theo[ma], float(g or 0), False
        if ma in sokho:
            return _canh_kho(sokho[ma]), float(g or 0), True
        raise SystemExit(f"Không có clip hay cảnh trám mã '{ma}'.")

    def _tran_canh(c, g, theo_canh=False):
        cs = c.get("canh") or []
        if theo_canh and len(cs) > 1:
            for sc in cs:
                if sc["tu"] - .06 <= g < sc["den"] - .06: return min(c["dai"], sc["den"]) - .04
        return c["dai"] - .05

    la_khong_loi = all(bool(d.get("hinh")) and not d.get("nhom") for d in kh["doan"])
    moc_truoc_file = {}
    for so_d, d in enumerate(kh["doan"]):
        dau_doan = vt
        tam_d = _kiem_tam(d["tam"], f"Đoạn {so_d + 1}") if "tam" in d else None
        if d.get("hinh"):
            ma_h = str(d["hinh"]); c, g, la_kho = nguon(ma_h); g = float(d.get("tu", g))
            tran = _tran_canh(c, g, "@" in ma_h or (len(c.get("canh") or ()) > 1 and "den" not in d))
            muon_dai = float(d["dai"]) if d.get("dai") else (float(d["den"]) - g if "den" in d else min(4.0, tran - g))
            dai = min(muon_dai, tran - g)
            if dai < .3: raise SystemExit(f"Đoạn {so_d + 1}: clip {d['hinh']} không đủ dài.")
            if la_khong_loi:
                if not la_kho and not kh.get("cho_phep_lia") and not d.get("cho_phep_lia"):
                    wins_c = c["on_dinh"] if "on_dinh" in c else kho.khoang_on_dinh(c["file"], c)
                    if wins_c and not any(g >= w["tu"] - .05 and g + dai <= w["den"] + .05 for w in wins_c):
                        w_tot = max(wins_c, key=lambda w: min(g + dai, w["den"]) - max(g, w["tu"]))
                        a_g, b_g = max(g, w_tot["tu"]), min(g + dai, w_tot["den"])
                        if b_g - a_g >= 1.2 - 1e-6:
                            g, dai = a_g, b_g - a_g
                        else:
                            goi_y = ", ".join(f"[{w['tu']:.2f}-{w['den']:.2f}s]" for w in wins_c)
                            raise SystemExit(f"Đoạn {so_d + 1} (G6): {d['hinh']} [{g:.2f}-{g + dai:.2f}s] rơi vào vùng đặt/bê máy. Khoảng máy yên dùng được: {goi_y}.")
                f_goc = str(Path(c["file"]).resolve())
                if not kh.get("cho_phep_dao") and not d.get("cho_phep_dao"):
                    if f_goc in moc_truoc_file and g < moc_truoc_file[f_goc] - .05:
                        raise SystemExit(f"Đoạn {so_d + 1} (G7): {d['hinh']} nhảy lùi thời gian ({g:.2f}s < {moc_truoc_file[f_goc]:.2f}s). Giữ thứ tự thời gian gốc hoặc đặt 'cho_phep_dao': true.")
                moc_truoc_file[f_goc] = g
            n = round(dai * FPS); nen_hinh.append([vt, n, d["hinh"], g, 1.0, tam_d])
            if d.get("giu_tieng"): loi.append((vt, n, c["file"], g, .5))
            vt += n; continue
        if d.get("nhom") not in nhom: raise SystemExit(f"Đoạn {so_d + 1}: không có nhóm '{d.get('nhom')}'.")
        n = nhom[d["nhom"]]; a0, b0 = float(d["tu"]), float(d["den"])
        dc_clip = {k: [n["clip"][k] + sc["tu"] for sc in theo[k].get("canh", ())[1:]] for k in n["clip"] if k in theo}
        dc_chung = sorted({x for ds_dc in dc_clip.values() for x in ds_dc})
        chu = [list(c) for c in n["chu"] if c[2] > a0 + .05 and c[1] < b0 - .05]
        # các mạch nói, bỏ chỗ nghỉ dài
        mach = []
        if chu and kh.get("cat_nghi", True) and d.get("cat_nghi", True):
            for c in chu:
                if mach and c[1] - mach[-1][1] <= nghi: mach[-1][1] = c[2]
                else: mach.append([c[1], c[2]])
            for i, m in enumerate(mach):
                c0, c1 = m[0], m[1]
                m[0] = max(c0 - .12, a0 - .15, 0); m[1] = min(c1 + .24, b0 + .3, n["dai"])
                for dc in dc_chung:
                    if m[0] < dc <= c0 + .03: m[0] = dc
                    if c1 - .03 <= dc < m[1]: m[1] = dc
                if i and m[0] < mach[i - 1][1]: m[0] = mach[i - 1][1] = (m[0] + mach[i - 1][1]) / 2
        else: mach = [[a0, min(b0, n["dai"])]]
        anh_xa = []   # (giây gốc đầu, giây gốc cuối, khung ra)
        goc_hien, tu_luc, kieu = None, 0, 0
        for m in mach:
            # chia mạch dài tại ranh giới chữ để đổi góc, tránh rơi sát điểm chuyển cảnh (<0.4s)
            moc = [m[0]]
            hi = [c[1] for c in chu if m[0] + 1.5 < c[1] < m[1] - 1.5 and all(abs(c[1] - dc) >= .45 for dc in dc_chung)]
            while m[1] - moc[-1] > nhip * 1.5 and (u := [h for h in hi if h > moc[-1] + nhip * .6]): moc.append(min(u, key=lambda h: abs(h - moc[-1] - nhip)))
            moc.append(m[1])
            for s, t in zip(moc, moc[1:]):
                f = round((t - s) * FPS)
                if f < 3: continue
                co = [k for k, o in n["clip"].items() if o <= s + .02 and o + theo[k]["dai"] >= t + .05]
                if not co: co = [k for k, o in n["clip"].items() if o <= s + .02 and o + theo[k]["dai"] > s + .3]
                if not co: continue
                muon = d.get("goc", "auto"); muon = [muon] if isinstance(muon, str) else muon
                dung_goc = [k for k in muon if k in co] or [k for k in co if k not in kh.get("bo_goc", [])] or co
                sat_dc = lambda k: any(abs(s - dc) < .45 or abs(t - dc) < .45 for dc in dc_clip.get(k, ()))
                if goc_hien not in dung_goc or (vt - tu_luc) / FPS >= nhip * .75:
                    moi = sorted(dung_goc, key=lambda k: (xoay.get(k, 0) / uu_tien(k, theo, n, tam, s), k))
                    cu = goc_hien; goc_hien = next((k for k in moi if k != cu), moi[0])
                    if goc_hien != cu: kieu = 0; tu_luc = vt
                    elif not sat_dc(goc_hien): kieu = (kieu + 1) % 2; tu_luc = vt
                elif vt > tu_luc and s != moc[0]: pass
                elif vt > tu_luc and not sat_dc(goc_hien): kieu = 1 - kieu   # cắt nghỉ trên cùng góc: nhích cỡ hình để không giật
                xoay[goc_hien] = xoay.get(goc_hien, 0) + f
                nen_hinh.append([vt, f, goc_hien, s - n["clip"][goc_hien], 1.12 if kieu else 1.0, None])
                for g in n["tieng"]:
                    x, y = max(s, g["tu"]), min(t, g["den"])
                    if y - x > .02: loi.append((vt + round((x - s) * FPS), round((y - x) * FPS), theo[g["clip"]]["file"], x - n["clip"][g["clip"]], 1.0))
                anh_xa.append((s, t, vt)); vt += f
        if not anh_xa: raise SystemExit(f"Đoạn {so_d + 1}: không clip nào phủ {a0}-{b0}.")

        def ra_luc(g):
            for s, t, v in anh_xa:
                if g < t: return v + max(0, round((g - s) * FPS))
            return vt
        chu_ra += [[c, ra_luc(a) / FPS, min(vt, ra_luc(b)) / FPS, so_d] for c, a, b in _sua(chu, kh.get("sua_chu"))]
        for so_t, t in enumerate(d.get("canh_tram", [])):
            tam_t = _kiem_tam(t["tam"], f"Đoạn {so_d + 1} canh_tram #{so_t + 1}") if "tam" in t else None
            ma_t = str(t["id"]); c, g, _ = nguon(ma_t); bd = ra_luc(float(t.get("tai", a0)))
            tran_t = _tran_canh(c, g, "@" in ma_t)
            n2 = round(min(float(t.get("dai", 3)), tran_t - g) * FPS)
            n2 = min(n2, vt - bd)
            if 0 < vt - bd - n2 < 15 and (vt - bd) / FPS < tran_t - g: n2 = vt - bd
            if n2 >= 12: tram.append([bd, n2, ma_t, g, 1.0, tam_t])
    tong = vt
    # đè cảnh trám lên hình nền
    hinh = nen_hinh
    for t in sorted(tram, key=lambda z: z[:5]):
        moi = []
        for h in hinh:
            a, b = h[0], h[0] + h[1]; x, y = t[0], t[0] + t[1]
            if y <= a or x >= b: moi.append(h); continue
            if x > a: moi.append([a, x - a, *h[2:]])
            if y < b: moi.append([y, b - y, h[2], h[3] + (y - a) / FPS, *h[4:]])
        hinh = sorted(moi + [t], key=lambda z: z[:5])
    # lát quá ngắn (<0.4s) thì cho cảnh trước kéo dài ra (không kéo lấn sang cảnh kế trong file nhiều cảnh)
    gon = []
    for h in hinh:
        if gon and h[1] < 12:
            c, _, _ = nguon(gon[-1][2]); tran_g = _tran_canh(c, gon[-1][3], "@" in str(gon[-1][2]) or len(c.get("canh") or ()) > 1)
            if gon[-1][3] + (gon[-1][1] + h[1]) / FPS < tran_g: gon[-1][1] += h[1]; continue
        gon.append(list(h))
    hinh = gon
    print(f"{ten}: {tong / FPS:.1f} giây, {len(hinh)} cảnh, {len(tram)} cảnh trám", flush=True)

    # đo hình từng cảnh: mặt ở đâu, màu thế nào
    def do(h):
        c, g, _ = nguon(h[2]); cao = int(round(480 * c["h"] / c["w"] / 2)) * 2
        ks = [nen.khung(c["file"], h[3] + h[1] / FPS * p, 480, cao) for p in (.2, .75)]; ks = [k for k in ks if k is not None]
        with _KHOA: m = [x for x in (nen.do_mat(k) for k in ks) if x]
        return ks, (m[0] if len(m) == 1 else [tuple((np.array(m[0][0]) + np.array(m[-1][0])) / 2), *m[0][1:]] if m else [])
    with ThreadPoolExecutor(4) as e: dos = list(e.map(do, hinh))
    anh = {}
    for h, (ks, _) in zip(hinh, dos): anh.setdefault(str(h[2]).partition("@")[0], []).extend(ks)
    mau, cube = {}, {}
    da_do = nen.doc(kc / "mau.json")   # màu đã đo lần trước theo vân tay file: sửa 1 đoạn không làm đổi màu cả clip
    for ma, ks in anh.items():
        c, _, la_kho = nguon(ma); ks = ks[::max(1, len(ks) // 8)]
        if not ks: raise SystemExit(f"Không đọc được hình từ {c['file']}")
        vt_m = _van_tay_file(c["file"])
        if la_kho: loai, so = "thuong", None
        elif da_do.get(ma, {}).get("file") == vt_m: loai, so = da_do[ma]["loai"], da_do[ma]["so"]
        else: loai = nen.loai_mau(c, ks); so = nen.tinh_mau(loai, ks)
        da_do[ma] = dict(file=vt_m, loai=loai, so=so)
        mau[ma] = loai; nen.ghi_cube(tam / f"{ma}.cube", loai, so, sac); cube[ma] = _bam((tam / f"{ma}.cube").read_bytes())
    nen.ghi(kc / "mau.json", da_do)

    tl_hinh = [None] * len(hinh); dung_lai = [0]

    def lam(i):
        h, (_, mats) = hinh[i], dos[i]; c, _, la_kho = nguon(h[2]); ma = str(h[2]).partition("@")[0]
        cw, ch, x, y = _cat_khung(c["w"], c["h"], W, H, mats, h[4], h[5])
        tl_hinh[i] = dict(file=str(Path(c["file"]).resolve()), w=c["w"], h=c["h"], tu=round(max(0, h[3]), 4), dai=round(h[1] / FPS, 4), vao=round(h[0] / FPS, 4),
                          crop=dict(cw=cw, ch=ch, x=x, y=y), zoom=h[4], tram=bool(la_kho), ma=str(h[2]))
        khoa = _bam(json.dumps([CONG_THUC, _van_tay_file(c["file"]), round(max(0, h[3]), 4), h[1], h[4], h[5] and list(h[5]), [cw, ch, x, y], mau[ma], cube[ma], sac, W, H, FPS]).encode())
        ra = kc / f"{khoa}.mp4"; tl_hinh[i]["_khuc"] = ra.name
        if ra.is_file() and ra.stat().st_size > 0: dung_lai[0] += 1; return ra
        dang = kc / f"{khoa}.dang.mp4"
        vf = (f"fps={FPS},crop={cw}:{ch}:{x}:{y},scale={W}:{H}:flags=lanczos,setsar=1,{nen.vao_mau(mau[ma])},lut3d={ma}.cube:interp=tetrahedral,{nen.RA_MAU},"
              f"tpad=stop_mode=clone:stop_duration=2")
        chay([FF, "-y", "-v", "error", "-ss", f"{max(0, h[3]):.3f}", "-t", f"{h[1] / FPS + .5:.3f}", "-i", c["file"], "-an", "-vf", vf, "-frames:v", h[1],
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-video_track_timescale", "15360", dang], cwd=tam)
        os.replace(dang, ra)
        return ra
    xong = 0
    with ThreadPoolExecutor(3) as e:
        for _ in e.map(lam, range(len(hinh))):
            xong += 1
            if xong % 10 == 0: print(f"  {xong}/{len(hinh)} cảnh", flush=True)
    print(f"[CACHE] dùng lại {dung_lai[0]}/{len(hinh)} khúc", flush=True)
    (tam / "ds.txt").write_text("".join(f"file '../{kc.name}/{t['_khuc']}'\n" for t in tl_hinh), encoding="utf-8")

    # tiếng nói
    sr = 48000; g = np.zeros(int(tong / FPS * sr) + sr // 10, np.float32); co_noi = False
    for bd, n, f, s, to in loi:
        x = _tieng(f, sr, s, n / FPS).astype(np.float32) / 32768; x = x[:int(n / FPS * sr)]
        if not len(x): continue
        m = min(380, len(x) // 2); x = x.copy(); x[:m] *= np.linspace(0, 1, m); x[-m:] *= np.linspace(1, 0, m)
        i = int(bd / FPS * sr); g[i:i + len(x)] += x[:len(g) - i] * to; co_noi = True
    with wave.open(str(tam / "noi.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(g, -1, 1) * 32767).astype("<i2").tobytes())
    # nhạc
    nhac = None; ten_nhac = ""
    kh_nhac = kh.get("nhac", "auto")
    if kh_nhac not in (None, False, "", "khong"):
        if str(kh_nhac).strip().lower() in ("auto", "tu_dong", "tu-dong"):
            dai_noi = sum(n / FPS for _, n, *_ in loi) if co_noi else 0.0
            mood_nhac = _doan_khong_khi_loi(chu_ra, dai_noi) if (chu_ra or co_noi) else "am"
        else:
            mood_nhac = kh_nhac
        nhac, ten_nhac = lay_nhac(mood_nhac, tong / FPS, ten); ten_nhac = kh.get("ten_nhac") or ten_nhac
    # chữ
    ve, hop, cum_pd = _chu(kh, chu_ra, W, H, tong)
    td, pdy, pdh = hop
    lenh = [FF, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "ds.txt", "-i", "chu.mov", "-i", "noi.wav"]
    if nhac: lenh += ["-stream_loop", "-1", "-ss", f"{float(kh.get('nhac_tu', 0)):.3f}", "-i", str(nhac)]
    fc = (f"[1:v]split[a][b];[a]crop={W}:{td[1]}:0:0[t];[b]crop={W}:{pdh}:0:{td[1]}[p];[0:v][t]overlay=0:{td[0]}:eof_action=pass[v1];[v1][p]overlay=0:{pdy}:eof_action=pass,format=yuv420p[v];")
    on = ",afftdn=nr=10:nf=-32" if kh.get("loc_on", True) else ""
    fc += f"[2:a]highpass=f=75{on},acompressor=threshold=-22dB:ratio=2.6:attack=8:release=160:makeup=2,loudnorm=I=-17:TP=-2:LRA=9,aresample=48000,aformat=channel_layouts=stereo" + (",asplit[n1][n2];" if nhac and co_noi else "[n1];")
    if nhac and co_noi:
        fc += (f"[3:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-29:TP=-6:LRA=7,aresample=48000,afade=t=in:d=0.4,afade=t=out:st={max(0, tong / FPS - 1.5):.2f}:d=1.5[m];"
               "[m][n2]sidechaincompress=threshold=0.03:ratio=3:attack=40:release=500[m2];[n1][m2]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.84:level=0[a]")
    elif nhac: fc += f"[n1]anullsink;[3:a]loudnorm=I=-16:TP=-1.5:LRA=9,aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.2,afade=t=out:st={max(0, tong / FPS - 1.5):.2f}:d=1.5,alimiter=limit=0.84:level=0[a]"
    else: fc += "[n1]alimiter=limit=0.84:level=0[a]"
    ra = nen.lam_viec() / "Video_Xong" / f"{nen.ten_file(ten)}.mp4"; k = 2
    while ra.exists(): ra = ra.with_name(f"{nen.ten_file(ten)}-{k}.mp4"); k += 1
    lenh += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast" if nhap else "medium", "-crf", "22" if nhap else "19", "-pix_fmt", "yuv420p",
             "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k", "-t", f"{tong / FPS:.3f}", "-movflags", "+faststart", str(ra)]
    with open(tam / "ghi.txt", "wb") as lg:
        # lớp chữ ghi ra file riêng trước (qtrle giữ kênh trong suốt): đẩy thẳng qua ống vào lệnh ghép nhiều đầu vào làm ffmpeg 8 thỉnh thoảng treo
        p = subprocess.Popen([str(x) for x in [FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{td[1] + pdh}", "-framerate", "15", "-i", "-",
                              "-c:v", "qtrle", "chu.mov"]], stdin=subprocess.PIPE, stderr=lg, cwd=tam, creationflags=nen.KHONG_CUA_SO)
        try:
            for b in ve: p.stdin.write(b)
            p.stdin.close()
        except (BrokenPipeError, OSError): pass
        if p.wait(): raise RuntimeError("Vẽ chữ lỗi: " + (tam / "ghi.txt").read_text(encoding="utf-8", errors="replace")[-900:])
        p = subprocess.Popen([str(x) for x in lenh], stdin=subprocess.DEVNULL, stderr=lg, cwd=tam, creationflags=nen.KHONG_CUA_SO)
        if p.wait(): raise RuntimeError("Ghép video lỗi: " + (tam / "ghi.txt").read_text(encoding="utf-8", errors="replace")[-900:])
    kho.danh_dau_dung({str(t[2]).partition("@")[0] for t in tram + nen_hinh}, ra.stem)
    f_kh = nen.lam_viec() / "Phien" / f"ke_hoach_{ra.stem}.json"; nen.ghi(f_kh, kh)
    # timeline phẳng cạnh thành phẩm: để sửa tay, chuyển sang CapCut
    if co_noi: shutil.copyfile(tam / "noi.wav", ra.with_suffix(".noi.wav"))
    luc_td = float(kh.get("tieu_de_giay", 3.2)) if str(kh.get("tieu_de") or "").strip() else 0
    nen.ghi(ra.with_suffix(".timeline.json"), dict(
        phien_ban=1, video=str(ra.resolve()), W=W, H=H, fps=FPS, dai=round(tong / FPS, 4), ke_hoach=str(f_kh.resolve()), sac=sac,
        hinh=[{k: v for k, v in t.items() if k != "_khuc"} for t in tl_hinh],
        noi=[dict(file=str(Path(f).resolve()), tu=round(max(0, s), 4), vao=round(bd / FPS, 4), dai=round(n / FPS, 4), am_luong=to) for bd, n, f, s, to in loi],
        noi_tron=str(ra.with_suffix(".noi.wav").resolve()) if co_noi else None,
        nhac=dict(file=str(Path(nhac).resolve()), nhac_tu=float(kh.get("nhac_tu", 0)), am_luong=.25 if co_noi else 1.0, ten=ten_nhac) if nhac else None,
        phu_de=[dict(chu=" ".join(x["c"]), vao=round(x["a"], 3), ra=round(x["b"], 3)) for x in cum_pd],
        tieu_de=dict(chu=str(kh.get("tieu_de")).strip(), vao=0, dai=luc_td) if luc_td else None,
        ket_thuc=dict(chu=str(kh.get("ket_thuc")).strip(), vao=round(max(luc_td + .5, tong / FPS - float(kh.get("ket_thuc_giay", 2.6))), 3),
                      dai=round(tong / FPS - max(luc_td + .5, tong / FPS - float(kh.get("ket_thuc_giay", 2.6))), 3)) if str(kh.get("ket_thuc") or "").strip() else None))
    for f in tam.glob("*"): f.unlink()
    tam.rmdir()
    dung_khuc = {t["_khuc"] for t in tl_hinh}
    for f in kc.glob("*.mp4"):
        if f.name not in dung_khuc: f.unlink(missing_ok=True)
    dat = kiem(ra, tong / FPS, ten_nhac)
    bao_telegram(ra, tong / FPS, dat, nhap)
    tu_capcut(ra)
    return ra


def tu_capcut(ra):
    """Dựng xong thì tạo sẵn dự án CapCut (nếu máy có CapCut). Lỗi không làm hỏng việc dựng."""
    if nen.cau_hinh().get("tu_capcut", True) is False: return
    try:
        import capcut
        if not capcut.tim_thu_muc(): print("CapCut: máy chưa có CapCut, bỏ qua bước tạo dự án."); return
        r = capcut.tao_du_an(ra); print(f'CapCut: đã tạo dự án "{r["ten"]}" — mở CapCut là thấy')
    except Exception as e: print("CapCut: chưa tạo được dự án (" + str(e)[:160] + ")")


CONG_THUC = "khuc-1"   # đổi khi đổi công thức dựng từng khúc để cache cũ tự bỏ


def _bam(b): return hashlib.sha1(b).hexdigest()[:20]


def _van_tay_file(f):
    p = Path(f); s = p.stat(); return f"{p.resolve()}|{s.st_size}|{s.st_mtime_ns}"


def bao_telegram(f, dai, dat, nhap):
    """Dựng xong thì gửi video về Telegram của người dùng (nếu đã nối). Lỗi gửi không làm hỏng việc dựng."""
    if nen.cau_hinh().get("tu_gui_telegram", True) is False: return
    try:
        sys.path.insert(0, str(nen.GOI / "may" / "gui" / "scripts")); sys.path.insert(0, str(nen.GOI / "may" / "core"))
        import drive_tele_helper as g
        tk, chat = g.tg.resolve_bot_credentials()
        if not tk or not chat: return
        loai = "Bản xem nhanh" if nhap else "Video xong"
        r = g.gui_tele(Path(f), f"🎬 {loai}: {Path(f).stem}\n{int(dai // 60)}:{int(dai % 60):02d} phút" + ("" if dat else " · máy kiểm thấy cần sửa, đang xem lại"))
        if not r["sent"]: g.tg.tg_send_text(tk, chat, f"🎬 {loai}: {Path(f).stem}\nFile nằm trên máy, chưa gửi được: {r['ly_do']}")
        print("TELEGRAM: " + ("đã gửi video về điện thoại" if r["sent"] else "đã báo tin, " + r["ly_do"]))
    except Exception as e: print("TELEGRAM: chưa gửi được (" + str(e)[:120] + ")")


_CK = {}


def _canh_kho(c):
    if c["id"] not in _CK:
        f = kho.goc() / c["file"]; t = nen.xem(f)
        if not t: raise SystemExit(f"Cảnh {c['id']} trong kho bị mất file: {f}")
        _CK[c["id"]] = dict(id=c["id"], file=str(f), dai=t["dai"], trc="", w=t["w"], h=t["h"])
    return _CK[c["id"]]


_TU_KHOA_KHONG_KHI = {
    "vui": (
        "tuyệt vời", "hào hứng", "vui", "thích lắm", "ngon", "thơm", "bánh", "pha trà",
        "chanh vàng", "mứt", "cà phê", "món ăn", "nấu ăn", "tươi", "rực rỡ", "bùng nổ",
        "chúc mừng", "năng lượng", "hấp dẫn", "thời trang", "du lịch",
    ),
    "am": (
        "spa", "thẩm mỹ", "làn da", "chăm sóc", "trị liệu", "massage", "dưỡng da", "nha khoa",
        "mỹ phẩm", "chân thành", "gia đình", "con cái", "bình yên", "nhẹ nhàng", "cảm ơn",
        "yêu thương", "ấm áp", "tự tay", "kỷ niệm", "gần gũi", "thư giãn",
    ),
    "kich-tinh": (
        "cảnh báo", "sai lầm", "mất tiền", "nguy hiểm", "cạm bẫy", "thất bại",
        "khủng hoảng", "đừng bao giờ", "trả giá", "vỡ nợ", "lừa đảo", "cẩn thận",
    ),
    "ket": (
        "tâm sự", "buồn", "cô đơn", "vất vả", "đêm khuya", "mệt mỏi", "ngày xưa",
        "nhớ lại", "nước mắt", "chữa lành", "biến cố", "vượt qua", "hành trình",
    ),
    "focus": (
        "chiến lược", "hệ thống", "quy trình", "doanh thu", "khách hàng", "công nghệ",
        "thuật toán", "dữ liệu", "phân tích", "kịch bản", "câu lệnh", "tối ưu",
        "hiệu suất", "kinh doanh", "vận hành", "chuyên gia", "bất động sản", "căn hộ", "tài chính",
    ),
}


def _doan_khong_khi_loi(chu_ra, dai_noi=0.0):
    """Tự đoán cảm xúc nhạc từ lời thoại đã bóc và tốc độ nói (chữ/giây)."""
    if isinstance(chu_ra, str):
        ds_tu = chu_ra.split()
    else:
        ds_tu = [str(x[0] if isinstance(x, (list, tuple)) else x).strip() for x in (chu_ra or [])]
        ds_tu = [w for w in ds_tu if w]
    txt = unicodedata.normalize("NFC", " ".join(ds_tu)).lower()
    diem = {}
    for kk, kws in _TU_KHOA_KHONG_KHI.items():
        d = sum((2 if " " in kw else 1) for kw in kws if kw in txt)
        if d > 0: diem[kk] = d
    if diem:
        tot = max(diem, key=lambda k: (diem[k], k in ("vui", "focus")))
        if diem[tot] >= 2: return tot
    so_tu = len(txt.split())
    if so_tu > 0 and dai_noi and float(dai_noi) > 0.5:
        wps = so_tu / float(dai_noi)
        if wps >= 3.6: return "vui"
        if wps <= 2.2: return "am"
    if diem: return max(diem, key=lambda k: diem[k])
    return "focus" if so_tu > 0 else "am"


def lay_nhac(mood, dai, hat):
    """Đường dẫn file nhạc và tên bài. mood là tên không khí hoặc file nhạc của người dùng."""
    if Path(str(mood)).suffix:
        f = Path(str(mood)).expanduser()
        if f.is_file(): return f, f.stem
        print("Không thấy file nhạc:", f)
    sys.path.insert(0, str(nen.GOI / "may" / "edit" / "scripts"))
    try:
        import readonly_media_bank as kn
        r = kn.select_and_fetch_music(mood=str(mood), min_duration_s=min(60, dai), seed_key=hat); f = Path(next(r[k] for k in ("cached_path", "path", "file") if r.get(k)))
        t = r.get("music_title") or r.get("title") or f.stem; return f, t if " " in t or len(t) < 25 else "nhạc trong danh mục"
    except Exception as e: print("Không lấy được nhạc:", e); return None, ""


def phach(f):
    """(giây của phách đầu, độ dài một phách) đo từ 60 giây nhạc."""
    d, _ = _bao(_tieng(f, dai=60)); d = np.clip(d, 0, None); d = d - d.mean()
    if len(d) < 800: return 0.0, .5
    N = 1 << int(np.ceil(np.log2(2 * len(d)))); F = np.fft.rfft(d, N); c = np.fft.irfft(F * np.conj(F), N)
    tre = np.arange(38, 101); diem = [(c[t] + .5 * c[2 * t] + .25 * c[4 * t]) * math.exp(-.5 * (math.log2(t / 55) / .6) ** 2) for t in tre]
    p0 = tre[int(np.argmax(diem))]; tot = (-1e9, 0.0, p0 / 100)
    for p in np.arange(p0 - .6, p0 + .61, .05):      # dò mịn để không trôi phách sau nhiều nhát cắt
        for o in np.arange(0, p, 1.0):
            i = np.round(np.arange(o, len(d) - 2, p)).astype(int); v = float((d[i] + .6 * d[np.minimum(i + 1, len(d) - 1)]).mean())
            if v > tot[0]: tot = (v, o / 100, p / 100)
    return tot[1], tot[2]


def theo_nhac(nguon, ten, mood="vui", khung="9:16", dai=25):
    """Dựng không lời: mỗi clip (hoặc mỗi cảnh trong một file nhiều cảnh) lấy các đoạn nét nhất, nhát cắt rơi đúng phách nhạc."""
    tep = [(f, t) for f in nen.tim_video(nguon) if (t := nen.xem(f)) and t["dai"] > 1.2]
    if not tep: raise SystemExit("Không thấy video nào trong chỗ vừa đưa.")
    tep.sort(key=lambda x: x[1]["luc"]); nhac, tn = lay_nhac(mood, dai, ten); o, p = phach(nhac) if nhac else (0.0, .5)
    b = max(1, round(1.7 / p)) * p; can = max(3, round(dai / b)); moi = math.ceil(can / len(tep)) + 1
    print(f"{len(tep)} clip, nhạc {tn or 'không có'}, {60 / p:.0f} phách/phút, mỗi cảnh {b:.2f} giây", flush=True)

    diem_hd = {}   # (mã cảnh, giây vào) -> (điểm hành động, tỉ lệ đứng im)

    def _lay_tu_file(idx_ft):
        idx, (f, t) = idx_ft; ma = f"c{idx + 1:02d}"
        with ThreadPoolExecutor(2) as ex_d:
            fut_d = ex_d.submit(kho.do_dong, str(f), t)
            fut_w = ex_d.submit(kho.khoang_on_dinh, str(f), t)
            cs = kho.tach_canh(str(f), t, ma)
            try: dd = fut_d.result()
            except Exception: dd = None
            try: wins = fut_w.result()
            except Exception: wins = []
        ng_min = max(.75, min(b * .55, 1.15))
        khung_sach = []   # [(tu_s, den_s, ma_h, net_s, tran_w)] — mỗi khoảng máy yên tối đa 1 nhát cắt
        da_ma = set()
        for w in wins:
            sc_tot = max(cs, key=lambda sc: min(sc["den"], w["den"]) - max(sc["tu"], w["tu"])) if cs else None
            if sc_tot is not None:
                a_s, b_s = max(sc_tot["tu"], w["tu"]), min(sc_tot["den"], w["den"])
                net_s = sc_tot.get("net", 100.0)
                m_h = sc_tot["id"] if (len(cs) >= 2 and sc_tot["id"] not in da_ma) else (ma if len(wins) == 1 and len(cs) < 2 else f"{ma}@{a_s:.2f}")
            else:
                a_s, b_s, net_s, m_h = w["tu"], w["den"], 100.0, (ma if len(wins) == 1 else f"{ma}@{w['tu']:.2f}")
            if b_s - a_s >= ng_min:
                da_ma.add(m_h); khung_sach.append((a_s, b_s, m_h, net_s, w["den"]))
        if not khung_sach and len(cs) >= 2:
            for sc in cs:
                L_sc = sc["den"] - sc["tu"]
                le_d = (.4 if L_sc >= 4.0 else .08 * L_sc) if sc["tu"] > .05 else 0.0
                le_c = (.8 if L_sc >= 4.0 else .08 * L_sc) if sc["den"] < t["dai"] - .05 else 0.0
                a_s, b_s = sc["tu"] + le_d, sc["den"] - le_c
                if b_s - a_s >= max(.65, min(b * .55, 1.15)):
                    khung_sach.append((a_s, b_s, sc["id"], sc.get("net", 100.0), b_s))
        if khung_sach and (len(khung_sach) >= 2 or len(tep) >= 2):
            try:
                if not dd: raise ValueError("không có số đo chuyển động")
                fd, e = dd; vong1 = []
                for a_s, b_s, m_h, net_s, tran_w in khung_sach:
                    L = min(b, max(.4, b_s - a_s - .02))
                    g, hd, im = kho.chon_hanh_dong(e, fd, a_s, b_s, L)
                    g = min(max(a_s, g), max(a_s, tran_w - L))
                    vong1.append([g, m_h, L, hd, net_s, im, tran_w])
                mh = max(z[3] for z in vong1) or 1.0; mn = max(z[4] for z in vong1) or 1.0
                for z in vong1: z.append(z[3] / mh + .3 * z[4] / mn)
                uu = sorted(vong1, key=lambda z: -z[7])[:moi]
                for z in uu: diem_hd[(z[1], round(z[0], 2))] = (z[3], z[5])
                return cs, wins, [(idx, z[0], z[1], z[2], z[6]) for z in sorted(uu, key=lambda z: z[0])]
            except Exception as loi:
                print("Không chọn được theo hành động, chọn theo độ nét:", loi, flush=True)
            vong1 = [(a_s + min(.12, max(0.0, (b_s - a_s - b) * .2)), m_h, min(b, max(.4, b_s - a_s - .02)), net_s, tran_w)
                     for a_s, b_s, m_h, net_s, tran_w in khung_sach]
            uu = sorted(vong1, key=lambda z: -z[3])[:moi]
            return cs, wins, [(idx, g, m_h, d_h, tw) for g, m_h, d_h, _, tw in sorted(uu, key=lambda z: z[0])]
        if wins:
            a_s, b_s, m_h, _, tran_w = khung_sach[0] if khung_sach else (wins[0]["tu"], wins[0]["den"], ma, 100.0, wins[0]["den"])
            L = min(b, max(.4, b_s - a_s - .02)); g = a_s + max(0.0, (b_s - a_s - L) * .3)
            return cs, wins, [(idx, g, m_h, L, tran_w)]
        ds_d = kho.chon_doan(str(f), t, moi, b + .15)
        return cs, wins, [(idx, d[0], ma, b, min(float(t["dai"]) - .05, d[0] + 2 * b)) for d in ds_d]

    with ThreadPoolExecutor(2) as e: ket = list(e.map(_lay_tu_file, enumerate(tep)))
    canhs_all = [cs for cs, _, _ in ket]; wins_all = [ws for _, ws, _ in ket]; ds = [l for _, _, l in ket]
    if len(tep) <= can:
        chon = [d for l in ds for d in l[:math.ceil(can / len(tep))]]
    else:
        chon = [l[0] for l in ds if l][::max(1, len(tep) // can)]
    chon = sorted(chon, key=lambda z: (z[0], z[1]))[:can]
    gop = []
    for z in chon:
        tr = gop[-1] if gop else None
        if tr and "@" in str(z[2]) and tr[0] == z[0] and tr[2] == z[2]:
            gop[-1] = (tr[0], tr[1], tr[2], max(tr[3], min(2 * b, tr[4] - tr[1])), tr[4])
        else: gop.append(z)
    chon = gop
    if len(chon) < 2: raise SystemExit("Footage chưa đủ đoạn nét để dựng theo nhạc. Thêm clip hoặc dùng lệnh quet rồi dung.")
    q = dict(ten=ten, clip=[dict(id=f"c{i + 1:02d}", may_quay="", canh=canhs_all[i], on_dinh=wins_all[i], **t) for i, (_, t) in enumerate(tep)], nhom=[])
    ph = nen.lam_viec() / "Phien" / nen.ten_file(ten); ph.mkdir(parents=True, exist_ok=True); nen.ghi(ph / "quet.json", q)
    doan = []
    tich = 0.0
    for _, g, m_h, d_h, tran_w in chon:
        tu_r = round(g, 2)
        tran_dai = max(0.0, min(tran_w - g, tran_w - tu_r))
        buoc = min(max(1, round(min(2 * b, d_h) / p)) * p, tran_dai)
        so_khung = min(round((tich + buoc) * FPS) - round(tich * FPS), int(math.floor(tran_dai * FPS + 1e-6)))
        if so_khung >= round(.4 * FPS):
            dai_r = so_khung / FPS
            doan.append(dict(hinh=m_h, tu=tu_r, dai=dai_r)); tich += dai_r
            if (m_h, tu_r) in diem_hd:
                hd, im = diem_hd[(m_h, tu_r)]; print(f"  {m_h}  vào {g:.2f}s  hành động {hd:.1f}  đứng im {im:.0%}", flush=True)
    if not doan: raise SystemExit("Footage chưa đủ đoạn ổn định để dựng theo nhạc.")
    kh = dict(ten=ten, phien=str(ph), khung=khung, nhac=str(nhac) if nhac else "khong", ten_nhac=tn, nhac_tu=round(o, 3), phu_de=False, doan=doan)
    return dung(kh)


def uu_tien(k, theo, n, tam, s):
    """Góc có mặt rõ được dùng nhiều gấp đôi góc không thấy mặt."""
    if "uu" not in n: n["uu"] = {}
    if k not in n["uu"]:
        c = theo[k]; cao = int(round(480 * c["h"] / c["w"] / 2)) * 2; m = 0
        for p in (.2, .5, .8):
            a = nen.khung(c["file"], c["dai"] * p, 480, cao)
            if a is not None:
                d = nen.do_mat(a); m = max(m, d[0][3] if d else 0)
        n["uu"][k] = 1.0 + (1.0 if m > .06 else 0) + (.4 if .1 < m < .5 else 0)
    return n["uu"][k]


def _chu(kh, chu, W, H, tong):
    """Vẽ tiêu đề + phụ đề thành dòng khung RGBA 15 hình/giây."""
    from PIL import Image, ImageDraw
    nfc = lambda x: unicodedata.normalize("NFC", str(x or ""))
    chu = [(nfc(c), a, b, d) for c, a, b, d in chu]
    doc_ = H > W; co = int(W * (.058 if doc_ else .031)); f = nen.font(co)
    th = int(H * (.2 if doc_ else .26)); ty = int(H * (.1 if doc_ else .05)); pdh = int(co * 3.2); pdy = int(H * (.70 if doc_ else .80)); pdh -= pdh % 2; th -= th % 2
    kh_pd = kh.get("phu_de", True); nhan = {re.sub(r"\W", "", w.lower()) for t in kh.get("nhan_manh", []) for w in nfc(t).split()}
    mau_nhan = kh.get("mau_nhan", "#FFD84A"); cum = []
    if kh_pd:
        for c, a, b, d in chu:
            o = cum[-1] if cum else None
            if o and o["d"] == d and a - o["b"] < .5 and len(" ".join(o["c"])) + len(c) < (24 if doc_ else 40) and not re.search(r"[.?!,…]$", o["c"][-1]): o["c"].append(c); o["b"] = b
            else: cum.append(dict(c=[c], a=a, b=b, d=d))
        for x, y in zip(cum, cum[1:]): x["b"] = min(max(x["b"] + .25, x["a"] + .5), y["a"])
        for x in cum: x["c"] = [w.rstrip(".,…") if i == len(x["c"]) - 1 else w for i, w in enumerate(x["c"])]
        if cum: cum[-1]["b"] += .3
    vien = max(3, co // 11)

    def ve_pd(ws):
        im = Image.new("RGBA", (W, pdh)); d = ImageDraw.Draw(im); kc = d.textlength(" ", f); do = [d.textlength(w, f) for w in ws]
        dong, r = [[]], 0
        for i, w in enumerate(do):
            if dong[-1] and r + w > W * .86: dong.append([]); r = 0
            dong[-1].append(i); r += w + kc
        y = 8
        for g in dong[:2]:
            x = (W - sum(do[i] for i in g) - kc * (len(g) - 1)) / 2
            for i in g:
                m = mau_nhan if re.sub(r"\W", "", ws[i].lower()) in nhan else "white"
                d.text((x, y), ws[i], font=f, fill=m, stroke_width=vien, stroke_fill=(0, 0, 0, 215)); x += do[i] + kc
            y += int(co * 1.32)
        return im
    def the(chu_, nen_, mau_chu, mau_vach):
        """Một thẻ chữ giữa dải trên: hộp bo góc, vạch màu bên trái, tự thu cỡ cho vừa."""
        im = Image.new("RGBA", (W, th)); chu_ = nfc(chu_).strip()
        if not chu_: return im
        d = ImageDraw.Draw(im); c2 = int(co * 1.18)
        while True:
            f2 = nen.font(c2); dg = [""]
            for w in chu_.split():
                if d.textlength((dg[-1] + " " + w).strip(), f2) > W * .80 and dg[-1]: dg.append(w)
                else: dg[-1] = (dg[-1] + " " + w).strip()
            if len(dg) * c2 * 1.62 + 12 < th or c2 < 24: break
            c2 -= 4
        if len(dg) > 1:  # chia đều các dòng, không để một chữ lẻ rơi xuống dòng dưới
            gh = max(d.textlength(chu_, f2) / len(dg) * 1.08, max(d.textlength(w, f2) for w in chu_.split()))
            while True:
                dg2 = [""]
                for w in chu_.split():
                    if d.textlength((dg2[-1] + " " + w).strip(), f2) > gh and dg2[-1]: dg2.append(w)
                    else: dg2[-1] = (dg2[-1] + " " + w).strip()
                if len(dg2) <= len(dg): dg = dg2; break
                gh *= 1.06
        y = 6
        for l in dg:
            w = d.textlength(l, f2); x = (W - w) / 2; cao = int(c2 * 1.55)
            d.rounded_rectangle((x - 24, y, x + w + 24, y + cao), 12, fill=nen_)
            d.rounded_rectangle((x - 24, y, x - 14, y + cao), 4, fill=mau_vach)
            d.text((x + 4, y + cao / 2), l, font=f2, fill=mau_chu, anchor="lm"); y += cao + int(c2 * .14)
        return im

    def bay(im, p, len_=True):
        """p 0→1: thẻ trượt từ trên xuống + hiện dần (ease-out)."""
        p = max(0., min(1., p)); e = 1 - (1 - p) ** 3
        if e >= .999: return im.tobytes()
        o = Image.new("RGBA", (W, th)); a = im.copy(); a.putalpha(a.getchannel("A").point(lambda v: int(v * e)))
        o.paste(a, (0, int(-th * .35 * (1 - e)) if len_ else 0), a); return o.tobytes()

    td = nfc(kh.get("tieu_de")).strip(); anh_td = the(td, (255, 255, 255, 242), "#141414", mau_nhan)
    kt = nfc(kh.get("ket_thuc")).strip(); anh_kt = the(kt, (20, 20, 20, 228), "white", mau_nhan)
    tat = b"\0" * (W * th * 4); trong = b"\0" * (W * pdh * 4); luc_td = float(kh.get("tieu_de_giay", 3.2)) if td else 0
    dai = tong / FPS; luc_kt = max(luc_td + .5, dai - float(kh.get("ket_thuc_giay", 2.6))) if kt else dai + 1
    vao, ra_ = .35, .3
    td_k = {n: bay(anh_td, n / 15 / vao) for n in range(int(vao * 15) + 1)}
    td_r = {n: bay(anh_td, n / 15 / ra_, False) for n in range(int(ra_ * 15) + 1)}
    kt_k = {n: bay(anh_kt, n / 15 / vao) for n in range(int(vao * 15) + 1)}
    td_b, kt_b = anh_td.tobytes(), anh_kt.tobytes()

    def tren(t):
        if t < luc_td:
            n = int(t * 15); con = int((luc_td - t) * 15)
            return td_k[n] if n in td_k else td_r[con] if con in td_r else td_b
        if t >= luc_kt:
            n = int((t - luc_kt) * 15); return kt_k.get(n, kt_b)
        return tat

    def chay_():
        i, cu, b = 0, None, trong
        for k in range(int(math.ceil(tong / FPS * 15)) + 1):
            t = k / 15
            while i < len(cum) and t >= cum[i]["b"]: i += 1
            j = i if i < len(cum) and cum[i]["a"] <= t + .03 else None
            if j != cu: b = ve_pd(cum[j]["c"]).tobytes() if j is not None else trong; cu = j
            yield tren(t) + b
    return chay_(), ((ty, th), pdy, pdh), cum


def kiem(f, mong=None, nhac=""):
    t = nen.xem(f); loi = []
    if not t: raise RuntimeError("Video ra bị hỏng.")
    if mong and abs(t["dai"] - mong) > .35: loi.append(f"dài {t['dai']}s, đáng ra {mong:.1f}s")
    r = chay([FF, "-hide_banner", "-i", f, "-vf", "fps=8,blackdetect=d=0.4:pix_th=0.06", "-af", "ebur128", "-f", "null", "-"], kiem=False).stderr.decode("utf-8", "replace")
    if "black_start" in r: loi.append("có đoạn hình đen: " + ", ".join(re.findall(r"black_start:([\d.]+)", r)[:4]))
    lu = re.findall(r"I:\s+(-?[\d.]+) LUFS", r); lu = float(lu[-1]) if lu else None
    if lu is not None and not -20 < lu < -12: loi.append(f"tiếng {lu} LUFS, ngoài khoảng -20 đến -12")
    cao = int(round(300 * t["h"] / t["w"] / 2)) * 2; n = 12
    with ThreadPoolExecutor(4) as e: ks = list(e.map(lambda i: nen.khung(f, t["dai"] * (i + .5) / n, 300, cao), range(n)))
    l = nen.luoi_anh([(f"{t['dai'] * (i + .5) / n:.1f}s", [k]) for i, k in enumerate(ks)], Path(f).with_suffix(".xem.jpg"), 6, 300)
    print(f"VIDEO: {f}\n{t['w']}x{t['h']}, {t['dai']:.1f} giây, {Path(f).stat().st_size / 1e6:.0f} MB, tiếng {lu} LUFS" + (f", nhạc: {nhac}" if nhac else ""))
    print("KIỂM MÁY: " + ("ĐẠT" if not loi else "CẦN SỬA: " + "; ".join(loi))); print("Lưới ảnh để soi bằng mắt:", l)
    return not loi
