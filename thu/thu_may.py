# -*- coding: utf-8 -*-
"""Thử cả dây chuyền bằng clip giả: nhập kho, khớp hai máy quay, bóc lời, dựng. Chạy bằng Python của bộ cài."""
import json, math, os, subprocess, sys, wave
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(os.environ["K5_STUDIO_HOME"]) / "goi" / "may"))
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
import nen, kho, dung
T = nen.lam_viec() / "Thử máy"; T.mkdir(parents=True, exist_ok=True); r = np.random.default_rng(5)

def am(f, x):
    with wave.open(str(f), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes((np.clip(x, -1, 1) * 30000).astype("<i2").tobytes())
t = np.arange(16000 * 40) / 16000; bat = np.repeat(r.random(400) ** 3, 1600)
goc = bat * np.sin(2 * math.pi * 190 * t) * .6
loi = os.environ.get("K5_THU_LOI")          # file tiếng nói thật, nếu có
if loi:
    x = dung._tieng(loi).astype(np.float32) / 32768; goc = np.concatenate([x, np.zeros(16000 * 2)]); goc = np.tile(goc, 1 + 16000 * 25 // len(goc))[:16000 * 40]
L = len(goc) / 16000
for ten, mau, lech, dai in (("may-a_01.mp4", "testsrc2", 0, L - 1), ("may-b_01.mp4", "mandelbrot", 3.2, L - 8)):
    x = goc[int(lech * 16000):int((lech + dai) * 16000)]; am(T / "t.wav", x * .5 + r.normal(0, .004, len(x)))
    nen.chay([nen.FF, "-y", "-v", "error", "-f", "lavfi", "-i", f"{mau}=size=540x960:rate=30", "-i", T / "t.wav", "-t", dai, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", T / ten])
(T / "t.wav").unlink()
assert len(kho.so()["canh"]) == 0
moi = kho.nhap([str(T / "may-b_01.mp4")]); assert moi, "nhập kho không ra cảnh nào"
kho.gan_nhan({moi[0]["id"]: dict(mo_ta="hoa văn thử", loai="thử", hop_cau=["câu thử"])})
ph = dung.quet([str(T)], "thu-may"); q = nen.doc(ph / "quet.json"); n = q["nhom"][0]
assert len(n["clip"]) == 2 and abs(max(n["clip"].values()) - 3.2) < .06, n["clip"]
print("Khớp hai máy:", n["clip"], "| số chữ nghe được:", len(n["chu"]))
if loi: assert len(n["chu"]) > 5, "không bóc được lời"
else: am(T.parent / "t.wav", goc); print("Bộ nghe chạy:", len(nen.boc_loi(T.parent / "t.wav", "base")), "chữ"); (T.parent / "t.wav").unlink()
ra = dung.dung(dict(ten="Thử tiếng Việt", phien="thu-may", tieu_de="Thử chữ có dấu: Ữ Ặ Đ", ket_thuc="Theo dõi để xem phần tiếp", nhac="chill", doan=[
    dict(nhom=n["id"], tu=4, den=12, canh_tram=[dict(id=moi[0]["id"], tai=6, dai=2)]), dict(hinh="c01", tu=2, dai=2)]))
assert ra.is_file(); dung.theo_nhac([str(T)], "thu-nhac", "vui", "1:1", 8); kho.tinh_trang(); print("THỬ MÁY: ĐẠT")
