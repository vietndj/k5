# Đưa kỹ năng mới hoặc bản sửa vào gói

Kỹ năng chỉ nằm ở một chỗ: `ky-nang/k5-<tên>/SKILL.md`. Tài liệu và lệnh kèm theo nằm ở `may/<bộ>/` (ví dụ kịch bản: `may/kich_ban/references/`), SKILL.md gọi tới bằng `{{GOI}}/may/...`, gọi lệnh bằng `{{K5}}`. Máy học viên tự thay hai chữ này lúc cài.

## Các bước
1. **Chép phần đổi** từ kỹ năng gốc (ví dụ `~/.gemini/config/skills/<tên>/`) sang `ky-nang/k5-<tên>/SKILL.md` và `may/<bộ>/`. Kỹ năng mới thì tạo thư mục `ky-nang/k5-<tên>/` có SKILL.md với `name:` và `description:` (câu học viên hay nói), rồi thêm một dòng vào bảng kỹ năng trong `README.md` và vào `ky-nang/k5-bat-dau/SKILL.md` nếu cần.
2. **Viết lại cho học viên:** họ là người nói trước máy, khách của họ là người xem. Bỏ tên người làm gói, tên miền riêng, đường dẫn máy làm gói, việc chỉ máy làm gói có (hook, trang riêng, nhà máy).
3. **Soát chữ không được lọt vào:**
   ```bash
   git diff -U0 | grep '^+' | grep -inE 'f[e]du|/Users/|kichban\.' || echo "SẠCH"
   ```
4. **Thử ở máy:**
   ```bash
   python3 thu/thu_cap_nhat.py                                   # đặt kỹ năng, cất bản tự sửa, tự cập nhật (thu_may.py cũng gọi)
   ~/.k5_studio/venv/bin/python thu/thu_may.py                    # cả dây chuyền (nếu máy đã cài K5)
   ```
5. **Đẩy và chờ máy thử:**
   ```bash
   git add -A && git commit -m "<việc đã đổi>" && git push origin main
   gh run list -R vietndj/k5 -L 3
   gh run watch -R vietndj/k5 <số lần chạy> --exit-status        # thu-cai phải ĐẠT mới coi là xong
   ```

## Máy học viên nhận bản mới thế nào
- Lệnh `k5` bất kỳ, mỗi ngày một lần, hỏi GitHub ở nền. Có bản mới thì tải sẵn; lần chạy `k5` sau đổi sang bản mới và đặt lại kỹ năng `k5-*`. Học viên không phải làm gì.
- Kỹ năng nào học viên tự sửa thì bản của họ được chép ra `~/.k5_studio/sao_luu_ky_nang/<giờ>/` trước khi thay.
- Bản mới đổi `requirements.txt` thì không tự đổi, chỉ nhắc chạy `k5 cap-nhat` (cài lại thư viện).
- Muốn lấy ngay: `k5 cap-nhat`. Tắt: `k5 ho-so tu_cap_nhat=tat` (hoặc biến môi trường `K5_TU_CAP_NHAT=0`). Nhật ký: `~/.k5_studio/cap_nhat.log`.
- Máy cài trước bản có tự cập nhật phải chạy `k5 cap-nhat` một lần, từ đó mới tự lấy.
