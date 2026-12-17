# -*- coding: utf-8 -*-
"""Bước cuối của bộ cài: ffmpeg riêng, lệnh tắt, kỹ năng Claude, tự kiểm. Chạy lại bao nhiêu lần cũng được."""
from __future__ import annotations
import os, shutil, subprocess, sys, sysconfig, tempfile, time, zipfile
from pathlib import Path

for s in (sys.stdout, sys.stderr):
    try: s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass
WIN = os.name == "nt"
K5 = Path(os.environ.get("K5_STUDIO_HOME") or Path.home() / ".k5_studio")
GOI = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "skills"
DUOI = ".exe" if WIN else ""


def dll_windows():
    """Máy Windows sạch thiếu msvcp140.dll thì thư viện nghe tiếng không chạy: nạp sẵn bản nằm trong Python riêng."""
    if not WIN: return
    sp = Path(sysconfig.get_paths()["purelib"])
    (sp / "k5_dll.py").write_text(
        "import os, sys, ctypes\n"
        "for g in (sys.prefix, os.path.join(sys.prefix, 'Scripts'), sys.base_prefix):\n"
        "    if os.path.isfile(os.path.join(g, 'msvcp140.dll')):\n"
        "        try:\n"
        "            os.add_dll_directory(g)\n"
        "            for n in ('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll', 'msvcp140_1.dll'):\n"
        "                p = os.path.join(g, n)\n"
        "                if os.path.isfile(p): ctypes.WinDLL(p)\n"
        "        except OSError: pass\n"
        "        break\n", encoding="ascii")
    (sp / "k5_dll.pth").write_text("import k5_dll\n", encoding="ascii")


def tai_tep(u, dich, lan=6):
    """Tải bằng curl có sẵn của máy: đứt thì nối tiếp, dưới 50 KB/giây suốt 20 giây thì nối lại."""
    c = shutil.which("curl")
    if not c: raise OSError("máy không có curl")
    for i in range(lan):
        r = subprocess.run([c, "-fsSL", "-C", "-", "--connect-timeout", "20", "--speed-limit", "50000", "--speed-time", "20", "-o", str(dich), u], capture_output=True, text=True, errors="replace")
        if zipfile.is_zipfile(dich): return
        if r.returncode in (0, 33, 36) or "416" in r.stderr: Path(dich).unlink(missing_ok=True)   # phần dở không dùng được: tải lại
        print(f"  Mạng chập chờn, tải tiếp lần {i + 2}...", flush=True); time.sleep(2)
    raise OSError("mạng quá chậm hoặc bị chặn")


def dat_ffmpeg():
    b = K5 / "bin"; b.mkdir(parents=True, exist_ok=True)
    def duoc(p): 
        try: return p.is_file() and subprocess.run([str(p), "-version"], capture_output=True).returncode == 0
        except OSError: return False
    if duoc(b / f"ffmpeg{DUOI}") and duoc(b / f"ffprobe{DUOI}"): return
    try:
        from static_ffmpeg import run
        z = K5 / "tai_ffmpeg.zip"; tai_tep(run.get_platform_http_zip(), z)
        with zipfile.ZipFile(z) as g:
            for m in g.namelist():
                if Path(m).name in (f"ffmpeg{DUOI}", f"ffprobe{DUOI}"):
                    with g.open(m) as v, open(b / Path(m).name, "wb") as r: shutil.copyfileobj(v, r)
        z.unlink()
        for t in ("ffmpeg", "ffprobe"): (b / f"{t}{DUOI}").chmod(0o755)
    except Exception as e:
        print("  Nguồn ffmpeg chính không tải được, dùng nguồn dự phòng:", str(e)[:120])
    if not duoc(b / f"ffmpeg{DUOI}"):
        import imageio_ffmpeg
        shutil.copy2(imageio_ffmpeg.get_ffmpeg_exe(), b / f"ffmpeg{DUOI}")
    for f in b.iterdir():
        if not WIN and f.is_file(): f.chmod(0o755)
    if not duoc(b / f"ffmpeg{DUOI}"): raise SystemExit("LỖI: chưa có ffmpeg chạy được. Chạy lại lệnh cài.")


def lenh_tat():
    if WIN:
        (K5 / "k5.cmd").write_text('@echo off\r\nset "PYTHONUTF8=1"\r\n"%~dp0venv\\Scripts\\python.exe" "%~dp0goi\\may\\k5.py" %*\r\n', encoding="ascii", newline="")
    f = K5 / "k5"   # Claude trên Windows dùng Git Bash nên vẫn cần bản này
    f.write_text('#!/bin/sh\nG="$(cd "$(dirname "$0")" && pwd)"\nP="$G/venv/bin/python"; [ -x "$P" ] || P="$G/venv/Scripts/python.exe"\n'
                 'PYTHONUTF8=1 exec "$P" "$G/goi/may/k5.py" "$@"\n', encoding="utf-8", newline="\n")
    f.chmod(0o755)


def ky_nang():
    """Chỉ ghi các thư mục k5-*. Kỹ năng khác của người dùng không bị đụng tới."""
    lenh = f'"{(K5 / "k5").as_posix()}"'; ten = []
    for d in sorted((GOI / "ky-nang").glob("k5-*")):
        dich = SKILL / d.name
        if dich.is_symlink(): dich.unlink()
        elif dich.exists(): shutil.rmtree(dich)
        shutil.copytree(d, dich)
        for f in dich.rglob("*.md"):
            t = f.read_text(encoding="utf-8").replace("{{K5}}", lenh).replace("{{GOI}}", GOI.as_posix())
            if WIN and f.name == "SKILL.md":
                t = t.rstrip() + f'\n\n## Máy Windows không có Bash\nChạy mọi lệnh ở trên bằng PowerShell, thay phần đầu thành: `& "{K5 / "k5.cmd"}" <lệnh>`\n'
            f.write_text(t, encoding="utf-8", newline="\n")
        ten.append(d.name)
    return ten


def kiem_tra():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    loi = []
    def thu(ten, f):
        try: print(f"  ĐẠT  {ten}" + (f": {r}" if (r := f()) else ""))
        except Exception as e: loi.append(ten); print(f"  HỎNG {ten}: {type(e).__name__}: {str(e)[:300]}")
    def video():
        import nen
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "thử có dấu.mp4"
            nen.chay([nen.FF, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=2", "-f", "lavfi", "-i", "sine=d=2", "-c:v", "libx264", "-c:a", "aac", f])
            x = nen.xem(f); assert x and abs(x["dai"] - 2) < .2 and nen.khung(f, 1, 320) is not None
            nen.do_mat(nen.khung(f, 1, 320))
        return "ghi, đọc và dò mặt được" + ("" if nen.FP else " (không có ffprobe, dùng đường dự phòng)")
    def nghe():
        import faster_whisper, ctranslate2; return f"faster-whisper {faster_whisper.__version__}"
    def tai():
        import yt_dlp; return f"yt-dlp {yt_dlp.version.__version__}"
    def chu():
        import nen; nen.font(40); nen.font(40, False); import scipy, yaml
    def thu_muc():
        import nen; return str(nen.lam_viec())
    def kn():
        t = [p.parent.name for p in SKILL.glob("k5-*/SKILL.md")]; assert t, "chưa có kỹ năng"; return ", ".join(sorted(t))
    for a in (("Dựng video", video), ("Nghe tiếng Việt", nghe), ("Tải từ link", tai), ("Chữ và thư viện", chu), ("Thư mục làm việc", thu_muc), ("Kỹ năng Claude", kn)): thu(*a)
    print("TỰ KIỂM: " + ("ĐẠT" if not loi else "CÒN HỎNG " + ", ".join(loi)))
    return 1 if loi else 0


def cap_nhat():
    u = "https://raw.githubusercontent.com/vietndj/k5/main/cai."
    l = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f"irm {u}ps1 | iex"] if WIN else ["bash", "-c", f"set -o pipefail; curl -fsSL {u}sh | bash"]
    return subprocess.run(l, env={**os.environ, "K5_CAP_NHAT": "1"}).returncode


def go_bo():
    import json
    for d in SKILL.glob("k5-*"):
        if (GOI / "ky-nang" / d.name).is_dir(): shutil.rmtree(d)
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import nen
    print("Đã gỡ kỹ năng K5 khỏi Claude. Video, kịch bản và kho cảnh trám vẫn nguyên ở:", nen.lam_viec())
    print("Phần máy còn nằm ở", K5, "- xoá thư mục này nếu muốn lấy lại dung lượng.")
    return 0


def _can_mo_ket_noi() -> bool:
    if any(os.environ.get(k, "").strip().lower() not in ("", "0", "false") for k in ("CI", "GITHUB_ACTIONS", "TF_BUILD")):
        return False
    import json
    try: cfg = json.loads((K5 / "config.json").read_text(encoding="utf-8-sig"))
    except Exception: cfg = {}
    da_noi = bool((cfg.get("bot_token") and cfg.get("owner_chat_id")) or os.environ.get("K5_BOT_TOKEN"))
    if da_noi: return False
    if os.environ.get("K5_CAP_NHAT") == "1" and (K5 / "config.json").is_file(): return False
    return True


def main():
    mo_kn = _can_mo_ket_noi()
    dll_windows(); print("  Đặt công cụ video...", flush=True); dat_ffmpeg(); lenh_tat(); ky_nang()
    if WIN: r = subprocess.run([sys.executable, str(Path(__file__).with_name("k5.py")), "kiem-tra"]).returncode   # tiến trình mới để nhận DLL
    else: r = kiem_tra()
    if r: return r
    k5_sh = (K5 / "k5").as_posix(); bd_md = (SKILL / "k5-bat-dau" / "SKILL.md").as_posix()
    tiep = (f'chạy "{k5_sh}" ket-noi ở nền ngay, rồi đọc {bd_md} và làm theo ngay trong cuộc trò chuyện này, không cần mở lại app.'
            if mo_kn else f"đọc {bd_md} rồi làm theo ngay trong cuộc trò chuyện này, không cần mở lại app.")
    print(f"\nCÀI XONG. Lệnh K5: {k5_sh}\nVIỆC TIẾP THEO CHO CLAUDE: {tiep}")
    return 0


if __name__ == "__main__": sys.exit(main())
