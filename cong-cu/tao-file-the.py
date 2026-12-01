#!/usr/bin/env python3
"""Tạo file Excel "thêm thẻ từ file" cho Danh mục thẻ hoàn của app Smart-B.

Dùng khi có chính sách thẻ mới: đọc thể lệ ngân hàng, ghi dữ liệu thẻ vào một file JSON
rồi chạy:   python3 cong-cu/tao-file-the.py the-moi.json ra-file.xlsx
Trong app: Danh mục thẻ hoàn (mở khoá) → Thêm thẻ từ file → chọn file .xlsx.
App chỉ thêm/cập nhật đúng các thẻ trong file (theo Mã thẻ), thẻ vào ở trạng thái chưa duyệt.

JSON:
{
  "cards": [
    {
      "the":  {"Mã thẻ": "msb-xyz", "Ngân hàng": "MSB", "Tên thẻ": "...", ...cột trang Thẻ...},
      "nhom": [{"Nhóm": "Ăn uống", "Loại chi tiêu": "Ăn uống, nhà hàng", "MCC": "5812;5814", "Tỷ lệ M1 (%)": 5, ...}],
      "tc":   [{"Nhóm trần chung": "...", "Trần M1": 300000}],
      "seg":  {"Chu kỳ đã xác nhận": "Có", "Miễn lãi (ngày)": 45}
    }
  ],
  "lt": [{"Ngân hàng": "MSB", "MCC loại trừ": "...", "Loại giao dịch loại trừ": "...", "Nguồn": "..."}]
}
Số tiền ghi bằng đồng (500000), tỷ lệ ghi % (5 hoặc 0,5). Cột bỏ trống thì không cần ghi.
"""
import json
import sys

import openpyxl

H = {
    "Thẻ": ["Mã thẻ", "Ngân hàng", "Tên thẻ", "Tổ chức thẻ", "Trạng thái", "Mức tin cậy", "Phí thường niên",
            "Phí ngoại tệ (%)", "Chu kỳ", "Xếp mức theo", "Mức 1", "Mức 1 từ", "Mức 2", "Mức 2 từ", "Mức 3",
            "Mức 3 từ", "Mức 4", "Mức 4 từ", "Mức 5", "Mức 5 từ", "Trần thẻ M1", "Trần thẻ M2", "Trần thẻ M3", "Trần thẻ M4", "Trần thẻ M5", "Trần năm", "Hoàn cơ bản (%)",
            "Số GD tối thiểu", "Kỳ từ ngày", "Ngày sao kê", "Hoàn tối thiểu/kỳ", "Số nhóm được chọn", "Ưu đãi mở mới",
            "Cách nhận", "Kiểu nhận", "Ngưỡng đổi điểm", "Hiệu lực từ", "Hiệu lực đến", "Loại trừ riêng",
            "Ghi chú", "Nguồn"],
    "Nhóm": ["Mã thẻ", "Nhóm", "Loại chi tiêu", "Được chọn", "MCC", "MCC loại trừ", "Đơn vị bán", "Kênh", "Ngày",
             "GD tối thiểu", "Tỷ lệ M1 (%)", "Tỷ lệ M2 (%)", "Tỷ lệ M3 (%)", "Tỷ lệ M4 (%)", "Tỷ lệ M5 (%)", "Trần M1", "Trần M2", "Trần M3", "Trần M4", "Trần M5",
             "Nhóm trần chung", "Ghi chú"],
    "Trần chung": ["Mã thẻ", "Nhóm trần chung", "Trần M1", "Trần M2", "Trần M3", "Trần M4", "Trần M5", "Ghi chú"],
    "Loại trừ": ["Ngân hàng", "MCC loại trừ", "Loại giao dịch loại trừ", "Nguồn"],
    "Chu kỳ & phân khúc": ["Mã thẻ", "Chu kỳ đã xác nhận", "Miễn lãi (ngày)", "Phân khúc", "Chi tối thiểu/kỳ",
                           "Số GD tối thiểu", "Trần hoàn/kỳ", "Cách chi"],
}


def main(src, out):
    data = json.load(open(src, encoding="utf-8"))
    rows = {k: [] for k in H}
    for c in data["cards"]:
        the = c["the"]
        cid = the["Mã thẻ"]
        rows["Thẻ"].append(the)
        for g in c.get("nhom", []):
            rows["Nhóm"].append({"Mã thẻ": cid, **g})
        for t in c.get("tc", []):
            rows["Trần chung"].append({"Mã thẻ": cid, **t})
        if c.get("seg"):
            rows["Chu kỳ & phân khúc"].append({"Mã thẻ": cid, **c["seg"]})
    rows["Loại trừ"] = data.get("lt", [])
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, hdr in H.items():
        if not rows[name]:
            continue
        ws = wb.create_sheet(name)
        ws.append(hdr)
        for r in rows[name]:
            unknown = set(r) - set(hdr)
            if unknown:
                sys.exit(f"Trang {name}: cột không có trong app: {', '.join(sorted(unknown))}")
            ws.append(["" if r.get(h) is None else r.get(h, "") for h in hdr])
    wb.save(out)
    print(f"Đã tạo {out}: {len(rows['Thẻ'])} thẻ, {len(rows['Nhóm'])} nhóm hoàn")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
