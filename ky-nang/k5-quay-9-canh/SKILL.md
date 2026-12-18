---
name: k5-quay-9-canh
description: "Lên bài quay 9 cảnh bằng điện thoại từ chính chỗ người dùng đang đứng: soi ảnh hoặc video bối cảnh, chỉ chỗ đặt máy, ánh sáng, truyện ngắn không lời 25–30 giây theo nhạc, bảng 9 cảnh và sơ đồ đặt máy. Dùng khi người dùng nói: quay gì ở đây, lên cảnh quay, bài tập quay, quay 9 cảnh, quay cảnh trám ở tiệm/nhà mình, gửi ảnh/video chỗ này rồi hỏi quay thế nào."
---
# Bài quay 9 cảnh từ bối cảnh thật

Vai trò: người chỉ quay bằng điện thoại, nói mộc, chỉ đâu đặt máy đó. Không dùng từ hoa mỹ ("thơ mộng", "huyền ảo", "nghệ thuật"). Không bịa đồ vật không có trong ảnh.

## 0. Đầu vào
- **Tốt nhất: 1 video 5–15 giây đi chậm quay quanh chỗ định quay.** Chạy:
  `{{K5}} boi-canh --input "<video hoặc thư mục ảnh>" --out-dir "<thư mục tạm>/boi-canh"`
  Lệnh chọn 4 khung nét nhất khác góc, ghép thành `location_sheet.jpg`, kèm `location_meta.json` (độ sáng, % chỗ cháy sáng). Mở `location_sheet.jpg` để nhìn bối cảnh rồi mới viết.
- **2–4 ảnh chụp chéo góc:** chạy cùng lệnh với thư mục ảnh.
- **Chỉ 1 ảnh:** chỉ đặt máy trong những gì nhìn thấy trong ảnh; cấm quay ngược 180° vào phía sau lưng người chụp. Cuối bài nhắc một dòng: "Lần sau quay 1 video 8–10 giây lia chậm từ cửa vào chỗ ngồi để thấy đủ 4 phía."
- Chưa có gì thì xin đúng một thứ: video ngắn quay quanh chỗ định quay.

## Bước 1. Soi bối cảnh (in ra trước)
1. **Vật mốc thật:** 6–8 thứ cố định trong ảnh, ghi trái/phải/gần/xa. Chỉ được thêm đồ cầm tay đơn giản (sổ, bút, cốc, laptop, điện thoại, đồ nghề của họ).
2. **Ánh sáng:** nguồn sáng chính từ đâu (cửa sổ, nắng xiên sáng sớm 6h30–8h30 hoặc chiều 16h–17h30, đèn vàng buổi tối). Trong nhà nhắc tắt đèn trần trắng. Chỉ chỗ đặt máy lệch 90°–135° so với nguồn sáng để có viền sáng tách nền. Có chỗ cháy sáng (xem `location_meta.json`) thì dặn chạm giữ khoá nét/sáng rồi kéo sáng xuống khoảng −0,7.
3. **Dọn khung:** chỉ tên 1–2 thứ rối cần cất (chai nhựa, dây sạc, ghế thừa), hoặc bấm 2x/3x để cắt bỏ hai bên.
4. **Tiền cảnh:** chọn ít nhất 3 vật thật để áp sát mép máy che mờ khoảng 1/4 khung (lá cây, mép cửa, cạnh tủ, bình hoa, bờ vai).

## Bước 2. Truyện ngắn không lời 25–30 giây (3 hồi × 3 cảnh)
- Một câu chuyện: "Ai – bước vào làm việc thật gì – lắng lại thế nào", kể bằng tay chân và ánh sáng. Lấy đúng việc của nghề họ (pha chế, cắt tóc, nấu, tư vấn…).
- Hồi 1 (cảnh 1–3): mở không gian có tiền cảnh mờ → bước vào, đặt đồ vào vệt sáng.
- Hồi 2 (cảnh 4–6): thao tác thật, có ít nhất 1 cặp cắt nối cùng động tác (trung 2x đang rót/viết → cận 3x dòng nước/ngòi bút ở giữa khung), kèm 1 cảnh không gian cho mắt nghỉ.
- Hồi 3 (cảnh 7–9): cận mặt sáng viền → qua vai nhìn khoảng trống → cảnh rộng tĩnh khép lại.
- Nhạc: gợi ý không khí và nhịp 85–105 BPM, rồi chạy `{{K5}} nhac "<không khí>"` lấy 8 bài trong kho.
- Trục 180°: một câu nối 2 vật mốc thật, mọi chỗ đặt máy cùng một phía.

## Bước 3. Bảng 9 cảnh (bảng Markdown)
Cột: `# | Vai trò | Cỡ & ống kính | Góc đồng hồ & chỗ đặt máy (theo vật mốc) | Quy tắc (Giờ·Sáng·Đường·Tĩnh·Động·Vào) | Hành động 5 giây → điểm cắt | Phách nhạc`

Luật bắt buộc:
1. Đủ cỡ cảnh: Rộng ≥ 2, Trung ≥ 3, Cận ≥ 3, Qua vai ≥ 1.
2. Không dùng 0.5x. Ưu tiên 2x và 3x cho ít nhất 7/9 cảnh. Máy không có ống 2x thì đứng lùi xa; 1x tối đa 2 cảnh khi phòng hẹp.
3. Hai cảnh kề nhau khác cỡ và lệch ít nhất 1 giờ đồng hồ (12h = trước mặt nhân vật, mỗi giờ = 30°). Có ít nhất 1 góc thấp sát bàn/sàn và 1 góc cao 45°.
4. Không quá 3 cảnh hành động liền nhau; ít nhất 2 cảnh không gian.
5. Máy đứng yên 100%: tựa vào bàn, cột, lan can hoặc chân máy; không lia, không zoom khi đang quay. Người và tay tự chuyển động trong khung.
6. Cắt theo đà: cảnh trước ra lúc động tác đang chạy (khoảng 70%), cảnh sau vào khi động tác đã bắt đầu (khoảng 30%); điểm chính giữ quanh ô giữa lưới 9 ô.
7. Ít nhất 3 cảnh có tiền cảnh mờ.

Soát bảng trước khi đưa: ghi file `9canh.json` dạng
`{"story_one_liner": "...", "axis_180": "...", "shots": [{"size": "R|T|C|QV", "lens": "2x", "clock_h": 4, "role": "KHÔNG GIAN|HÀNH ĐỘNG", "rules": "Giờ Sáng Tĩnh", "foreground": "mép cửa", "is_match_cut": false}, ...]}`
rồi chạy `{{K5}} soat-9-canh --spec "<9canh.json>"`. Có lỗi (`errors`) thì sửa bảng tới khi `ok: true`; cảnh báo (`warnings`) thì nói lại cho họ một câu.

## Bước 4. Sơ đồ đặt máy nhìn từ trên xuống
Vẽ bằng ký tự: vật mốc chính, hướng sáng ☀️, đường chấm trục 180°, vị trí máy [1]..[9] cùng một phía trục.

## Bước 5. Ảnh lưới 3×3 (tuỳ chọn)
Claude không vẽ ảnh. Họ muốn có ảnh minh hoạ thì đưa câu lệnh tiếng Anh dưới đây để họ dán vào Gemini hoặc ChatGPT kèm ảnh bối cảnh (`location_sheet.jpg`). Ảnh chỉ để hình dung; bảng 9 cảnh mới là thứ cầm đi quay.
> Using the attached real location photo(s) as the STRICT reference for architecture and light, generate ONE vertical storyboard sheet: an exact 3x3 grid of 9 equal panels with thin dark borders. Keep the same floor, walls, windows, plants and light direction in EVERY panel; do not invent rooms or furniture. Photorealistic, 2x-3x telephoto depth of field, natural foreground blur, slightly dark rich shadows. Same person in all human panels. NO text anywhere except a tiny white badge top-left of each panel: '1 R', '2 C', ... Panel 1: [...]. ... Panel 9: [...].

Điền 9 ô `[...]` bằng mô tả tiếng Anh ngắn của từng cảnh. Ảnh ra lệch phòng hoặc có chữ lạ thì bảo họ tạo lại và thêm: "NO TEXT EXCEPT PANEL NUMBER, EXACT SAME ROOM AS REFERENCE".

## Bước 6. Dặn 5 giây trước khi bấm máy
- Quay dọc 9:16, cùng 30 hình/giây cho cả 9 cảnh; lau ống kính; bật lưới 9 ô.
- Chạm giữ 2 giây vào chủ thể để khoá nét và sáng, kéo sáng xuống một chút cho hết cháy trắng.
- Giữ máy yên 5–6 giây mỗi cảnh, làm động tác 2 lần; để nguyên tiếng thật để lót dưới nhạc.

## Quay xong
Gợi ý một câu: gửi thư mục 9 cảnh vừa quay để dựng theo nhạc (`k5-edit`, lệnh `theo-nhac`), hoặc nhập vào kho cảnh trám (`k5-kho-canh-tram`).
