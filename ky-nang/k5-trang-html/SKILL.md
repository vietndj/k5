---
name: k5-trang-html
description: "Trình bày kịch bản hoặc tài liệu thành trang đẹp để đọc, in, mở trên điện thoại; tuỳ chọn đưa lên mạng thành link. Dùng khi người dùng nói: làm trang này đẹp, xuất html, in kịch bản, cho tôi link đọc, mở trên điện thoại."
---
# Trang đọc

```bash
{{K5}} html --compile "<file.md>" --output "<file.html>" --mode reference
{{K5}} mo "<file.html>"
```
- `--mode`: `reference` cho kịch bản và tài liệu tra cứu, `article` cho bài đọc, `dialogue` cho hỏi đáp.
- Trang là một file duy nhất, gửi qua Zalo hay mở không cần mạng đều được. In thì bấm Ctrl+P hoặc Cmd+P.

## Muốn có link
Cần tài khoản GitHub, và chỉ nhắc tới khi họ muốn link. Trang đưa lên là **công khai, ai có link đều xem được**: nói rõ điều này và chờ họ đồng ý trước khi đưa lên.
1. Kiểm `gh auth status`. Chưa có công cụ `gh` thì hướng dẫn cài từ cli.github.com, rồi để họ tự đăng nhập bằng `gh auth login`. Không nhận mật khẩu hay mã qua khung chat.
2. `{{K5}} html --deploy-pages "<file.html>" --repo "<tài khoản>/<tên kho>" --page-name "<ten-trang>.html"`
3. Mở link kiểm thấy trang rồi mới đưa cho họ.
