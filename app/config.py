"""Application configuration and directory bootstrap."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"

DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
DB_PATH = DATA_DIR / "chamdiem.db"
UPLOADS_DIR = DATA_DIR / "uploads"
PAPERS_DIR = DATA_DIR / "papers"
SHEETS_DIR = DATA_DIR / "sheets"
EXPORTS_DIR = DATA_DIR / "exports"
SCAN_INBOX_DIR = Path(
    os.getenv("SCAN_INBOX_DIR", str(DATA_DIR / "scan_inbox"))
).resolve()
SCAN_PROCESSED_DIR = DATA_DIR / "scan_processed"

APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = int(os.getenv("APP_PORT", "8000"))

DEFAULT_GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()


def ensure_directories() -> None:
    """Ensure all required runtime data directories exist."""
    for path in (
        DATA_DIR,
        UPLOADS_DIR,
        PAPERS_DIR,
        SHEETS_DIR,
        EXPORTS_DIR,
        SCAN_INBOX_DIR,
        SCAN_PROCESSED_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
