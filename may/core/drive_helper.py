#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""drive_helper.py — Đồng bộ Google Drive 2 chiều cho K5 Studio (Rclone + Google Drive Desktop + Local Mirror)."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional


def get_home_dir() -> Path:
    env_home = os.environ.get("HOME", "").strip()
    return Path(env_home).expanduser() if env_home else Path.home()


def get_k5_dir() -> Path:
    e = os.environ.get("K5_STUDIO_HOME", "").strip()
    return Path(e).expanduser() if e else get_home_dir() / ".k5_studio"


def get_config_path() -> Path:
    return get_k5_dir() / "config.json"


def get_profile_path() -> Path:
    return get_k5_dir() / "profile.json"


def get_local_mirror_dir() -> Path:
    return get_k5_dir() / "drive_mirror"


def load_config() -> Dict[str, Any]:
    p = get_config_path()
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def load_profile() -> Dict[str, Any]:
    p = get_profile_path()
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _rclone_env() -> Dict[str, str]:
    env = dict(os.environ)
    env["HOME"] = str(get_home_dir())
    return env


def detect_desktop_drive_dir() -> Optional[Path]:
    cfg = load_config()
    custom = str(cfg.get("drive_desktop_dir") or "").strip()
    if custom and Path(custom).expanduser().is_dir():
        return Path(custom).expanduser()
    home = get_home_dir()
    if sys.platform == "darwin":
        cs = home / "Library" / "CloudStorage"
        if cs.is_dir():
            for d in sorted(cs.glob("GoogleDrive-*")):
                for sub in ("My Drive", "Bộ nhớ của tôi"):
                    if (d / sub).is_dir():
                        return d / sub
    elif sys.platform == "win32":
        for drv in ("G:", "H:", "I:"):
            for sub in ("My Drive", "Bộ nhớ của tôi"):
                p = Path(f"{drv}\\{sub}")
                if p.is_dir():
                    return p
    return None


def has_rclone_remote(remote_name: str = "") -> Optional[str]:
    rclone_bin = shutil.which("rclone")
    if not rclone_bin:
        return None
    cfg = load_config()
    if cfg.get("force_local_mirror"):
        return None
    target = (remote_name or str(cfg.get("rclone_remote") or "k5_drive")).strip().rstrip(":")
    try:
        out = subprocess.check_output(
            [rclone_bin, "listremotes", "--long"],
            text=True,
            timeout=6,
            env=_rclone_env(),
            stderr=subprocess.DEVNULL,
        )
        drive_remotes: List[str] = []
        all_remotes: List[str] = []
        for ln in out.splitlines():
            if ":" not in ln:
                continue
            name_part, type_part = ln.split(":", 1)
            r_name = name_part.strip()
            r_type = type_part.strip().lower()
            if r_name:
                all_remotes.append(r_name)
                if r_type == "drive":
                    drive_remotes.append(r_name)
        if target in all_remotes:
            return target
        if drive_remotes:
            return drive_remotes[0]
        return None
    except Exception:
        return None


def extract_drive_id(url_or_id: str) -> str:
    s = url_or_id.strip()
    for pat in (
        r"/file/d/([a-zA-Z0-9_-]{15,})",
        r"/folders/([a-zA-Z0-9_-]{15,})",
        r"[?&]id=([a-zA-Z0-9_-]{15,})",
    ):
        m = re.search(pat, s)
        if m:
            return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{18,}", s):
        return s
    return ""


def get_drive_status() -> Dict[str, Any]:
    cfg = load_config()
    root_folder = str(cfg.get("drive_root_folder") or "K5_Studio").strip("/")
    rem = has_rclone_remote()
    desk = detect_desktop_drive_dir()
    mirror = get_local_mirror_dir()
    if rem:
        mode = "rclone"
    elif desk:
        mode = "google_drive_desktop"
    else:
        mode = "local_mirror"
    return {
        "ok": True,
        "mode": mode,
        "root_folder": root_folder,
        "rclone_remote": rem or "",
        "desktop_drive": str(desk or ""),
        "local_mirror_dir": str(mirror),
    }


def upload_to_drive(
    local_path: str,
    subfolder: str = "03_Thanh_Pham",
    allow_local_mirror: bool = True,
) -> Dict[str, Any]:
    src = Path(local_path).expanduser().resolve()
    if not src.exists():
        return {"ok": False, "error": f"Không tìm thấy file hoặc thư mục: {src}"}
    day_tag = datetime.date.today().strftime("%Y-%m-%d")
    cfg = load_config()
    root_folder = str(cfg.get("drive_root_folder") or "K5_Studio").strip("/")
    clean_sub = (subfolder or "03_Thanh_Pham").strip("/")

    remote = has_rclone_remote()
    if remote:
        rclone_bin = shutil.which("rclone") or "rclone"
        remote_dir = f"{remote}:{root_folder}/{clean_sub}/{day_tag}"
        remote_item = f"{remote_dir}/{src.name}"
        target_arg = remote_dir if src.is_file() else remote_item
        r = subprocess.run(
            [rclone_bin, "copy", str(src), target_arg],
            capture_output=True,
            text=True,
            timeout=900,
            env=_rclone_env(),
        )
        if r.returncode == 0:
            lk = subprocess.run(
                [rclone_bin, "link", remote_item],
                capture_output=True,
                text=True,
                timeout=25,
                env=_rclone_env(),
            )
            share_url = lk.stdout.strip() if lk.returncode == 0 else ""
            if not share_url:
                lk2 = subprocess.run(
                    [rclone_bin, "link", remote_dir],
                    capture_output=True,
                    text=True,
                    timeout=25,
                    env=_rclone_env(),
                )
                share_url = lk2.stdout.strip() if lk2.returncode == 0 else ""
            return {
                "ok": True,
                "mode": "rclone",
                "remote_path": remote_item,
                "synced_path": "",
                "url": share_url,
            }

    desk = detect_desktop_drive_dir()
    if desk:
        dst_dir = desk / root_folder / clean_sub / day_tag
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
        return {
            "ok": True,
            "mode": "google_drive_desktop",
            "synced_path": str(dst),
            "url": "",
        }

    if allow_local_mirror:
        mirror_dir = get_local_mirror_dir() / root_folder / clean_sub / day_tag
        mirror_dir.mkdir(parents=True, exist_ok=True)
        dst = mirror_dir / src.name
        if src.is_dir():
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
        return {
            "ok": True,
            "mode": "local_mirror",
            "synced_path": str(dst),
            "url": dst.as_uri(),
        }

    return {
        "ok": False,
        "error": "Chưa kết nối Google Drive (hãy chạy rclone config hoặc bật Google Drive Desktop).",
    }


def download_from_drive(url_or_id: str, out_dir: str) -> Dict[str, Any]:
    dest = Path(out_dir).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)

    raw_s = url_or_id.strip()
    if raw_s.startswith("file://"):
        parsed = urllib.parse.unquote(urllib.parse.urlparse(raw_s).path)
        local_src = Path(parsed)
        if local_src.is_file():
            dst_file = dest / local_src.name
            shutil.copy2(local_src, dst_file)
            return {"ok": True, "mode": "local_mirror", "files": [str(dst_file)]}

    fid = extract_drive_id(raw_s)
    if not fid:
        return {"ok": False, "error": f"Không nhận diện được mã file Google Drive từ: {url_or_id}"}

    before = {p.name for p in dest.iterdir()}

    remote = has_rclone_remote()
    if remote:
        rclone_bin = shutil.which("rclone") or "rclone"
        r = subprocess.run(
            [rclone_bin, "backend", "copyid", f"{remote}:", fid, str(dest) + os.sep],
            capture_output=True,
            text=True,
            timeout=900,
            env=_rclone_env(),
        )
        if r.returncode == 0:
            added = [str(dest / p.name) for p in dest.iterdir() if p.name not in before]
            return {"ok": True, "mode": "rclone", "files": added or [str(dest)]}

    is_folder = "/folders/" in raw_s
    cmd = [sys.executable, "-m", "gdown", "--fuzzy"]
    if is_folder:
        cmd.append("--folder")
    cmd.extend([raw_s, "-O", str(dest) + os.sep])
    r2 = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r2.returncode == 0:
        added = [str(dest / p.name) for p in dest.iterdir() if p.name not in before]
        if added:
            return {"ok": True, "mode": "gdown", "files": added}

    if not is_folder:
        direct_url = f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
        fallback_path = dest / f"drive_{fid}.bin"
        try:
            with urllib.request.urlopen(direct_url, timeout=180) as resp:
                cd = resp.headers.get("Content-Disposition") or ""
                m_fn = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd)
                if m_fn:
                    fallback_path = dest / urllib.parse.unquote(m_fn.group(1).strip())
                with open(fallback_path, "wb") as out_f:
                    shutil.copyfileobj(resp, out_f)
            if fallback_path.is_file() and fallback_path.stat().st_size > 0:
                return {"ok": True, "mode": "direct_http", "files": [str(fallback_path)]}
        except Exception:
            pass

    err_msg = (r2.stderr or r2.stdout or "Không tải được link Drive (kiểm tra quyền chia sẻ hoặc kết nối rclone).").strip()
    return {"ok": False, "error": err_msg[:300]}


def pull_inbox_from_drive(out_dir: str) -> Dict[str, Any]:
    cfg = load_config()
    root_folder = str(cfg.get("drive_root_folder") or "K5_Studio").strip("/")
    inbox_sub = str(cfg.get("drive_inbox_subfolder") or "01_Quay_Tho").strip("/")
    inbox_rel = f"{root_folder}/{inbox_sub}"
    dest = Path(out_dir).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)

    remote = has_rclone_remote()
    if remote:
        rclone_bin = shutil.which("rclone") or "rclone"
        subprocess.run(
            [rclone_bin, "mkdir", f"{remote}:{inbox_rel}"],
            capture_output=True,
            timeout=20,
            env=_rclone_env(),
        )
        r = subprocess.run(
            [rclone_bin, "copy", f"{remote}:{inbox_rel}", str(dest)],
            capture_output=True,
            text=True,
            timeout=900,
            env=_rclone_env(),
        )
        files = sorted(str(p) for p in dest.iterdir() if p.is_file() and not p.name.startswith("."))
        return {"ok": r.returncode == 0, "mode": "rclone", "inbox": f"{remote}:{inbox_rel}", "files": files}

    desk = detect_desktop_drive_dir()
    if desk:
        src_in = desk / root_folder / inbox_sub
        src_in.mkdir(parents=True, exist_ok=True)
        copied: List[str] = []
        for p in sorted(src_in.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                dst_p = dest / p.name
                shutil.copy2(p, dst_p)
                copied.append(str(dst_p))
        return {"ok": True, "mode": "google_drive_desktop", "inbox": str(src_in), "files": copied}

    mirror_in = get_local_mirror_dir() / root_folder / inbox_sub
    mirror_in.mkdir(parents=True, exist_ok=True)
    copied_mirror: List[str] = []
    for p in sorted(mirror_in.iterdir()):
        if p.is_file() and not p.name.startswith("."):
            dst_p = dest / p.name
            if p.resolve() != dst_p.resolve():
                shutil.copy2(p, dst_p)
            copied_mirror.append(str(dst_p))
    return {"ok": True, "mode": "local_mirror", "inbox": str(mirror_in), "files": copied_mirror}


def run_selftest() -> int:
    old_home = os.environ.get("HOME")
    with tempfile.TemporaryDirectory(prefix="k5_drive_selftest_") as tmp_home:
        try:
            os.environ["HOME"] = tmp_home
            sample = Path(tmp_home) / "video_mau.mp4"
            sample.write_text("k5 sample video bytes", encoding="utf-8")

            st = get_drive_status()
            up = upload_to_drive(str(sample), subfolder="03_Thanh_Pham")
            dl_dir = Path(tmp_home) / "dl_out"
            dl = download_from_drive(str(up.get("url") or ""), str(dl_dir))

            inbox_src = get_local_mirror_dir() / "K5_Studio" / "01_Quay_Tho"
            inbox_src.mkdir(parents=True, exist_ok=True)
            (inbox_src / "clip_tho_01.mp4").write_text("raw clip", encoding="utf-8")
            pulled = pull_inbox_from_drive(str(Path(tmp_home) / "inbox_pulled"))

            checks = {
                "status_local_mirror_isolated": st.get("mode") == "local_mirror",
                "upload_ok": bool(up.get("ok")) and up.get("mode") == "local_mirror",
                "synced_path_exists": Path(str(up.get("synced_path") or "")).is_file(),
                "download_mirror_ok": bool(dl.get("ok")) and len(dl.get("files") or []) == 1,
                "pull_inbox_ok": bool(pulled.get("ok")) and len(pulled.get("files") or []) == 1,
                "extract_id_ok": extract_drive_id("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUv/view")
                == "1AbCdEfGhIjKlMnOpQrStUv",
            }
            ok = all(checks.values())
            print(json.dumps({"selftest_pass": ok, "checks": checks, "sample_upload": up}, ensure_ascii=False, indent=2))
            return 0 if ok else 1
        finally:
            if old_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old_home


def main() -> int:
    ap = argparse.ArgumentParser(description="Công cụ đồng bộ Google Drive 2 chiều cho K5 Studio")
    ap.add_argument("--selftest", action="store_true", help="Chạy tự kiểm tra chế độ cô lập HOME")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("status")
    up = sub.add_parser("upload")
    up.add_argument("path")
    up.add_argument("--subfolder", default="03_Thanh_Pham")
    dn = sub.add_parser("download")
    dn.add_argument("url")
    dn.add_argument("--out", required=True)
    ib = sub.add_parser("pull-inbox")
    ib.add_argument("--out", required=True)
    args = ap.parse_args()

    if args.selftest:
        return run_selftest()

    if args.cmd == "upload":
        res = upload_to_drive(args.path, args.subfolder)
    elif args.cmd == "download":
        res = download_from_drive(args.url, args.out)
    elif args.cmd == "pull-inbox":
        res = pull_inbox_from_drive(args.out)
    else:
        res = get_drive_status()
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
