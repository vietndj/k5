# -*- coding: utf-8 -*-
"""Thử cả dây chuyền bằng clip giả: nhập kho, khớp hai máy quay, bóc lời, dựng. Chạy bằng Python của bộ cài."""
import atexit, json, math, os, shutil, subprocess, sys, tempfile, wave
for _k_env in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_k_env, "1")
from pathlib import Path
import numpy as np
_GOI_GOC = Path(__file__).resolve().parents[1]
if "K5_STUDIO_HOME" in os.environ:
    _K5H = Path(os.environ["K5_STUDIO_HOME"]).resolve()
else:
    _K5H = Path(tempfile.mkdtemp(prefix="k5_thu_home_")).resolve()
    atexit.register(shutil.rmtree, _K5H, True)
    _goc_cai = Path.home() / ".k5_studio"
    for _ten, _phu in (("bin", None), ("bo_nghe", Path.home() / ".cache" / "huggingface" / "hub")):
        _nguon = _goc_cai / _ten if (_goc_cai / _ten).exists() else _phu
        if _nguon is not None and _nguon.exists() and not (_K5H / _ten).exists():
            try: (_K5H / _ten).symlink_to(_nguon, target_is_directory=True)
            except OSError:
                if os.name == "nt": subprocess.run(["cmd", "/c", "mklink", "/J", str(_K5H / _ten), str(_nguon)], capture_output=True)
                elif _nguon == _goc_cai / _ten: shutil.copytree(_nguon, _K5H / _ten)
    try: (_K5H / "goi").symlink_to(_GOI_GOC, target_is_directory=True)
    except OSError: pass
    os.environ["K5_STUDIO_HOME"] = str(_K5H)
os.environ["K5_CAPCUT_DIR"] = str(_K5H / "khong_co_capcut")   # không bao giờ ghi vào CapCut thật của máy chạy thử
_CI = any(os.environ.get(k) for k in ("CI", "GITHUB_ACTIONS", "TF_BUILD"))
assert _CI or _K5H != (Path.home() / ".k5_studio").resolve(), "K5_STUDIO_HOME phải trỏ vào thư mục tạm khi chạy thử"
if "K5_LAM_VIEC" not in os.environ:
    _lv = _K5H / "lam_viec_thu"
    assert _lv != (Path.home() / "K5_Studio").resolve()
    if _lv.exists(): shutil.rmtree(_lv)
    os.environ["K5_LAM_VIEC"] = str(_lv)
_duong_may = _K5H / "goi" / "may"
sys.path.insert(0, str(_duong_may if _duong_may.is_dir() else (_GOI_GOC / "may")))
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
# Ca thử tách cảnh one-shot (>= 5 cảnh mốc biết trước) và ca một góc liền không được tách
O = nen.lam_viec() / "Thu_OneShot"; O.mkdir(parents=True, exist_ok=True)
mau_cs = [
    (1.87, "testsrc2=s=540x960:r=30"),
    (2.43, "mandelbrot=s=540x960:r=30"),
    (1.77, "color=c=navy:s=540x960:r=30,drawbox=x=60:y=180:w=420:h=540:c=gold:t=fill"),
    (2.53, "life=s=540x960:r=30:ratio=0.4:seed=7"),
    (1.93, "color=c=#2a1810:s=540x960:r=30,drawgrid=w=60:h=60:t=4:c=white"),
    (2.27, "cellauto=s=540x960:r=30:seed=11"),
]
ds_p = []
for idx, (du, sr) in enumerate(mau_cs):
    nf = round(du * 30); p_i = O / f"p{idx}.mp4"
    nen.chay([nen.FF, "-y", "-v", "error", "-f", "lavfi", "-i", sr, "-frames:v", nf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p_i])
    ds_p.append((p_i, nf / 30.0))
(O / "ds.txt").write_text("".join(f"file '{p_i.name}'\n" for p_i, _ in ds_p), encoding="ascii")
oneshot = O / "oneshot_6canh.mp4"
nen.chay([nen.FF, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "ds.txt", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", oneshot], cwd=O)
for p_i, _ in ds_p: p_i.unlink()
(O / "ds.txt").unlink()
moc_that = [round(float(x), 3) for x in np.cumsum([d for _, d in ds_p])[:-1]]
cs_tim = kho.tach_canh(oneshot, ma="c01")
moc_tim = [x["tu"] for x in cs_tim[1:]]
sai_so = [round(abs(a - b), 3) for a, b in zip(moc_that, moc_tim)]
print(f"One-shot {len(cs_tim)} cảnh | mốc thật: {moc_that} | mốc tìm được: {moc_tim} | sai số: {sai_so}s")
assert len(moc_tim) == len(moc_that) and max(sai_so) <= 0.15, f"Sai mốc one-shot: {moc_that} vs {moc_tim}"

mot_goc = O / "mot_goc.mp4"
nen.chay([nen.FF, "-y", "-v", "error", "-f", "lavfi",
          "-i", "color=c=#d8d2c5:s=540x960:r=30:d=8,drawgrid=w=120:h=120:t=2:c=#b0a898,"
                "drawbox=x='160+40*sin(3*t)':y='300+30*cos(4*t)':w=220:h=320:c=#334455:t=fill,"
                "drawbox=x='190+60*sin(7*t)':y='520+45*sin(5*t)':w=140:h=90:c=#dca888:t=fill",
          "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", mot_goc])
cs_1goc = kho.tach_canh(mot_goc, ma="c02")
print(f"Ca một góc liền: {len(cs_1goc)} cảnh ({cs_1goc})")
assert len(cs_1goc) == 1, f"Tách nhầm file một góc: {cs_1goc}"

nguoi_qua = O / "nguoi_qua.mp4"
nen.chay([nen.FF, "-y", "-v", "error", "-f", "lavfi",
          "-i", "color=c=#cfc8b8:s=540x960:r=30:d=9,drawgrid=w=48:h=48:t=2:c=#7a7264,"
                "drawbox=x=40:y=80:w=160:h=220:c=#485868:t=fill,drawbox=x=330:y=110:w=170:h=260:c=#685448:t=fill,"
                "drawbox=x='-420+260*t':y=160:w=380:h=760:c=#1f2428:t=fill",
          "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", nguoi_qua])
cs_nq = kho.tach_canh(nguoi_qua, ma="c03")
print(f"Ca người đi qua khung cố định: {len(cs_nq)} cảnh ({cs_nq})")
assert len(cs_nq) == 1, f"Tách nhầm khi có người đi qua khung: {cs_nq}"
ph_os = dung.quet([str(oneshot)], "thu-oneshot", khong_loi=True)
q_os = nen.doc(ph_os / "quet.json")
assert len(q_os["clip"][0]["canh"]) == 6 and (ph_os / "luoi_01.jpg").is_file()
ra_os = dung.theo_nhac([str(oneshot)], "thu-nhac-oneshot", "vui", "9:16", 9)
kh_os = nen.doc(nen.lam_viec() / "Phien" / f"ke_hoach_{ra_os.stem}.json")
assert len({d["hinh"] for d in kh_os["doan"]}) >= 3, f"theo_nhac one-shot chưa lấy từ nhiều cảnh: {kh_os['doan']}"

# Ca giả lập: cảnh tĩnh A (6s) -> máy bị bê vung đi (1.5s) -> cảnh tĩnh B (6s)
mau_bm = [
    (6.0, "color=c=#dcd4c6:s=540x960:r=30,drawgrid=w=60:h=60:t=3:c=#8c8272,drawbox=x=50:y=140:w=160:h=220:c=#384c5e:t=fill,"
          "drawbox=x=320:y=200:w=150:h=180:c=#6e5244:t=fill,drawbox=x='210+22*sin(6*t)':y='520+16*cos(5*t)':w=90:h=70:c=#c8926e:t=fill"),
    (1.5, "color=c=#7a7062:s=1400x1200:r=30,drawgrid=w=70:h=70:t=5:c=#e8dfc8,drawbox=x=180:y=220:w=260:h=360:c=#26384a:t=fill,"
          "drawbox=x=640:y=300:w=280:h=340:c=#8a4b38:t=fill,drawbox=x=1020:y=180:w=240:h=400:c=#3e5c48:t=fill,crop=540:960:x='40+520*t':y='80+70*sin(7*t)'"),
    (6.0, "color=c=#28323c:s=540x960:r=30,drawgrid=w=72:h=72:t=3:c=#566472,drawbox=x=70:y=600:w=180:h=220:c=#d4a258:t=fill,"
          "drawbox=x=300:y=150:w=170:h=240:c=#8c584c:t=fill,drawbox=x='190+24*cos(5*t)':y='400+18*sin(6*t)':w=100:h=76:c=#e0b088:t=fill"),
]
ds_bm_p = []
for idx, (du, sr) in enumerate(mau_bm):
    nf = round(du * 30); p_i = O / f"bm{idx}.mp4"
    nen.chay([nen.FF, "-y", "-v", "error", "-f", "lavfi", "-i", sr, "-frames:v", nf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p_i])
    ds_bm_p.append(p_i)
(O / "ds_bm.txt").write_text("".join(f"file '{p_i.name}'\n" for p_i in ds_bm_p), encoding="ascii")
be_may = O / "be_may.mp4"
nen.chay([nen.FF, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "ds_bm.txt", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", be_may], cwd=O)
for p_i in ds_bm_p: p_i.unlink()
(O / "ds_bm.txt").unlink()
ws_bm = kho.khoang_on_dinh(be_may)
print("Khoảng máy yên be_may:", ws_bm)
assert len(ws_bm) == 2 and ws_bm[0]["den"] <= 4.55 and ws_bm[1]["tu"] >= 8.05, f"Chưa trừ đủ lề trước/sau bê máy: {ws_bm}"
assert kho.kiem_on_dinh(be_may, 1.0, 3.0) is None and kho.kiem_on_dinh(be_may, 5.2, 6.8) is not None
ra_bm = dung.theo_nhac([str(be_may)], "thu-be-may", "vui", "9:16", 6)
kh_bm = nen.doc(nen.lam_viec() / "Phien" / f"ke_hoach_{ra_bm.stem}.json")
ds_bm = kh_bm["doan"]
assert len(ds_bm) == 2, f"Mỗi khoảng máy yên chỉ lấy tối đa 1 nhát: {ds_bm}"
assert all(d["tu"] + d["dai"] <= 4.55 or d["tu"] >= 8.05 for d in ds_bm), f"Lọt đoạn đặt/bê máy [4.5..8.1]: {ds_bm}"
assert ds_bm[0]["tu"] < 4.55 and ds_bm[1]["tu"] >= 8.05, f"Sai thứ tự thời gian A -> B: {ds_bm}"

assert len(kho.so()["canh"]) == 0
moi = kho.nhap([str(T / "may-b_01.mp4")]); assert moi, "nhập kho không ra cảnh nào"
kho.gan_nhan({moi[0]["id"]: dict(mo_ta="hoa văn thử", loai="thử", hop_cau=["câu thử"])})
ph = dung.quet([str(T)], "thu-may"); q = nen.doc(ph / "quet.json"); n = q["nhom"][0]
assert len(n["clip"]) == 2 and abs(max(n["clip"].values()) - 3.2) < .06, n["clip"]
print("Khớp hai máy:", n["clip"], "| số chữ nghe được:", len(n["chu"]))
if loi: assert len(n["chu"]) > 5, "không bóc được lời"
else:
    am(T.parent / "t.wav", goc); print("Bộ nghe chạy:", len(nen.boc_loi(T.parent / "t.wav", "base")), "chữ"); (T.parent / "t.wav").unlink()
    n["chu"] = [["Giữ", 4.2, 4.6], ["chữ", 4.6, 5.0], ["hoa", 5.0, 5.4], ["dấu", 5.4, 5.8], ["chồng:", 5.8, 6.3], ["Ữ", 6.3, 6.7], ["Ặ", 6.7, 7.1], ["Ể", 7.1, 7.5], ["Ỗ", 7.5, 8.0]]
    nen.ghi(ph / "quet.json", q)
_cc = _K5H / "Nguyễn Thử" / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"; _cc.mkdir(parents=True, exist_ok=True)
nen.ghi(_cc / "root_meta_info.json", {"all_draft_store": [], "draft_ids": 0, "root_path": str(_cc)})
os.environ["K5_CAPCUT_DIR"] = str(_cc)
kh_thu = dict(ten="Thử tiếng Việt", phien="thu-may", tieu_de="Thử chữ có dấu: Ữ Ặ Ể Ỗ Đ", ket_thuc="Theo dõi để xem phần tiếp", nhac="chill", nhan_manh=["Ữ", "Ặ"], doan=[
    dict(nhom=n["id"], tu=4, den=12, canh_tram=[dict(id=moi[0]["id"], tai=8.5, dai=2)]), dict(hinh="c01", tu=2, dai=2)])
ra = dung.dung(kh_thu)
assert ra.is_file()
# Timeline phẳng + dự án CapCut tự tạo cuối lần dựng
import capcut, contextlib, io, time as _t
tl = nen.doc(ra.with_suffix(".timeline.json")); assert tl["hinh"] and all(Path(h["file"]).is_file() for h in tl["hinh"]), "timeline thiếu hình"
assert tl["phu_de"] and tl["tieu_de"] and tl["ket_thuc"] and Path(tl["noi_tron"]).is_file(), f"timeline thiếu phần: {list(tl)}"
du_an = [d for d in _cc.iterdir() if d.is_dir()]; assert len(du_an) == 1, f"CapCut: cần đúng 1 dự án, thấy {du_an}"
for f in ("draft_info.json", "draft_info.json.bak", "template-2.tmp", "draft_meta_info.json", "Timelines/project.json"): json.loads((du_an[0] / f).read_text(encoding="utf-8"))
_di = nen.doc(du_an[0] / "draft_info.json"); _loai = [t["type"] for t in _di["tracks"]]
assert "video" in _loai and "text" in _loai and "audio" in _loai, _loai
_loi = capcut.kiem(du_an[0]); assert not _loi, f"Dự án CapCut lỗi: {_loi}"
assert nen.doc(_cc / "root_meta_info.json")["all_draft_store"][0]["draft_name"] == du_an[0].name
_r2 = capcut.tao_du_an(ra); assert _r2["ten"] != du_an[0].name, "tên dự án trùng"
os.environ["K5_CAPCUT_DIR"] = str(_K5H / "khong_co_capcut"); assert capcut.tim_thu_muc() is None
_o = io.StringIO()
with contextlib.redirect_stdout(_o): dung.tu_capcut(ra); _ma = capcut.main(str(ra))
assert "chưa có CapCut" in _o.getvalue() and _ma == 1, _o.getvalue()
print("CapCut: ĐẠT", du_an[0].name, "| ", len(_di["tracks"]), "track")
# Cache theo khúc: dựng lại sau khi đổi 1 đoạn chỉ dựng khúc đổi
kh_thu["doan"][1]["dai"] = 2.5; _t0 = _t.time(); _o = io.StringIO()
with contextlib.redirect_stdout(_o): ra2 = dung.dung(kh_thu)
_dong = [l for l in _o.getvalue().splitlines() if l.startswith("[CACHE]")]; print(_dong, f"{_t.time() - _t0:.1f}s")
_x, _y = map(int, _dong[0].split()[3].split("/")); assert _y - _x == 1 and _x >= 1, _dong
assert ra2.is_file(); dung.theo_nhac([str(T)], "thu-nhac", "vui", "1:1", 8); kho.tinh_trang()
_cn = subprocess.run([sys.executable, str(_GOI_GOC / "thu" / "thu_cap_nhat.py")]); assert _cn.returncode == 0, "thử tự cập nhật hỏng"
print("THỬ MÁY: ĐẠT")
