"""Duplex scan upload, Scan-to-Folder photocopier watcher control, and demo batch endpoints."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app import database as db
from app.config import UPLOADS_DIR
from app.services.folder_watcher import watcher
from app.services.pipeline import process_scan_batch
from scripts.generate_demo_scan import generate_synthetic_duplex_pdf

router = APIRouter(prefix="/api/batches", tags=["batches"])


@router.get("")
def get_batches(exam_id: str | None = None):
    return {"batches": db.list_batches(exam_id=exam_id)}


@router.post("/upload")
async def upload_scan_files(
    exam_id: str = Form(...),
    files: list[UploadFile] = File(...),
):
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    if not files:
        raise HTTPException(status_code=400, detail="Chưa chọn file PDF hoặc ảnh bài thi")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_paths: list[Path] = []
    names: list[str] = []

    for f in files:
        safe_name = Path(f.filename or "scan.pdf").name
        dest = UPLOADS_DIR / f"{exam_id}_{stamp}_{safe_name}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        content = await f.read()
        dest.write_bytes(content)
        saved_paths.append(dest)
        names.append(safe_name)

    batch = db.create_batch(
        exam_id=exam_id,
        filename=", ".join(names),
        source="upload",
    )
    result = await asyncio.to_thread(
        process_scan_batch, exam_id, saved_paths, batch["id"]
    )
    return result


@router.post("/demo/{exam_id}")
async def run_demo_duplex_scan(exam_id: str):
    """Generate a realistic 3-student 2-sided photocopier scan PDF and run full grading pipeline."""
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    demo_pdf_path = UPLOADS_DIR / f"demo_duplex_{exam_id}_{stamp}.pdf"
    await asyncio.to_thread(generate_synthetic_duplex_pdf, exam, None, demo_pdf_path)

    batch = db.create_batch(
        exam_id=exam_id,
        filename=f"Demo_Scan_2Mat_{exam_id}.pdf",
        source="demo",
    )
    result = await asyncio.to_thread(
        process_scan_batch, exam_id, [demo_pdf_path], batch["id"]
    )
    return result


@router.get("/watcher/status")
def get_watcher_status():
    settings = db.get_settings()
    return {
        "inbox_dir": str(watcher.get_inbox_dir()),
        "auto_watch_enabled": settings.get("auto_watch_enabled", "true").lower() == "true",
        "active_watch_exam_id": settings.get("active_watch_exam_id", ""),
        "pending_files": watcher.list_pending_files(),
        "last_scan_at": watcher.last_scan_at,
        "last_event": watcher.last_event,
        "processed_count": watcher.processed_count,
    }


@router.post("/watcher/scan-now")
async def trigger_watcher_now():
    triggered = await asyncio.to_thread(watcher.scan_once, True)
    return {
        "triggered_batches": triggered,
        "last_event": watcher.last_event,
        "pending_files": watcher.list_pending_files(),
    }
