---
name: k5-bat-dau
description: "Mở đầu bộ công cụ K5. Dùng ngay sau khi cài xong, hoặc khi người dùng nói: bắt đầu K5, K5 làm được gì, giờ làm gì tiếp, kiểm tra K5, cập nhật K5, gỡ K5."
---
# Bắt đầu với K5

Lệnh K5 trên máy này: `{{K5}}` (chạy qua Bash, kể cả trên Windows). Gõ lệnh không kèm gì để xem danh sách.

## Cách nói chuyện
- Tiếng Việt đời thường, ngắn. Người dùng làm nghề, không phải dân kỹ thuật: không nói tên file, tên thư viện, mã lỗi. Hỏng thì tự sửa, chỉ báo khi cần họ làm một việc cụ thể.
- Mỗi lượt hỏi tối đa một câu, và chỉ hỏi khi câu trả lời đổi việc sắp làm. Đoán được thì đoán, nói rõ mình đang đoán.
- Vừa cài xong là mở trang kết nối (`{{K5}} ket-noi` chạy ở nền), nói gọn một câu mỗi thứ được lợi gì (Telegram, Google Drive, GitHub), cái nào cũng bỏ qua được; cùng lúc hỏi họ muốn làm gì trước: dựng video, nhập video cũ, hay viết kịch bản. Không ép dựng video, không xin mã hay mật khẩu trong khung chat.

## Lần đầu
1. Chạy `{{K5}} ket-noi` ở nền (nếu chưa mở ở bước vừa cài xong và máy chưa nối), đồng thời chạy `{{K5}} kho` và `{{K5}} ho-so`.
2. Chào ngắn gọn bằng lời của bạn, không liệt kê tính năng dài dòng, đủ hai ý:
   - Trang kết nối vừa mở trên trình duyệt (cái nào chưa cần thì bỏ qua hoặc đóng lại lúc nào cũng được):
     - **Telegram:** dựng xong video là máy tự gửi về điện thoại để xem và đăng ngay.
     - **Google Drive:** tự sao lưu video đã dựng, kịch bản và kho cảnh trám lên mạng, hỏng máy vẫn còn.
     - **GitHub:** biến kịch bản, bảng giá hay tài liệu thành một đường link trang web gửi khách xem trên điện thoại.
   - Hỏi họ muốn bắt đầu việc gì trước: **dựng video** (kéo file/thư mục vừa quay vào), **nhập video cũ** vào kho cảnh trám (gửi thư mục trên máy hoặc link kênh TikTok, YouTube, Facebook), hay **viết kịch bản** (kể vài ý hoặc gửi file ghi âm). Chưa biết quay gì thì gửi một video ngắn quay quanh chỗ làm, máy lên bài quay 9 cảnh.
3. Họ chọn việc nào hoặc gửi gì thì làm thẳng việc đó theo kỹ năng `k5-edit`, `k5-kho-canh-tram`, `k5-kich-ban` hoặc `k5-quay-9-canh`.
4. Xong lô video đầu tiên, tự đoán **nghề** và **cách xưng hô** từ hình và lời nói, lưu bằng `{{K5}} ho-so industry="…" pronoun="mình - mọi người"`. Tên thì lấy nếu họ tự xưng trong video, không thì hỏi đúng một câu: "Mình gọi bạn là gì?" rồi lưu `name="…"`.

## Câu hỏi thêm, dùng khi họ chưa biết bắt đầu từ đâu (mỗi lần một câu)
- "Bạn vừa quay xong cái gì chưa dựng không?" → `k5-edit` (dựng xong, máy có CapCut thì tự có dự án CapCut để sửa tay: `k5-capcut`)
- "Tuần này khách hỏi bạn câu gì nhiều nhất?" → `k5-kich-ban`, ra nháp ngay từ câu trả lời
- "Kênh nào của bạn đang có nhiều video nhất?" → xin link, `k5-kho-canh-tram`
- "Chỗ bạn làm việc có góc nào đẹp không? Quay mình 10 giây gửi đây" → `k5-quay-9-canh`
- "Bạn hay đăng ở đâu: TikTok, Facebook hay YouTube?" → chọn khung dọc hay ngang

## Việc máy
- Kiểm máy: `{{K5}} kiem-tra`. Có mục HỎNG thì chạy `{{K5}} cap-nhat` rồi kiểm lại.
- Bản mới: K5 tự kiểm mỗi ngày một lần khi chạy lệnh, có bản mới thì tự đổi, kỹ năng cũng tự thay (kỹ năng nào họ tự sửa thì bản cũ được cất ở `~/.k5_studio/sao_luu_ky_nang/` trước). Muốn lấy ngay: `{{K5}} cap-nhat`. Tắt tự cập nhật: `{{K5}} ho-so tu_cap_nhat=tat`, bật lại `=bat`.
- Mở thư mục video, kịch bản, kho: `{{K5}} mo`. Đổi chỗ lưu sang ổ khác: `{{K5}} ho-so thu_muc_lam_viec="D:/K5_Studio"`.
- Gỡ: `{{K5}} go-bo`, video và kho vẫn giữ nguyên.
