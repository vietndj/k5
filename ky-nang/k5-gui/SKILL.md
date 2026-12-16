---
name: k5-gui
description: "Cất video, kịch bản, kho cảnh trám lên Google Drive và gửi về Telegram của người dùng. Dùng khi họ nói: gửi về điện thoại, gửi Telegram, đưa lên Drive, sao lưu kho, nối Telegram, nối Google Drive, lấy file từ link Drive."
---
# Gửi và cất

Lệnh: `{{K5}}`. Cả hai đều tuỳ chọn. Chỉ nối khi họ muốn dùng, chỉ gửi khi họ bảo gửi.

## Google Drive
1. Cài Google Drive cho máy tính từ google.com/drive/download, đăng nhập. Xong là máy tự nhận, không cần mã nào.
2. `{{K5}} gui status` để xem đã nhận chưa.
3. Cất kho và kịch bản: `{{K5}} sao-luu`. Kèm cả video đã dựng: `{{K5}} sao-luu --video`. Chạy lại chỉ chép file mới.

## Telegram
1. `{{K5}} noi-telegram` (chạy nền). Một trang mở trên trình duyệt máy họ, hướng dẫn ba bước tạo bot. **Họ tự dán mã vào trang đó.** Đừng xin mã trong khung chat. Họ lỡ dán vào chat thì nhắc họ đổi mã mới ở BotFather.
2. Gửi video hoặc kịch bản: `{{K5}} gui ship "<file>" --caption "<một dòng>"`. Lệnh này cất Drive nếu có và gửi Telegram nếu có.
3. Gửi một link: `{{K5}} gui send-link "<link>"`.

## Lấy file từ Drive về
`{{K5}} gui download "<link Drive>"`. Link phải để chế độ ai có link cũng xem được.
