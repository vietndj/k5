# -*- coding: utf-8 -*-
"""Thử tự cập nhật trong thư mục tạm: cất kỹ năng người dùng tự sửa, tải bản mới từ GitHub ở nền, đổi bản, tắt được.
Chỉ cần Python thường và mạng: python3 thu/thu_cap_nhat.py"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")
T = Path(tempfile.mkdtemp(prefix="k5_thu_cn_")); K5 = T / ".k5_studio"; SK = T / ".claude" / "skills"
shutil.copytree(REPO, K5 / "goi", ignore=shutil.ignore_patterns(".git", "__pycache__"))
MOI = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "TF_BUILD", "K5_NGUON", "K5_TU_CAP_NHAT")}
MOI.update(K5_STUDIO_HOME=str(K5), CLAUDE_CONFIG_DIR=str(T / ".claude"), PYTHONUTF8="1")
CAI = K5 / "goi" / "may" / "cai.py"
loi = []


def chay(*a, env=None):
    return subprocess.run([sys.executable, *map(str, a)], env=env or MOI, capture_output=True, text=True, errors="replace")


def py(ma, env=None):
    return chay("-c", f"import sys; sys.path.insert(0, {str(K5 / 'goi' / 'may')!r}); import cai; {ma}", env=env)


def dat(ten, dk):
    print(("  ĐẠT  " if dk else "  HỎNG ") + ten)
    if not dk: loi.append(ten)


def sao_luu(): return sorted((K5 / "sao_luu_ky_nang").glob("*/*")) if (K5 / "sao_luu_ky_nang").is_dir() else []


try:
    r = chay(CAI, "--chi-ky-nang"); dat("đặt kỹ năng lần đầu", r.returncode == 0 and (SK / "k5-kich-ban" / "SKILL.md").is_file())
    r = chay(CAI, "--chi-ky-nang"); dat("đặt lại khi chưa sửa gì: không cất bản cũ", r.returncode == 0 and not sao_luu())
    f = SK / "k5-kich-ban" / "SKILL.md"; f.write_text(f.read_text(encoding="utf-8") + "\nCâu tôi tự thêm.\n", encoding="utf-8")
    r = chay(CAI, "--chi-ky-nang"); c = sao_luu()
    dat("kỹ năng tự sửa được cất trước khi thay", len(c) == 1 and "Câu tôi tự thêm." in (c[0] / "SKILL.md").read_text(encoding="utf-8")
        and "Câu tôi tự thêm." not in f.read_text(encoding="utf-8"))
    dat("bản cài có quy tắc câu hỏi mở", "cau_hoi_mo.md" in f.read_text(encoding="utf-8"))

    (K5 / "config.json").write_text(json.dumps({"tu_cap_nhat": False}), encoding="utf-8")
    r = py("print(cai.tu_cap_nhat_tat())"); dat("tắt được bằng ho-so tu_cap_nhat=tat", r.stdout.strip() == "True")
    (K5 / "config.json").unlink()
    r = py("print(cai.tu_cap_nhat_tat())"); dat("mặc định là bật", r.stdout.strip() == "False")
    r = py("print(cai.tu_cap_nhat_tat())", env={**MOI, "CI": "true"}); dat("máy thử CI không tự cập nhật", r.stdout.strip() == "True")

    # Giả như máy đang ở bản cũ: kiểm ở nền phải tải bản trên GitHub vào goi_san_sang, lần chạy sau đổi sang.
    (K5 / "cap_nhat.json").write_text(json.dumps({"sha": "0" * 40, "lan_kiem": 0}), encoding="utf-8")
    r = py("cai.tu_dong()"); dat("lệnh chạy nhanh, kiểm ở nền", r.returncode == 0)
    san = K5 / "goi_san_sang" / ".k5_sha"; het = time.time() + 240
    while time.time() < het and not san.is_file() and "can_cai_lai" not in (K5 / "cap_nhat.json").read_text(): time.sleep(2)
    tt = json.loads((K5 / "cap_nhat.json").read_text())
    if "can_cai_lai" in tt: print("  (bản trên GitHub đổi thư viện: chỉ nhắc chạy cap-nhat, đúng ý)"); dat("nhắc cài lại khi đổi thư viện", True)
    else:
        dat("bản mới tải sẵn ở nền", san.is_file())
        sha = san.read_text().strip() if san.is_file() else ""
        (SK / "k5-edit" / "SKILL.md").write_text("người dùng sửa\n", encoding="utf-8")
        r = py("print(cai.ap_ban_moi())"); tt = json.loads((K5 / "cap_nhat.json").read_text())
        dat("đổi sang bản mới và ghi nhớ bản", r.stdout.strip().endswith("True") and tt.get("sha") == sha and (K5 / "goi" / ".k5_sha").is_file()
            and not (K5 / "goi_san_sang").exists() and not (K5 / "goi_cu").exists())
        dat("đổi bản cũng cất kỹ năng tự sửa", any((p / "SKILL.md").read_text(encoding="utf-8") == "người dùng sửa\n" for p in sao_luu() if p.name == "k5-edit"))
        r = py("print(cai.ap_ban_moi())"); dat("không đổi lại lần hai", r.stdout.strip() == "False")
    print(open(K5 / "cap_nhat.log", encoding="utf-8").read().strip() if (K5 / "cap_nhat.log").is_file() else "")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("THỬ TỰ CẬP NHẬT: " + ("ĐẠT" if not loi else "HỎNG " + ", ".join(loi)))
sys.exit(1 if loi else 0)
