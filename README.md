# K5 Studio: bộ công cụ làm video cho Claude

Cài một lần, rồi nói chuyện với Claude để nhập kho cảnh trám, dựng video nhiều máy quay, ra kịch bản nháp, xuất trang web. Chạy trên Windows 10/11 và Mac, không cần quyền quản trị, không cần tạo tài khoản nào.

## Cài
Mở app Claude, vào mục **Code**, nhắn: `vào k5.fedu.vn/cai cài giúp tôi`.

Hoặc tự chạy:

**Mac**
```bash
curl -fsSL https://raw.githubusercontent.com/vietndj/k5/main/cai.sh | bash
```
**Windows**
```bash
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/vietndj/k5/main/cai.ps1 | iex"
```

## Bộ cài đụng vào đâu
- `~/.k5_studio`: Python riêng, ffmpeg, thư viện (khoảng 0,8 GB).
- `~/.claude/skills/k5-*`: 8 kỹ năng cho Claude. Kỹ năng khác giữ nguyên.
- `~/K5_Studio`: video và kho cảnh của bạn. Gỡ bộ công cụ không xoá thư mục này.

Gỡ: `~/.k5_studio/k5 go-bo`. Cập nhật: tự lấy bản mới mỗi ngày một lần khi dùng; muốn lấy ngay thì `~/.k5_studio/k5 cap-nhat`, tắt tự cập nhật bằng `~/.k5_studio/k5 ho-so tu_cap_nhat=tat`. Kỹ năng bạn tự sửa được cất bản cũ ở `~/.k5_studio/sao_luu_ky_nang/` trước khi thay.

## Tám kỹ năng
| Kỹ năng | Nói với Claude |
|---|---|
| k5-bat-dau | "bắt đầu", "cập nhật K5" |
| k5-kho-canh-tram | "nhập kho từ link này", "tìm cảnh đang rót trà" |
| k5-edit | "edit video này", "edit nhanh" (không lời: cắt theo hành động, khớp nhạc) |
| k5-kich-ban | "viết cho tôi kịch bản về…" |
| k5-trang-html | "làm trang web từ bài này" |
| k5-gui | "gửi video lên Drive", "gửi Telegram" |
| k5-capcut | "chuyển sang CapCut", "mở trong CapCut" |
| k5-quay-9-canh | "quay gì ở chỗ này", gửi video 10 giây quanh chỗ làm |

Google Drive, Telegram và GitHub chỉ được hỏi tới khi bạn dùng đúng việc cần chúng.

## Ghi công
Xem [GIAY_PHEP_BEN_THU_BA.md](GIAY_PHEP_BEN_THU_BA.md).
