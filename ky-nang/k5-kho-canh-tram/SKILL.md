---
name: k5-kho-canh-tram
description: "Kho cảnh trám: nhập video cũ từ thư mục hoặc link TikTok, Facebook, YouTube; tự cắt cảnh đẹp, gắn nhãn hợp câu nào, cảm xúc nào; tìm cảnh; xem kho. Dùng khi người dùng gửi link video hoặc kênh để lấy về, nói: nhập kho, cảnh trám, kho cảnh, tải video này về, tìm cảnh hợp câu, xem kho, kho có gì."
---
# Kho cảnh trám

Lệnh: `{{K5}}`. Video gốc của người dùng chỉ đọc, không sửa, không xoá.

## Nhập
```bash
{{K5}} nhap "<thư mục hoặc file>" "<link>" …
```
- Lệnh dài hơn 2 phút thì chạy nền, báo một câu là đang nhập bao nhiêu video.
- Kênh nhiều video: mặc định lấy 30 video mới nhất, thêm `--toi-da-clip 100` nếu họ muốn hết.
- Video đã nhập thì máy tự bỏ qua, chạy lại bao nhiêu lần cũng được.
- Máy bỏ cảnh người đang nói vào ống kính. Họ muốn giữ thì thêm `--giu-mat`.

**Link trang hoặc hồ sơ Facebook:** lệnh trên chỉ tải được từng video, không tự liệt kê cả trang. Làm như sau:
1. Mở trang đó ở mục Reels hoặc Video bằng trình duyệt trong Claude. Facebook đòi đăng nhập thì nhờ họ tự đăng nhập trên trình duyệt, không hỏi mật khẩu.
2. Cuộn trang, gom link dạng `/reel/…`, `/videos/…`, `/watch?v=…`. Lấy khoảng 30 link đầu rồi báo số lượng.
3. Đưa cả loạt link vào `nhap`.
Không có trình duyệt thì nhờ họ dán link từng video. Video riêng tư thì nhờ họ tải file về máy rồi kéo vào.

Chỉ nhập video của chính họ hoặc video họ được phép dùng. Link rõ ràng của người khác thì hỏi lại một câu trước khi lấy.

## Gắn nhãn (bắt buộc làm ngay sau khi nhập)
1. Mở từng lưới ảnh máy in ra ở mục "Lưới ảnh chờ nhãn". Mỗi ô là một cảnh: ba khung đầu, giữa, cuối, mã `ct…` ở trên.
2. Nhìn hình rồi viết file JSON, đủ mọi mã trong lưới:
```json
{"ct0001": {"mo_ta": "tay thợ chải màu lên lọn tóc, cận", "loai": "thao tác", "hop_cau": ["làm kỹ từng bước", "khách không thấy phần này"], "cam_xuc": ["tỉ mỉ", "yên tâm"], "co_chu": false},
 "ct0002": {"bo": true, "ly_do": "mờ, rung"}}
```
- `mo_ta`: chỉ điều nhìn thấy, có chủ thể, hành động, cỡ cảnh.
- `loai`: một trong `thao tác`, `khách hàng`, `không gian`, `sản phẩm`, `trước sau`, `đời thường`, `con số`, `đường phố`.
- `hop_cau`: 2 đến 4 câu nói ngắn mà cảnh này đắp lên thì thuyết phục, viết như lời người làm nghề này nói thật.
- `co_chu`: true nếu hình dính phụ đề hay chữ cũ, vì lúc dựng sẽ bị chồng chữ.
- Bỏ (`bo`) cảnh mờ, rung, lộ thông tin riêng của khách, hoặc không nói lên điều gì.
3. `{{K5}} gan-nhan <file.json>`, rồi `{{K5}} xem-kho` để mở trang xem.
4. Báo gọn: kho có bao nhiêu cảnh, mạnh loại nào, **thiếu loại nào nên quay thêm** (2 đến 3 cảnh cụ thể, quay được ở chỗ họ làm).

## Tìm cảnh
`{{K5}} tim "<câu nói>" --chieu dọc --cam-xuc "yên tâm"`. Kết quả theo chữ có thể sót, nên kho dưới 300 cảnh thì chạy `{{K5}} kho --liet-ke` rồi tự chọn theo nghĩa.
