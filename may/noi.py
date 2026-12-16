# -*- coding: utf-8 -*-
"""Nối Telegram qua một trang chỉ mở trên máy này (mã bot không đi qua khung chat) và sao lưu lên Drive."""
from __future__ import annotations
import html, http.server, os, secrets, shutil, subprocess, sys, threading, time, urllib.parse, webbrowser
from pathlib import Path
import nen

sys.path.insert(0, str(nen.GOI / "may" / "core"))


def telegram():
    import tg_api
    khoa = secrets.token_urlsafe(12); xong = threading.Event(); kq = {"loi": ""}
    def trang(than): return (f'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Nối Telegram</title>'
                             f'<body style="font:17px/1.6 -apple-system,Segoe UI,sans-serif;max-width:560px;margin:8vh auto;padding:0 20px">{than}</body></html>').encode()
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def tra(self, t, ma=200):
            b = trang(t); self.send_response(ma); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path != f"/{khoa}": return self.tra("Không có trang này.", 404)
            self.tra('<h1 style="font-size:26px">Nối bot Telegram của bạn</h1><ol><li>Mở Telegram, tìm <b>@BotFather</b>, gửi <b>/newbot</b>, đặt tên bot.</li>'
                     '<li>Mở bot vừa tạo, bấm <b>Start</b>.</li><li>Dán mã BotFather đưa vào ô dưới.</li></ol>' + (f'<p style="color:#b00020">{html.escape(kq["loi"])}</p>' if kq["loi"] else "") +
                     f'<form method="post" action="/{khoa}"><input name="t" type="password" autocomplete="off" required aria-label="Mã bot" style="font:inherit;width:100%;padding:10px;box-sizing:border-box">'
                     '<button style="font:inherit;margin-top:12px;padding:10px 18px">Nối bot</button></form><p style="color:#666">Mã chỉ lưu trong máy bạn.</p>')
        def do_POST(self):
            if self.path != f"/{khoa}": return self.tra("Không có trang này.", 404)
            t = urllib.parse.parse_qs(self.rfile.read(min(4096, int(self.headers.get("Content-Length", 0)))).decode()).get("t", [""])[0].strip()
            me = tg_api.tg_call(t, "getMe"); kq["loi"] = ""
            if not me.get("ok"): kq["loi"] = "Mã chưa đúng. Chép lại nguyên dòng mã từ BotFather."; return self.do_GET()
            chat = None
            for u in reversed((tg_api.tg_call(t, "getUpdates", {"timeout": 0}).get("result") or [])):
                c = (u.get("message") or {}).get("chat") or {}
                if c.get("type") == "private": chat = c; break
            if not chat: kq["loi"] = "Mã đúng rồi. Giờ mở bot, bấm Start (hoặc gửi một chữ bất kỳ), rồi dán mã lại."; return self.do_GET()
            d = nen.cau_hinh(); d.update(bot_token=t, owner_chat_id=chat["id"]); f = nen.K5 / "config.json"; nen.ghi(f, d)
            if not nen.WIN: f.chmod(0o600)
            tg_api.tg_send_text(t, chat["id"], "Đã nối xong. Video và kịch bản sẽ gửi về đây.")
            kq["bot"] = me["result"].get("username", ""); self.tra("<h1>Đã nối xong</h1><p>Đóng trang này và quay lại Claude.</p>"); xong.set()
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{s.server_port}/{khoa}"; print("Trang nối Telegram đang mở trên trình duyệt máy này:", u, flush=True); webbrowser.open(u)
    ok = xong.wait(540); time.sleep(.5); s.shutdown()
    print(f"ĐÃ NỐI bot @{kq['bot']}" if ok else "Chưa nối được trong 9 phút. Chạy lại lệnh khi sẵn sàng."); return 0 if ok else 1


def sao_luu(video=False):
    import drive_helper as d
    ten = ["Canh_Tram", "Kich_Ban"] + (["Video_Xong"] if video else [])
    g = d.detect_desktop_drive_dir(); lv = nen.lam_viec()
    if g:
        n = 0
        for t in ten:
            for f in (lv / t).rglob("*"):
                if not f.is_file() or any(p.startswith(".") for p in f.relative_to(lv).parts) or "Nguon_Tai_Ve" in f.parts: continue
                o = Path(g) / "K5_Studio" / f.relative_to(lv); s = f.stat()
                if o.exists() and o.stat().st_size == s.st_size and o.stat().st_mtime >= s.st_mtime - 2: continue
                o.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, o); n += 1
        print(f"Đã chép {n} file mới vào Google Drive: {Path(g) / 'K5_Studio'}. Drive tự tải lên khi có mạng."); return 0
    r = d.has_rclone_remote()
    if r:
        for t in ten:
            if subprocess.run(["rclone", "copy", str(lv / t), f"{r}:K5_Studio/{t}", "--exclude", "Nguon_Tai_Ve/**", "--exclude", ".*/**"]).returncode: return 1
        print("Đã chép lên Google Drive, thư mục K5_Studio."); return 0
    print("Chưa thấy Google Drive trên máy. Cài Google Drive cho máy tính (google.com/drive/download), đăng nhập, rồi chạy lại lệnh này."); return 1
