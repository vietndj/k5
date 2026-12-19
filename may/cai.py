# -*- coding: utf-8 -*-
"""Bước cuối của bộ cài: ffmpeg riêng, lệnh tắt, kỹ năng Claude, tự kiểm. Chạy lại bao nhiêu lần cũng được."""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, sys, sysconfig, tarfile, tempfile, time, zipfile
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


def _bam(b: bytes) -> str: return hashlib.sha256(b).hexdigest()


DA_BO = ("k5-quay-9-canh",)  # kỹ năng từng phát hành rồi bỏ


def ky_nang():
    """Chỉ ghi các thư mục k5-*. Kỹ năng khác của người dùng không bị đụng tới.
    Người dùng tự sửa file nào trong k5-* (khác cả bản máy cài lần trước lẫn bản mới) thì chép cả thư mục ra sao_luu_ky_nang trước khi thay."""
    lenh = f'"{(K5 / "k5").as_posix()}"'; ten = []
    so = K5 / "ky_nang_da_cai.json"
    try: da_cai = json.loads(so.read_text(encoding="utf-8"))
    except Exception: da_cai = {}
    moi_so = {}; luc = time.strftime("%Y%m%d-%H%M%S")
    for d in sorted((GOI / "ky-nang").glob("k5-*")):
        dich = SKILL / d.name; ban = {}
        for f in sorted(d.rglob("*")):
            if not f.is_file() or "__pycache__" in f.parts: continue
            b = f.read_bytes()
            if f.suffix == ".md":
                t = b.decode("utf-8").replace("{{K5}}", lenh).replace("{{GOI}}", GOI.as_posix())
                if WIN and f.name == "SKILL.md":
                    t = t.rstrip() + f'\n\n## Máy Windows không có Bash\nChạy mọi lệnh ở trên bằng PowerShell, thay phần đầu thành: `& "{K5 / "k5.cmd"}" <lệnh>`\n'
                b = t.replace("\r\n", "\n").encode("utf-8")
            ban[f.relative_to(d).as_posix()] = b
        if dich.is_dir() and not dich.is_symlink():
            cu = da_cai.get(d.name, {}); sua = []
            for f in dich.rglob("*"):
                if not f.is_file() or "__pycache__" in f.parts: continue
                r = f.relative_to(dich).as_posix(); h = _bam(f.read_bytes())
                if h != cu.get(r) and (r not in ban or h != _bam(ban[r])): sua.append(r)
            if sua:
                cat = K5 / "sao_luu_ky_nang" / luc / d.name
                shutil.copytree(dich, cat, dirs_exist_ok=True)
                print(f"  Kỹ năng {d.name} có chỗ bạn tự sửa ({', '.join(sua[:3])}): bản cũ cất ở {cat}")
        if dich.is_symlink(): dich.unlink()
        elif dich.exists(): shutil.rmtree(dich)
        for r, b in ban.items():
            f = dich / r; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)
        moi_so[d.name] = {r: _bam(b) for r, b in ban.items()}; ten.append(d.name)
    # Kỹ năng K5 đã bỏ khỏi gói: gỡ khỏi máy (chỗ người dùng tự sửa thì cất ra sao_luu_ky_nang trước)
    for ten_cu in sorted(set(da_cai) | set(DA_BO)):
        dich = SKILL / ten_cu
        if not ten_cu.startswith("k5-") or ten_cu in moi_so or not dich.exists(): continue
        if dich.is_symlink(): dich.unlink(); continue
        cu = da_cai.get(ten_cu, {})
        if any(f.is_file() and _bam(f.read_bytes()) != cu.get(f.relative_to(dich).as_posix()) for f in dich.rglob("*") if "__pycache__" not in f.parts):
            cat = K5 / "sao_luu_ky_nang" / luc / ten_cu; shutil.copytree(dich, cat, dirs_exist_ok=True)
            print(f"  Kỹ năng {ten_cu} đã bỏ khỏi gói, bản bạn tự sửa cất ở {cat}")
        shutil.rmtree(dich)
    try: so.parent.mkdir(parents=True, exist_ok=True); so.write_text(json.dumps(moi_so, indent=1), encoding="utf-8")
    except OSError: pass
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


# Tự cập nhật lặng lẽ: mỗi ngày một lần, lệnh k5 bất kỳ hỏi GitHub ở nền xem có bản mới không.
# Có thì tải sẵn vào goi_san_sang; lần chạy k5 kế tiếp đổi sang bản mới (vài phần giây) rồi đặt lại kỹ năng.
# Bản mới cần thêm thư viện thì không tự đổi, chỉ nhắc chạy `k5 cap-nhat`. Tắt: `k5 ho-so tu_cap_nhat=tat` hoặc K5_TU_CAP_NHAT=0.
API_SHA = "https://api.github.com/repos/vietndj/k5/commits/main"
TAI_SHA = "https://codeload.github.com/vietndj/k5/tar.gz/"
TT = K5 / "cap_nhat.json"; SAN = K5 / "goi_san_sang"; NGAY = 86400
KHONG = ("0", "false", "tat", "tắt", "khong", "không", "no", "off")


def _tt():
    try: return json.loads(TT.read_text(encoding="utf-8"))
    except Exception: return {}


def _ghi_tt(d):
    TT.parent.mkdir(parents=True, exist_ok=True); tam = TT.with_name(TT.name + ".tam")
    tam.write_text(json.dumps(d, indent=1), encoding="utf-8"); os.replace(tam, TT)


def _nhat_ky(s):
    try:
        with open(K5 / "cap_nhat.log", "a", encoding="utf-8") as f: f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + s + "\n")
    except OSError: pass


def tu_cap_nhat_tat() -> bool:
    if os.environ.get("K5_TU_CAP_NHAT", "").strip().lower() in KHONG: return True
    if any(os.environ.get(k, "").strip().lower() not in ("", "0", "false") for k in ("CI", "GITHUB_ACTIONS", "TF_BUILD")): return True
    if (K5 / "goi").is_symlink() or _tt().get("nguon_may"): return True   # máy làm gói, chạy thử: không đụng
    try: cfg = json.loads((K5 / "config.json").read_text(encoding="utf-8-sig"))
    except Exception: cfg = {}
    v = cfg.get("tu_cap_nhat", True)
    return v is False or str(v).strip().lower() in KHONG


def _curl(*a, cho=30):
    c = shutil.which("curl")
    if not c: raise OSError("máy không có curl")
    return subprocess.run([c, "-fsSL", "--connect-timeout", "15", "--max-time", str(cho), *a], capture_output=True, check=True,
                          creationflags=0x08000000 if WIN else 0).stdout


def sha_moi() -> str:
    s = _curl("-H", "Accept: application/vnd.github.sha", "-H", "User-Agent: k5", API_SHA, cho=20).decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", s): raise ValueError("GitHub trả lời lạ: " + s[:80])
    return s


def kiem_ban_moi() -> int:
    """Chạy ở nền: tải bản mới vào goi_san_sang, không đụng bản đang chạy."""
    tt = _tt(); tt["lan_kiem"] = time.time(); _ghi_tt(tt)
    try:
        s = sha_moi()
        if s == tt.get("sha"): return 0
        if (SAN / ".k5_sha").is_file() and (SAN / ".k5_sha").read_text().strip() == s: return 0
        tai = K5 / "goi_tai"; shutil.rmtree(tai, ignore_errors=True); (tai / "x").mkdir(parents=True)
        (tai / "goi.tar.gz").write_bytes(_curl(TAI_SHA + s, cho=600))
        with tarfile.open(tai / "goi.tar.gz") as g:
            if hasattr(tarfile, "data_filter"): g.extractall(tai / "x", filter="data")
            else: g.extractall(tai / "x")
        goc = next(p for p in (tai / "x").iterdir() if p.is_dir())
        if not (goc / "may" / "cai.py").is_file() or not (goc / "ky-nang").is_dir(): raise ValueError("gói tải về bị thiếu")
        if (goc / "requirements.txt").read_bytes() != (GOI / "requirements.txt").read_bytes():
            tt = _tt(); tt["can_cai_lai"] = s; _ghi_tt(tt); _nhat_ky(f"bản {s[:7]} cần thêm thư viện: chờ k5 cap-nhat")
        else:
            shutil.rmtree(SAN, ignore_errors=True); os.replace(goc, SAN); (SAN / ".k5_sha").write_text(s)
            _nhat_ky(f"đã tải sẵn bản {s[:7]}")
        shutil.rmtree(tai, ignore_errors=True)
    except Exception as e:
        tt = _tt(); tt["lan_kiem"] = time.time() - NGAY + 3600; _ghi_tt(tt)   # lỗi mạng: thử lại sau 1 giờ
        _nhat_ky(f"chưa kiểm được: {type(e).__name__}: {str(e)[:200]}"); return 1
    return 0


def ap_ban_moi() -> bool:
    """Đổi sang bản đã tải sẵn. Hỏng giữa chừng thì trả lại bản cũ."""
    m = SAN / ".k5_sha"
    if not m.is_file(): return False
    s = m.read_text().strip(); tt = _tt(); goi = K5 / "goi"; cu = K5 / "goi_cu"
    if s == tt.get("sha"): shutil.rmtree(SAN, ignore_errors=True); return False
    shutil.rmtree(cu, ignore_errors=True); doi = False
    try:
        os.replace(goi, cu); doi = True; os.replace(SAN, goi)
        r = subprocess.run([sys.executable, str(goi / "may" / "cai.py"), "--chi-ky-nang"], capture_output=True, text=True, errors="replace",
                           env={**os.environ, "PYTHONUTF8": "1"})
        if r.returncode: raise RuntimeError((r.stdout + r.stderr)[-300:])
    except Exception as e:
        if doi and cu.is_dir():
            if goi.is_dir(): shutil.rmtree(goi, ignore_errors=True)
            if not goi.exists(): os.replace(cu, goi)
            shutil.rmtree(SAN, ignore_errors=True)
        _nhat_ky(f"chưa đổi được sang bản {s[:7]}: {type(e).__name__}: {str(e)[:200]}"); return False
    shutil.rmtree(cu, ignore_errors=True)
    tt = _tt(); tt["sha"] = s; tt["luc_cap_nhat"] = time.time(); _ghi_tt(tt)
    _nhat_ky(f"đã đổi sang bản {s[:7]}" + (f"; {r.stdout.strip()}" if "cất ở" in r.stdout else ""))
    for d in r.stdout.splitlines():
        if "cất ở" in d: print(d.strip(), file=sys.stderr)
    return True


def tu_dong():
    """Gọi đầu mỗi lệnh k5. Không bao giờ làm lệnh chính chậm hay hỏng."""
    if tu_cap_nhat_tat(): return
    ap_ban_moi(); tt = _tt()
    if (c := tt.get("can_cai_lai")) and c != tt.get("sha") and time.time() - tt.get("lan_bao", 0) > NGAY:
        print("K5 có bản mới cần cài thêm thư viện: chạy lệnh k5 cap-nhat khi rảnh.", file=sys.stderr)
        tt["lan_bao"] = time.time(); _ghi_tt(tt)
    if time.time() - tt.get("lan_kiem", 0) < NGAY: return
    tt["lan_kiem"] = time.time(); _ghi_tt(tt)
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if WIN: kw["creationflags"] = 0x00000008 | 0x00000200   # chạy tách, không hiện cửa sổ
    else: kw["start_new_session"] = True
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--kiem-ban-moi"], env={**os.environ, "PYTHONUTF8": "1"}, **kw)


def ghi_ban_vua_cai():
    """Sau khi cài: nhớ bản đang có để lần kiểm sau không tải lại chính nó."""
    tu_may = bool(os.environ.get("K5_NGUON"))
    shutil.rmtree(SAN, ignore_errors=True); shutil.rmtree(K5 / "goi_tai", ignore_errors=True)
    s = ""
    if not tu_may and os.environ.get("K5_TU_CAP_NHAT", "").strip().lower() not in KHONG:
        try: s = sha_moi()
        except Exception: pass
    tt = {k: v for k, v in _tt().items() if k not in ("can_cai_lai", "lan_bao")}
    tt.update(sha=s, lan_kiem=time.time(), nguon_may=tu_may); _ghi_tt(tt)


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
    try: ghi_ban_vua_cai()
    except Exception as e: print("  Chưa ghi được bản đang cài:", e)
    if WIN: r = subprocess.run([sys.executable, str(Path(__file__).with_name("k5.py")), "kiem-tra"]).returncode   # tiến trình mới để nhận DLL
    else: r = kiem_tra()
    if r: return r
    k5_sh = (K5 / "k5").as_posix(); bd_md = (SKILL / "k5-bat-dau" / "SKILL.md").as_posix()
    tiep = (f'chạy "{k5_sh}" ket-noi ở nền ngay, rồi đọc {bd_md} và làm theo ngay trong cuộc trò chuyện này, không cần mở lại app.'
            if mo_kn else f"đọc {bd_md} rồi làm theo ngay trong cuộc trò chuyện này, không cần mở lại app.")
    print(f"\nCÀI XONG. Lệnh K5: {k5_sh}\nVIỆC TIẾP THEO CHO CLAUDE: {tiep}")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--chi-ky-nang"]: print("  Kỹ năng:", ", ".join(ky_nang())); sys.exit(0)
    if sys.argv[1:] == ["--kiem-ban-moi"]: sys.exit(kiem_ban_moi())
    sys.exit(main())
