"""OpenCV OMR engine and duplex photocopier PDF/image processor."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import fitz  # PyMuPDF
import numpy as np

from app.services.omr_layout import (
    FRAME_H_MM,
    FRAME_W_MM,
    ORIENT_MARK_CENTER,
    ORIENT_MARK_SIZE_MM,
    PAGE_H_MM,
    PAGE_W_MM,
    PX_PER_MM,
    QR_P1_BOX_MM,
    QR_P2_BOX_MM,
    WARP_H_PX,
    WARP_W_PX,
    BubbleSpec,
    get_essay_boxes_mm,
    get_exam_code_grid,
    get_mcq_grid,
    get_sbd_grid,
    get_short_grid,
    get_tf_grid,
    mm_box_to_warp_px,
    mm_to_warp_px,
)


@dataclass
class PageAnalysis:
    page_number: int
    raw_image: np.ndarray
    warped_image: np.ndarray | None
    fiducials_found: bool
    rotated_180: bool
    qr_raw: str
    qr_exam_id: str
    qr_page_role: str  # "P1", "P2", or ""
    is_blank: bool


def load_scan_pages(file_path: Path, dpi: int = 200) -> list[np.ndarray]:
    """Load all pages from a PDF or single/multi-frame image file as BGR numpy arrays."""
    suffix = file_path.suffix.lower()
    pages: list[np.ndarray] = []

    if suffix == ".pdf":
        doc = fitz.open(str(file_path))
        try:
            zoom = dpi / 72.0
            mat = fitz.Matrix(zoom, zoom)
            for page in doc:
                pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.height, pix.width, 3
                )
                bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
                # Photocopiers occasionally scan A4 in landscape orientation
                if bgr.shape[1] > bgr.shape[0] * 1.15:
                    bgr = cv2.rotate(bgr, cv2.ROTATE_90_CLOCKWISE)
                pages.append(bgr)
        finally:
            doc.close()
    else:
        img = cv2.imread(str(file_path), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError(f"Không thể đọc file ảnh: {file_path.name}")
        if img.shape[1] > img.shape[0] * 1.15:
            img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        pages.append(img)

    return pages


def is_blank_page(img: np.ndarray) -> bool:
    """Detect completely blank scanned pages (ignoring thin scanner edge shadows)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = gray.shape
    crop = gray[int(h * 0.06) : int(h * 0.94), int(w * 0.06) : int(w * 0.94)]
    dark_ratio = float(np.mean(crop < 200))
    return dark_ratio < 0.0025


def _find_corner_fiducial(
    gray: np.ndarray, x0: int, y0: int, x1: int, y1: int, page_area: float
) -> tuple[float, float] | None:
    """Locate the solid black square fiducial marker inside a corner search window."""
    roi = gray[y0:y1, x0:x1]
    if roi.size == 0:
        return None

    blurred = cv2.GaussianBlur(roi, (5, 5), 0)
    _, thresh = cv2.threshold(
        blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )
    # Remove tiny noise speckles
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    cleaned = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel)

    contours, _ = cv2.findContours(
        cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    min_area = page_area * 0.00020
    max_area = page_area * 0.00450

    best_score = -1.0
    best_center: tuple[float, float] | None = None

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw == 0 or bh == 0:
            continue
        aspect = bw / float(bh)
        if not (0.65 <= aspect <= 1.55):
            continue
        extent = area / float(bw * bh)
        if extent < 0.65:
            continue

        # Verify interior darkness in original grayscale ROI
        patch = roi[y : y + bh, x : x + bw]
        darkness = 1.0 - (float(np.mean(patch)) / 255.0)
        if darkness < 0.45:
            continue

        # Score favors squareness, solidity, darkness, and expected fiducial size (~7mm^2 / A4 ~ 0.00078)
        target_area = page_area * 0.00078
        size_fit = 1.0 / (1.0 + abs(area - target_area) / max(target_area, 1.0))
        square_fit = 1.0 - abs(1.0 - aspect)
        score = extent * 0.35 + darkness * 0.30 + square_fit * 0.20 + size_fit * 0.15

        if score > best_score:
            m = cv2.moments(cnt)
            if m["m00"] > 0:
                cx = x0 + (m["m10"] / m["m00"])
                cy = y0 + (m["m01"] / m["m00"])
            else:
                cx = x0 + x + bw / 2.0
                cy = y0 + y + bh / 2.0
            best_score = score
            best_center = (cx, cy)

    return best_center


def detect_and_warp(img: np.ndarray) -> tuple[np.ndarray | None, bool, bool]:
    """Detect 4 corner fiducial markers, perspective-warp to canonical frame, and fix 180-deg flip."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = gray.shape
    page_area = float(w * h)

    # Search outer corner bands (20% width x 16% height)
    cw = int(w * 0.22)
    ch = int(h * 0.18)

    tl = _find_corner_fiducial(gray, 0, 0, cw, ch, page_area)
    tr = _find_corner_fiducial(gray, w - cw, 0, w, ch, page_area)
    bl = _find_corner_fiducial(gray, 0, h - ch, cw, h, page_area)
    br = _find_corner_fiducial(gray, w - cw, h - ch, w, h, page_area)

    if not all((tl, tr, bl, br)):
        return None, False, False

    src = np.array([tl, tr, br, bl], dtype=np.float32)
    dst = np.array(
        [
            [0.0, 0.0],
            [float(WARP_W_PX - 1), 0.0],
            [float(WARP_W_PX - 1), float(WARP_H_PX - 1)],
            [0.0, float(WARP_H_PX - 1)],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(
        img,
        matrix,
        (WARP_W_PX, WARP_H_PX),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )

    # Check orientation anchor near TL vs its 180-degree twin near BR
    warped_gray = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    half = ORIENT_MARK_SIZE_MM / 2.0
    ox, oy = ORIENT_MARK_CENTER
    tl_box = mm_box_to_warp_px(ox - half, oy - half, ox + half, oy + half)
    mx, my = PAGE_W_MM - ox, PAGE_H_MM - oy
    br_box = mm_box_to_warp_px(mx - half, my - half, mx + half, my + half)

    tl_patch = warped_gray[tl_box[1] : tl_box[3], tl_box[0] : tl_box[2]]
    br_patch = warped_gray[br_box[1] : br_box[3], br_box[0] : br_box[2]]

    tl_dark = 1.0 - (float(np.mean(tl_patch)) / 255.0) if tl_patch.size else 0.0
    br_dark = 1.0 - (float(np.mean(br_patch)) / 255.0) if br_patch.size else 0.0

    rotated_180 = False
    if br_dark > tl_dark + 0.15:
        warped = cv2.rotate(warped, cv2.ROTATE_180)
        rotated_180 = True

    return warped, True, rotated_180


def decode_qr(img: np.ndarray, warped: bool = True) -> tuple[str, str, str]:
    """Decode sheet QR code (`SE1|<exam_id>|P1` or `P2`). Returns (raw, exam_id, role)."""
    detector = cv2.QRCodeDetector()
    candidates: list[np.ndarray] = []

    if warped:
        for bx, by, bw, bh in (QR_P1_BOX_MM, QR_P2_BOX_MM):
            x1, y1, x2, y2 = mm_box_to_warp_px(
                bx - 4.0, by - 4.0, bx + bw + 4.0, by + bh + 4.0
            )
            crop = img[y1:y2, x1:x2]
            if crop.size > 0:
                candidates.append(crop)
                # Also try high-contrast thresholded version
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                _, bw_img = cv2.threshold(
                    gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
                )
                candidates.append(bw_img)
    else:
        h, w = img.shape[:2]
        # Top-right & bottom-left (in case upside-down)
        candidates.append(img[0 : int(h * 0.25), int(w * 0.65) : w])
        candidates.append(
            cv2.rotate(img[int(h * 0.75) : h, 0 : int(w * 0.35)], cv2.ROTATE_180)
        )
        candidates.append(img)

    raw_text = ""
    for cand in candidates:
        try:
            data, _, _ = detector.detectAndDecode(cand)
            if data and data.strip():
                raw_text = data.strip()
                break
        except cv2.error:
            continue

    exam_id = ""
    role = ""
    if raw_text.startswith("SE1|"):
        parts = raw_text.split("|")
        if len(parts) >= 3:
            exam_id = parts[1].strip()
            role = parts[2].strip().upper()
    return raw_text, exam_id, role


def analyze_page(img: np.ndarray, page_number: int) -> PageAnalysis:
    """Analyze a single scanned page: detect blankness, fiducials, orientation, and QR."""
    blank = is_blank_page(img)
    warped, found, rotated_180 = detect_and_warp(img)
    if found and warped is not None:
        qr_raw, qr_exam_id, qr_role = decode_qr(warped, warped=True)
    else:
        qr_raw, qr_exam_id, qr_role = decode_qr(img, warped=False)

    return PageAnalysis(
        page_number=page_number,
        raw_image=img,
        warped_image=warped,
        fiducials_found=found,
        rotated_180=rotated_180,
        qr_raw=qr_raw,
        qr_exam_id=qr_exam_id,
        qr_page_role=qr_role,
        is_blank=blank,
    )


def pair_duplex_pages(
    analyses: list[PageAnalysis],
    mode: str = "standard_sheet",
    pages_per_paper: int = 2,
) -> list[list[PageAnalysis]]:
    """Group sequential pages from a duplex photocopier PDF into individual student papers.

    In `standard_sheet` mode, QR role `P1` always starts a new student paper — preventing
    alignment drift even if a photocopier skips a blank back side or a student adds extra pages!
    """
    if not analyses:
        return []

    if mode == "standard_sheet":
        has_any_p1 = any(a.qr_page_role == "P1" for a in analyses)
        if has_any_p1:
            papers: list[list[PageAnalysis]] = []
            current: list[PageAnalysis] = []
            for page in analyses:
                if page.qr_page_role == "P1":
                    if current:
                        papers.append(current)
                    current = [page]
                else:
                    if not current:
                        current = [page]
                    else:
                        current.append(page)
            if current:
                papers.append(current)
            return papers

    # Fallback / printed_exam mode: chunk strictly by pages_per_paper
    step = max(1, int(pages_per_paper))
    return [analyses[i : i + step] for i in range(0, len(analyses), step)]


def _prepare_binary_for_omr(warped_bgr: np.ndarray) -> np.ndarray:
    """Create a clean inverted binary image (255 = dark ink/pencil, 0 = white paper)."""
    gray = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    # Combine global Otsu with gentle local adaptive thresholding for uneven photocopier lighting
    _, otsu = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    adaptive = cv2.adaptiveThreshold(
        blurred,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        31,
        14,
    )
    # Pixel is considered dark if either clearly dark globally or locally dark vs paper
    combined = cv2.bitwise_and(otsu, adaptive)
    # Also include genuinely dark solid fills (< 120 gray) even if adaptive window is dark
    solid_dark = (blurred < 135).astype(np.uint8) * 255
    return cv2.bitwise_or(combined, solid_dark)


def _measure_bubble(binary_inv: np.ndarray, spec: BubbleSpec) -> float:
    """Compute ink fill ratio (0.0 .. 1.0) inside the inner disk of a bubble."""
    cx, cy = mm_to_warp_px(spec.cx_mm, spec.cy_mm)
    r_inner = max(3.0, spec.r_mm * PX_PER_MM * 0.72)

    x1 = max(0, int(np.floor(cx - r_inner - 1)))
    y1 = max(0, int(np.floor(cy - r_inner - 1)))
    x2 = min(binary_inv.shape[1], int(np.ceil(cx + r_inner + 1)))
    y2 = min(binary_inv.shape[0], int(np.ceil(cy + r_inner + 1)))
    if x2 <= x1 or y2 <= y1:
        return 0.0

    patch = binary_inv[y1:y2, x1:x2]
    yy, xx = np.ogrid[y1:y2, x1:x2]
    mask = ((xx - cx) ** 2 + (yy - cy) ** 2) <= (r_inner**2)
    total = int(np.sum(mask))
    if total == 0:
        return 0.0
    filled = int(np.sum(patch[mask] > 0))
    return filled / float(total)


def _pick_single_bubble(
    bubbles: list[BubbleSpec],
    binary_inv: np.ndarray,
    threshold: float = 0.34,
) -> dict[str, Any]:
    """Select the filled bubble from a mutually exclusive group (e.g., A/B/C/D or 0..9)."""
    scores = [(b, _measure_bubble(binary_inv, b)) for b in bubbles]
    sorted_scores = sorted(scores, key=lambda item: item[1], reverse=True)
    top_bubble, top_val = sorted_scores[0]
    second_val = sorted_scores[1][1] if len(sorted_scores) > 1 else 0.0
    baseline = float(np.median([s for _, s in scores])) if scores else 0.0

    # Effective darkness above printed letter inside empty circle
    effective_thresh = max(threshold, baseline + 0.18)
    filled = [(b, s) for b, s in scores if s >= effective_thresh]

    if len(filled) == 1:
        margin = top_val - second_val
        confidence = min(1.0, max(0.5, 0.55 + margin * 1.4))
        ambiguous = margin < 0.12
        return {
            "value": filled[0][0].label,
            "status": "ambiguous" if ambiguous else "ok",
            "confidence": round(confidence, 3),
            "filled_labels": [filled[0][0].label],
            "scores": {b.label: round(s, 3) for b, s in scores},
        }
    elif len(filled) > 1:
        # If one bubble is overwhelmingly darker than the second (e.g. poorly erased mark)
        if top_val - second_val >= 0.28 and top_val >= 0.62:
            return {
                "value": top_bubble.label,
                "status": "ambiguous",
                "confidence": 0.68,
                "filled_labels": [b.label for b, _ in filled],
                "scores": {b.label: round(s, 3) for b, s in scores},
            }
        return {
            "value": "",
            "status": "multiple",
            "confidence": 0.25,
            "filled_labels": [b.label for b, _ in filled],
            "scores": {b.label: round(s, 3) for b, s in scores},
        }
    else:
        # Check for faint mark
        faint_thresh = max(0.22, baseline + 0.11)
        if top_val >= faint_thresh and (top_val - second_val) >= 0.09:
            return {
                "value": top_bubble.label,
                "status": "faint",
                "confidence": 0.55,
                "filled_labels": [top_bubble.label],
                "scores": {b.label: round(s, 3) for b, s in scores},
            }
        return {
            "value": "",
            "status": "blank",
            "confidence": 0.95,
            "filled_labels": [],
            "scores": {b.label: round(s, 3) for b, s in scores},
        }


def read_standard_omr_sheet(
    warped_bgr: np.ndarray,
    exam_config: dict[str, Any],
    answer_keys: dict[str, Any],
    threshold: float = 0.34,
) -> dict[str, Any]:
    """Read SBD, Mã đề, Phần I (MCQ), Phần II (Đúng/Sai), Phần III (Trả lời ngắn) and draw overlay."""
    binary_inv = _prepare_binary_for_omr(warped_bgr)
    overlay = warped_bgr.copy()
    review_reasons: list[str] = []

    COLOR_GREEN = (74, 163, 22)
    COLOR_RED = (38, 38, 220)
    COLOR_BLUE = (235, 99, 37)
    COLOR_AMBER = (6, 119, 217)

    # 1. Read SBD (6 digits)
    sbd_grid = get_sbd_grid()
    sbd_chars: list[str] = []
    sbd_issues = 0
    for col in sbd_grid:
        res = _pick_single_bubble(col, binary_inv, threshold=threshold)
        if res["value"]:
            sbd_chars.append(res["value"])
            for b in col:
                if b.label == res["value"]:
                    color = COLOR_GREEN if res["status"] == "ok" else COLOR_AMBER
                    _draw_bubble_circle(overlay, b, color, 2)
        else:
            sbd_chars.append("?")
            sbd_issues += 1
    sbd_str = "".join(sbd_chars).replace("?", "")
    if sbd_issues > 0:
        review_reasons.append(f"Số báo danh chưa rõ ({''.join(sbd_chars)})")

    # 2. Read Mã đề (3 digits)
    code_grid = get_exam_code_grid()
    code_chars: list[str] = []
    code_issues = 0
    for col in code_grid:
        res = _pick_single_bubble(col, binary_inv, threshold=threshold)
        if res["value"]:
            code_chars.append(res["value"])
            for b in col:
                if b.label == res["value"]:
                    color = COLOR_GREEN if res["status"] == "ok" else COLOR_AMBER
                    _draw_bubble_circle(overlay, b, color, 2)
        else:
            code_chars.append("?")
            code_issues += 1
    exam_code = "".join(code_chars).replace("?", "")
    if code_issues > 0 and len(answer_keys) > 1:
        review_reasons.append(f"Mã đề chưa rõ ({''.join(code_chars)})")

    # Select active answer key
    key_set = (
        answer_keys.get(exam_code)
        or answer_keys.get("DEFAULT")
        or (next(iter(answer_keys.values())) if answer_keys else {})
    )
    if exam_code and answer_keys and exam_code not in answer_keys and "DEFAULT" not in answer_keys:
        review_reasons.append(f"Mã đề '{exam_code}' không có trong bộ đáp án (dùng mã mặc định)")

    mcq_key: dict[str, str] = key_set.get("mcq", {}) if isinstance(key_set, dict) else {}
    tf_key: dict[str, dict[str, str]] = key_set.get("tf", {}) if isinstance(key_set, dict) else {}
    short_key: dict[str, str] = key_set.get("short", {}) if isinstance(key_set, dict) else {}

    # 3. Phần I — MCQ
    mcq_count = int(exam_config.get("mcq_count", 0))
    mcq_pts_each = float(exam_config.get("mcq_points_each", 0.25))
    mcq_grid = get_mcq_grid(mcq_count)
    mcq_results: list[dict[str, Any]] = []
    mcq_score = 0.0

    for q_num, bubbles in mcq_grid.items():
        res = _pick_single_bubble(bubbles, binary_inv, threshold=threshold)
        student_ans = res["value"]
        correct_ans = str(mcq_key.get(str(q_num), "")).strip().upper()
        is_correct = bool(correct_ans and student_ans == correct_ans and res["status"] != "multiple")
        pts = mcq_pts_each if is_correct else 0.0
        mcq_score += pts

        if res["status"] in ("multiple", "faint", "ambiguous"):
            review_reasons.append(f"Phần I - Câu {q_num}: {res['status']} ({'/'.join(res['filled_labels'])})")

        # Annotate overlay
        for b in bubbles:
            if b.label in res["filled_labels"]:
                if is_correct:
                    _draw_bubble_circle(overlay, b, COLOR_GREEN, 3)
                elif res["status"] in ("faint", "ambiguous"):
                    _draw_bubble_circle(overlay, b, COLOR_AMBER, 3)
                else:
                    _draw_bubble_circle(overlay, b, COLOR_RED, 3)
            elif correct_ans and b.label == correct_ans and not is_correct:
                _draw_bubble_circle(overlay, b, COLOR_BLUE, 2)

        mcq_results.append(
            {
                "question": q_num,
                "student_answer": student_ans,
                "correct_answer": correct_ans,
                "is_correct": is_correct,
                "score": round(pts, 4),
                "max_score": mcq_pts_each,
                "status": res["status"],
                "confidence": res["confidence"],
                "filled_labels": res["filled_labels"],
            }
        )

    # 4. Phần II — Đúng / Sai
    tf_count = int(exam_config.get("tf_count", 0))
    tf_scoring = exam_config.get("tf_scoring") or [0.1, 0.25, 0.5, 1.0]
    tf_grid = get_tf_grid(tf_count)
    tf_results: list[dict[str, Any]] = []
    tf_score = 0.0

    for q_num, sub_map in tf_grid.items():
        q_key = tf_key.get(str(q_num), {})
        sub_results: dict[str, Any] = {}
        correct_sub_count = 0

        for sub_label, bubbles in sub_map.items():
            res = _pick_single_bubble(bubbles, binary_inv, threshold=threshold)
            student_val = res["value"]
            expected_val = str(q_key.get(sub_label, "")).strip().upper()
            if expected_val == "D":
                expected_val = "Đ"
            is_ok = bool(expected_val and student_val == expected_val and res["status"] != "multiple")
            if is_ok:
                correct_sub_count += 1
            if res["status"] in ("multiple", "faint", "ambiguous"):
                review_reasons.append(f"Phần II - Câu {q_num}{sub_label}: {res['status']}")

            for b in bubbles:
                if b.label in res["filled_labels"]:
                    color = COLOR_GREEN if is_ok else COLOR_RED
                    _draw_bubble_circle(overlay, b, color, 2)
                elif expected_val and b.label == expected_val and not is_ok:
                    _draw_bubble_circle(overlay, b, COLOR_BLUE, 2)

            sub_results[sub_label] = {
                "student_answer": student_val,
                "correct_answer": expected_val,
                "is_correct": is_ok,
                "status": res["status"],
                "confidence": res["confidence"],
            }

        q_pts = float(tf_scoring[correct_sub_count - 1]) if correct_sub_count > 0 else 0.0
        q_max = float(tf_scoring[-1]) if tf_scoring else 1.0
        tf_score += q_pts
        tf_results.append(
            {
                "question": q_num,
                "sub_items": sub_results,
                "correct_count": correct_sub_count,
                "score": round(q_pts, 4),
                "max_score": q_max,
            }
        )

    # 5. Phần III — Trả lời ngắn
    short_count = int(exam_config.get("short_count", 0))
    short_pts_each = float(exam_config.get("short_points_each", 0.5))
    short_grid = get_short_grid(short_count)
    short_results: list[dict[str, Any]] = []
    short_score = 0.0

    for q_num, cols in short_grid.items():
        chars: list[str] = []
        col_statuses: list[str] = []
        for col_bubbles in cols:
            res = _pick_single_bubble(col_bubbles, binary_inv, threshold=threshold)
            col_statuses.append(res["status"])
            if res["value"]:
                chars.append(res["value"])
                for b in col_bubbles:
                    if b.label == res["value"]:
                        _draw_bubble_circle(overlay, b, COLOR_GREEN, 2)
            if res["status"] in ("multiple", "faint", "ambiguous"):
                review_reasons.append(f"Phần III - Câu {q_num}: có cột {res['status']}")

        student_raw = "".join(chars)
        expected_raw = str(short_key.get(str(q_num), "")).strip()
        is_correct = _compare_short_answer(student_raw, expected_raw)
        pts = short_pts_each if is_correct else 0.0
        short_score += pts

        short_results.append(
            {
                "question": q_num,
                "student_answer": student_raw,
                "correct_answer": expected_raw,
                "is_correct": is_correct,
                "score": round(pts, 4),
                "max_score": short_pts_each,
                "col_statuses": col_statuses,
            }
        )

    return {
        "sbd": sbd_str,
        "exam_code": exam_code,
        "mcq_score": round(mcq_score, 4),
        "tf_score": round(tf_score, 4),
        "short_score": round(short_score, 4),
        "mcq": mcq_results,
        "tf": tf_results,
        "short": short_results,
        "review_reasons": review_reasons,
        "overlay_image": overlay,
    }


def _compare_short_answer(student: str, expected: str) -> bool:
    """Compare numeric short answers allowing comma/dot equivalence (e.g. '12,5' == '12.5')."""
    if not student or not expected:
        return False
    s = student.strip().replace(",", ".")
    e = expected.strip().replace(",", ".")
    if s == e:
        return True
    try:
        return abs(float(s) - float(e)) < 1e-6
    except ValueError:
        return False


def _draw_bubble_circle(
    img: np.ndarray, spec: BubbleSpec, bgr_color: tuple[int, int, int], thickness: int = 2
) -> None:
    cx, cy = mm_to_warp_px(spec.cx_mm, spec.cy_mm)
    r = int(round(spec.r_mm * PX_PER_MM * 1.12))
    cv2.circle(img, (int(round(cx)), int(round(cy))), r, bgr_color, thickness, cv2.LINE_AA)


def crop_essay_regions(
    warped_p2: np.ndarray, essay_questions: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Crop individual essay answer boxes from a warped Page 2 image."""
    boxes = get_essay_boxes_mm(essay_questions)
    crops: list[dict[str, Any]] = []
    for box in boxes:
        x1, y1, x2, y2 = mm_box_to_warp_px(
            box["x1"] - 1.5, box["y1"] - 1.0, box["x2"] + 1.5, box["y2"] + 1.5
        )
        crop = warped_p2[y1:y2, x1:x2]
        crops.append(
            {
                "number": box["number"],
                "title": box["title"],
                "max_score": box["max_score"],
                "image": crop,
            }
        )
    return crops
