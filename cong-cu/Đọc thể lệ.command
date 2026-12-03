#!/bin/bash
# Bấm đúp để đọc thể lệ thẻ và lập bản nháp số liệu (chạy trên máy, không cần mạng AI).
cd "$(dirname "$0")/.."
echo "ĐỌC THỂ LỆ THẺ – lập bản nháp"
echo "Dán link thể lệ (web/PDF/ảnh) hoặc kéo thả file vào đây."
echo "Nhiều link/file của CÙNG một thẻ thì cách nhau bằng dấu cách. Xong bấm Enter."
read -r -p "> " NGUON
[ -z "$NGUON" ] && exit 0
python3 cong-cu/doc-the-le.py "$NGUON" 2>&1 | grep -v "CoreGraphics"
F=$(ls -t nhap-the-le/*.xlsx 2>/dev/null | head -1)
if [ -n "$F" ]; then
  open -R "$F"
  open "$F"
  echo
  echo "Đã mở bản nháp. Gửi file .xlsx này cho Claude để kiểm tra và chốt."
fi
read -r -p "Bấm Enter để đóng." _
