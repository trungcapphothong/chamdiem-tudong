"""Background Scan-to-Folder watcher for school LAN photocopiers (SMB/FTP inbox)."""

from __future__ import annotations

import asyncio
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app import database as db
from app.config import SCAN_INBOX_DIR, SCAN_PROCESSED_DIR
from app.services.pipeline import detect_exam_id_from_file, process_scan_batch

logger = logging.getLogger("chamdiem.watcher")

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}


class ScanFolderWatcher:
    """Watches the photocopier Scan-to-Folder inbox and auto-grades completed PDFs/images."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._seen_sizes: dict[Path, int] = {}
        self.last_scan_at: str = ""
        self.last_event: str = "Đang chờ file từ máy photocopy..."
        self.processed_count: int = 0

    def get_inbox_dir(self) -> Path:
        settings = db.get_settings()
        raw = settings.get("scan_inbox_dir") or str(SCAN_INBOX_DIR)
        path = Path(raw).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def list_pending_files(self) -> list[dict[str, Any]]:
        inbox = self.get_inbox_dir()
        files: list[dict[str, Any]] = []
        for p in sorted(inbox.iterdir()):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS and not p.name.startswith("."):
                stat = p.stat()
                files.append(
                    {
                        "name": p.name,
                        "size_bytes": stat.st_size,
                        "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    }
                )
        return files

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="scan_folder_watcher")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                settings = db.get_settings()
                if settings.get("auto_watch_enabled", "true").lower() == "true":
                    await asyncio.to_thread(self.scan_once)
            except Exception as exc:
                logger.warning("Scan-to-Folder poll error: %s", exc)
                self.last_event = f"Lỗi quét thư mục: {exc}"
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                continue

    def scan_once(self, force_immediate: bool = False) -> list[dict[str, Any]]:
        """Check inbox for stable new files, auto-route to matching exam, grade, and archive."""
        inbox = self.get_inbox_dir()
        settings = db.get_settings()
        fallback_exam_id = settings.get("active_watch_exam_id", "").strip()
        self.last_scan_at = datetime.now().isoformat(timespec="seconds")

        triggered: list[dict[str, Any]] = []
        for path in sorted(inbox.iterdir()):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if path.name.startswith(".") or path.name.endswith(".part") or path.name.endswith(".tmp"):
                continue

            size = path.stat().st_size
            if size == 0:
                continue

            # Debounce: wait until file size stops growing across two polls (photocopier finishing write)
            if not force_immediate:
                prev_size = self._seen_sizes.get(path)
                if prev_size is None or prev_size != size:
                    self._seen_sizes[path] = size
                    continue
            self._seen_sizes.pop(path, None)

            # Auto-detect target exam via QR code first, else active watch exam
            target_exam_id = detect_exam_id_from_file(path) or fallback_exam_id
            if not target_exam_id or not db.get_exam(target_exam_id):
                self.last_event = (
                    f"Phát hiện '{path.name}' nhưng chưa xác định được kỳ thi đích — "
                    f"vui lòng chọn 'Kỳ thi nhận tự động' trong trang Scan."
                )
                continue

            SCAN_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = SCAN_PROCESSED_DIR / f"{stamp}_{path.name}"
            shutil.move(str(path), str(dest))

            batch = db.create_batch(
                exam_id=target_exam_id,
                filename=path.name,
                source="scan_folder",
            )
            try:
                res = process_scan_batch(
                    exam_id=target_exam_id,
                    file_paths=[dest],
                    batch_id=batch["id"],
                )
                self.processed_count += 1
                self.last_event = (
                    f"Đã tự động chấm '{path.name}' ({len(res['submissions'])} bài) vào kỳ thi {target_exam_id}."
                )
                triggered.append(res["batch"])
            except Exception as exc:
                self.last_event = f"Lỗi chấm file '{path.name}': {exc}"

        return triggered


watcher = ScanFolderWatcher()
