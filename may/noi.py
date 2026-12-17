# -*- coding: utf-8 -*-
"""Nối Telegram qua một trang chỉ mở trên máy này (mã bot không đi qua khung chat) và sao lưu lên Drive."""
from __future__ import annotations
import html, http.server, os, secrets, shutil, subprocess, sys, threading, time, urllib.parse, webbrowser
from pathlib import Path
import nen

sys.path.insert(0, str(nen.GOI / "may" / "core"))


TAI_TG = "https://telegram.org/dl"
TAI_TG_IOS = "https://apps.apple.com/app/telegram-messenger/id686449807"
TAI_TG_AND = "https://play.google.com/store/apps/details?id=org.telegram.messenger"
TAI_TG_MAY = "https://desktop.telegram.org/"
BOTFATHER_WEB = "https://web.telegram.org/k/#@BotFather"
BOTFATHER = "https://t.me/BotFather"
TAI_DRIVE = "https://www.google.com/drive/download/"
GH_DANG_KY = "https://github.com/signup"
GH_CLI = "https://cli.github.com/"

CSS = """*{box-sizing:border-box}body{font:16px/1.6 -apple-system,Segoe UI,Roboto,sans-serif;background:#f4f5f7;color:#1b1d21;margin:0;padding:24px 16px 60px}
main{max-width:760px;margin:auto}h1{font-size:26px;margin:4px 0 2px}.phu{color:#5b616e;margin:0 0 20px}
.the{background:#fff;border-radius:16px;padding:20px 22px;margin:0 0 18px;box-shadow:0 1px 3px #0001}.the h2{font-size:20px;margin:0 0 4px;display:flex;gap:10px;align-items:center}
.loi{background:#f1f7ff;border-radius:10px;padding:10px 14px;margin:10px 0}.loi li{margin:2px 0}.buoc{counter-reset:b;list-style:none;padding:0}.buoc>li{counter-increment:b;position:relative;padding:10px 0 10px 40px;border-top:1px solid #eee}
.buoc>li:before{content:counter(b);position:absolute;left:0;top:10px;width:28px;height:28px;border-radius:50%;background:#1b1d21;color:#fff;text-align:center;line-height:28px;font-weight:700}
a.nut,button{display:inline-block;font:inherit;font-weight:600;background:#2a7de1;color:#fff;border:0;border-radius:10px;padding:9px 16px;margin:4px 6px 4px 0;text-decoration:none;cursor:pointer}a.nut.phu2{background:#e8ebf0;color:#1b1d21}
.qr{display:flex;gap:16px;flex-wrap:wrap;margin:8px 0}.qr figure{margin:0;text-align:center;font-size:13px;color:#5b616e}.qr svg{width:132px;height:132px;background:#fff}
.xong{background:#e7f7ec;color:#14632f;border-radius:10px;padding:8px 14px;font-weight:600}.can{background:#fff4e5;color:#8a4b00;border-radius:10px;padding:8px 14px}
input{font:inherit;width:100%;padding:11px;border:1px solid #c9ced6;border-radius:10px}.do{color:#b00020;font-weight:600}code{background:#eef0f3;padding:1px 6px;border-radius:5px}small{color:#5b616e}"""


def _qr(u, nhan):
    try:
        import segno
        return f'<figure>{segno.make(u, error="m").svg_inline(scale=4, border=2)}<figcaption>{html.escape(nhan)}</figcaption></figure>'
    except Exception: return ""


def _gh():
    if not shutil.which("gh"): return "chua_cai"
    try: return "da_noi" if subprocess.run(["gh", "auth", "status"], capture_output=True, timeout=15).returncode == 0 else "chua_noi"
    except Exception: return "chua_noi"


def telegram(day_du=False):
    import tg_api, json as _j
    khoa = secrets.token_urlsafe(12); xong = threading.Event(); kq = {"loi": "", "tk": "", "bot": ""}
    def trang(than): return (f'<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Kết nối K5</title>'
                             f'<style>{CSS}</style><body><main>{than}</main></body></html>').encode()

    def the_tg():
        tk, chat = tg_api.resolve_bot_credentials()
        if tk and chat and not kq["tk"]:
            return ('<section class="the" id="tg"><h2>📲 Telegram: nhận video về điện thoại</h2><p class="xong">Đã nối. Dựng xong video nào, máy tự gửi về Telegram của bạn.</p>'
                    f'<form method="post" action="/{khoa}/thu"><button>Gửi thử một tin</button></form><small>Muốn nối bot khác thì dán mã mới vào ô dưới.</small>' + _o_ma() + '</section>')
        h = ('<section class="the" id="tg"><h2>📲 Telegram: nhận video về điện thoại</h2>'
             '<div class="loi"><b>Nối xong bạn được gì</b><ul><li>Dựng xong video là máy tự gửi về điện thoại, không phải ngồi chờ.</li>'
             '<li>Xem lại ngay trên điện thoại, chuyển tiếp cho khách hoặc tải về đăng TikTok, Facebook.</li><li>Kịch bản, link trang web cũng gửi về đây.</li></ul></div>')
        if kq["tk"]:
            u = f"https://t.me/{kq['bot']}?start=k5"
            return h + (f'<p class="can">Mã đúng rồi. Bước cuối: mở bot <b>@{html.escape(kq["bot"])}</b> và bấm <b>Start</b> (hoặc gửi một chữ bất kỳ).</p>'
                        f'<div class="qr">{_qr(u, "Quét bằng điện thoại")}</div><p><a class="nut" href="{u}" target="_blank">Mở bot của tôi</a></p>'
                        '<p id="cho"><small>Đang chờ bạn bấm Start… trang tự chuyển khi xong.</small></p>'
                        f'<script>let _x=0;setInterval(()=>{{if(_x)return;fetch("/{khoa}/cho").then(r=>r.json()).then(d=>{{if(d.ok){{_x=1;location.reload()}}}})}},2000)</script></section>')
        return h + ('<ol class="buoc">'
                    f'<li><b>Cài Telegram trên điện thoại</b> (có rồi thì bỏ qua). Quét mã bằng camera điện thoại, máy tự mở đúng chợ ứng dụng.'
                    f'<div class="qr">{_qr(TAI_TG, "Tải Telegram")}</div><a class="nut phu2" href="{TAI_TG_IOS}" target="_blank">iPhone</a>'
                    f'<a class="nut phu2" href="{TAI_TG_AND}" target="_blank">Android</a><a class="nut phu2" href="{TAI_TG_MAY}" target="_blank">Telegram cho máy tính</a></li>'
                    f'<li><b>Tạo bot riêng của bạn</b> (1 phút). Bấm nút dưới, trang Telegram mở ngay trên máy tính này; lần đầu nó hiện mã QR, mở Telegram trên điện thoại, vào <i>Cài đặt › Thiết bị › Kết nối thiết bị</i> rồi quét.'
                    f'<br><a class="nut" href="{BOTFATHER_WEB}" target="_blank">Mở BotFather trên máy tính</a>'
                    f'<div class="qr">{_qr(BOTFATHER, "Hoặc quét để mở trên điện thoại")}</div>'
                    'Trong BotFather: gửi <code>/newbot</code> → gõ tên bot, ví dụ <code>Video của tôi</code> → gõ tên đuôi kết thúc bằng <code>bot</code>, ví dụ <code>tiemtoc_video_bot</code>. BotFather trả về một dòng mã dài dạng <code>123456:ABC…</code>: chép dòng đó.</li>'
                    '<li><b>Dán mã vào đây</b>. Mã chỉ lưu trong máy bạn, không gửi đi đâu.' + _o_ma() + '</li></ol></section>')

    def _o_ma():
        return ((f'<p class="do">{html.escape(kq["loi"])}</p>' if kq["loi"] else "") +
                f'<form method="post" action="/{khoa}"><input name="t" type="password" autocomplete="off" required placeholder="Dán mã bot vào đây" aria-label="Mã bot">'
                '<button style="margin-top:10px">Nối bot</button></form>')

    def the_khac():
        from drive_helper import detect_desktop_drive_dir, has_rclone_remote
        dr = bool(detect_desktop_drive_dir() or has_rclone_remote()); gh = _gh()
        d = ('<section class="the" id="drive"><h2>☁️ Google Drive: cất video và kho lên mạng</h2>'
             '<div class="loi"><b>Nối xong bạn được gì</b><ul><li>Video đã dựng, kịch bản, kho cảnh trám có bản sao trên mạng: hỏng máy, mất máy vẫn còn.</li>'
             '<li>Mở trên điện thoại hoặc máy khác, gửi link cho thợ, cho khách.</li></ul></div>' +
             ('<p class="xong">Đã thấy Google Drive trên máy. Nói với Claude: “sao lưu kho”.</p>' if dr else
              f'<ol class="buoc"><li>Tải Google Drive cho máy tính, cài như phần mềm thường.<br><a class="nut" href="{TAI_DRIVE}" target="_blank">Tải Google Drive</a></li>'
              '<li>Mở Google Drive, đăng nhập bằng Gmail của bạn. Xong là máy tự nhận, không cần mã nào.</li></ol>') + '</section>')
        g = ('<section class="the" id="github"><h2>🌐 GitHub: biến kịch bản, tài liệu thành link trang web</h2>'
             '<div class="loi"><b>Nối xong bạn được gì</b><ul><li>Kịch bản, bảng giá, trang giới thiệu dịch vụ thành <b>một đường link</b>, mở đẹp trên điện thoại.</li>'
             '<li>Gửi link qua Zalo, Messenger cho khách hoặc nhân viên, sửa nội dung là link tự cập nhật.</li><li>Miễn phí. Lưu ý: trang đưa lên là công khai, ai có link đều xem được.</li></ul></div>' +
             ('<p class="xong">Đã đăng nhập GitHub trên máy. Nói với Claude: “cho tôi link trang này”.</p>' if gh == "da_noi" else
              f'<ol class="buoc"><li>Tạo tài khoản GitHub (dùng Gmail của bạn, 2 phút).<br><a class="nut" href="{GH_DANG_KY}" target="_blank">Tạo tài khoản GitHub</a></li>' +
              (f'<li>Cài công cụ GitHub cho máy tính.<br><a class="nut phu2" href="{GH_CLI}" target="_blank">Tải GitHub CLI</a> <small>hoặc nói với Claude “cài GitHub giúp tôi”.</small></li>' if gh == "chua_cai" else "") +
              '<li>Nói với Claude: <b>“đăng nhập GitHub giúp tôi”</b>. Một trang GitHub mở ra, bạn bấm <b>Authorize</b> là xong.</li></ol>') + '</section>')
        return d + g

    def toan_trang():
        dau = '<h1>Kết nối điện thoại và mạng</h1><p class="phu">Cả ba đều tuỳ chọn và miễn phí. Làm cái nào bạn cần, bỏ qua cái còn lại. Xong thì đóng trang, quay lại Claude.</p>'
        return dau + the_tg() + (the_khac() if day_du else "") + f'<form method="post" action="/{khoa}/dong"><button class="nut phu2" style="background:#1b1d21">Xong, quay lại Claude</button></form>'

    def nhan_chat(tk):
        for u in reversed((tg_api.tg_call(tk, "getUpdates", {"timeout": 0}).get("result") or [])):
            c = (u.get("message") or {}).get("chat") or {}
            if c.get("type") == "private": return c
        return None

    def luu(tk, chat):
        d = nen.cau_hinh(); d.update(bot_token=tk, owner_chat_id=chat["id"]); f = nen.K5 / "config.json"; nen.ghi(f, d)
        if not nen.WIN: f.chmod(0o600)
        tg_api.tg_send_text(tk, chat["id"], "Đã nối xong K5. Từ giờ dựng xong video nào, máy tự gửi về đây.")
        kq["tk"] = ""; kq["xong_bot"] = kq["bot"]
        if not day_du: xong.set()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def tra(self, t, ma=200, loai="text/html; charset=utf-8"):
            b = t if isinstance(t, bytes) else trang(t); self.send_response(ma); self.send_header("Content-Type", loai); self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def chuyen(self, dich):
            self.send_response(303); self.send_header("Location", dich); self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", "0"); self.end_headers()
        def do_GET(self):
            duong = urllib.parse.urlsplit(self.path).path
            if duong == f"/{khoa}/cho":
                ok = False
                if kq["tk"]:
                    c = nhan_chat(kq["tk"])
                    if c: luu(kq["tk"], c); ok = True
                else: ok = bool(kq.get("xong_bot"))
                return self.tra(_j.dumps({"ok": ok}).encode(), loai="application/json")
            if duong != f"/{khoa}": return self.tra("Không có trang này.", 404)
            self.tra(toan_trang())
        def do_POST(self):
            duong = urllib.parse.urlsplit(self.path).path
            n = min(4096, int(self.headers.get("Content-Length", 0))); than = self.rfile.read(n).decode()
            if duong == f"/{khoa}/dong":
                xong.set(); return self.tra("<section class=the><h1>Xong rồi</h1><p>Đóng tab này và quay lại Claude.</p></section>")
            if duong == f"/{khoa}/thu":
                tk, chat = tg_api.resolve_bot_credentials()
                if tk and chat: tg_api.tg_send_text(tk, chat, "Tin thử từ K5: nối vẫn chạy tốt.")
                return self.chuyen(f"/{khoa}#tg")
            if duong != f"/{khoa}": return self.tra("Không có trang này.", 404)
            t = urllib.parse.parse_qs(than).get("t", [""])[0].strip(); kq["loi"] = ""
            me = tg_api.tg_call(t, "getMe")
            if not me.get("ok"): kq["loi"] = "Mã chưa đúng. Chép lại nguyên dòng mã BotFather gửi (dạng 123456:ABC…)."; return self.chuyen(f"/{khoa}#tg")
            kq["bot"] = me["result"].get("username", "")
            c = nhan_chat(t)
            if c: luu(t, c); return self.chuyen(f"/{khoa}#tg")
            kq["tk"] = t; return self.chuyen(f"/{khoa}#tg")

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    u = f"http://127.0.0.1:{s.server_port}/{khoa}"; print("Trang kết nối đang mở trên trình duyệt máy này:", u, flush=True); webbrowser.open(u)
    ok = xong.wait(1200 if day_du else 900); time.sleep(.5); s.shutdown()
    bot = kq.get("xong_bot") or ""
    if bot: print(f"ĐÃ NỐI Telegram: bot @{bot}. Dựng xong video sẽ tự gửi về.")
    elif day_du: print("Đã đóng trang kết nối." + ("" if tg_api.resolve_bot_credentials()[0] else " Telegram chưa nối."))
    else: print("Chưa nối được. Chạy lại lệnh khi sẵn sàng.")
    return 0 if (bot or day_du) else 1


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
