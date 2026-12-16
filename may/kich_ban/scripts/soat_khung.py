#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Soát Khung Câu Hỏi Nối cho kịch bản nói tự do.
Dùng:
  python3 soat_khung.py <file.md>
  python3 soat_khung.py --selftest
In ĐẠT / TRƯỢT kèm chi tiết lỗi & cảnh báo.
"""

import argparse
import re
import sys

NOI = ("nhưng", "thế thì", "thế ", "vậy", "sao", "còn", "có sao")
NHAT = ("lúc đầu", "là gì?", "thế nào?", "là gọt thế nào")
THOI_GIAN = ("rồi sau đó", "đến khóa sau", "tiếp theo là")


def check_khung_markdown(md_raw: str):
    """Kiểm tra cấu trúc Khung Câu Hỏi Nối trên chuỗi Markdown.
    Trả về dict: {"pass": bool, "khuc_count": int, "errors": [...], "warnings": [...]}
    """
    md = re.split(r"\n<details", md_raw or "")[0]
    loi, canh = [], []

    if not re.search(r"(?:Sáu|6)\s+chữ\s+khóa", md, re.I):
        loi.append("thiếu 6 chữ khóa")
    if not re.search(r"Chuỗi\s+câu\s+hỏi\s+nối", md, re.I):
        loi.append("thiếu dòng Chuỗi câu hỏi nối")

    khuc = [re.split(r"\n##\s", x)[0] for x in re.split(r"\n(?=\*\*\d+\s*·)", md)[1:]]
    if not 6 <= len(khuc) <= 12:
        loi.append(f"số khúc {len(khuc)} (cần 6–12)")

    hoi_truoc = None
    for i, k in enumerate(khuc, 1):
        dong = [x.strip() for x in k.strip().splitlines() if x.strip()]
        if not dong:
            loi.append(f"khúc {i}: rỗng")
            continue
        ten = dong[0][:40]
        y = next((x for x in dong[1:] if x.startswith("**") and x.endswith("**")), None)
        if not y:
            loi.append(f"khúc {i} ({ten}): thiếu Ý chính in đậm")
            continue
        so_tieng = len(re.sub(r"[*\"“”]", "", y).split())
        if so_tieng > 26:
            loi.append(f"khúc {i}: Ý chính {so_tieng} tiếng (>26)")

        phu = [x for x in dong if x.startswith("- ") and "❓" not in x]
        if not 1 <= len(phu) <= 3:
            loi.append(f"khúc {i}: {len(phu)} ý phụ (cần 1–3)")

        hoi = [x for x in dong if "❓" in x]
        cuoi = i == len(khuc)
        if cuoi:
            if hoi:
                canh.append("khúc kết có ❓, kết nên đóng lại")
            continue

        if not hoi:
            loi.append(f"khúc {i}: thiếu dòng '- ↪ ❓ \"câu hỏi\"'")
            continue

        q = hoi[0].lower()
        if not hoi[0].startswith("- ↪ ❓"):
            loi.append(f"khúc {i}: câu hỏi phải viết dạng '- ↪ ❓ \"...\"' để trang render thanh nối")
        if "?" not in q:
            loi.append(f"khúc {i}: câu ❓ không kết bằng dấu hỏi")
        if i > 1 and not any(w in q for w in NOI):
            canh.append(f"khúc {i}: câu ❓ chưa có chữ vặn (nhưng/thế thì/vậy/sao/còn), dễ thành câu dẫn nhạt")
        if any(w in q for w in THOI_GIAN) or any(w in k.lower() for w in THOI_GIAN):
            canh.append(f"khúc {i}: nối bằng thời gian, cần nối bằng nhân quả")
        if hoi_truoc and hoi_truoc == q:
            loi.append(f"khúc {i}: câu ❓ trùng khúc trước")
        hoi_truoc = q

    return {
        "pass": len(loi) == 0,
        "khuc_count": len(khuc),
        "errors": loi,
        "warnings": canh,
    }


def run_selftest() -> int:
    sample_good = """# Kịch bản mẫu tự kiểm

## 1. 6 chữ khóa
1. Đứng quầy tư vấn da
2. Khách mang túi kem cũ
3. Bôi chồng nhiều lớp
4. Da cần nghỉ trước
5. Rút gọn còn hai bước
6. Nhìn bề mặt da sáng hôm sau

## 2. Chuỗi câu hỏi nối
Vì sao bôi đủ món mà da vẫn đỏ? → Nhưng bỏ bớt thì sợ thiếu chất không? → Thế thì giữ lại món nào trước? → Vậy sao biết da bắt đầu êm lại? → Còn lúc bận quá thì làm thế nào? → Nhưng làm gọn thế có giữ được lâu không? → Vậy sáng mai tự soi gương kiểm tra bằng cách nào?

## 3. Bản nháp (8 khúc)

**1 · Mở trực diện tại quầy**
**Sáng nay đứng ở quầy soi da, mình gặp đúng chuyện nhiều người đang loay hoay.**
- khách mang theo cả túi sáu lọ bôi mỗi tối
- càng bôi dày mặt càng nóng rát khi ra nắng
- ↪ ❓ "Vì sao bôi đủ món đắt tiền mà da vẫn đỏ?"

**2 · Tình huống đối diện**
**Chị khách ngồi đối diện kể mỗi lần thấy da khô lại mua thêm một lọ mới đắp lên.**
- trên bàn tư vấn bày đủ sáu lọ mở nắp dở dang
- da đang mỏng mà gánh bốn lớp hoạt chất cùng lúc
- ↪ ❓ "Nhưng đang quen bôi kỹ thế, bỏ bớt có sợ thiếu chất không?"

**3 · Thói quen cũ và hệ quả**
**Cứ thấy da căng là đắp thêm đồ dưỡng đặc khiến bề mặt bí bách suốt đêm.**
- lỗ chân lông không kịp thở sau ngày dài bụi bặm
- sáng ngủ dậy vùng má rát nhẹ mỗi khi rửa nước
- ↪ ❓ "Thế thì lúc da đang yếu phải giữ lại món nào trước?"

**4 · Cú lật từ nghề thật**
**Làm nghề chăm sóc da thật, lúc da đang kích ứng thì bớt đi quan trọng hơn thêm vào.**
- dừng toàn bộ lọ tẩy mạnh trong bảy ngày đầu
- chỉ giữ sữa rửa dịu nhẹ và một lớp dưỡng phục hồi
- ↪ ❓ "Vậy sao chỉ còn hai bước mà da lại hồi nhanh hơn?"

**5 · Cơ chế vì sao**
**Khi bớt lớp chồng chéo, hàng rào ẩm tự nhiên mới có khoảng nghỉ để tự lành.**
- giống lúc tay bị trầy nhẹ, rửa sạch rồi để thoáng sẽ mau khô miệng
- da hết phải gồng chống đỡ nhiều hoạt chất lạ cùng lúc
- ↪ ❓ "Còn những hôm đi làm về muộn quá thì giữ nhịp thế nào?"

**6 · Lát cắt đời thường**
**Hồi mới mở cơ sở, mình cũng từng xếp lịch năm bước dài làm khách về nhà bỏ dở.**
- đặt hai lọ cần dùng ngay cạnh bồn rửa mặt cho vừa tầm tay
- việc gì gói gọn trong hai phút thì tối nào mệt cũng làm đều được
- ↪ ❓ "Nhưng làm gọn thế có đủ giữ nền da khỏe lâu dài không?"

**7 · Đổi cách làm vừa sức**
**Đợi nền da khỏe hẳn sau hai tuần rồi mới thêm từng món một để nghe phản ứng thật.**
- mỗi tuần chỉ thử đúng một sản phẩm mới ở góc hàm
- món nào hợp thật sự thì giữ, không mua theo lời đồn
- ↪ ❓ "Vậy sáng mai thức dậy tự kiểm tra da êm lại bằng cách nào?"

**8 · Kết bằng điều nắm chắc trong tay**
**Sáng mai rửa mặt bằng nước mát, chạm nhẹ hai gò má không còn rát là đi đúng hướng.**
- nhìn trong gương dưới nắng sớm thấy da dịu và đỡ đỏ hẳn
- cứ giữ đúng hai lọ đang hợp tay trước khi nghĩ tới món tiếp theo
"""
    res = check_khung_markdown(sample_good)
    if res["pass"] and res["khuc_count"] == 8 and not res["warnings"]:
        print("SELFTEST ĐẠT · 8 khúc · 0 lỗi · 0 cảnh báo")
        return 0
    print("SELFTEST TRƯỢT:", res)
    return 1


def main():
    parser = argparse.ArgumentParser(description="Soát Khung Câu Hỏi Nối cho kịch bản nói tự do")
    parser.add_argument("file", nargs="?", help="Đường dẫn file Markdown kịch bản")
    parser.add_argument("--file", dest="file_opt", help="Đường dẫn file Markdown kịch bản")
    parser.add_argument("--selftest", action="store_true", help="Chạy kiểm tra tự động")
    args = parser.parse_args()

    if args.selftest:
        sys.exit(run_selftest())

    target = args.file or args.file_opt
    if not target:
        parser.print_help()
        sys.exit(1)

    with open(target, encoding="utf-8") as f:
        md = f.read()

    res = check_khung_markdown(md)
    loi = res["errors"]
    canh = res["warnings"]
    print(("ĐẠT" if res["pass"] else "TRƯỢT") + f" · {res['khuc_count']} khúc · {len(loi)} lỗi · {len(canh)} cảnh báo")
    for x in loi:
        print("  ❌", x)
    for x in canh:
        print("  ⚠️", x)
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
