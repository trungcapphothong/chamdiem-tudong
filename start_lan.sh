#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "[1/3] Tạo môi trường ảo Python (.venv)..."
  python3 -m venv .venv
  echo "[2/3] Cài đặt thư viện (FastAPI, OpenCV, PyMuPDF, ReportLab, OpenPyXL)..."
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

mkdir -p data/scan_inbox

LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "127.0.0.1")
echo "[3/3] Khởi động Hệ thống Chấm Điểm Tự Động 2 Mặt..."
echo " -> Truy cập trên máy này:    http://localhost:8000"
echo " -> Truy cập trong mạng LAN: http://${LAN_IP}:8000"
echo " -> Thư mục Scan-to-Folder:  $(pwd)/data/scan_inbox"
echo ""

exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
