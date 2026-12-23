"""Shared millimeter-exact geometry for A4 2-sided standard answer sheets.

Both `sheet_generator.py` (ReportLab PDF writer) and `omr_engine.py` (OpenCV OMR reader)
import all coordinates from this single source of truth so bubble detection stays exact.
Coordinate system: A4 portrait (210mm x 297mm), origin at TOP-LEFT, y increases downward.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PAGE_W_MM = 210.0
PAGE_H_MM = 297.0

# 4 Corner Fiducial Markers (centers in mm)
FIDUCIAL_SIZE_MM = 7.0
FIDUCIAL_TL = (12.0, 12.0)
FIDUCIAL_TR = (198.0, 12.0)
FIDUCIAL_BL = (12.0, 285.0)
FIDUCIAL_BR = (198.0, 285.0)

# Orientation marker inside top-left margin (absent near BR) for 100% reliable 180-deg flip detection
ORIENT_MARK_CENTER = (22.5, 14.2)
ORIENT_MARK_SIZE_MM = 3.6

# Canonical warped image dimensions (covers the rectangle between fiducial centers)
FRAME_X0_MM = FIDUCIAL_TL[0]  # 12.0
FRAME_Y0_MM = FIDUCIAL_TL[1]  # 12.0
FRAME_W_MM = FIDUCIAL_TR[0] - FIDUCIAL_TL[0]  # 186.0
FRAME_H_MM = FIDUCIAL_BL[1] - FIDUCIAL_TL[1]  # 273.0

PX_PER_MM = 8.0  # ~203 DPI
WARP_W_PX = int(round(FRAME_W_MM * PX_PER_MM))  # 1488
WARP_H_PX = int(round(FRAME_H_MM * PX_PER_MM))  # 2184

# QR code placement on Page 1 & Page 2
QR_P1_BOX_MM = (169.0, 18.0, 24.0, 24.0)  # (x, y, w, h)
QR_P2_BOX_MM = (170.0, 18.0, 22.0, 22.0)

# Bubble radii in mm
BUBBLE_R_SMALL_MM = 1.75
BUBBLE_R_MCQ_MM = 1.95

# Standard capacities
MAX_MCQ = 40
MAX_TF = 8
MAX_SHORT = 6
SBD_DIGITS = 6
EXAM_CODE_DIGITS = 3

SHORT_ROWS = ["-", ",", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
MCQ_OPTIONS = ["A", "B", "C", "D"]
TF_SUBITEMS = ["a", "b", "c", "d"]
TF_OPTIONS = ["Đ", "S"]


@dataclass(frozen=True)
class BubbleSpec:
    cx_mm: float
    cy_mm: float
    r_mm: float
    label: str


def mm_to_warp_px(x_mm: float, y_mm: float) -> tuple[float, float]:
    """Convert page mm coordinates (top-left origin) to canonical warped image pixels."""
    return (
        (x_mm - FRAME_X0_MM) * PX_PER_MM,
        (y_mm - FRAME_Y0_MM) * PX_PER_MM,
    )


def mm_box_to_warp_px(
    x1_mm: float, y1_mm: float, x2_mm: float, y2_mm: float
) -> tuple[int, int, int, int]:
    px1, py1 = mm_to_warp_px(x1_mm, y1_mm)
    px2, py2 = mm_to_warp_px(x2_mm, y2_mm)
    return (
        max(0, int(round(px1))),
        max(0, int(round(py1))),
        min(WARP_W_PX, int(round(px2))),
        min(WARP_H_PX, int(round(py2))),
    )


def get_sbd_grid() -> list[list[BubbleSpec]]:
    """Return 6 columns x 10 digit bubbles (0..9) for Số báo danh."""
    cols: list[list[BubbleSpec]] = []
    for col in range(SBD_DIGITS):
        cx = 23.0 + col * 6.5
        col_bubbles = [
            BubbleSpec(cx_mm=cx, cy_mm=63.5 + row * 4.6, r_mm=BUBBLE_R_SMALL_MM, label=str(row))
            for row in range(10)
        ]
        cols.append(col_bubbles)
    return cols


def get_exam_code_grid() -> list[list[BubbleSpec]]:
    """Return 3 columns x 10 digit bubbles (0..9) for Mã đề thi."""
    cols: list[list[BubbleSpec]] = []
    for col in range(EXAM_CODE_DIGITS):
        cx = 72.5 + col * 6.5
        col_bubbles = [
            BubbleSpec(cx_mm=cx, cy_mm=63.5 + row * 4.6, r_mm=BUBBLE_R_SMALL_MM, label=str(row))
            for row in range(10)
        ]
        cols.append(col_bubbles)
    return cols


def get_tf_grid(tf_count: int = MAX_TF) -> dict[int, dict[str, list[BubbleSpec]]]:
    """Return Phần II (Đúng/Sai) bubbles: question(1..8) -> subitem('a'..'d') -> [Đ, S]."""
    count = max(0, min(MAX_TF, int(tf_count)))
    grid: dict[int, dict[str, list[BubbleSpec]]] = {}
    for q_idx in range(count):
        bc = q_idx % 4
        br = q_idx // 4
        bx = 99.0 + bc * 23.2
        by = 55.0 + br * 27.0
        sub_map: dict[str, list[BubbleSpec]] = {}
        for row, sub in enumerate(TF_SUBITEMS):
            cy = by + 6.5 + row * 4.6
            sub_map[sub] = [
                BubbleSpec(cx_mm=bx + 9.0, cy_mm=cy, r_mm=BUBBLE_R_SMALL_MM, label="Đ"),
                BubbleSpec(cx_mm=bx + 16.0, cy_mm=cy, r_mm=BUBBLE_R_SMALL_MM, label="S"),
            ]
        grid[q_idx + 1] = sub_map
    return grid


def get_mcq_grid(mcq_count: int = MAX_MCQ) -> dict[int, list[BubbleSpec]]:
    """Return Phần I (4-option MCQ) bubbles: question(1..40) -> [A, B, C, D]."""
    count = max(0, min(MAX_MCQ, int(mcq_count)))
    grid: dict[int, list[BubbleSpec]] = {}
    for q_idx in range(count):
        cg = q_idx // 10
        row = q_idx % 10
        gx = 20.5 + cg * 43.0
        cy = 125.0 + row * 5.6
        grid[q_idx + 1] = [
            BubbleSpec(
                cx_mm=gx + 12.5 + opt_idx * 7.2,
                cy_mm=cy,
                r_mm=BUBBLE_R_MCQ_MM,
                label=opt,
            )
            for opt_idx, opt in enumerate(MCQ_OPTIONS)
        ]
    return grid


def get_short_grid(short_count: int = MAX_SHORT) -> dict[int, list[list[BubbleSpec]]]:
    """Return Phần III (Trả lời ngắn) bubbles: question(1..6) -> 4 columns -> valid symbols."""
    count = max(0, min(MAX_SHORT, int(short_count)))
    grid: dict[int, list[list[BubbleSpec]]] = {}
    for q_idx in range(count):
        qx = 19.5 + q_idx * 28.6
        cols: list[list[BubbleSpec]] = []
        for col in range(4):
            cx = qx + 4.8 + col * 6.0
            col_bubbles: list[BubbleSpec] = []
            for sym_idx, sym in enumerate(SHORT_ROWS):
                # Standard MoET 2025 validity: '-' only in col 0; ',' only in cols 1 & 2; digits 0-9 in all 4 cols
                if sym == "-" and col != 0:
                    continue
                if sym == "," and col not in (1, 2):
                    continue
                cy = 203.0 + sym_idx * 5.9
                col_bubbles.append(
                    BubbleSpec(cx_mm=cx, cy_mm=cy, r_mm=BUBBLE_R_SMALL_MM, label=sym)
                )
            cols.append(col_bubbles)
        grid[q_idx + 1] = cols
    return grid


def get_essay_boxes_mm(essay_questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compute vertical box coordinates (x1, y1, x2, y2 in mm) on Page 2 for each essay question."""
    if not essay_questions:
        return [
            {
                "number": 1,
                "title": "Bài làm tự luận",
                "max_score": 0.0,
                "x1": 18.0,
                "y1": 44.0,
                "x2": 192.0,
                "y2": 276.0,
            }
        ]
    total_y_start = 44.0
    total_y_end = 276.0
    gap = 3.0
    n = len(essay_questions)
    available_h = (total_y_end - total_y_start) - gap * (n - 1)
    weights = [max(0.5, float(q.get("max_score") or 1.0)) for q in essay_questions]
    weight_sum = sum(weights)

    # Guarantee minimum height per question box while summing to available_h
    min_h = min(32.0, available_h / n)
    raw_heights = [max(min_h, available_h * (w / weight_sum)) for w in weights]
    scale = available_h / sum(raw_heights)
    heights = [h * scale for h in raw_heights]

    boxes: list[dict[str, Any]] = []
    curr_y = total_y_start
    for q, h in zip(essay_questions, heights):
        boxes.append(
            {
                "number": int(q.get("number", len(boxes) + 1)),
                "title": str(q.get("title") or f"Câu {len(boxes) + 1}"),
                "max_score": float(q.get("max_score", 1.0)),
                "prompt": str(q.get("prompt", "")),
                "x1": 18.0,
                "y1": curr_y,
                "x2": 192.0,
                "y2": curr_y + h,
            }
        )
        curr_y += h + gap
    return boxes
