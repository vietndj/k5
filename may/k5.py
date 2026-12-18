# -*- coding: utf-8 -*-
"""K5: một cửa lệnh. Gõ `k5` không kèm gì để xem danh sách."""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
for s in (sys.stdout, sys.stderr):
    try: s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass


def con(tep, *a):
    import nen
    m = {**os.environ, "PYTHONUTF8": "1", "HOME": str(Path.home()), "K5_STUDIO_HOME": str(nen.K5), "K5_CORE_DIR": str(nen.GOI / "may" / "core"),
         "PATH": str(nen.K5 / "bin") + os.pathsep + os.environ.get("PATH", "")}
    return subprocess.run([sys.executable, str(nen.GOI / "may" / tep), *map(str, a)], env=m).returncode


def tu_cap_nhat():
    """Mỗi ngày một lần lặng lẽ lấy bản mới từ GitHub (xem cai.tu_dong). Lỗi gì cũng bỏ qua."""
    if len(sys.argv) > 1 and sys.argv[1] in ("cap-nhat", "go-bo", "-h", "--help"): return
    try: import cai; cai.tu_dong()
    except Exception: pass


def main():
    tu_cap_nhat()
    p = argparse.ArgumentParser(prog="k5"); s = p.add_subparsers(dest="l", metavar="lệnh")
    def c(t, h): return s.add_parser(t, help=h)
    c("kiem-tra", "tự kiểm máy")
    x = c("kho", "tình trạng kho cảnh trám"); x.add_argument("--liet-ke", action="store_true")
    x = c("nhap", "nhập kho từ file, thư mục, link"); x.add_argument("nguon", nargs="+"); x.add_argument("--toi-da-clip", type=int, default=30); x.add_argument("--moi-video", type=int); x.add_argument("--giu-mat", action="store_true"); x.add_argument("--trinh-duyet", choices=["chrome", "edge", "firefox", "safari"])
    x = c("gan-nhan", "gắn nhãn cảnh từ file json"); x.add_argument("file")
    x = c("tim", "tìm cảnh hợp câu nói"); x.add_argument("cau"); x.add_argument("-n", type=int, default=8); x.add_argument("--chieu", choices=["dọc", "ngang"]); x.add_argument("--cam-xuc")
    x = c("xem-kho", "mở trang xem kho"); x.add_argument("--khong-mo", action="store_true")
    x = c("quet", "đọc footage, khớp các máy, bóc lời"); x.add_argument("nguon", nargs="+"); x.add_argument("--ten"); x.add_argument("--bo-nghe", choices=["base", "small", "medium", "large-v3-turbo"]); x.add_argument("--khong-loi", action="store_true")
    x = c("dung", "dựng theo ke_hoach.json"); x.add_argument("ke_hoach"); x.add_argument("--nhap", action="store_true", help="bản xem nhanh")
    x = c("capcut", "tạo dự án CapCut từ video đã dựng"); x.add_argument("nguon", nargs="?", help="video, .timeline.json hoặc ke_hoach_*.json (bỏ trống: video mới nhất)"); x.add_argument("--ten")
    x = c("theo-nhac", "dựng không lời, cắt theo nhạc"); x.add_argument("nguon", nargs="+"); x.add_argument("--ten", default="theo-nhac"); x.add_argument("--mood", default="vui"); x.add_argument("--khung", default="9:16"); x.add_argument("--dai", type=float, default=25, help="giây")
    x = c("nhac", "gợi ý 8 bài nhạc hợp không khí"); x.add_argument("mo_ta", nargs="*", help="mô tả không khí"); x.add_argument("-n", type=int, default=8)
    x = c("ho-so", "xem hoặc sửa hồ sơ người dùng"); x.add_argument("cap", nargs="*", help="khoá=giá trị")
    x = c("mo", "mở file hoặc thư mục"); x.add_argument("duong", nargs="?")
    x = c("sao-luu", "chép kho và video xong lên Google Drive"); x.add_argument("--video", action="store_true")
    c("noi-telegram", "nối bot Telegram qua trang trên máy"); c("ket-noi", "trang hướng dẫn nối Telegram, Google Drive, GitHub"); c("cap-nhat", "lấy bản mới"); c("go-bo", "gỡ bộ công cụ, giữ video")
    for t, h in (("soat-loi", "soát từ sáo trong kịch bản"), ("soat-khung", "soát khung 8 khúc"), ("nen-ghi-am", "bóc file ghi âm"), ("kich-ban", "bộ kịch bản theo câu hỏi"), ("html", "xuất trang HTML"), ("gui", "gửi Drive/Telegram"), ("boi-canh", "soi bối cảnh từ video hoặc ảnh, chọn góc"), ("soat-9-canh", "soát bảng 9 cảnh quay")):
        x = c(t, h); x.add_argument("a", nargs=argparse.REMAINDER)
    bo = {"soat-loi": "kich_ban/scripts/verify_voice.py", "soat-khung": "kich_ban/scripts/soat_khung.py", "nen-ghi-am": "kich_ban/scripts/nen_bang_ghi_am.py",
          "kich-ban": "kich_ban/scripts/kich_ban_hoc_gu.py", "html": "html/scripts/xuat_html_pages.py", "gui": "gui/scripts/drive_tele_helper.py",
          "boi-canh": "quay9/boi_canh.py", "soat-9-canh": "quay9/soat_9canh.py"}
    if len(sys.argv) > 1 and sys.argv[1] in bo: return con(bo[sys.argv[1]], *sys.argv[2:])
    a = p.parse_args()
    if not a.l: p.print_help(); return 0
    import nen
    if a.l == "kiem-tra": import cai; return cai.kiem_tra()
    if a.l == "go-bo": import cai; return cai.go_bo()
    if a.l == "cap-nhat": import cai; return cai.cap_nhat()
    if a.l == "kho":
        import kho; return kho.liet_ke() if a.liet_ke else kho.tinh_trang()
    if a.l == "nhap": import kho; kho.nhap(a.nguon, a.toi_da_clip, a.moi_video, a.giu_mat, a.trinh_duyet); return 0
    if a.l == "gan-nhan": import kho; return kho.gan_nhan(nen.doc(a.file))
    if a.l == "tim": import kho; kho.tim(a.cau, a.n, a.chieu, a.cam_xuc); return 0
    if a.l == "xem-kho":
        import kho; f = kho.trang(); print(f); return 0 if a.khong_mo else mo(f)
    if a.l == "quet": import dung; dung.quet(a.nguon, a.ten, a.bo_nghe, a.khong_loi); return 0
    if a.l == "dung": import dung; dung.dung(a.ke_hoach, a.nhap); return 0
    if a.l == "capcut": import capcut; return capcut.main(a.nguon, a.ten)
    if a.l == "theo-nhac":
        import dung; dung.theo_nhac(a.nguon, a.ten, a.mood, a.khung, a.dai); return 0
    if a.l == "nhac":
        sys.path.insert(0, str(nen.GOI / "may" / "edit" / "scripts"))
        import readonly_media_bank as kn; kn.in_goi_y_nhac(" ".join(a.mo_ta), a.n); return 0
    if a.l == "ho-so":
        f = nen.K5 / "profile.json"; d = nen.doc(f)
        for x in a.cap:
            k, _, v = x.partition("="); d[k] = v
            if k == "name": d["student_name"] = v
            if k == "thu_muc_lam_viec": g = nen.cau_hinh(); g[k] = str(Path(v).expanduser()); nen.ghi(nen.K5 / "config.json", g)
            if k in ("tu_gui_telegram", "tu_capcut", "tu_cap_nhat"): g = nen.cau_hinh(); g[k] = v.strip().lower() not in ("0", "false", "tat", "tắt", "khong", "không"); nen.ghi(nen.K5 / "config.json", g)
        if a.cap: nen.ghi(f, d)
        print(json.dumps(d, ensure_ascii=False, indent=1) if d else "Chưa có hồ sơ."); print("Thư mục làm việc:", nen.lam_viec()); return 0
    if a.l == "mo": return mo(Path(a.duong).expanduser() if a.duong else nen.lam_viec())
    if a.l == "sao-luu": import noi; return noi.sao_luu(a.video)
    if a.l == "noi-telegram": import noi; return noi.telegram()
    if a.l == "ket-noi": import noi; return noi.telegram(day_du=True)


def mo(f):
    if os.name == "nt": os.startfile(str(f))
    else: subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(f)])
    return 0


if __name__ == "__main__":
    try: sys.exit(main() or 0)
    except KeyboardInterrupt: sys.exit(130)
    except RuntimeError as e: print("LỖI:", e); sys.exit(1)
