"""Printable A4 2-sided standard OMR + Essay answer sheet PDF generator."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import qrcode
from reportlab.lib.colors import Color, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.services.omr_layout import (
    FIDUCIAL_BL,
    FIDUCIAL_BR,
    FIDUCIAL_SIZE_MM,
    FIDUCIAL_TL,
    FIDUCIAL_TR,
    ORIENT_MARK_CENTER,
    ORIENT_MARK_SIZE_MM,
    PAGE_H_MM,
    QR_P1_BOX_MM,
    QR_P2_BOX_MM,
    SHORT_ROWS,
    TF_SUBITEMS,
    BubbleSpec,
    get_essay_boxes_mm,
    get_exam_code_grid,
    get_mcq_grid,
    get_sbd_grid,
    get_short_grid,
    get_tf_grid,
)

_FONTS_REGISTERED = False
FONT_REGULAR = "Helvetica"
FONT_BOLD = "Helvetica-Bold"


def _ensure_fonts() -> None:
    """Register Unicode Vietnamese-capable TrueType fonts (DejaVuSans) if installed."""
    global _FONTS_REGISTERED, FONT_REGULAR, FONT_BOLD
    if _FONTS_REGISTERED:
        return

    candidates = [
        (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        (
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ),
        (
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ),
    ]
    for reg_path, bold_path in candidates:
        if Path(reg_path).exists() and Path(bold_path).exists():
            pdfmetrics.registerFont(TTFont("VietSans", reg_path))
            pdfmetrics.registerFont(TTFont("VietSans-Bold", bold_path))
            FONT_REGULAR = "VietSans"
            FONT_BOLD = "VietSans-Bold"
            break
    _FONTS_REGISTERED = True


def _y(y_mm: float) -> float:
    """Convert top-left origin y_mm to ReportLab bottom-left y in points."""
    return (PAGE_H_MM - y_mm) * mm


def _draw_rect_tl(
    c: canvas.Canvas,
    x_mm: float,
    y_mm: float,
    w_mm: float,
    h_mm: float,
    stroke: int = 1,
    fill: int = 0,
    radius_mm: float = 0.0,
) -> None:
    y_bottom = (PAGE_H_MM - (y_mm + h_mm)) * mm
    if radius_mm > 0:
        c.roundRect(
            x_mm * mm, y_bottom, w_mm * mm, h_mm * mm, radius_mm * mm, stroke=stroke, fill=fill
        )
    else:
        c.rect(x_mm * mm, y_bottom, w_mm * mm, h_mm * mm, stroke=stroke, fill=fill)


def _draw_fiducials(c: canvas.Canvas) -> None:
    """Draw 4 solid black corner fiducials + top-left orientation anchor."""
    c.saveState()
    c.setFillColor(black)
    c.setStrokeColor(black)
    half = FIDUCIAL_SIZE_MM / 2.0
    for cx, cy in (FIDUCIAL_TL, FIDUCIAL_TR, FIDUCIAL_BL, FIDUCIAL_BR):
        _draw_rect_tl(
            c, cx - half, cy - half, FIDUCIAL_SIZE_MM, FIDUCIAL_SIZE_MM, stroke=0, fill=1
        )
    ohalf = ORIENT_MARK_SIZE_MM / 2.0
    ox, oy = ORIENT_MARK_CENTER
    _draw_rect_tl(
        c, ox - ohalf, oy - ohalf, ORIENT_MARK_SIZE_MM, ORIENT_MARK_SIZE_MM, stroke=0, fill=1
    )
    c.restoreState()


def _draw_qr(c: canvas.Canvas, payload: str, box_mm: tuple[float, float, float, float]) -> None:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    x_mm, y_mm, w_mm, h_mm = box_mm
    y_bottom = (PAGE_H_MM - (y_mm + h_mm)) * mm
    c.drawImage(ImageReader(buf), x_mm * mm, y_bottom, width=w_mm * mm, height=h_mm * mm)


def _draw_bubble(c: canvas.Canvas, spec: BubbleSpec) -> None:
    """Draw a high-contrast OMR bubble: crisp outer circle + light interior guide letter."""
    c.saveState()
    c.setStrokeColor(Color(0.32, 0.32, 0.32))
    c.setLineWidth(0.55)
    c.setFillColor(white)
    c.circle(spec.cx_mm * mm, _y(spec.cy_mm), spec.r_mm * mm, stroke=1, fill=1)

    c.setFillColor(Color(0.58, 0.58, 0.58))
    font_size = 6.2 if spec.r_mm >= 1.9 else 5.5
    c.setFont(FONT_REGULAR, font_size)
    c.drawCentredString(spec.cx_mm * mm, _y(spec.cy_mm + 0.72), spec.label)
    c.restoreState()


def _fit_text(text: str, font_name: str, font_size: float, max_width_mm: float) -> str:
    """Truncate text with ellipsis so it never overflows max_width_mm."""
    max_pt = max_width_mm * mm
    if pdfmetrics.stringWidth(text, font_name, font_size) <= max_pt:
        return text
    trimmed = text
    while len(trimmed) > 4 and pdfmetrics.stringWidth(trimmed + "…", font_name, font_size) > max_pt:
        trimmed = trimmed[:-1]
    return trimmed.rstrip() + "…"


def _draw_page_1(c: canvas.Canvas, exam: dict[str, Any]) -> None:
    """Draw Front Page (Mặt 1): Header, QR, SBD, Mã đề, Phần I, Phần II, Phần III."""
    _draw_fiducials(c)

    exam_id = exam["id"]
    school_name = str(exam.get("school_name") or "TRƯỜNG TRUNG CẤP PHỔ THÔNG").upper()
    exam_name = str(exam.get("name") or "PHIẾU TRẢ LỜI TRẮC NGHIỆM & TỰ LUẬN")
    subject = str(exam.get("subject") or "")
    grade_class = str(exam.get("grade_class") or "")
    cfg = exam.get("config") or {}

    # QR code top-right
    _draw_qr(c, f"SE1|{exam_id}|P1", QR_P1_BOX_MM)
    c.setFont(FONT_REGULAR, 5.5)
    c.setFillColor(Color(0.35, 0.35, 0.35))
    c.drawCentredString(181.0 * mm, _y(44.2), f"Mặt 1 · {exam_id}")

    # Header text (strictly bounded left of QR code: 18mm .. 165mm -> 147mm max)
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 9.0)
    c.drawString(18.0 * mm, _y(22.0), _fit_text(school_name, FONT_BOLD, 9.0, 146.0))

    c.setFont(FONT_BOLD, 10.5)
    title_str = _fit_text(f"PHIẾU TRẢ LỜI THI — {exam_name}", FONT_BOLD, 10.5, 146.0)
    c.drawString(18.0 * mm, _y(27.5), title_str)

    c.setFont(FONT_REGULAR, 8.0)
    meta_parts = [p for p in [f"Môn: {subject}" if subject else "", grade_class] if p]
    sub_str = _fit_text(
        " | ".join(meta_parts) + "   (Tô đậm kín ô tròn bằng bút chì 2B hoặc bút mực tối màu)",
        FONT_REGULAR,
        8.0,
        146.0,
    )
    c.drawString(18.0 * mm, _y(32.3), sub_str)

    # Student info write-in box
    c.setStrokeColor(Color(0.55, 0.55, 0.55))
    c.setLineWidth(0.5)
    _draw_rect_tl(c, 18.0, 34.5, 148.0, 11.5, stroke=1, fill=0, radius_mm=1.2)
    c.setFont(FONT_REGULAR, 8.2)
    c.setFillColor(black)
    c.drawString(20.0 * mm, _y(38.8), "Họ và tên thí sinh: ........................................................................")
    c.drawString(120.0 * mm, _y(38.8), "Lớp: ...........................")
    c.drawString(20.0 * mm, _y(44.0), "Phòng thi: ......................   Ngày thi: ....../....../20......")
    c.drawString(115.0 * mm, _y(44.0), "Chữ ký CBCT: ...................")

    # --- BOX 1: SỐ BÁO DANH ---
    c.setStrokeColor(Color(0.25, 0.25, 0.25))
    c.setLineWidth(0.65)
    _draw_rect_tl(c, 18.0, 48.0, 44.0, 62.0, stroke=1, fill=0, radius_mm=1.2)
    c.setFillColor(Color(0.93, 0.93, 0.93))
    _draw_rect_tl(c, 18.0, 48.0, 44.0, 5.2, stroke=1, fill=1)
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 7.5)
    c.drawCentredString(40.0 * mm, _y(51.6), "SỐ BÁO DANH (6 SỐ)")

    sbd_grid = get_sbd_grid()
    for col in sbd_grid:
        cx = col[0].cx_mm
        c.setStrokeColor(Color(0.45, 0.45, 0.45))
        c.setLineWidth(0.45)
        _draw_rect_tl(c, cx - 2.6, 54.4, 5.2, 5.0, stroke=1, fill=0)
        for b in col:
            _draw_bubble(c, b)

    # --- BOX 2: MÃ ĐỀ THI ---
    c.setStrokeColor(Color(0.25, 0.25, 0.25))
    c.setLineWidth(0.65)
    _draw_rect_tl(c, 66.0, 48.0, 26.0, 62.0, stroke=1, fill=0, radius_mm=1.2)
    c.setFillColor(Color(0.93, 0.93, 0.93))
    _draw_rect_tl(c, 66.0, 48.0, 26.0, 5.2, stroke=1, fill=1)
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 7.5)
    c.drawCentredString(79.0 * mm, _y(51.6), "MÃ ĐỀ THI")

    code_grid = get_exam_code_grid()
    for col in code_grid:
        cx = col[0].cx_mm
        c.setStrokeColor(Color(0.45, 0.45, 0.45))
        c.setLineWidth(0.45)
        _draw_rect_tl(c, cx - 2.6, 54.4, 5.2, 5.0, stroke=1, fill=0)
        for b in col:
            _draw_bubble(c, b)

    # --- BOX 3: PHẦN II — ĐÚNG / SAI ---
    tf_count = int(cfg.get("tf_count", 4))
    c.setStrokeColor(Color(0.25, 0.25, 0.25))
    c.setLineWidth(0.65)
    _draw_rect_tl(c, 96.0, 48.0, 96.0, 62.0, stroke=1, fill=0, radius_mm=1.2)
    c.setFillColor(Color(0.93, 0.93, 0.93))
    _draw_rect_tl(c, 96.0, 48.0, 96.0, 5.2, stroke=1, fill=1)
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 7.5)
    c.drawString(98.5 * mm, _y(51.6), f"PHẦN II. TRẮC NGHIỆM ĐÚNG / SAI ({tf_count} câu)")

    tf_grid = get_tf_grid(tf_count)
    if tf_count == 0:
        c.setFont(FONT_REGULAR, 8.0)
        c.setFillColor(Color(0.55, 0.55, 0.55))
        c.drawCentredString(144.0 * mm, _y(80.0), "(Đề thi này không có Phần II - Đúng/Sai)")
    else:
        for q_num, sub_map in tf_grid.items():
            q_idx = q_num - 1
            bc = q_idx % 4
            br = q_idx // 4
            bx = 99.0 + bc * 23.2
            by = 55.0 + br * 27.0
            c.setStrokeColor(Color(0.75, 0.75, 0.75))
            c.setLineWidth(0.35)
            _draw_rect_tl(c, bx, by, 21.6, 25.0, stroke=1, fill=0, radius_mm=0.8)
            c.setFillColor(black)
            c.setFont(FONT_BOLD, 6.0)
            c.drawString((bx + 1.0) * mm, _y(by + 3.5), f"Câu {q_num}")
            c.setFont(FONT_BOLD, 6.2)
            c.drawCentredString((bx + 9.0) * mm, _y(by + 3.5), "Đ")
            c.drawCentredString((bx + 16.0) * mm, _y(by + 3.5), "S")
            for row, sub in enumerate(TF_SUBITEMS):
                cy = by + 6.5 + row * 4.6
                c.setFillColor(black)
                c.setFont(FONT_BOLD, 6.8)
                c.drawString((bx + 2.2) * mm, _y(cy + 0.8), f"{sub})")
                for b in sub_map[sub]:
                    _draw_bubble(c, b)

    # --- BOX 4: PHẦN I — TRẮC NGHIỆM 4 LỰA CHỌN ---
    mcq_count = int(cfg.get("mcq_count", 12))
    c.setStrokeColor(Color(0.25, 0.25, 0.25))
    c.setLineWidth(0.65)
    _draw_rect_tl(c, 18.0, 114.0, 174.0, 68.0, stroke=1, fill=0, radius_mm=1.2)
    c.setFillColor(Color(0.93, 0.93, 0.93))
    _draw_rect_tl(c, 18.0, 114.0, 174.0, 5.4, stroke=1, fill=1)
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 7.8)
    c.drawString(
        20.5 * mm,
        _y(117.7),
        f"PHẦN I. TRẮC NGHIỆM NHIỀU LỰA CHỌN ({mcq_count} câu — mỗi câu chỉ tô 1 phương án A, B, C hoặc D)",
    )

    mcq_grid = get_mcq_grid(mcq_count)
    if mcq_count == 0:
        c.setFont(FONT_REGULAR, 8.5)
        c.setFillColor(Color(0.55, 0.55, 0.55))
        c.drawCentredString(105.0 * mm, _y(148.0), "(Đề thi này không có Phần I - Trắc nghiệm nhiều lựa chọn)")
    else:
        num_groups = (mcq_count + 9) // 10
        for cg in range(num_groups):
            gx = 20.5 + cg * 43.0
            c.setFont(FONT_BOLD, 6.5)
            c.setFillColor(Color(0.25, 0.25, 0.25))
            for opt_idx, opt in enumerate(("A", "B", "C", "D")):
                c.drawCentredString((gx + 12.5 + opt_idx * 7.2) * mm, _y(121.8), opt)
            if cg > 0:
                c.setStrokeColor(Color(0.82, 0.82, 0.82))
                c.setLineWidth(0.35)
                c.line((gx - 2.0) * mm, _y(120.2), (gx - 2.0) * mm, _y(180.5))

        for q_num, bubbles in mcq_grid.items():
            cg = (q_num - 1) // 10
            gx = 20.5 + cg * 43.0
            cy = bubbles[0].cy_mm
            c.setFillColor(black)
            c.setFont(FONT_BOLD, 7.2)
            c.drawRightString((gx + 8.0) * mm, _y(cy + 0.85), f"{q_num:02d}")
            for b in bubbles:
                _draw_bubble(c, b)

    # --- BOX 5: PHẦN III — TRẢ LỜI NGẮN ---
    short_count = int(cfg.get("short_count", 4))
    c.setStrokeColor(Color(0.25, 0.25, 0.25))
    c.setLineWidth(0.65)
    _draw_rect_tl(c, 18.0, 186.0, 174.0, 92.0, stroke=1, fill=0, radius_mm=1.2)
    c.setFillColor(Color(0.93, 0.93, 0.93))
    _draw_rect_tl(c, 18.0, 186.0, 174.0, 5.4, stroke=1, fill=1)
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 7.8)
    c.drawString(
        20.5 * mm,
        _y(189.7),
        f"PHẦN III. TRẮC NGHIỆM TRẢ LỜI NGẮN ({short_count} câu — viết đáp án vào 4 ô trên rồi tô tròn tương ứng bên dưới)",
    )

    short_grid = get_short_grid(short_count)
    if short_count == 0:
        c.setFont(FONT_REGULAR, 8.5)
        c.setFillColor(Color(0.55, 0.55, 0.55))
        c.drawCentredString(105.0 * mm, _y(232.0), "(Đề thi này không có Phần III - Trả lời ngắn)")
    else:
        for q_num, cols in short_grid.items():
            qx = 19.5 + (q_num - 1) * 28.6
            c.setStrokeColor(Color(0.75, 0.75, 0.75))
            c.setLineWidth(0.4)
            _draw_rect_tl(c, qx, 192.8, 27.6, 83.2, stroke=1, fill=0, radius_mm=0.8)

            c.setFillColor(black)
            c.setFont(FONT_BOLD, 7.0)
            c.drawCentredString((qx + 13.8) * mm, _y(195.8), f"Câu {q_num}")

            # 4 write-in digit boxes at top of each short question
            for col_idx in range(4):
                cx = qx + 4.8 + col_idx * 6.0
                c.setStrokeColor(Color(0.45, 0.45, 0.45))
                c.setLineWidth(0.45)
                _draw_rect_tl(c, cx - 2.4, 196.8, 4.8, 4.0, stroke=1, fill=0)

            # Faint horizontal row dividers for easy eye tracking
            c.setStrokeColor(Color(0.90, 0.90, 0.90))
            c.setLineWidth(0.25)
            for sym_idx in range(len(SHORT_ROWS)):
                ry = 203.0 + sym_idx * 5.9 + 2.95
                if sym_idx < len(SHORT_ROWS) - 1:
                    c.line((qx + 1.0) * mm, _y(ry), (qx + 26.6) * mm, _y(ry))

            for col_bubbles in cols:
                for b in col_bubbles:
                    _draw_bubble(c, b)

    # Footer note
    c.setFont(FONT_REGULAR, 6.5)
    c.setFillColor(Color(0.4, 0.4, 0.4))
    c.drawCentredString(
        105.0 * mm,
        _y(282.5),
        "MẶT 1 (TRẮC NGHIỆM) — Lật sang MẶT 2 để làm Phần Tự luận · Không vẽ lên 4 ô vuông đen ở góc giấy",
    )


def _draw_page_2(c: canvas.Canvas, exam: dict[str, Any]) -> None:
    """Draw Back Page (Mặt 2): Structured ruled Essay boxes with fiducials + QR."""
    _draw_fiducials(c)

    exam_id = exam["id"]
    exam_name = str(exam.get("name") or "")
    subject = str(exam.get("subject") or "")
    cfg = exam.get("config") or {}
    essay_questions = cfg.get("essay_questions") or []

    # QR code top-right
    _draw_qr(c, f"SE1|{exam_id}|P2", QR_P2_BOX_MM)
    c.setFont(FONT_REGULAR, 5.5)
    c.setFillColor(Color(0.35, 0.35, 0.35))
    c.drawCentredString(181.0 * mm, _y(42.2), f"Mặt 2 · {exam_id}")

    # Header
    c.setFillColor(black)
    c.setFont(FONT_BOLD, 10.5)
    c.drawString(
        18.0 * mm,
        _y(23.5),
        _fit_text(f"PHẦN TỰ LUẬN — {exam_name}", FONT_BOLD, 10.5, 146.0),
    )

    c.setFont(FONT_REGULAR, 8.2)
    c.drawString(
        18.0 * mm,
        _y(29.0),
        f"Môn: {subject}   |   Thí sinh viết rõ ràng, sạch đẹp đúng vào khung từng câu bên dưới.",
    )
    c.drawString(
        18.0 * mm,
        _y(35.0),
        "Họ và tên: .................................................................   SBD: ........................   Mã đề: ............",
    )

    c.setStrokeColor(Color(0.65, 0.65, 0.65))
    c.setLineWidth(0.5)
    c.line(18.0 * mm, _y(38.5), 166.0 * mm, _y(38.5))

    boxes = get_essay_boxes_mm(essay_questions)
    for box in boxes:
        x1, y1, x2, y2 = box["x1"], box["y1"], box["x2"], box["y2"]
        w = x2 - x1
        h = y2 - y1

        c.setStrokeColor(Color(0.25, 0.25, 0.25))
        c.setLineWidth(0.65)
        _draw_rect_tl(c, x1, y1, w, h, stroke=1, fill=0, radius_mm=1.2)

        # Box header strip
        header_h = 6.2
        c.setFillColor(Color(0.94, 0.94, 0.94))
        _draw_rect_tl(c, x1, y1, w, header_h, stroke=1, fill=1)
        c.setFillColor(black)
        c.setFont(FONT_BOLD, 8.0)
        pts_txt = f" ({box['max_score']:.2g} điểm)" if box.get("max_score", 0) > 0 else ""
        prompt_snippet = str(box.get("prompt") or "").strip()
        if prompt_snippet:
            prompt_snippet = " — " + (prompt_snippet[:78] + ("..." if len(prompt_snippet) > 78 else ""))
        c.drawString((x1 + 2.5) * mm, _y(y1 + 4.3), f"{box['title']}{pts_txt}{prompt_snippet}")

        # Dashed writing guide lines every 7.5mm
        c.saveState()
        c.setStrokeColor(Color(0.76, 0.76, 0.76))
        c.setLineWidth(0.35)
        c.setDash(1.5, 2.0)
        line_y = y1 + header_h + 7.5
        while line_y < y2 - 2.5:
            c.line((x1 + 3.0) * mm, _y(line_y), (x2 - 3.0) * mm, _y(line_y))
            line_y += 7.5
        c.restoreState()

    c.setFont(FONT_REGULAR, 6.5)
    c.setFillColor(Color(0.4, 0.4, 0.4))
    c.drawCentredString(
        105.0 * mm,
        _y(282.5),
        "MẶT 2 (TỰ LUẬN) — In 2 mặt (Duplex) trên giấy A4 · Khi chấm đặt cả xấp vào khay ADF máy photocopy chọn Scan 2 mặt",
    )


def generate_answer_sheet_pdf(exam: dict[str, Any], output_path: Path | None = None) -> bytes:
    """Generate a printable 2-page A4 duplex PDF answer sheet and return its bytes."""
    _ensure_fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Phiếu trả lời 2 mặt - {exam.get('name', 'Kỳ thi')}")
    c.setAuthor("Chấm Điểm Tự Động - SmartExam")

    _draw_page_1(c, exam)
    c.showPage()
    _draw_page_2(c, exam)
    c.showPage()
    c.save()

    pdf_bytes = buf.getvalue()
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(pdf_bytes)
    return pdf_bytes
