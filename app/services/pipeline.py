"""End-to-end duplex scan grading pipeline: PDF split -> OMR -> AI -> DB."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app import database as db
from app.config import PAPERS_DIR
from app.services.ai_grader import grade_essay_pages, grade_printed_exam_pages
from app.services.omr_engine import (
    PageAnalysis,
    analyze_page,
    crop_essay_regions,
    load_scan_pages,
    pair_duplex_pages,
    read_standard_omr_sheet,
)


def compute_exam_max_score(exam: dict[str, Any]) -> float:
    """Compute the theoretical maximum score of an exam from its configuration."""
    cfg = exam.get("config") or {}
    if exam.get("mode") == "printed_exam":
        qs = cfg.get("printed_exam_questions") or []
        total = sum(float(q.get("max_score", 0.0)) for q in qs)
        return round(total, 2) if total > 0 else 10.0

    mcq_max = int(cfg.get("mcq_count", 0)) * float(cfg.get("mcq_points_each", 0.25))
    tf_scoring = cfg.get("tf_scoring") or [0.1, 0.25, 0.5, 1.0]
    tf_max = int(cfg.get("tf_count", 0)) * (float(tf_scoring[-1]) if tf_scoring else 1.0)
    short_max = int(cfg.get("short_count", 0)) * float(cfg.get("short_points_each", 0.5))
    essay_max = sum(
        float(q.get("max_score", 0.0)) for q in (cfg.get("essay_questions") or [])
    )
    total = mcq_max + tf_max + short_max + essay_max
    return round(total, 2) if total > 0 else 10.0


def recalculate_scores(
    exam: dict[str, Any], details: dict[str, Any]
) -> dict[str, float]:
    """Recalculate subtotal and total scores cleanly from editable question details."""
    if exam.get("mode") == "printed_exam":
        items = details.get("printed_items") or []
        mcq_score = sum(
            float(it.get("score", 0.0))
            for it in items
            if it.get("type") in ("mcq", "tf", "short")
        )
        essay_score = sum(
            float(it.get("score", 0.0))
            for it in items
            if it.get("type") not in ("mcq", "tf", "short")
        )
        total = mcq_score + essay_score
        return {
            "mcq_score": round(mcq_score, 2),
            "tf_score": 0.0,
            "short_score": 0.0,
            "essay_score": round(essay_score, 2),
            "total_score": round(total, 2),
            "max_score": compute_exam_max_score(exam),
        }

    mcq_score = sum(float(q.get("score", 0.0)) for q in (details.get("mcq") or []))
    tf_score = sum(float(q.get("score", 0.0)) for q in (details.get("tf") or []))
    short_score = sum(float(q.get("score", 0.0)) for q in (details.get("short") or []))
    essay_score = sum(float(q.get("score", 0.0)) for q in (details.get("essay") or []))
    total = mcq_score + tf_score + short_score + essay_score
    return {
        "mcq_score": round(mcq_score, 2),
        "tf_score": round(tf_score, 2),
        "short_score": round(short_score, 2),
        "essay_score": round(essay_score, 2),
        "total_score": round(total, 2),
        "max_score": compute_exam_max_score(exam),
    }


def _save_jpeg(img: np.ndarray, dest: Path, quality: int = 86) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest), img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    return str(dest.relative_to(PAPERS_DIR)).replace("\\", "/")


def _lookup_student(exam: dict[str, Any], sbd: str) -> tuple[str, str]:
    students = exam.get("students") or {}
    if not sbd:
        return "", ""
    rec = students.get(sbd) or students.get(sbd.lstrip("0"))
    if isinstance(rec, dict):
        return str(rec.get("name") or ""), str(rec.get("class_name") or "")
    return "", ""


def detect_exam_id_from_file(file_path: Path) -> str | None:
    """Quickly peek at page 1 QR code to auto-route Scan-to-Folder files to their exam."""
    try:
        pages = load_scan_pages(file_path, dpi=150)
        if not pages:
            return None
        analysis = analyze_page(pages[0], 1)
        if analysis.qr_exam_id and db.get_exam(analysis.qr_exam_id):
            return analysis.qr_exam_id
    except Exception:
        return None
    return None


def process_scan_batch(
    exam_id: str,
    file_paths: list[Path],
    batch_id: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Process one or more uploaded/scanned duplex files and persist graded submissions."""
    exam = db.get_exam(exam_id, db_path)
    if not exam:
        db.update_batch(
            batch_id,
            {"status": "failed", "error_message": f"Không tìm thấy kỳ thi {exam_id}"},
            db_path,
        )
        raise ValueError(f"Exam not found: {exam_id}")

    settings = db.get_settings(db_path)
    api_key = settings.get("gemini_api_key", "").strip()
    gemini_model = settings.get("gemini_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    omr_threshold = float(settings.get("omr_fill_threshold", "0.34") or 0.34)

    db.update_batch(batch_id, {"status": "processing"}, db_path)

    try:
        all_raw_pages: list[np.ndarray] = []
        for fp in file_paths:
            all_raw_pages.extend(load_scan_pages(fp, dpi=200))

        analyses: list[PageAnalysis] = [
            analyze_page(img, idx + 1) for idx, img in enumerate(all_raw_pages)
        ]

        mode = exam.get("mode", "standard_sheet")
        pages_per_paper = int(exam.get("pages_per_paper", 2))
        paper_groups = pair_duplex_pages(analyses, mode=mode, pages_per_paper=pages_per_paper)

        db.update_batch(
            batch_id,
            {
                "total_pages": len(analyses),
                "total_papers": len(paper_groups),
                "processed_papers": 0,
            },
            db_path,
        )

        max_score = compute_exam_max_score(exam)
        created_subs: list[dict[str, Any]] = []

        for idx, group in enumerate(paper_groups, start=1):
            sub_id = db.short_id("SB")
            sub_dir = PAPERS_DIR / exam_id / batch_id / sub_id

            if mode == "standard_sheet":
                sub_payload = _grade_standard_paper(
                    exam=exam,
                    group=group,
                    sub_dir=sub_dir,
                    omr_threshold=omr_threshold,
                    api_key=api_key,
                    gemini_model=gemini_model,
                    max_score=max_score,
                )
            else:
                sub_payload = _grade_printed_paper(
                    exam=exam,
                    group=group,
                    sub_dir=sub_dir,
                    api_key=api_key,
                    gemini_model=gemini_model,
                    max_score=max_score,
                )

            sub_payload.update(
                {
                    "id": sub_id,
                    "exam_id": exam_id,
                    "batch_id": batch_id,
                    "paper_index": idx,
                }
            )
            sub = db.create_submission(sub_payload, db_path)
            created_subs.append(sub)
            db.update_batch(batch_id, {"processed_papers": idx}, db_path)

        db.update_batch(
            batch_id,
            {
                "status": "completed",
                "processed_papers": len(created_subs),
                "completed_at": db.utc_now_iso(),
            },
            db_path,
        )
        return {
            "batch": db.get_batch(batch_id, db_path),
            "submissions": created_subs,
        }
    except Exception as exc:
        db.update_batch(
            batch_id,
            {
                "status": "failed",
                "error_message": str(exc),
                "completed_at": db.utc_now_iso(),
            },
            db_path,
        )
        raise


def _grade_standard_paper(
    exam: dict[str, Any],
    group: list[PageAnalysis],
    sub_dir: Path,
    omr_threshold: float,
    api_key: str,
    gemini_model: str,
    max_score: float,
) -> dict[str, Any]:
    cfg = exam.get("config") or {}
    answer_keys = exam.get("answer_keys") or {}
    review_reasons: list[str] = []
    pages_meta: dict[str, Any] = {
        "front_raw": "",
        "front_warped": "",
        "front_overlay": "",
        "back_pages": [],
        "essay_crops": [],
    }

    front = group[0]
    backs = group[1:]

    pages_meta["front_raw"] = _save_jpeg(front.raw_image, sub_dir / "front_raw.jpg")

    sbd = ""
    exam_code = ""
    mcq_score = 0.0
    tf_score = 0.0
    short_score = 0.0
    details: dict[str, Any] = {"mcq": [], "tf": [], "short": [], "essay": []}

    if front.fiducials_found and front.warped_image is not None:
        pages_meta["front_warped"] = _save_jpeg(
            front.warped_image, sub_dir / "front_warped.jpg"
        )
        omr = read_standard_omr_sheet(
            warped_bgr=front.warped_image,
            exam_config=cfg,
            answer_keys=answer_keys,
            threshold=omr_threshold,
        )
        pages_meta["front_overlay"] = _save_jpeg(
            omr["overlay_image"], sub_dir / "front_overlay.jpg"
        )
        sbd = omr["sbd"]
        exam_code = omr["exam_code"]
        mcq_score = omr["mcq_score"]
        tf_score = omr["tf_score"]
        short_score = omr["short_score"]
        details["mcq"] = omr["mcq"]
        details["tf"] = omr["tf"]
        details["short"] = omr["short"]
        review_reasons.extend(omr["review_reasons"])
    else:
        review_reasons.append(
            "Không tìm thấy đủ 4 ô vuông định vị trên Mặt 1 (giấy bị lệch mạnh hoặc cắt góc)"
        )

    # Process back/essay pages
    essay_questions = cfg.get("essay_questions") or []
    essay_images_for_ai: list[np.ndarray] = []

    for b_idx, back in enumerate(backs, start=1):
        img_to_use = back.warped_image if back.warped_image is not None else back.raw_image
        rel = _save_jpeg(img_to_use, sub_dir / f"back_{b_idx}.jpg")
        pages_meta["back_pages"].append(rel)
        if not back.is_blank:
            essay_images_for_ai.append(img_to_use)
            # Crop structured essay boxes on first warped back page
            if b_idx == 1 and back.warped_image is not None and essay_questions:
                for crop_info in crop_essay_regions(back.warped_image, essay_questions):
                    crop_rel = _save_jpeg(
                        crop_info["image"],
                        sub_dir / f"essay_q{crop_info['number']}.jpg",
                    )
                    pages_meta["essay_crops"].append(
                        {
                            "number": crop_info["number"],
                            "title": crop_info["title"],
                            "path": crop_rel,
                        }
                    )

    essay_score = 0.0
    if essay_questions:
        essay_results, essay_reasons = grade_essay_pages(
            images=essay_images_for_ai,
            exam=exam,
            api_key=api_key,
            model=gemini_model,
        )
        details["essay"] = essay_results
        essay_score = round(sum(float(q.get("score", 0.0)) for q in essay_results), 2)
        review_reasons.extend(essay_reasons)

    student_name, student_class = _lookup_student(exam, sbd)
    total_score = round(mcq_score + tf_score + short_score + essay_score, 2)
    status = "needs_review" if review_reasons else "graded"

    return {
        "sbd": sbd,
        "student_name": student_name,
        "student_class": student_class,
        "exam_code": exam_code,
        "status": status,
        "review_reasons": review_reasons,
        "mcq_score": round(mcq_score, 2),
        "tf_score": round(tf_score, 2),
        "short_score": round(short_score, 2),
        "essay_score": round(essay_score, 2),
        "total_score": total_score,
        "max_score": max_score,
        "details": details,
        "pages": pages_meta,
    }


def _grade_printed_paper(
    exam: dict[str, Any],
    group: list[PageAnalysis],
    sub_dir: Path,
    api_key: str,
    gemini_model: str,
    max_score: float,
) -> dict[str, Any]:
    """Mode B: Grade student answers directly on teacher's existing printed exam pages."""
    pages_meta: dict[str, Any] = {
        "front_raw": "",
        "front_warped": "",
        "front_overlay": "",
        "back_pages": [],
        "essay_crops": [],
    }
    non_blank_imgs: list[np.ndarray] = []

    for idx, page in enumerate(group, start=1):
        img = page.raw_image
        rel = _save_jpeg(img, sub_dir / f"page_{idx}.jpg")
        if idx == 1:
            pages_meta["front_raw"] = rel
        else:
            pages_meta["back_pages"].append(rel)
        if not page.is_blank:
            non_blank_imgs.append(img)

    ai_res = grade_printed_exam_pages(
        images=non_blank_imgs,
        exam=exam,
        api_key=api_key,
        model=gemini_model,
    )
    sbd = ai_res["sbd"]
    roster_name, roster_class = _lookup_student(exam, sbd)
    student_name = roster_name or ai_res["student_name"]
    student_class = roster_class or ai_res["student_class"]

    mcq_score = round(ai_res["mcq_score"], 2)
    essay_score = round(ai_res["essay_score"], 2)
    total_score = round(mcq_score + essay_score, 2)
    review_reasons = ai_res["review_reasons"]
    status = "needs_review" if review_reasons else "graded"

    return {
        "sbd": sbd,
        "student_name": student_name,
        "student_class": student_class,
        "exam_code": ai_res["exam_code"],
        "status": status,
        "review_reasons": review_reasons,
        "mcq_score": mcq_score,
        "tf_score": 0.0,
        "short_score": 0.0,
        "essay_score": essay_score,
        "total_score": total_score,
        "max_score": max_score,
        "details": {"printed_items": ai_res["printed_items"]},
        "pages": pages_meta,
    }


def regrade_submission_ai(
    sub_id: str, db_path: Path | None = None
) -> dict[str, Any]:
    """Re-run Gemini Vision AI grading on an existing submission's saved scanned images."""
    sub = db.get_submission(sub_id, db_path)
    if not sub:
        raise ValueError("Không tìm thấy bài thi")
    exam = db.get_exam(sub["exam_id"], db_path)
    if not exam:
        raise ValueError("Không tìm thấy kỳ thi")

    settings = db.get_settings(db_path)
    api_key = settings.get("gemini_api_key", "").strip()
    model = settings.get("gemini_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    if not api_key:
        raise ValueError("Vui lòng nhập Gemini API Key trong mục Cài đặt trước khi chấm lại AI")

    pages = sub.get("pages") or {}
    details = dict(sub.get("details") or {})
    review_reasons = [
        r for r in (sub.get("review_reasons") or []) if "Tự luận" not in r and "AI" not in r and "Đề in sẵn" not in r
    ]

    if exam.get("mode") == "printed_exam":
        rel_paths = [p for p in [pages.get("front_raw"), *(pages.get("back_pages") or [])] if p]
        imgs = [cv2.imread(str(PAPERS_DIR / p)) for p in rel_paths]
        imgs = [im for im in imgs if im is not None]
        ai_res = grade_printed_exam_pages(imgs, exam, api_key, model)
        details["printed_items"] = ai_res["printed_items"]
        review_reasons.extend(ai_res["review_reasons"])
        scores = recalculate_scores(exam, details)
        return db.update_submission(
            sub_id,
            {
                "sbd": sub["sbd"] or ai_res["sbd"],
                "student_name": sub["student_name"] or ai_res["student_name"],
                "student_class": sub["student_class"] or ai_res["student_class"],
                "exam_code": sub["exam_code"] or ai_res["exam_code"],
                "details": details,
                "review_reasons": review_reasons,
                "status": "needs_review" if review_reasons else "graded",
                **scores,
            },
            db_path,
        )  # type: ignore[return-value]
    else:
        rel_paths = list(pages.get("back_pages") or [])
        imgs = [cv2.imread(str(PAPERS_DIR / p)) for p in rel_paths]
        imgs = [im for im in imgs if im is not None]
        essay_results, essay_reasons = grade_essay_pages(imgs, exam, api_key, model)
        details["essay"] = essay_results
        review_reasons.extend(essay_reasons)
        scores = recalculate_scores(exam, details)
        return db.update_submission(
            sub_id,
            {
                "details": details,
                "review_reasons": review_reasons,
                "status": "needs_review" if review_reasons else "graded",
                **scores,
            },
            db_path,
        )  # type: ignore[return-value]
