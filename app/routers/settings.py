"""Application settings & LAN network info endpoints."""

from __future__ import annotations

import socket

from fastapi import APIRouter

from app import database as db
from app.config import APP_PORT
from app.models import SettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


@router.get("")
def get_app_settings():
    raw = db.get_settings()
    api_key = raw.get("gemini_api_key", "")
    masked = ""
    if api_key:
        masked = api_key[:6] + "•" * max(4, len(api_key) - 10) + api_key[-4:] if len(api_key) > 12 else "••••••"
    lan_ip = _get_lan_ip()
    return {
        "gemini_api_key_set": bool(api_key),
        "gemini_api_key_masked": masked,
        "gemini_model": raw.get("gemini_model", "gemini-2.5-flash"),
        "scan_inbox_dir": raw.get("scan_inbox_dir", ""),
        "auto_watch_enabled": raw.get("auto_watch_enabled", "true").lower() == "true",
        "active_watch_exam_id": raw.get("active_watch_exam_id", ""),
        "school_name_default": raw.get("school_name_default", "TRƯỜNG TRUNG CẤP PHỔ THÔNG"),
        "omr_fill_threshold": float(raw.get("omr_fill_threshold", "0.34") or 0.34),
        "lan_url": f"http://{lan_ip}:{APP_PORT}",
    }


@router.put("")
def put_app_settings(payload: SettingsUpdate):
    patch = payload.model_dump(exclude_unset=True)
    # Preserve existing key if user leaves field blank unless explicitly clearing with "__CLEAR__"
    if "gemini_api_key" in patch:
        val = (patch["gemini_api_key"] or "").strip()
        if val == "__CLEAR__":
            patch["gemini_api_key"] = ""
        elif val == "":
            patch.pop("gemini_api_key")
    db.update_settings(patch)
    return get_app_settings()
