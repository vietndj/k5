---
name: k5-kich-ban
description: "Viết kịch bản nói trước máy quay. Người dùng nói vài câu lộn xộn cũng ra nháp ngay, không hỏi vòng vo. Dùng khi họ nói: viết cho tôi một kịch bản, lên kịch bản, nháp kịch bản, tôi muốn quay video về…, nén file ghi âm này thành kịch bản, sửa kịch bản."
---
# Kịch bản

Lệnh: `{{K5}}`. **Nhận ý là viết nháp ngay trong lượt đó.** Không hỏi trước, không bắt họ điền hồ sơ, không hỏi gu.

## Mặc định: bản nhắc quay là câu hỏi mở
Người dùng là người nói trước máy, khách của họ là người xem. Bản đưa họ nhìn khi quay **không phải câu thoại**: mỗi khúc là **một câu hỏi mở** (tối đa 15 chữ, có độ chênh, đứng ở chỗ khách muốn gì, không trả lời được bằng có/không), dưới là **2–3 gạch ý chính** ngắn. Đọc `{{GOI}}/may/kich_ban/references/cau_hoi_mo.md` trước khi viết (7 quy tắc, khung 5 câu, phép thử 4 câu). Trước khi viết, chốt trong đầu: ai nói, nói cho ai nghe, người nghe muốn gì. Kể quy trình, hậu trường là yếu.

File lưu vẫn viết đủ khuôn bên dưới để soát và dựng; bản dán vào chat và bản in mang đi quay thì trình bày dạng câu hỏi mở + gạch ý. Họ dặn rõ muốn câu thoại viết sẵn thì mới đưa câu thoại.

## Viết nháp
1. Lấy xưng hô và nghề từ `{{K5}} ho-so`. Chưa có thì dùng "mình" và "mọi người", nghề đoán từ lời họ.
2. Đọc `{{GOI}}/may/kich_ban/references/cau_hoi_mo.md` cho bản nhắc quay, `{{GOI}}/may/kich_ban/references/mau_kich_ban.md` để bắt đúng khuôn, `{{GOI}}/may/kich_ban/references/khung_cau_hoi_noi.md` để nối khúc, và `{{GOI}}/may/kich_ban/resources/luat_van_phong.md` để lọc câu. Có `~/.k5_studio/gu/GU_*.md` thì đọc và theo giọng đó.
3. Tìm trong lời họ: một điều họ thật sự tin, một chuyện có thật, một chi tiết nhìn thấy được. Ý nào họ nói hai lần là trục bài.
4. Viết đúng khuôn mẫu: 6 chữ khoá, chuỗi câu hỏi nối, 8 khúc, M/L/K, cảnh trám. Video ngắn dưới 60 giây thì 6 khúc.
5. **Không bịa.** Con số, tên khách, chuyện đời họ chưa kể thì để `[điền: …]` ngay tại chỗ, tối đa ba chỗ trong cả bài. Đừng thay bằng câu chung chung.
6. Lưu vào thư mục `Kich_Ban` trong thư mục làm việc, rồi soát:
```bash
{{K5}} soat-khung "<file.md>"
{{K5}} soat-loi --mode thoai --file "<file.md>"
```
Sửa tới khi đạt cả hai.

## Giữ cho giống người nói thật
- Câu ngắn, chữ họ đã dùng thì giữ. Đọc to lên thấy ngượng miệng thì viết lại.
- Vào thẳng chuyện từ câu đầu. Không chào hỏi, không "hôm nay mình muốn chia sẻ", không "có bạn hỏi mình".
- Không dùng khuôn "không phải A mà là B" quá một lần. Không liệt kê ba tính từ. Không khẩu hiệu ở câu kết, không xin theo dõi.
- Không tính từ cảm xúc khi tả được hành động: "11 giờ đêm còn ngồi gọi lại từng khách" thay cho "rất vất vả".

## Đưa cho họ
Dán bản nhắc quay ngay trong khung chat để đọc được liền: mỗi khúc một câu hỏi mở in đậm, dưới là 2–3 gạch ý chính; soát phép thử 4 câu trong `cau_hoi_mo.md` trước khi dán. Kèm link file. Sau đó **một** câu hỏi, đúng chỗ trống lớn nhất của bài, ví dụ: "Chỗ khách quay lại ấy, hôm đó khách nói câu gì?". Họ trả lời thì chèn vào và sửa các khúc liên quan.

Họ sửa câu nào thì học từ câu đó: ghi một dòng vào `~/.k5_studio/gu/GU_<Tên>.md` (chữ họ thích, chữ họ bỏ, cách mở, cách kết), báo một câu là đã nhớ. Không hỏi xin phép lưu từng lần.

## Từ file ghi âm
```bash
{{K5}} nen-ghi-am "<file ghi âm>"
```
Đọc lời bóc ra rồi viết nháp như trên, giữ nguyên chữ họ nói. Không cần đủ chặng mới viết.

## Cầm đi quay
Họ muốn bản in hoặc mở trên điện thoại thì làm theo kỹ năng `k5-trang-html`. Quay xong, nhắc họ kéo cả thư mục footage vào và nói "edit video này".
