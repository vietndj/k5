#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tg_api.py — Tiện ích Telegram HTTP API (0 thư viện ngoài), bóc băng giọng nói tiếng Việt & nén video xem nhanh."""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


def get_home_dir() -> Path:
    env_home = os.environ.get("HOME", "").strip()
    return Path(env_home).expanduser() if env_home else Path.home()


def get_k5_dir() -> Path:
    e = os.environ.get("K5_STUDIO_HOME", "").strip()
    return Path(e).expanduser() if e else get_home_dir() / ".k5_studio"


def load_k5_config() -> Dict[str, Any]:
    cfg_path = get_k5_dir() / "config.json"
    if cfg_path.is_file():
        try:
            return json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def resolve_bot_credentials(cfg: Optional[Dict[str, Any]] = None) -> Tuple[str, int]:
    data = cfg if cfg is not None else load_k5_config()
    token = (
        os.environ.get("K5_TEST_BOT_TOKEN")
        or os.environ.get("K5_BOT_TOKEN")
        or data.get("bot_token")
        or ""
    )
    raw_chat = (
        os.environ.get("K5_TEST_CHAT_ID")
        or os.environ.get("K5_CHAT_ID")
        or data.get("owner_chat_id")
        or data.get("chat_id")
        or 0
    )
    try:
        chat_id = int(str(raw_chat).strip()) if str(raw_chat).strip() else 0
    except ValueError:
        chat_id = 0
    return str(token).strip(), chat_id


def tg_call(token: str, method: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 35) -> Dict[str, Any]:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as he:
        body = he.read().decode("utf-8", errors="ignore")
        try:
            return json.loads(body)
        except Exception:
            return {"ok": False, "description": f"HTTP {he.code}: {body[:200]}"}
    except Exception as e:
        return {"ok": False, "description": str(e)}


def tg_send_text(token: str, chat_id: int, text: str, reply_to: int = 0) -> int:
    msg = (text or "").strip() or "✅ Đã hoàn tất."
    chunks = [msg[i : i + 3900] for i in range(0, len(msg), 3900)]
    last_id = 0
    for idx, ch in enumerate(chunks):
        pl: Dict[str, Any] = {"chat_id": chat_id, "text": ch, "disable_web_page_preview": True}
        if reply_to and idx == 0:
            pl["reply_to_message_id"] = reply_to
        r = tg_call(token, "sendMessage", pl)
        if r.get("ok"):
            last_id = int((r.get("result") or {}).get("message_id") or 0)
    return last_id


def tg_edit_text(token: str, chat_id: int, message_id: int, text: str) -> None:
    if not message_id:
        return
    tg_call(
        token,
        "editMessageText",
        {"chat_id": chat_id, "message_id": message_id, "text": text[:3900], "disable_web_page_preview": True},
    )


def tg_delete_msg(token: str, chat_id: int, message_id: int) -> None:
    if message_id:
        tg_call(token, "deleteMessage", {"chat_id": chat_id, "message_id": message_id})


def tg_download_file(token: str, file_id: str, dest_path: Path) -> Dict[str, Any]:
    info = tg_call(token, "getFile", {"file_id": file_id}, timeout=20)
    if not info.get("ok"):
        desc = str(info.get("description") or "")
        too_big = "too big" in desc.lower()
        return {"ok": False, "too_big": too_big, "error": desc}
    fpath = (info.get("result") or {}).get("file_path") or ""
    if not fpath:
        return {"ok": False, "too_big": False, "error": "Không lấy được đường dẫn file Telegram"}
    dl_url = f"https://api.telegram.org/file/bot{token}/{fpath}"
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if not dest_path.suffix:
        ext = Path(fpath).suffix or ".bin"
        dest_path = dest_path.with_suffix(ext)
    with urllib.request.urlopen(dl_url, timeout=180) as r, open(dest_path, "wb") as out_f:
        shutil.copyfileobj(r, out_f)
    return {"ok": True, "path": str(dest_path)}


def build_multipart_payload(
    chat_id: int,
    file_path: Path,
    caption: str = "",
    reply_to: int = 0,
) -> Tuple[str, str, bytes]:
    ext = file_path.suffix.lower()
    if ext in (".mp4", ".mov", ".m4v"):
        method, field = "sendVideo", "video"
    elif ext in (".jpg", ".jpeg", ".png", ".webp"):
        method, field = "sendPhoto", "photo"
    else:
        method, field = "sendDocument", "document"

    boundary = f"----K5StudioBoundary{uuid.uuid4().hex}"
    fields: Dict[str, str] = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption[:1000]
    if reply_to:
        fields["reply_to_message_id"] = str(reply_to)
    if method == "sendVideo":
        fields["supports_streaming"] = "true"

    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))

    ctype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="{field}"; filename="{file_path.name}"\r\n'.encode("utf-8")
    )
    body.extend(f"Content-Type: {ctype}\r\n\r\n".encode("utf-8"))
    body.extend(file_path.read_bytes())
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return method, boundary, bytes(body)


def tg_upload_file(token: str, chat_id: int, file_path: Path, caption: str = "", reply_to: int = 0) -> Dict[str, Any]:
    method, boundary, payload_bytes = build_multipart_payload(
        chat_id=chat_id,
        file_path=file_path,
        caption=caption,
        reply_to=reply_to,
    )
    url = f"https://api.telegram.org/bot{token}/{method}"
    req = urllib.request.Request(
        url,
        data=payload_bytes,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as he:
        body = he.read().decode("utf-8", errors="ignore")
        try:
            return json.loads(body)
        except Exception:
            return {"ok": False, "description": f"HTTP {he.code}: {body[:200]}"}
    except Exception as e:
        return {"ok": False, "description": str(e)}


def compress_preview_for_telegram(src_video: Path) -> Optional[Path]:
    ff = shutil.which("ffmpeg")
    if not ff or not src_video.is_file():
        return None
    out = src_video.with_name(f"{src_video.stem}_xem_nhanh_720p.mp4")
    cmd = [
        ff,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src_video),
        "-vf",
        "scale='min(720,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "28",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(out),
    ]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    if r.returncode == 0 and out.is_file() and out.stat().st_size < 47 * 1024 * 1024:
        return out
    return None


def transcribe_voice_local(audio_path: Path) -> str:
    if not audio_path.is_file():
        return ""
    try:
        from faster_whisper import WhisperModel  # type: ignore

        model_size = os.environ.get("K5_WHISPER_MODEL", "base").strip() or "base"
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segs, _ = model.transcribe(str(audio_path), language="vi", vad_filter=True)
        return " ".join(s.text.strip() for s in segs).strip()
    except Exception:
        pass
    try:
        import mlx_whisper  # type: ignore

        res = mlx_whisper.transcribe(str(audio_path), language="vi")
        return str(res.get("text") or "").strip()
    except Exception:
        return ""


def run_selftest() -> int:
    with tempfile.TemporaryDirectory(prefix="k5_tg_selftest_") as tmp:
        sample = Path(tmp) / "ban_nhap.mp4"
        sample.write_bytes(b"\x00\x00\x00\x18ftypmp42testpayload")
        method, boundary, body = build_multipart_payload(123456, sample, caption="Bản xem nhanh")
        old_tok = os.environ.get("K5_TEST_BOT_TOKEN")
        old_cid = os.environ.get("K5_TEST_CHAT_ID")
        try:
            os.environ["K5_TEST_BOT_TOKEN"] = "12345:TEST_TOKEN"
            os.environ["K5_TEST_CHAT_ID"] = "987654"
            tok, cid = resolve_bot_credentials({})
        finally:
            if old_tok is None:
                os.environ.pop("K5_TEST_BOT_TOKEN", None)
            else:
                os.environ["K5_TEST_BOT_TOKEN"] = old_tok
            if old_cid is None:
                os.environ.pop("K5_TEST_CHAT_ID", None)
            else:
                os.environ["K5_TEST_CHAT_ID"] = old_cid

        checks = {
            "method_is_sendVideo": method == "sendVideo",
            "boundary_has_k5_prefix": boundary.startswith("----K5StudioBoundary"),
            "payload_contains_filename": b'filename="ban_nhap.mp4"' in body,
            "env_credentials_resolved": tok == "12345:TEST_TOKEN" and cid == 987654,
        }
        ok = all(checks.values())
        print(json.dumps({"selftest_pass": ok, "checks": checks}, ensure_ascii=False, indent=2))
        return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Tiện ích Telegram HTTP API cho K5 Studio")
    ap.add_argument("--selftest", action="store_true", help="Chạy tự kiểm tra đóng gói API")
    args = ap.parse_args()
    if args.selftest:
        return run_selftest()
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
