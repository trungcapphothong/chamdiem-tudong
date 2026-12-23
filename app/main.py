"""Main FastAPI entrypoint serving REST APIs, scanned paper images, and the Web UI."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import database as db
from app.config import PAPERS_DIR, WEB_DIR, ensure_directories
from app.routers import batches, exams, settings, submissions
from app.services.folder_watcher import watcher


def _seed_sample_exam_if_empty() -> None:
    """Seed one ready-to-test sample MoET 2025 exam (MCQ + TF + Short + Essay) on first run."""
    if db.list_exams():
        return
    sample = {
        "id": "EX2025TOAN",
        "name": "Kiểm tra Giữa kỳ II — Toán 12 (Mẫu chuẩn 2025)",
        "subject": "Toán học",
        "school_name": "TRƯỜNG TRUNG CẤP PHỔ THÔNG",
        "grade_class": "Khối 12",
        "mode": "standard_sheet",
        "pages_per_paper": 2,
        "config": {
            "mcq_count": 12,
            "mcq_points_each": 0.25,
            "tf_count": 2,
            "tf_scoring": [0.1, 0.25, 0.5, 1.0],
            "short_count": 2,
            "short_points_each": 0.5,
            "essay_questions": [
                {
                    "number": 1,
                    "title": "Câu 1",
                    "max_score": 2.0,
                    "prompt": "Tìm khoảng đồng biến, nghịch biến của hàm số y = x³ - 3x² + 2.",
                    "expected_answer": "y' = 3x² - 6x; y' = 0 <=> x = 0 hoặc x = 2. Đồng biến trên (-∞; 0) và (2; +∞), nghịch biến trên (0; 2).",
                    "rubric": "Tính đúng đạo hàm (+0.5đ); giải đúng nghiệm y'=0 (+0.5đ); lập bảng xét dấu (+0.5đ); kết luận đúng khoảng ĐB/NB (+0.5đ).",
                },
                {
                    "number": 2,
                    "title": "Câu 2",
                    "max_score": 2.0,
                    "prompt": "Bài toán thực tế lập phương trình tìm vận tốc dự định.",
                    "expected_answer": "x = 45 km/h",
                    "rubric": "Đặt ẩn và điều kiện (+0.5đ); lập đúng phương trình (+0.75đ); giải đúng x = 45 và kết luận (+0.75đ).",
                },
            ],
            "printed_exam_rubric": "",
            "printed_exam_questions": [],
        },
        "answer_keys": {
            "101": {
                "mcq": {
                    "1": "A", "2": "B", "3": "C", "4": "D",
                    "5": "A", "6": "C", "7": "B", "8": "D",
                    "9": "A", "10": "B", "11": "C", "12": "A",
                },
                "tf": {
                    "1": {"a": "Đ", "b": "S", "c": "Đ", "d": "S"},
                    "2": {"a": "S", "b": "Đ", "c": "Đ", "d": "S"},
                },
                "short": {
                    "1": "12,5",
                    "2": "-4",
                },
            }
        },
        "students": {
            "001001": {"name": "Nguyễn Minh Anh", "class_name": "12A1"},
            "001002": {"name": "Trần Quốc Bảo", "class_name": "12A1"},
            "001003": {"name": "Lê Thảo Vy", "class_name": "12A2"},
        },
    }
    db.create_exam(sample)
    db.update_settings({"active_watch_exam_id": "EX2025TOAN"})


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    db.init_db()
    _seed_sample_exam_if_empty()
    await watcher.start()
    try:
        yield
    finally:
        await watcher.stop()


app = FastAPI(
    title="Chấm Điểm Tự Động — SmartExam Duplex Grader",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(exams.router)
app.include_router(batches.router)
app.include_router(submissions.router)
app.include_router(settings.router)

ensure_directories()
app.mount("/media/papers", StaticFiles(directory=str(PAPERS_DIR)), name="papers")
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "chamdiem-tudong"}


@app.get("/")
def serve_index():
    return FileResponse(str(WEB_DIR / "index.html"))
