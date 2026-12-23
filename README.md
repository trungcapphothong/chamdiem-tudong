# Hệ thống Chấm Điểm Tự Động 2 Mặt (Trắc nghiệm & Tự luận qua Máy Photocopy)

Hệ thống chấm điểm tự động cho **tất cả các môn học** (Toán, Ngữ văn, Tiếng Anh, Vật lí, Hóa học, Sinh học, Lịch sử, Địa lí, GDKT&PL, Tin học...), thiết kế tối ưu cho **máy photocopy có khay nạp giấy & scan tự động 2 mặt (ARDF / SPDF)** tại trường học.

## Tính năng nổi bật

1. **Hỗ trợ 2 chế độ giấy thi 2 mặt linh hoạt**:
   - **Chế độ 1 — Phiếu chuẩn A4 2 mặt tự sinh (Khuyên dùng)**:
     - Hệ thống tự xuất file PDF A4 2 mặt có **4 ô vuông định vị góc + dấu định hướng + mã QR** (`SE1|<MãKỳThi>|P1/P2`).
     - **Mặt 1**: Chuẩn cấu trúc đề thi **Bộ GD&ĐT 2025** — Số báo danh (6 số), Mã đề (3 số), **Phần I** (tối đa 40 câu ABCD), **Phần II** (tối đa 8 câu Đúng/Sai tính điểm lũy tiến `0.1 / 0.25 / 0.5 / 1.0`), **Phần III** (tối đa 6 câu Trả lời ngắn tô số, dấu `-`, dấu `,`).
     - **Mặt 2**: Khung kẻ dòng **Phần Tự luận** tự chia chiều cao tỷ lệ theo thang điểm từng câu.
     - Tự động tách đúng từng thí sinh bằng mã QR, tự xoay ngược 180° khi giấy bị nạp ngược hoặc đảo mặt trên khay photocopy.
   - **Chế độ 2 — Chấm trực tiếp trên đề / giấy thi in sẵn của giáo viên**:
     - Không cần đổi mẫu giấy — chỉ cần chọn số trang mỗi thí sinh (2 trang = 1 tờ 2 mặt), nhập đáp án/barem và gửi ảnh scan 2 mặt cho AI Vision chấm trực tiếp.

2. **Chấm lai (Hybrid Engine) — Chính xác & Minh bạch**:
   - **Trắc nghiệm (OMR Offline 100%)**: Dùng OpenCV xử lý cục bộ, không cần Internet, không tốn chi phí API, sinh **ảnh lớp phủ màu** (Xanh: đúng, Đỏ: sai, Xanh dương: đáp án đúng, Vàng: tô mờ/tô 2 ô cần duyệt).
   - **Tự luận (AI Vision — Gemini API)**: Đọc chữ viết tay tiếng Việt & công thức, đối chiếu từng ý trong barem điểm, trích xuất nội dung bài làm + giải trình điểm + độ tin cậy; tự gắn cờ **Cần duyệt** với bài mờ hoặc độ tin cậy thấp. Khi chưa có API Key, giáo viên vẫn xem ảnh cắt từng câu để nhập điểm tay nhanh ngay trên màn hình.

3. **Kết nối trực tiếp Máy Photocopy trong mạng LAN (Scan-to-Folder)**:
   - Tự động lắng nghe thư mục `data/scan_inbox` (chia sẻ SMB/FTP cho máy photocopy Ricoh, Toshiba, Canon, Konica Minolta...).
   - Đặt cả xấp bài thi vào khay nạp tự động 2 mặt -> bấm Scan -> hệ thống tự phát hiện khi máy ghi xong file PDF, tự định tuyến đúng kỳ thi theo mã QR và chấm điểm tự động!

4. **Duyệt bài song song & Xuất bảng điểm Excel**:
   - Màn hình đối chiếu ảnh scan 2 mặt (zoom, xoay, bật/tắt lớp phủ OMR) song song bảng điểm sửa nhanh.
   - Xuất **Excel (`.xlsx`)** 3 sheet (*Bảng điểm tổng hợp*, *Chi tiết từng câu*, *Thống kê phổ điểm*) và **CSV** chuẩn UTF-8.

---

## Cài đặt & Khởi chạy nhanh (Mạng LAN trường học)

### Cách 1: Chạy trực tiếp trên Windows / Linux (Khuyên dùng cho máy phòng khảo thí)
- **Windows**: Nháy đúp file `start_lan.bat` (cần cài sẵn Python 3.11+).
- **Linux / macOS**:
  ```bash
  chmod +x start_lan.sh
  ./start_lan.sh
  ```
Mở trình duyệt tại `http://localhost:8000` (hoặc `http://<IP-LAN>:8000` từ máy giáo viên khác trong trường).

### Cách 2: Chạy bằng Docker Compose
```bash
cp .env.example .env
docker compose -f docker-compose.lan.yml up -d --build
```

---

## Hướng dẫn cấu hình Máy Photocopy Scan 2 mặt (SMB Scan-to-Folder)

1. Trên máy tính chạy phần mềm, chia sẻ (Share) thư mục `data/scan_inbox` (hoặc `./scan_inbox` nếu dùng Docker) với quyền Đọc/Ghi cho tài khoản SMB của máy photocopy.
2. Trên màn hình máy photocopy (Ricoh / Toshiba / Canon / Konica Minolta):
   - Tạo nút tắt **Scan to Folder** trỏ tới `\\<IP-May-Tinh>\scan_inbox`.
   - Cài đặt mặc định:
     - **Original Feed**: `2-Sided` (Scan 2 mặt tự động qua khay ARDF/SPDF)
     - **File Type**: `Multi-page PDF`
     - **Resolution**: `200 dpi` (tối ưu tốc độ & độ nét OMR)
     - **Color Mode**: `Grayscale` (hoặc Color)
3. Đặt cả xấp phiếu thi 2 mặt vào khay nạp tự động và nhấn **Start** — phần mềm sẽ tự động chấm ngay sau khi máy photocopy gửi file xong.

## Chạy kiểm thử tự động (E2E)
```bash
.venv/bin/pytest -v
```
