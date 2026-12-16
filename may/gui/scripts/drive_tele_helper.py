#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cất file lên Google Drive của người dùng và gửi về bot Telegram của họ. Chỉ chạy khi người dùng bảo gửi."""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path

CORE = Path(os.environ.get("K5_CORE_DIR") or Path(__file__).resolve().parents[2] / "core")
sys.path.insert(0, str(CORE))
import drive_helper as dr
import tg_api as tg

GIOI_HAN = 49 * 1024 * 1024


def gui_tele(f: Path, chu: str) -> dict:
    token, chat = tg.resolve_bot_credentials()
    if not token or not chat: return {"sent": False, "ly_do": "chưa nối Telegram (k5 noi-telegram)"}
    nho, tam = f, None
    if f.stat().st_size > GIOI_HAN and f.suffix.lower() in (".mp4", ".mov", ".m4v"):
        tam = nho = tg.compress_preview_for_telegram(f)
        chu = (chu + "\n" if chu else "") + "Bản xem nhanh, bản đủ nét nằm trên máy."
    if not nho or nho.stat().st_size > GIOI_HAN: return {"sent": False, "ly_do": "file quá 50 MB, Telegram không nhận"}
    r = tg.tg_upload_file(token, chat, nho, caption=chu)
    if tam: tam.unlink(missing_ok=True)
    return {"sent": bool(r.get("ok")), "ly_do": "" if r.get("ok") else r.get("description") or r.get("error")}


def main() -> int:
    p = argparse.ArgumentParser(prog="k5 gui"); s = p.add_subparsers(dest="l", required=True)
    x = s.add_parser("ship", help="cất Drive và gửi Telegram"); x.add_argument("file", nargs="?"); x.add_argument("--file", dest="file_opt"); x.add_argument("--caption", default=""); x.add_argument("--subfolder", default=""); x.add_argument("--skip-telegram", action="store_true"); x.add_argument("--chi-telegram", action="store_true")
    x = s.add_parser("send-link", help="gửi một link về Telegram"); x.add_argument("url"); x.add_argument("--title", "--caption", dest="title", default="")
    x = s.add_parser("download", help="lấy file từ link Drive"); x.add_argument("url"); x.add_argument("--out-dir")
    s.add_parser("status", help="đã nối gì rồi")
    a = p.parse_args()
    if a.l == "status":
        token, chat = tg.resolve_bot_credentials()
        noi = str(dr.detect_desktop_drive_dir() or "") or dr.has_rclone_remote() or ""
        print(f"Google Drive: {noi or 'chưa nối'}\nTelegram: {'đã nối' if token and chat else 'chưa nối'}"); return 0
    if a.l == "send-link":
        token, chat = tg.resolve_bot_credentials()
        if not token or not chat: print("Chưa nối Telegram. Chạy: k5 noi-telegram"); return 1
        ok = bool(tg.tg_send_text(token, chat, (a.title + "\n" if a.title else "") + a.url)); print("Đã gửi." if ok else "Chưa gửi được."); return 0 if ok else 1
    if a.l == "download":
        ra = a.out_dir or str(Path(json.loads((dr.get_config_path()).read_text("utf-8")).get("thu_muc_lam_viec", "") if dr.get_config_path().is_file() else "") or Path.home() / "K5_Studio")
        ra = str(Path(ra) / "Quay_Tho") if not a.out_dir else ra
        r = dr.download_from_drive(a.url, ra); print("\n".join(r["files"]) if r.get("ok") else "Chưa tải được: " + str(r.get("error"))); return 0 if r.get("ok") else 1
    f = Path(a.file or a.file_opt or "").expanduser()
    if not f.is_file(): print("Không thấy file:", f); return 1
    ok = False
    if not a.chi_telegram:
        d = dr.upload_to_drive(str(f), subfolder=a.subfolder or ("Kich_Ban" if f.suffix.lower() in (".html", ".md", ".txt", ".pdf") else "Video_Xong"), allow_local_mirror=False)
        ok = bool(d.get("ok")); print("Google Drive:", (d.get("url") or d.get("synced_path") or d.get("remote_path")) if ok else "chưa nối, bỏ qua")
    if not a.skip_telegram:
        t = gui_tele(f, a.caption); ok = ok or t["sent"]; print("Telegram:", "đã gửi" if t["sent"] else t["ly_do"])
    return 0 if ok else 1


if __name__ == "__main__": sys.exit(main())
