---
name: k5-edit
description: "Dựng video từ footage thô: một máy hoặc 2-4 máy quay cùng lúc (tự khớp bằng tiếng), tự cắt chỗ nghỉ, đổi góc, đắp cảnh trám, phụ đề, nhạc, chỉnh màu; ra một bản xem ngay rồi gợi ý kiểu khác. Dùng khi người dùng nói: edit video này, edit nhanh, dựng video, cắt video, ghép các góc máy, làm video từ thư mục này. Video không lời (toàn cảnh trám) thì chạy `{{K5}} theo-nhac`: máy cắt theo hành động, khớp phách nhạc."
---
# Dựng video

Lệnh: `{{K5}}`. **Ra một bản xem được trước, hỏi sau.** Không hỏi kiểu dựng, thời lượng hay nhạc trước khi có bản đầu. Họ đã nói muốn gì thì làm theo đúng điều đó.

**Lối tắt "edit nhanh":** người dùng gửi video không lời (quay một mạch chuỗi hoạt động: làm bánh, nấu, làm tóc, làm móng…) hoặc nói "edit nhanh" → bỏ qua bước 1–3, chạy ngay:
```bash
{{K5}} theo-nhac "<file hoặc thư mục>" --ten "<tên ngắn>"
```
Máy tự đo khoảng máy đứng yên để cắt bỏ khúc vừa đặt máy và 1,5 giây cuối lúc người đứng dậy tiến tới bê máy; mỗi góc máy yên chỉ giữ một nhát liền lúc tay đang làm (không cắt đôi một góc tĩnh thành nhiều nhát giật), giữ đúng thứ tự thời gian gốc, cắt khớp phách nhạc, khung dọc 9:16, không chèn chữ, rồi tạo luôn dự án CapCut "K5 <tên>" để đổi nhạc hay kéo nhát. Báo video dài bao nhiêu, mấy cảnh, tên nhạc, và nhắc mở CapCut nếu muốn chỉnh. Không tự thêm chữ trừ khi họ xin.

## 1. Đọc footage
```bash
{{K5}} quet "<thư mục hoặc các file>" --ten "<tên ngắn>"
```
Chạy nền nếu nhiều clip. Máy tự khớp các máy quay theo tiếng (không cần giờ máy đúng), gom thành nhóm `n1, n2…`, bóc lời, làm lưới ảnh. Xong thì:
- Đọc `loi.txt`: lời nói có mốc giây theo từng nhóm, danh sách các cảnh nếu một file có nhiều cảnh bên trong, và dòng `Khoảng máy yên cXX: [tu-den s]` (vùng máy đã đặt cố định, sạch khúc đặt và nhấc máy).
- Xem hết các `luoi_*.jpg`: clip một cảnh là một ô bốn khung (`c01…`); clip quay liền nhiều cảnh (cắt cứng hoặc lia máy nhanh) được tách thành **ô riêng cho từng cảnh** với nhãn gọi được ngay dạng `c01@12.40` kèm độ dài. Ghi nhớ cảnh nào là người nói, cảnh nào là cảnh trám đẹp, cảnh nào rung/nhoè/hỏng để bỏ.
- Lời bóc sai nhiều thì quét lại với `--bo-nghe medium`.

## 2. Chọn lời rồi viết kế hoạch
Đọc hết lời trước khi chọn. Chọn như người biên tập:
- **Mở bằng câu mạnh nhất** trong toàn bộ lời, không mở bằng câu chào.
- Giữ một mạch: chuyện gì → vì sao → làm thế nào hoặc kết quả. Bỏ câu nói vấp, nói lại, lan man, câu nói với người quay phim.
- Một ý nói nhiều lần thì lấy lần gọn và tự tin nhất.
- Cắt tại ranh giới câu, lấy mốc giây trong `loi.txt`. Đoạn ghép lại phải nghe liền, không đổi nghĩa lời họ.
- Dài bản đầu: 45 đến 90 giây nếu đủ lời hay. Ít lời hay thì ngắn hơn, không kéo cho dài.

Viết `ke_hoach.json` vào thư mục phiên:
```json
{
 "ten": "ba loi nhuom toc tai nha", "phien": "<thư mục phiên máy in ra>",
 "khung": "9:16", "tieu_de": "Ba lỗi khi nhuộm tóc ở nhà", "ket_thuc": "Theo dõi để xem lỗi thứ tư", "nhac": "focus", "sac": "tu_nhien", "nhip": 5,
 "sua_chu": {"chữ nghe sai": "chữ đúng"}, "nhan_manh": ["từ khoá"],
 "doan": [
  {"nhom": "n1", "tu": 42.1, "den": 51.8, "goc": "auto", "canh_tram": [{"id": "c07@12", "tai": 45.0, "dai": 3, "tam": [0.72, 0.55]}, {"id": "ct0012", "tai": 49.2, "dai": 2.5}]},
  {"hinh": "c11", "tu": 3, "dai": 2.5, "tam": [0.35, 0.6], "giu_tieng": true},
  {"nhom": "n1", "tu": 60.4, "den": 74.0}
 ]
}
```
- `khung`: `9:16`, `16:9`, `1:1`, `4:5`. Mặc định dọc.
- `goc`: `auto` để máy luân phiên góc có mặt rõ, hoặc mã clip, hoặc danh sách mã. `bo_goc`: góc không dùng làm hình nói.
- `canh_tram.tai`: mốc giây **trong nhóm** lúc lời đó vang lên. `c07@12` là clip c07 từ giây 12. `ct…` là cảnh trong kho.
- `hinh`: đoạn không lời, cho nhạc hoặc tiếng hiện trường chạy.
- `tam`: `[x, y]` từ `0` đến `1` trên hình gốc sau khi đã xoay đúng chiều, tuỳ chọn cho mỗi `hinh` và mỗi mục `canh_tram` để đặt tâm vùng cắt. Cảnh không có mặt thì nhìn khung hình, ghi tâm hành động chính; cảnh có mặt mà hành động mới là chính (tay đang làm) cũng ghi; không chắc thì bỏ trống.
- `nhac`: bỏ trống (hoặc ghi `"auto"`) để máy tự đoán không khí nhạc từ lời thoại và nhịp nói; hoặc chọn bài bằng `{{K5}} nhac "<mô tả không khí>"` (in 8 bài gồm mã, tên, nhịp BPM, độ dài) rồi điền **mã bài** vào `"nhac"` (link chết máy tự sang bài kế); hoặc ghi tên không khí (`focus`, `chill`, `epic`, `vui`), đường dẫn file nhạc của họ, hoặc `khong`. Máy tự tránh lặp lại bài nhạc đã dùng trong cùng ngày.
- `sac`: `tu_nhien`, `am`, `lanh`, `dam`, `den_trang`.
- `sua_chu`: soát chính tả phụ đề, nhất là tên riêng và từ nghề. Chỉ sửa chữ nghe sai, không đổi lời.
- `tieu_de` (mở đầu): câu móc 4 đến 9 chữ, nói đúng điều người xem được, không giật tít sai. Thẻ trượt vào ở giây đầu, hiện `tieu_de_giay` giây (mặc định 3.2) rồi mờ đi. Viết đủ dấu tiếng Việt.
- `ket_thuc` (thẻ cuối): **luôn có**, một câu kêu gọi ngắn theo cách xưng hô trong hồ sơ, ví dụ "Theo dõi để xem phần 2", "Nhắn tin để đặt lịch". Hiện ở `ket_thuc_giay` giây cuối (mặc định 2.6). Video dưới 10 giây thì bỏ.
- Sau khi dựng: soi ảnh lưới xem chữ có đủ dấu, không vỡ, không đè mặt. Dấu hỏng là lỗi phải sửa trước khi đưa.
- `phu_de`: false nếu không cần chữ. `nghi_toi_da`: giây nghỉ tối đa giữa hai câu, mặc định 0.6.

**Dựng từ một file one shot (nhiều cảnh quay liền trong 1 file):**
- **Chọn cảnh & bỏ cảnh hỏng:** đối chiếu các ô `c01@0.00`, `c01@12.40…` trên `luoi_*.jpg` với dòng `Khoảng máy yên` trong `loi.txt` (và `on_dinh` trong `quet.json`). Lưới ảnh chỉ lấy vài khung mẫu nên phải bám mốc `Khoảng máy yên` để không dính khúc đặt máy hay 1,5 giây cuối lúc người đứng dậy tiến tới bê máy. Bỏ hẳn cảnh nói vấp, hướng máy xuống đất, nhoè, cảnh người bước sát vào nhìn thẳng ống kính để tắt/nhấc máy, và khung trống sau khi người đã rời đi.
- **Có lời:** đối chiếu mốc giây trong `loi.txt` với khoảng `[tu, den]` của từng cảnh để chọn các đoạn `{"nhom": "n1", "tu": …, "den": …}`. Sắp lại thứ tự các đoạn để mở bằng cảnh/câu đắt nhất (ví dụ đưa cảnh kết quả lên đầu rồi mới kể các bước); dùng các cảnh không lời đẹp khác trong chính file đó làm `canh_tram` (`{"id": "c01@35.20", "tai": …, "dai": 2.5}`).
- **Không lời:** chỉ lấy mốc nằm gọn trong `Khoảng máy yên`, mỗi góc máy cố định lấy tối đa một cảnh (không cắt vụn cùng một góc), xếp đúng thứ tự thời gian hành động trên cùng file vào `doan` dạng `{"hinh": "c01@12.40", "tu": 13.0, "dai": 2.5}` (cần đảo thứ tự mới thêm `"cho_phep_dao": true`, cần giữ cú lia máy chủ đích mới thêm `"cho_phep_lia": true`), hoặc chạy nhanh `{{K5}} theo-nhac "<file>" --ten "<tên>" --mood vui`. Máy tự chọn trong từng khoảng yên đoạn có động tác rõ nhất, vào cảnh lúc tay hay vật đang chuyển động, nhát cắt rơi đúng phách nhạc mà không tràn sang lúc bê máy.

**Cảnh trám:** ba giây đầu để thấy mặt người nói, trừ khi cảnh trám mạnh hơn hẳn. Sau đó cứ 6 đến 12 giây một cảnh, dài 2 đến 4 giây, hình phải nói đúng điều đang nói. Tìm trong clip vừa quay trước, rồi `{{K5}} tim "<câu>" --chieu dọc`. Không có cảnh hợp thì để mặt người nói, không đắp cho có. Tránh cảnh "CÓ CHỮ".

## 3. Dựng, soi, sửa
```bash
{{K5}} dung "<ke_hoach.json>"
```
Xem ảnh lưới `.xem.jpg` máy in ra: mặt có bị cắt, hành động có ở giữa không, chữ có đè mặt, cảnh trám có đúng ý, màu có lệch không. Dòng KIỂM MÁY phải ĐẠT. Sai thì sửa kế hoạch, dựng lại, rồi mới đưa cho họ. Xong thì `{{K5}} mo "<video>"`.

**Sửa 1 chỗ:** sửa đúng khúc sai trong `ke_hoach.json` (giữ nguyên `ten`) rồi chạy `{{K5}} dung` lại. Máy luôn giữ cache theo khúc: chỉ dựng khúc đổi, ghép lại các khúc cũ, dòng `[CACHE] dùng lại X/Y khúc` cho biết dùng lại bao nhiêu. Màu đo lần đầu được giữ, nên sửa 1 đoạn không làm đổi màu cả clip. Đổi `ten` là bắt đầu cache mới.

Dựng xong, cạnh video có `<video>.timeline.json` (từng cảnh: file gốc, giây, ô cắt; tiếng nói; nhạc; phụ đề; tiêu đề) và `<video>.noi.wav` (tiếng nói đã ghép). Máy có CapCut thì tự tạo luôn dự án CapCut để sửa tay (xem `k5-capcut`).


Không có lời nói (toàn cảnh đẹp): viết `doan` gồm các `hinh` 1,5 đến 3 giây, hoặc "edit nhanh": `{{K5}} theo-nhac "<thư mục hoặc file>" --ten "<tên>" --mood vui` (máy cắt theo hành động trong từng cảnh, khớp phách nhạc).

## 4. Đưa bản đầu và gợi ý
Hai câu: video dài bao nhiêu, kể chuyện gì. Nói thật nếu còn chỗ yếu (tiếng ồn, thiếu cảnh). Rồi gợi ý **ba đến năm kiểu khác, rút từ chính footage này**, mỗi kiểu một dòng, nói nó khác bản đầu ở đâu. Ví dụ hướng:
- Bản 30 giây chỉ giữ một ý mạnh nhất
- Mở bằng kết quả trước, kể cách làm sau
- Đổi góc dày hơn, nhịp nhanh, nhạc rõ
- Kể chậm, ít cắt, màu ấm
- Bản ngang cho YouTube, giữ đủ chuyện
- Không lời, chỉ hình và nhạc

Họ nói chi tiết ý nào thì làm ý đó, và gợi ý lượt sau bám theo hướng đó. Đổi kiểu thì sửa kế hoạch rồi dựng lại, không cần quét lại.

## 5. Cất cảnh tốt vào kho
Sau khi họ xem bản đầu, chạy `{{K5}} nhap "<đường dẫn các clip cảnh trám đẹp trong lần quay này>"`, gắn nhãn theo kỹ năng `k5-kho-canh-tram`. Báo một câu: kho thêm bao nhiêu cảnh. Kho trống thì nhắc họ một lần là gửi được link kênh hoặc thư mục video cũ.
