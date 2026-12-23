"""End-to-end verification tests for A4 2-sided PDF generation, duplex OMR, and API."""

from __future__ import annotations

import io
from pathlib import Path

import fitz
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app import config, database as db
from app.main import app
from app.services.omr_engine import analyze_page, load_scan_pages, pair_duplex_pages
from app.services.pipeline import process_scan_batch
from app.services.sheet_generator import generate_answer_sheet_pdf
from scripts.generate_demo_scan import generate_synthetic_duplex_pdf


def _make_sample_exam() -> dict:
    return {
        "id": "EXTEST01",
        "name": "Kiểm tra Toán 12 — E2E",
        "subject": "Toán học",
        "school_name": "TRƯỜNG TRUNG CẤP PHỔ THÔNG",
        "grade_class": "12A1",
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
                    "prompt": "Tìm khoảng đồng biến nghịch biến",
                    "expected_answer": "y' = 3x^2 - 6x",
                    "rubric": "Đạo hàm 0.5đ; nghiệm 0.5đ; kết luận 1.0đ",
                },
                {
                    "number": 2,
                    "title": "Câu 2",
                    "max_score": 2.0,
                    "prompt": "Giải bài toán thực tế",
                    "expected_answer": "x = 45 km/h",
                    "rubric": "Lập pt 1.0đ; giải đúng 1.0đ",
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
                "short": {"1": "12,5", "2": "-4"},
            }
        },
        "students": {
            "001001": {"name": "Nguyễn Minh Anh", "class_name": "12A1"},
            "001002": {"name": "Trần Quốc Bảo", "class_name": "12A1"},
            "001003": {"name": "Lê Thảo Vy", "class_name": "12A2"},
        },
    }


def test_duplex_sheet_generation_and_omr_accuracy(tmp_path: Path):
    """Verify A4 2-sided PDF generation + skew + 180-deg upside-down auto-correction + exact OMR."""
    db_file = tmp_path / "test.db"
    db.init_db(db_file)
    exam = db.create_exam(_make_sample_exam(), db_file)

    # 1. Verify printable 2-sided A4 PDF
    sheet_pdf = generate_answer_sheet_pdf(exam)
    doc = fitz.open(stream=sheet_pdf, filetype="pdf")
    assert len(doc) == 2
    doc.close()

    # 2. Generate synthetic 3-student duplex photocopier scan PDF (skewed + flipped 180°)
    scan_pdf_path = tmp_path / "duplex_3students.pdf"
    generate_synthetic_duplex_pdf(exam, output_path=scan_pdf_path)

    raw_pages = load_scan_pages(scan_pdf_path, dpi=200)
    assert len(raw_pages) == 6

    analyses = [analyze_page(img, i + 1) for i, img in enumerate(raw_pages)]
    # All 6 pages must have 4 corner fiducials detected and QR decoded even when flipped 180°!
    for idx, a in enumerate(analyses):
        assert a.fiducials_found, f"Page {idx + 1} fiducials not found"
        assert a.qr_exam_id == "EXTEST01", f"Page {idx + 1} QR exam mismatch: {a.qr_raw}"
        expected_role = "P1" if idx % 2 == 0 else "P2"
        assert a.qr_page_role == expected_role

    # Student 2 Page 2 (idx 3) and Student 3 Page 1 & 2 (idx 4, 5) were flipped 180°
    assert analyses[3].rotated_180 is True
    assert analyses[4].rotated_180 is True
    assert analyses[5].rotated_180 is True

    groups = pair_duplex_pages(analyses, mode="standard_sheet")
    assert len(groups) == 3

    # 3. Run full pipeline
    batch = db.create_batch(exam["id"], scan_pdf_path.name, source="demo", db_path=db_file)
    result = process_scan_batch(exam["id"], [scan_pdf_path], batch["id"], db_path=db_file)
    subs = result["submissions"]
    assert len(subs) == 3

    # Student 1: perfect on all OMR sections (12*0.25=3.0, 2*1.0=2.0, 2*0.5=1.0)
    s1 = subs[0]
    assert s1["sbd"] == "001001"
    assert s1["student_name"] == "Nguyễn Minh Anh"
    assert s1["exam_code"] == "101"
    assert s1["mcq_score"] == 3.0
    assert s1["tf_score"] == 2.0
    assert s1["short_score"] == 1.0
    assert len(s1["pages"]["essay_crops"]) == 2

    # Student 2: 3 wrong MCQ (9*0.25=2.25), TF Q1 3/4 (0.5) + Q2 3/4 (0.5) = 1.0, Short 1/2 (0.5)
    s2 = subs[1]
    assert s2["sbd"] == "001002"
    assert s2["student_name"] == "Trần Quốc Bảo"
    assert s2["mcq_score"] == 2.25
    assert s2["tf_score"] == 1.0
    assert s2["short_score"] == 0.5

    # Student 3 (upside-down P1 + P2, Q4 double-marked): 9 right MCQ (2.25), flagged needs_review
    s3 = subs[2]
    assert s3["sbd"] == "001003"
    assert s3["student_name"] == "Lê Thảo Vy"
    assert s3["mcq_score"] == 2.25
    assert s3["status"] == "needs_review"
    q4 = next(q for q in s3["details"]["mcq"] if q["question"] == 4)
    assert q4["status"] == "multiple"


def test_api_end_to_end_flow():
    """Verify HTTP API: health, exams, sheet PDF, demo batch, manual review edit, and Excel export."""
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # Sample seeded exam exists
        exams_resp = client.get("/api/exams").json()["exams"]
        assert len(exams_resp) >= 1
        exam_id = exams_resp[0]["id"]

        # Download printable 2-sided PDF
        pdf_resp = client.get(f"/api/exams/{exam_id}/sheet.pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content[:4] == b"%PDF"

        # Run demo 2-sided scan batch
        demo_resp = client.post(f"/api/batches/demo/{exam_id}")
        assert demo_resp.status_code == 200
        subs = demo_resp.json()["submissions"]
        assert len(subs) == 3

        # Teacher grades essay manually & marks reviewed
        sub = subs[0]
        details = sub["details"]
        if details.get("essay"):
            details["essay"][0]["score"] = 1.75
            details["essay"][1]["score"] = 2.0
        upd = client.put(
            f"/api/submissions/{sub['id']}",
            json={
                "status": "reviewed",
                "teacher_note": "Trình bày rõ ràng",
                "details": details,
            },
        )
        assert upd.status_code == 200
        upd_data = upd.json()
        assert upd_data["status"] == "reviewed"
        assert upd_data["essay_score"] == 3.75
        assert upd_data["total_score"] == 9.75

        # Export Excel & verify workbook sheets
        xlsx_resp = client.get(f"/api/exams/{exam_id}/export.xlsx")
        assert xlsx_resp.status_code == 200
        wb = load_workbook(io.BytesIO(xlsx_resp.content))
        assert "Bảng điểm tổng hợp" in wb.sheetnames
        assert "Thống kê phổ điểm" in wb.sheetnames
