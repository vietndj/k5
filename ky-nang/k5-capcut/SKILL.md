---
name: k5-capcut
description: "Đưa video K5 đã dựng thành dự án CapCut để sửa tay: đủ từng cảnh, tiếng nói, nhạc, phụ đề, tiêu đề. Dùng khi người dùng nói: chuyển sang CapCut, mở trong CapCut, đưa vào CapCut, làm dự án CapCut, sửa tiếp bằng CapCut."
---
# Chuyển sang CapCut

Lệnh: `{{K5}}`. Máy không render gì thêm, chỉ tạo dự án nháp trỏ vào file gốc.

## Tự động
Máy có CapCut thì **dựng xong video nào máy tự tạo dự án CapCut**, log in `CapCut: đã tạo dự án "<tên>" — mở CapCut là thấy`. Tắt: `{{K5}} ho-so tu_capcut=tat`, bật lại `=bat`.

## Tạo bằng tay
- Video mới nhất: `{{K5}} capcut`
- Video cụ thể: `{{K5}} capcut "<video.mp4 | video.timeline.json | ke_hoach_*.json>"` (thêm `--ten "<tên dự án>"` nếu muốn)
- Video ngoài K5 (không có timeline): vẫn được, ra dự án một đoạn.

Báo họ: mở CapCut, dự án nằm đầu danh sách với đúng tên trên. Đang mở CapCut sẵn thì đóng hẳn rồi mở lại mới thấy.

## Máy không có CapCut
Log in `máy chưa có CapCut`. Nói: cài CapCut bản máy tính (capcut.com), mở một lần cho nó tạo thư mục dự án, rồi chạy `{{K5}} capcut`. Thư mục dự án để chỗ lạ thì đặt biến môi trường `K5_CAPCUT_DIR` trỏ tới thư mục `com.lveditor.draft`.

## Trong CapCut có gì, sửa thế nào
- Track hình: từng cảnh đúng giây gốc, đã phóng và đặt vị trí như bản K5 (cảnh trám nằm luôn trên track này). Kéo mép để dài ngắn, bấm cảnh rồi Thay thế để đổi cảnh.
- Track tiếng nói: một đoạn liền đã ghép (hình để tiếng 0). Track nhạc: âm lượng nhỏ dưới lời, lặp nếu nhạc ngắn.
- Phụ đề (phông Be Vietnam Pro, đủ dấu): sửa chữ trực tiếp; tiêu đề và thẻ kết thúc nằm trên track chữ riêng.
- Màu: CapCut lấy file gốc nên **chưa có màu K5**. Cần màu giống bản K5 thì chỉnh trong CapCut, hoặc sửa `ke_hoach.json` rồi `{{K5}} dung` lại (máy có cache, chỉ dựng khúc đổi).
- Xuất: nút Xuất trong CapCut như bình thường.
