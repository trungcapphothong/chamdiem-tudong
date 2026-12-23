"""Exam management, answer key, student roster, and A4 2-sided PDF sheet endpoints."""

from __future__ import annotations

import csv
import io
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Response, UploadFile

from app import database as db
from app.models import ExamCreate, ExamUpdate
from app.services.excel_exporter import export_exam_csv, export_exam_xlsx
from app.services.pipeline import compute_exam_max_score
from app.services.sheet_generator import generate_answer_sheet_pdf

router = APIRouter(prefix="/api/exams", tags=["exams"])


@router.get("")
def get_exams():
    exams = db.list_exams()
    for ex in exams:
        ex["max_score"] = compute_exam_max_score(ex)
    return {"exams": exams}


@router.post("")
def post_exam(payload: ExamCreate):
    data = payload.model_dump()
    exam = db.create_exam(data)
    exam["max_score"] = compute_exam_max_score(exam)
    return exam


@router.get("/{exam_id}")
def get_exam_detail(exam_id: str):
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    exam["max_score"] = compute_exam_max_score(exam)
    return exam


@router.put("/{exam_id}")
def put_exam(exam_id: str, payload: ExamUpdate):
    patch = payload.model_dump(exclude_unset=True)
    updated = db.update_exam(exam_id, patch)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    updated["max_score"] = compute_exam_max_score(updated)
    return updated


@router.delete("/{exam_id}")
def remove_exam(exam_id: str):
    ok = db.delete_exam(exam_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    return {"deleted": True}


@router.get("/{exam_id}/sheet.pdf")
def download_answer_sheet(exam_id: str):
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    pdf_bytes = generate_answer_sheet_pdf(exam)
    filename = f"Phieu_2_mat_{exam_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}"},
    )


@router.post("/{exam_id}/students/import")
async def import_students_csv(exam_id: str, file: UploadFile = File(...)):
    """Import student roster from CSV (columns: sbd, name/ho_ten, class/lop)."""
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")

    raw = await file.read()
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    students = dict(exam.get("students") or {})
    added = 0

    for row_idx, row in enumerate(reader):
        if not row or len(row) < 2:
            continue
        first = row[0].strip()
        if row_idx == 0 and any(k in first.lower() for k in ("sbd", "số báo danh", "so bao danh", "mã")):
            continue
        sbd = first.zfill(6) if first.isdigit() and len(first) <= 6 else first
        name = row[1].strip()
        cls = row[2].strip() if len(row) >= 3 else ""
        if sbd and name:
            students[sbd] = {"name": name, "class_name": cls}
            added += 1

    updated = db.update_exam(exam_id, {"students": students})
    return {"imported": added, "total_students": len(students), "exam": updated}


@router.get("/{exam_id}/export.xlsx")
def download_exam_excel(exam_id: str):
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    subs = db.list_submissions(exam_id=exam_id)
    xlsx_bytes = export_exam_xlsx(exam, subs)
    filename = f"BangDiem_{exam_id}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/{exam_id}/export.csv")
def download_exam_csv(exam_id: str):
    exam = db.get_exam(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")
    subs = db.list_submissions(exam_id=exam_id)
    csv_bytes = export_exam_csv(subs)
    filename = f"BangDiem_{exam_id}.csv"
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
