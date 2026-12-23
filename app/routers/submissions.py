"""Submissions listing, inspection, teacher manual review, and AI re-grading endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from app import database as db
from app.models import SubmissionUpdate
from app.services.pipeline import recalculate_scores, regrade_submission_ai

router = APIRouter(prefix="/api/submissions", tags=["submissions"])


@router.get("")
def get_submissions(exam_id: str | None = None, status: str | None = None):
    subs = db.list_submissions(exam_id=exam_id, status=status)
    return {"submissions": subs}


@router.get("/{sub_id}")
def get_submission_detail(sub_id: str):
    sub = db.get_submission(sub_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi")
    return sub


@router.put("/{sub_id}")
def update_submission_review(sub_id: str, payload: SubmissionUpdate):
    existing = db.get_submission(sub_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi")
    exam = db.get_exam(existing["exam_id"])
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy kỳ thi")

    patch = payload.model_dump(exclude_unset=True)
    details = patch.get("details") if "details" in patch else existing["details"]

    # Auto-lookup student name from roster if SBD changed and name not manually overridden
    if "sbd" in patch and patch["sbd"] and not patch.get("student_name"):
        roster = exam.get("students") or {}
        rec = roster.get(patch["sbd"]) or roster.get(patch["sbd"].lstrip("0"))
        if isinstance(rec, dict):
            patch["student_name"] = rec.get("name", existing["student_name"])
            if not patch.get("student_class"):
                patch["student_class"] = rec.get("class_name", existing["student_class"])

    scores = recalculate_scores(exam, details)
    patch.update(scores)

    if patch.get("status") == "reviewed":
        patch["review_reasons"] = []

    updated = db.update_submission(sub_id, patch)
    return updated


@router.post("/{sub_id}/regrade-ai")
async def trigger_regrade_ai(sub_id: str):
    try:
        updated = await asyncio.to_thread(regrade_submission_ai, sub_id)
        return updated
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{sub_id}")
def remove_submission(sub_id: str):
    ok = db.delete_submission(sub_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi")
    return {"deleted": True}
