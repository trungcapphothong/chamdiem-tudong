"""Gemini Vision AI grader for handwritten essays and direct printed exams."""

from __future__ import annotations

import base64
import json
import re
from typing import Any

import cv2
import httpx
import numpy as np


def _encode_image_jpeg_b64(img: np.ndarray, max_dim: int = 1600, quality: int = 85) -> str:
    """Resize if needed and base64-encode a BGR image as JPEG for Gemini Vision."""
    h, w = img.shape[:2]
    scale = min(1.0, float(max_dim) / max(h, w))
    if scale < 1.0:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise ValueError("Không thể mã hóa ảnh JPEG để gửi AI")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def _extract_json_payload(text: str) -> dict[str, Any]:
    """Robustly parse JSON from Gemini response text."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _call_gemini_vision(
    api_key: str,
    model: str,
    prompt: str,
    images: list[np.ndarray],
    timeout_sec: float = 90.0,
) -> dict[str, Any]:
    """Call Gemini generateContent REST endpoint with structured JSON output."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    parts: list[dict[str, Any]] = [{"text": prompt}]
    for img in images:
        parts.append(
            {
                "inlineData": {
                    "mimeType": "image/jpeg",
                    "data": _encode_image_jpeg_b64(img),
                }
            }
        )

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    with httpx.Client(timeout=timeout_sec) as client:
        resp = client.post(url, params={"key": api_key}, json=payload)
        if resp.status_code >= 400:
            detail = resp.text[:400]
            raise RuntimeError(f"Gemini API lỗi {resp.status_code}: {detail}")
        data = resp.json()

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini API không trả về kết quả chấm")
    content_parts = candidates[0].get("content", {}).get("parts", [])
    raw_text = "".join(p.get("text", "") for p in content_parts if "text" in p)
    return _extract_json_payload(raw_text)


def build_pending_essay_results(
    essay_questions: list[dict[str, Any]],
    reason: str = "Chưa cấu hình Gemini API Key — giáo viên chấm trực tiếp hoặc nhập API Key trong Cài đặt.",
) -> tuple[list[dict[str, Any]], list[str]]:
    """Create manual-review placeholder records when AI is unavailable or unconfigured."""
    results: list[dict[str, Any]] = []
    for idx, q in enumerate(essay_questions, start=1):
        results.append(
            {
                "number": int(q.get("number", idx)),
                "title": str(q.get("title") or f"Câu {idx}"),
                "max_score": float(q.get("max_score", 1.0)),
                "score": 0.0,
                "transcribed_text": "",
                "criteria_breakdown": [],
                "feedback": reason,
                "confidence": 0.0,
                "needs_review": True,
                "graded_by": "manual_pending",
            }
        )
    reasons = ["Phần Tự luận chờ chấm / duyệt thủ công"] if results else []
    return results, reasons


def grade_essay_pages(
    images: list[np.ndarray],
    exam: dict[str, Any],
    api_key: str,
    model: str = "gemini-2.5-flash",
) -> tuple[list[dict[str, Any]], list[str]]:
    """Grade handwritten essay pages (Page 2+) using Gemini Vision against teacher's rubric."""
    cfg = exam.get("config") or {}
    essay_questions: list[dict[str, Any]] = cfg.get("essay_questions") or []
    if not essay_questions:
        return [], []

    if not api_key:
        return build_pending_essay_results(essay_questions)

    if not images:
        return build_pending_essay_results(
            essay_questions, reason="Không tìm thấy trang bài làm tự luận trong file scan."
        )

    rubric_lines = []
    for idx, q in enumerate(essay_questions, start=1):
        rubric_lines.append(
            f"- Câu số {q.get('number', idx)} ({q.get('title', f'Câu {idx}')}) | Điểm tối đa: {q.get('max_score', 1.0)}\n"
            f"  Đề bài: {q.get('prompt', '(Không ghi)')}\n"
            f"  Đáp án chuẩn: {q.get('expected_answer', '(Chấm theo kiến thức chuẩn môn học)')}\n"
            f"  Barem / Thang điểm chi tiết: {q.get('rubric', '(Chia điểm hợp lý theo từng bước đúng)')}"
        )

    prompt = (
        f"Bạn là giám khảo chấm thi chuyên nghiệp môn {exam.get('subject', 'Tổng hợp')} tại trường học Việt Nam.\n"
        f"Hãy đọc chữ viết tay tiếng Việt (và công thức toán/lý/hóa/tin nếu có) trong ảnh bài làm tự luận đính kèm "
        f"và chấm điểm công tâm, chặt chẽ theo đúng barem điểm dưới đây.\n\n"
        f"DANH SÁCH CÂU HỎI TỰ LUẬN & BAREM:\n" + "\n".join(rubric_lines) + "\n\n"
        f"YÊU CẦU QUAN TRỌNG:\n"
        f"1. Đọc kỹ từng câu trong ảnh. Nếu thí sinh bỏ trống, cho 0 điểm và ghi rõ 'Thí sinh bỏ trống'.\n"
        f"2. Chấm điểm từng bước đúng (có thể cho điểm thành phần 0.25, 0.5...), KHÔNG vượt quá max_score.\n"
        f"3. Nếu chữ viết quá mờ, gạch xóa nhiều, thiếu ý mơ hồ, hoặc bạn không chắc chắn (confidence < 0.78), "
        f"hãy đặt `needs_review: true` để giáo viên duyệt lại.\n"
        f"4. Trả về DUY NHẤT JSON hợp lệ theo cấu trúc sau:\n"
        f'{{\n'
        f'  "questions": [\n'
        f'    {{\n'
        f'      "number": 1,\n'
        f'      "transcribed_text": "Nội dung bài làm đọc được từ ảnh",\n'
        f'      "score": 1.5,\n'
        f'      "confidence": 0.88,\n'
        f'      "criteria_breakdown": ["Ý 1 đúng (+0.75đ)", "Ý 2 đúng (+0.75đ)", "Thiếu kết luận (-0.5đ)"],\n'
        f'      "feedback": "Nhận xét ngắn gọn bằng tiếng Việt",\n'
        f'      "needs_review": false\n'
        f'    }}\n'
        f'  ]\n'
        f'}}\n'
    )

    try:
        parsed = _call_gemini_vision(api_key, model, prompt, images)
    except Exception as exc:
        return build_pending_essay_results(
            essay_questions,
            reason=f"Lỗi gọi Gemini AI ({exc}) — giáo viên có thể chấm tay hoặc bấm Chấm lại AI.",
        )

    ai_items = {
        int(item.get("number", i + 1)): item
        for i, item in enumerate(parsed.get("questions") or [])
    }

    results: list[dict[str, Any]] = []
    review_reasons: list[str] = []
    for idx, q in enumerate(essay_questions, start=1):
        num = int(q.get("number", idx))
        max_sc = float(q.get("max_score", 1.0))
        ai_q = ai_items.get(num, {})
        raw_score = float(ai_q.get("score", 0.0) or 0.0)
        clamped_score = round(max(0.0, min(max_sc, raw_score)), 2)
        confidence = float(ai_q.get("confidence", 0.5) or 0.5)
        needs_rev = bool(ai_q.get("needs_review", False)) or confidence < 0.78

        if needs_rev:
            review_reasons.append(
                f"Tự luận {q.get('title', f'Câu {num}')} cần duyệt (độ tin cậy {int(confidence * 100)}%)"
            )

        results.append(
            {
                "number": num,
                "title": str(q.get("title") or f"Câu {num}"),
                "max_score": max_sc,
                "score": clamped_score,
                "transcribed_text": str(ai_q.get("transcribed_text") or ""),
                "criteria_breakdown": list(ai_q.get("criteria_breakdown") or []),
                "feedback": str(ai_q.get("feedback") or ""),
                "confidence": round(confidence, 3),
                "needs_review": needs_rev,
                "graded_by": f"ai:{model}",
            }
        )

    return results, review_reasons


def grade_printed_exam_pages(
    images: list[np.ndarray],
    exam: dict[str, Any],
    api_key: str,
    model: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    """Mode B: Grade directly on teacher's existing printed exam papers (MCQ + Essay) via Gemini Vision."""
    cfg = exam.get("config") or {}
    questions: list[dict[str, Any]] = cfg.get("printed_exam_questions") or []
    general_rubric: str = str(cfg.get("printed_exam_rubric") or "").strip()

    if not api_key:
        fallback_items = [
            {
                "code": str(q.get("code") or f"Câu {i + 1}"),
                "type": q.get("type", "essay"),
                "max_score": float(q.get("max_score", 1.0)),
                "score": 0.0,
                "student_answer": "",
                "expected_answer": str(q.get("expected_answer", "")),
                "feedback": "Chưa cấu hình Gemini API Key — giáo viên nhập điểm trực tiếp hoặc nhập API Key trong Cài đặt.",
                "confidence": 0.0,
                "needs_review": True,
                "graded_by": "manual_pending",
            }
            for i, q in enumerate(questions)
        ]
        return {
            "sbd": "",
            "student_name": "",
            "student_class": "",
            "exam_code": "",
            "printed_items": fallback_items,
            "mcq_score": 0.0,
            "essay_score": 0.0,
            "review_reasons": [
                "Chế độ Đề in sẵn cần Gemini API Key để chấm tự động (đang chờ duyệt thủ công)"
            ],
        }

    q_desc = []
    for i, q in enumerate(questions, start=1):
        q_desc.append(
            f"- {q.get('code', f'Câu {i}')} [loại: {q.get('type', 'essay')}, tối đa: {q.get('max_score', 1.0)}đ]\n"
            f"  Đáp án: {q.get('expected_answer', '')}\n"
            f"  Barem: {q.get('rubric', '')}"
        )

    prompt = (
        f"Bạn là giám khảo chấm bài thi trực tiếp trên đề/giấy thi in sẵn môn {exam.get('subject', 'Tổng hợp')}.\n"
        f"Các ảnh đính kèm là các mặt của 1 bài làm thí sinh (đã scan 2 mặt từ máy photocopy).\n"
        f"Hãy trích xuất thông tin thí sinh (Họ và tên, Lớp, SBD, Mã đề nếu có trên giấy) và chấm điểm toàn bộ câu hỏi.\n\n"
        f"HƯỚNG DẪN CHUNG / ĐÁP ÁN TỔNG QUÁT:\n{general_rubric or '(Chấm theo danh sách câu bên dưới)'}\n\n"
        f"DANH SÁCH CÂU HỎI CẦN CHẤM:\n" + ("\n".join(q_desc) if q_desc else "(Tự phát hiện các câu trên bài thi)") + "\n\n"
        f"Trả về DUY NHẤT JSON hợp lệ:\n"
        f'{{\n'
        f'  "student_name": "Nguyễn Văn A",\n'
        f'  "sbd": "001234",\n'
        f'  "student_class": "12A1",\n'
        f'  "exam_code": "101",\n'
        f'  "items": [\n'
        f'    {{\n'
        f'      "code": "Câu 1",\n'
        f'      "type": "mcq",\n'
        f'      "student_answer": "Khoanh B",\n'
        f'      "score": 0.5,\n'
        f'      "max_score": 0.5,\n'
        f'      "confidence": 0.92,\n'
        f'      "feedback": "Đúng đáp án B",\n'
        f'      "needs_review": false\n'
        f'    }}\n'
        f'  ]\n'
        f'}}\n'
    )

    try:
        parsed = _call_gemini_vision(api_key, model, prompt, images)
    except Exception as exc:
        return {
            "sbd": "",
            "student_name": "",
            "student_class": "",
            "exam_code": "",
            "printed_items": [],
            "mcq_score": 0.0,
            "essay_score": 0.0,
            "review_reasons": [f"Lỗi chấm AI đề in sẵn: {exc}"],
        }

    items_out: list[dict[str, Any]] = []
    mcq_score = 0.0
    essay_score = 0.0
    review_reasons: list[str] = []

    raw_items = parsed.get("items") or []
    cfg_by_code = {str(q.get("code", "")).strip(): q for q in questions}

    for idx, it in enumerate(raw_items):
        code = str(it.get("code") or f"Câu {idx + 1}")
        q_cfg = cfg_by_code.get(code, {})
        q_type = str(it.get("type") or q_cfg.get("type") or "essay")
        max_sc = float(q_cfg.get("max_score", it.get("max_score", 1.0)) or 1.0)
        sc = round(max(0.0, min(max_sc, float(it.get("score", 0.0) or 0.0))), 2)
        conf = float(it.get("confidence", 0.6) or 0.6)
        needs_rev = bool(it.get("needs_review", False)) or conf < 0.78

        if q_type in ("mcq", "tf", "short"):
            mcq_score += sc
        else:
            essay_score += sc

        if needs_rev:
            review_reasons.append(f"{code} cần duyệt (độ tin cậy {int(conf * 100)}%)")

        items_out.append(
            {
                "code": code,
                "type": q_type,
                "max_score": max_sc,
                "score": sc,
                "student_answer": str(it.get("student_answer") or ""),
                "expected_answer": str(q_cfg.get("expected_answer") or ""),
                "feedback": str(it.get("feedback") or ""),
                "confidence": round(conf, 3),
                "needs_review": needs_rev,
                "graded_by": f"ai:{model}",
            }
        )

    student_name = str(parsed.get("student_name") or "").strip()
    sbd = str(parsed.get("sbd") or "").strip()
    if not student_name and not sbd:
        review_reasons.append("Chưa nhận diện được Họ tên / SBD trên bài thi")

    return {
        "sbd": sbd,
        "student_name": student_name,
        "student_class": str(parsed.get("student_class") or "").strip(),
        "exam_code": str(parsed.get("exam_code") or "").strip(),
        "printed_items": items_out,
        "mcq_score": round(mcq_score, 4),
        "essay_score": round(essay_score, 4),
        "review_reasons": review_reasons,
    }
