@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv" (
    echo [1/3] Dang tao moi truong ao Python ^(.venv^)...
    python -m venv .venv
    echo [2/3] Dang cai dat thu vien...
    .venv\Scripts\pip install --upgrade pip
    .venv\Scripts\pip install -r requirements.txt
)

if not exist "data\scan_inbox" mkdir "data\scan_inbox"

echo [3/3] Khoi dong He thong Cham Diem Tu Dong 2 Mat...
echo  - Truy cap trinh duyet: http://localhost:8000
echo  - Thu muc Scan-to-Folder cho may photocopy: %cd%\data\scan_inbox
echo.
.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
