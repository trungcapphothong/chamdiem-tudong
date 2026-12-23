"""Generate realistic synthetic 2-sided photocopier scan PDFs for testing & teacher demos."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.services.omr_layout import (
    PAGE_H_MM,
    PAGE_W_MM,
    BubbleSpec,
    get_essay_boxes_mm,
    get_exam_code_grid,
    get_mcq_grid,
    get_sbd_grid,
    get_short_grid,
    get_tf_grid,
)
from app.services.sheet_generator import generate_answer_sheet_pdf


def _mm_to_px(x_mm: float, y_mm: float, w_px: int, h_px: int) -> tuple[int, int]:
    return (
        int(round((x_mm / PAGE_W_MM) * w_px)),
        int(round((y_mm / PAGE_H_MM) * h_px)),
    )


def _shade_bubble(img: np.ndarray, spec: BubbleSpec, intensity: int = 32) -> None:
    """Simulate a student pencil/pen shading inside an OMR bubble."""
    h, w = img.shape[:2]
    cx, cy = _mm_to_px(spec.cx_mm, spec.cy_mm, w, h)
    r = max(3, int(round((spec.r_mm / PAGE_W_MM) * w * 0.86)))
    cv2.circle(img, (cx, cy), r, (intensity, intensity, intensity), -1, cv2.LINE_AA)


def _apply_photocopier_effect(
    img: np.ndarray, angle_deg: float = 0.0, flip_180: bool = False, seed: int = 1
) -> np.ndarray:
    """Simulate real photocopier ADF scan: slight skew, optional 180-deg flip, subtle paper noise."""
    out = img.copy()
    h, w = out.shape[:2]
    if abs(angle_deg) > 0.01:
        mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle_deg, 0.975)
        out = cv2.warpAffine(
            out,
            mat,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(245, 245, 245),
        )
    if flip_180:
        out = cv2.rotate(out, cv2.ROTATE_180)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 3.0, out.shape).astype(np.int16)
    out = np.clip(out.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return out


def _draw_vietnamese_essay_text(
    img_bgr: np.ndarray, exam: dict[str, Any], essay_texts: dict[int, str]
) -> np.ndarray:
    """Render simulated student handwriting/ink onto Page 2 essay boxes."""
    pil_img = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        font = ImageFont.truetype(font_path, 24)
    except Exception:
        font = ImageFont.load_default()

    w, h = pil_img.size
    boxes = get_essay_boxes_mm((exam.get("config") or {}).get("essay_questions") or [])
    for box in boxes:
        num = box["number"]
        text = essay_texts.get(num, "")
        if not text:
            continue
        x1, y1 = _mm_to_px(box["x1"] + 4.0, box["y1"] + 9.0, w, h)
        lines = text.splitlines()
        curr_y = y1
        for line in lines:
            draw.text((x1, curr_y), line, fill=(24, 52, 118), font=font)
            curr_y += 34

    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)


def generate_synthetic_duplex_pdf(
    exam: dict[str, Any],
    students_spec: list[dict[str, Any]] | None = None,
    output_path: Path | None = None,
) -> bytes:
    """Create a multi-student 2-sided scanned PDF ready for OMR + AI grading tests."""
    blank_pdf = generate_answer_sheet_pdf(exam)
    doc = fitz.open(stream=blank_pdf, filetype="pdf")
    zoom = 200 / 72.0
    mat = fitz.Matrix(zoom, zoom)
    p1_pix = doc[0].get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
    p2_pix = doc[1].get_pixmap(matrix=mat, colorspace=fitz.csRGB, alpha=False)
    base_p1 = cv2.cvtColor(
        np.frombuffer(p1_pix.samples, dtype=np.uint8).reshape(p1_pix.height, p1_pix.width, 3),
        cv2.COLOR_RGB2BGR,
    )
    base_p2 = cv2.cvtColor(
        np.frombuffer(p2_pix.samples, dtype=np.uint8).reshape(p2_pix.height, p2_pix.width, 3),
        cv2.COLOR_RGB2BGR,
    )
    doc.close()

    cfg = exam.get("config") or {}
    answer_keys = exam.get("answer_keys") or {}
    default_code = next(iter(answer_keys.keys()), "101")
    if default_code == "DEFAULT":
        default_code = "101"
    key_set = answer_keys.get(default_code) or answer_keys.get("DEFAULT") or {}
    mcq_key = key_set.get("mcq") or {}
    tf_key = key_set.get("tf") or {}
    short_key = key_set.get("short") or {}

    if students_spec is None:
        # Build 3 realistic student sheets: perfect student, mixed + 180-deg flipped back, and 1 double-mark review case
        mcq_count = int(cfg.get("mcq_count", 12))
        tf_count = int(cfg.get("tf_count", 4))
        short_count = int(cfg.get("short_count", 4))

        def make_mcq(wrong_indices: set[int], double_indices: set[int] | None = None) -> dict[int, list[str]]:
            out: dict[int, list[str]] = {}
            alts = {"A": "B", "B": "C", "C": "D", "D": "A"}
            for q in range(1, mcq_count + 1):
                correct = str(mcq_key.get(str(q), "A")).upper()
                if double_indices and q in double_indices:
                    out[q] = [correct, alts.get(correct, "B")]
                elif q in wrong_indices:
                    out[q] = [alts.get(correct, "B")]
                else:
                    out[q] = [correct]
            return out

        def make_tf(flip_sub: set[tuple[int, str]]) -> dict[int, dict[str, str]]:
            out: dict[int, dict[str, str]] = {}
            for q in range(1, tf_count + 1):
                qk = tf_key.get(str(q), {"a": "Đ", "b": "S", "c": "Đ", "d": "S"})
                out[q] = {}
                for sub in ("a", "b", "c", "d"):
                    v = str(qk.get(sub, "Đ")).upper()
                    v = "Đ" if v == "D" else v
                    if (q, sub) in flip_sub:
                        v = "S" if v == "Đ" else "Đ"
                    out[q][sub] = v
            return out

        def make_short(wrong_q: set[int]) -> dict[int, str]:
            out: dict[int, str] = {}
            for q in range(1, short_count + 1):
                val = str(short_key.get(str(q), "12,5"))
                out[q] = "99" if q in wrong_q else val
            return out

        students_spec = [
            {
                "sbd": "001001",
                "exam_code": default_code.zfill(3)[:3],
                "mcq": make_mcq(set()),
                "tf": make_tf(set()),
                "short": make_short(set()),
                "angle": 1.4,
                "flip_p1": False,
                "flip_p2": False,
                "essays": {
                    1: "Bài làm Câu 1:\nÁp dụng định nghĩa đạo hàm, ta tính y' = 3x^2 - 6x.\nGiải phương trình y' = 0 => x = 0 hoặc x = 2.\nKết luận: Hàm số đồng biến trên (-∞; 0) và (2; +∞).",
                    2: "Bài làm Câu 2:\nGọi x là vận tốc dự định (x > 0). Lập phương trình theo đề bài.\nGiải ra x = 45 km/h (thỏa mãn điều kiện).",
                },
            },
            {
                "sbd": "001002",
                "exam_code": default_code.zfill(3)[:3],
                "mcq": make_mcq({2, 5, 9}),
                "tf": make_tf({(1, "b"), (2, "d")}),
                "short": make_short({2}),
                "angle": -1.8,
                "flip_p1": False,
                "flip_p2": True,  # Simulate photocopier short-edge duplex flip!
                "essays": {
                    1: "Bài làm Câu 1:\nTính đạo hàm y' = 3x^2 - 6x = 0 => x = 0, x = 2.\nChưa lập đầy đủ bảng biến thiên.",
                    2: "Bài làm Câu 2:\nLập được phương trình nhưng giải nhầm ra x = 40 km/h.",
                },
            },
            {
                "sbd": "001003",
                "exam_code": default_code.zfill(3)[:3],
                "mcq": make_mcq({3, 7}, double_indices={4}),  # Intentional double-bubble for Teacher Review
                "tf": make_tf({(1, "a"), (1, "c")}),
                "short": make_short({1, 3}),
                "angle": 1.1,
                "flip_p1": True,  # Upside-down sheet fed into copier!
                "flip_p2": True,
                "essays": {
                    1: "Bài làm Câu 1:\nEm tính y' = 3x^2 - 6x.",
                    2: "",
                },
            },
        ]

    sbd_grid = get_sbd_grid()
    code_grid = get_exam_code_grid()
    mcq_grid = get_mcq_grid(int(cfg.get("mcq_count", 0)))
    tf_grid = get_tf_grid(int(cfg.get("tf_count", 0)))
    short_grid = get_short_grid(int(cfg.get("short_count", 0)))

    out_pdf = fitz.open()
    for idx, st in enumerate(students_spec):
        p1 = base_p1.copy()
        p2 = base_p2.copy()

        # Shade SBD
        sbd = str(st.get("sbd", "")).zfill(6)[:6]
        for col_idx, ch in enumerate(sbd):
            for b in sbd_grid[col_idx]:
                if b.label == ch:
                    _shade_bubble(p1, b)

        # Shade Mã đề
        code = str(st.get("exam_code", "101")).zfill(3)[:3]
        for col_idx, ch in enumerate(code):
            for b in code_grid[col_idx]:
                if b.label == ch:
                    _shade_bubble(p1, b)

        # Shade Phần I (MCQ)
        for q_num, labels in (st.get("mcq") or {}).items():
            q_bubbles = mcq_grid.get(int(q_num), [])
            label_list = [labels] if isinstance(labels, str) else list(labels)
            for b in q_bubbles:
                if b.label in label_list:
                    _shade_bubble(p1, b)

        # Shade Phần II (Đúng/Sai)
        for q_num, sub_answers in (st.get("tf") or {}).items():
            sub_map = tf_grid.get(int(q_num), {})
            for sub, val in sub_answers.items():
                v = "Đ" if str(val).upper() in ("Đ", "D") else "S"
                for b in sub_map.get(sub, []):
                    if b.label == v:
                        _shade_bubble(p1, b)

        # Shade Phần III (Trả lời ngắn)
        for q_num, ans_str in (st.get("short") or {}).items():
            cols = short_grid.get(int(q_num), [])
            chars = list(str(ans_str).replace(".", ","))[:4]
            for col_idx, ch in enumerate(chars):
                if col_idx < len(cols):
                    for b in cols[col_idx]:
                        if b.label == ch:
                            _shade_bubble(p1, b)

        # Draw simulated essay handwriting on Page 2
        if st.get("essays"):
            p2 = _draw_vietnamese_essay_text(p2, exam, st["essays"])

        # Apply realistic photocopier scan imperfections
        angle = float(st.get("angle", 0.0))
        p1_scan = _apply_photocopier_effect(
            p1, angle_deg=angle, flip_180=bool(st.get("flip_p1", False)), seed=100 + idx
        )
        p2_scan = _apply_photocopier_effect(
            p2, angle_deg=-angle * 0.7, flip_180=bool(st.get("flip_p2", False)), seed=200 + idx
        )

        # Append both pages to the duplex PDF
        for page_img in (p1_scan, p2_scan):
            ok, jpg_bytes = cv2.imencode(".jpg", page_img, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if not ok:
                continue
            page = out_pdf.new_page(width=595.28, height=841.89)  # A4 points
            page.insert_image(page.rect, stream=jpg_bytes.tobytes())

    buf = io.BytesIO()
    out_pdf.save(buf)
    out_pdf.close()
    pdf_bytes = buf.getvalue()
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(pdf_bytes)
    return pdf_bytes
