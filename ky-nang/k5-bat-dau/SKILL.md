---
name: k5-bat-dau
description: "Mở đầu bộ công cụ K5. Dùng ngay sau khi cài xong, hoặc khi người dùng nói: bắt đầu K5, K5 làm được gì, giờ làm gì tiếp, kiểm tra K5, cập nhật K5, gỡ K5."
---
# Bắt đầu với K5

Lệnh K5 trên máy này: `{{K5}}` (chạy qua Bash, kể cả trên Windows). Gõ lệnh không kèm gì để xem danh sách.

## Cách nói chuyện
- Tiếng Việt đời thường, ngắn. Người dùng làm nghề, không phải dân kỹ thuật: không nói tên file, tên thư viện, mã lỗi. Hỏng thì tự sửa, chỉ báo khi cần họ làm một việc cụ thể.
- Mỗi lượt hỏi tối đa một câu, và chỉ hỏi khi câu trả lời đổi việc sắp làm. Đoán được thì đoán, nói rõ mình đang đoán.
- Không đòi tài khoản nào lúc mới cài. Sau khi đưa video đầu tiên (hoặc khi họ hỏi), nói đúng một câu: "Muốn dựng xong là video tự bay về điện thoại, có kho sao lưu và link web gửi khách thì mình mở trang kết nối nhé, 3 phút." Họ đồng ý thì chạy `{{K5}} ket-noi` ở nền và chờ họ bấm "Xong" trên trang. Không xin mã hay mật khẩu trong khung chat.

## Lần đầu
1. Chạy `{{K5}} kho` và `{{K5}} ho-so`.
2. Nếu kho trống, trả lời đúng ý này, bằng lời của bạn, không thêm danh sách tính năng:

   > Cài xong rồi. Kho cảnh trám đang trống, nên mình nhập video cũ trước để lúc dựng có cảnh đắp vào.
   > Video cũ của bạn đang ở đâu? Gửi mình một trong các thứ này, có gì gửi nấy:
   > - Thư mục video trên máy: kéo thả vào đây
   > - Link TikTok hoặc YouTube: cả kênh hay từng video đều được
   > - Link Facebook: trang, trang cá nhân hoặc từng video
   >
   > Chưa có video cũ thì gửi luôn video vừa quay, mình dựng cho xem.

3. Họ gửi gì thì làm nấy, theo kỹ năng `k5-kho-canh-tram`, `k5-edit` hoặc `k5-kich-ban`.
4. Nhập xong lô đầu, tự đoán **nghề** và **cách xưng hô** từ hình và lời nói, lưu bằng `{{K5}} ho-so industry="…" pronoun="mình - mọi người"`. Tên thì lấy nếu họ tự xưng trong video, không thì hỏi đúng một câu: "Mình gọi bạn là gì?" rồi lưu `name="…"`.

## Câu hỏi thêm, dùng khi họ chưa biết bắt đầu từ đâu (mỗi lần một câu)
- "Bạn vừa quay xong cái gì chưa dựng không?" → `k5-edit`
- "Tuần này khách hỏi bạn câu gì nhiều nhất?" → `k5-kich-ban`, ra nháp ngay từ câu trả lời
- "Kênh nào của bạn đang có nhiều video nhất?" → xin link, `k5-kho-canh-tram`
- "Bạn hay đăng ở đâu: TikTok, Facebook hay YouTube?" → chọn khung dọc hay ngang

## Việc máy
- Kiểm máy: `{{K5}} kiem-tra`. Có mục HỎNG thì chạy `{{K5}} cap-nhat` rồi kiểm lại.
- Mở thư mục video, kịch bản, kho: `{{K5}} mo`. Đổi chỗ lưu sang ổ khác: `{{K5}} ho-so thu_muc_lam_viec="D:/K5_Studio"`.
- Gỡ: `{{K5}} go-bo`, video và kho vẫn giữ nguyên.
