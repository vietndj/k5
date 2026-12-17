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

## Trang kết nối (cả ba trong một)
`{{K5}} ket-noi` (chạy nền): mở trang trên máy họ, mỗi mục ghi rõ nối xong được gì, có link tải app, mã QR quét bằng điện thoại, tự nhận khi xong. Dùng khi họ hỏi "nối điện thoại", "nhận video trên điện thoại", "có link web", hoặc sau video đầu tiên (xem `k5-bat-dau`).

## Telegram
Đã nối thì **dựng xong video nào máy tự gửi về Telegram** (file trên 50 MB gửi bản nén xem nhanh). Tắt: `{{K5}} ho-so tu_gui_telegram=tat`, bật lại `=bat`.
1. `{{K5}} noi-telegram` hoặc `{{K5}} ket-noi` (chạy nền). Một trang mở trên trình duyệt máy họ, hướng dẫn ba bước tạo bot, có QR tải app; dán mã xong trang tự chờ họ bấm Start bot. **Họ tự dán mã vào trang đó.** Đừng xin mã trong khung chat. Họ lỡ dán vào chat thì nhắc họ đổi mã mới ở BotFather.
2. Gửi video hoặc kịch bản: `{{K5}} gui ship "<file>" --caption "<một dòng>"`. Lệnh này cất Drive nếu có và gửi Telegram nếu có.
3. Gửi một link: `{{K5}} gui send-link "<link>"`.

## Lấy file từ Drive về
`{{K5}} gui download "<link Drive>"`. Link phải để chế độ ai có link cũng xem được.
