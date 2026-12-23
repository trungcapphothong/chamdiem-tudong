"""Excel (.xlsx) and CSV gradebook exporter with item analysis and score statistics."""

from __future__ import annotations

import csv
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def export_exam_xlsx(exam: dict[str, Any], submissions: list[dict[str, Any]]) -> bytes:
    """Generate a formatted multi-sheet Excel gradebook for an exam."""
    wb = Workbook()

    # Palette (clean academic slate/emerald/amber)
    header_fill = PatternFill("solid", fgColor="1E3A5F")
    subhead_fill = PatternFill("solid", fgColor="EDF2F7")
    review_fill = PatternFill("solid", fgColor="FEF3C7")
    pass_fill = PatternFill("solid", fgColor="ECFDF5")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=14, bold=True, color="0F172A")
    bold_font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    # --- Sheet 1: Bảng điểm tổng hợp ---
    ws1 = wb.active
    ws1.title = "Bảng điểm tổng hợp"
    ws1.merge_cells("A1:M1")
    ws1["A1"] = f"{exam.get('school_name', '')} — BẢNG ĐIỂM: {exam.get('name', '')}"
    ws1["A1"].font = title_font
    ws1["A2"] = f"Môn: {exam.get('subject', '')} | Khối/Lớp: {exam.get('grade_class', '')} | Tổng số bài: {len(submissions)}"

    headers = [
        "STT",
        "SBD",
        "Họ và tên",
        "Lớp",
        "Mã đề",
        "Trắc nghiệm P.I",
        "Đúng/Sai P.II",
        "Trả lời ngắn P.III",
        "Tự luận",
        "Tổng điểm",
        "Điểm tối đa",
        "Trạng thái",
        "Ghi chú / Lý do cần duyệt",
    ]
    ws1.append([])  # row 3 blank
    ws1.append(headers)  # row 4
    for col_idx in range(1, len(headers) + 1):
        cell = ws1.cell(row=4, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws1.row_dimensions[4].height = 28

    status_labels = {
        "graded": "Đã chấm tự động",
        "reviewed": "Giáo viên đã duyệt",
        "needs_review": "Cần duyệt",
        "error": "Lỗi đọc bài",
    }

    for idx, sub in enumerate(submissions, start=1):
        notes_parts = []
        if sub.get("teacher_note"):
            notes_parts.append(sub["teacher_note"])
        if sub.get("status") == "needs_review" and sub.get("review_reasons"):
            notes_parts.append("; ".join(sub["review_reasons"][:4]))

        row_vals = [
            idx,
            sub.get("sbd", ""),
            sub.get("student_name", ""),
            sub.get("student_class", ""),
            sub.get("exam_code", ""),
            round(float(sub.get("mcq_score", 0.0)), 2),
            round(float(sub.get("tf_score", 0.0)), 2),
            round(float(sub.get("short_score", 0.0)), 2),
            round(float(sub.get("essay_score", 0.0)), 2),
            round(float(sub.get("total_score", 0.0)), 2),
            round(float(sub.get("max_score", 10.0)), 2),
            status_labels.get(sub.get("status", ""), sub.get("status", "")),
            " | ".join(notes_parts),
        ]
        ws1.append(row_vals)
        r_idx = ws1.max_row
        for c_idx in range(1, len(headers) + 1):
            cell = ws1.cell(row=r_idx, column=c_idx)
            cell.border = border
            if c_idx in (1, 2, 4, 5, 12):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif 6 <= c_idx <= 11:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "0.00"
            if c_idx == 10:
                cell.font = bold_font
            if sub.get("status") == "needs_review":
                cell.fill = review_fill
            elif sub.get("status") == "reviewed":
                cell.fill = pass_fill

    col_widths = [6, 13, 26, 10, 10, 14, 14, 15, 12, 13, 12, 18, 38]
    for i, w in enumerate(col_widths, start=1):
        ws1.column_dimensions[get_column_letter(i)].width = w
    ws1.freeze_panes = "A5"

    # --- Sheet 2: Chi tiết từng câu ---
    ws2 = wb.create_sheet("Chi tiết từng câu")
    cfg = exam.get("config") or {}
    detail_headers = ["STT", "SBD", "Họ và tên", "Mã đề"]
    if exam.get("mode") == "printed_exam":
        p_qs = cfg.get("printed_exam_questions") or []
        for q in p_qs:
            detail_headers.append(str(q.get("code", "Câu")))
    else:
        for i in range(1, int(cfg.get("mcq_count", 0)) + 1):
            detail_headers.append(f"PI.{i}")
        for i in range(1, int(cfg.get("tf_count", 0)) + 1):
            detail_headers.append(f"PII.{i}")
        for i in range(1, int(cfg.get("short_count", 0)) + 1):
            detail_headers.append(f"PIII.{i}")
        for q in cfg.get("essay_questions") or []:
            detail_headers.append(f"TL.{q.get('number', '')}")
    detail_headers.append("Tổng điểm")

    ws2.append(detail_headers)
    for c_idx in range(1, len(detail_headers) + 1):
        cell = ws2.cell(row=1, column=c_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
        cell.border = border

    for idx, sub in enumerate(submissions, start=1):
        det = sub.get("details") or {}
        row = [idx, sub.get("sbd", ""), sub.get("student_name", ""), sub.get("exam_code", "")]
        if exam.get("mode") == "printed_exam":
            by_code = {str(it.get("code")): it for it in (det.get("printed_items") or [])}
            for q in cfg.get("printed_exam_questions") or []:
                it = by_code.get(str(q.get("code")), {})
                row.append(round(float(it.get("score", 0.0)), 2))
        else:
            mcq_map = {int(q["question"]): q for q in (det.get("mcq") or [])}
            for i in range(1, int(cfg.get("mcq_count", 0)) + 1):
                q = mcq_map.get(i, {})
                ans = q.get("student_answer", "")
                mark = "✓" if q.get("is_correct") else "✗"
                row.append(f"{ans} ({mark})" if ans else "-")
            tf_map = {int(q["question"]): q for q in (det.get("tf") or [])}
            for i in range(1, int(cfg.get("tf_count", 0)) + 1):
                q = tf_map.get(i, {})
                row.append(round(float(q.get("score", 0.0)), 2))
            short_map = {int(q["question"]): q for q in (det.get("short") or [])}
            for i in range(1, int(cfg.get("short_count", 0)) + 1):
                q = short_map.get(i, {})
                row.append(q.get("student_answer", ""))
            essay_map = {int(q["number"]): q for q in (det.get("essay") or [])}
            for q in cfg.get("essay_questions") or []:
                eq = essay_map.get(int(q.get("number", 0)), {})
                row.append(round(float(eq.get("score", 0.0)), 2))
        row.append(round(float(sub.get("total_score", 0.0)), 2))
        ws2.append(row)
    ws2.freeze_panes = "E2"

    # --- Sheet 3: Thống kê phổ điểm ---
    ws3 = wb.create_sheet("Thống kê phổ điểm")
    ws3["A1"] = "THỐNG KÊ KẾT QUẢ CHẤM THI"
    ws3["A1"].font = title_font

    scores = [float(s.get("total_score", 0.0)) for s in submissions]
    max_sc = float(submissions[0].get("max_score", 10.0)) if submissions else 10.0
    n = len(scores)
    avg_sc = round(sum(scores) / n, 2) if n else 0.0
    highest = round(max(scores), 2) if n else 0.0
    lowest = round(min(scores), 2) if n else 0.0
    pass_cnt = sum(1 for sc in scores if sc >= max_sc * 0.5)

    stats_rows = [
        ("Chỉ số", "Giá trị"),
        ("Tổng số bài thi", n),
        ("Điểm trung bình", avg_sc),
        ("Điểm cao nhất", highest),
        ("Điểm thấp nhất", lowest),
        ("Số bài đạt (>= 50% điểm tối đa)", pass_cnt),
        ("Tỷ lệ đạt (%)", round(pass_cnt * 100.0 / n, 1) if n else 0.0),
        ("Số bài cần giáo viên duyệt", sum(1 for s in submissions if s.get("status") == "needs_review")),
    ]
    for r_i, (label, val) in enumerate(stats_rows, start=3):
        ws3.cell(row=r_i, column=1, value=label).border = border
        ws3.cell(row=r_i, column=2, value=val).border = border
        if r_i == 3:
            ws3.cell(row=r_i, column=1).fill = header_fill
            ws3.cell(row=r_i, column=1).font = header_font
            ws3.cell(row=r_i, column=2).fill = header_fill
            ws3.cell(row=r_i, column=2).font = header_font

    # Band distribution (normalized to 10-point scale)
    bands = [
        ("Xuất sắc (9.0 - 10.0)", 0.90, 1.01),
        ("Giỏi (8.0 - <9.0)", 0.80, 0.90),
        ("Khá (6.5 - <8.0)", 0.65, 0.80),
        ("Trung bình (5.0 - <6.5)", 0.50, 0.65),
        ("Yếu (< 5.0)", -0.01, 0.50),
    ]
    start_row = 13
    ws3.cell(row=start_row, column=1, value="Mức xếp loại").fill = subhead_fill
    ws3.cell(row=start_row, column=1).font = bold_font
    ws3.cell(row=start_row, column=2, value="Số lượng").fill = subhead_fill
    ws3.cell(row=start_row, column=2).font = bold_font
    ws3.cell(row=start_row, column=3, value="Tỷ lệ (%)").fill = subhead_fill
    ws3.cell(row=start_row, column=3).font = bold_font

    for idx, (label, lo, hi) in enumerate(bands, start=start_row + 1):
        cnt = sum(1 for sc in scores if lo <= (sc / max(max_sc, 0.01)) < hi)
        pct = round(cnt * 100.0 / n, 1) if n else 0.0
        ws3.cell(row=idx, column=1, value=label).border = border
        ws3.cell(row=idx, column=2, value=cnt).border = border
        ws3.cell(row=idx, column=3, value=pct).border = border

    ws3.column_dimensions["A"].width = 36
    ws3.column_dimensions["B"].width = 16
    ws3.column_dimensions["C"].width = 14

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_exam_csv(submissions: list[dict[str, Any]]) -> bytes:
    """Export UTF-8 BOM CSV for direct import into Vietnamese school LMS / VnEdu / SMAS."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "STT",
            "SBD",
            "Ho va ten",
            "Lop",
            "Ma de",
            "Diem PI",
            "Diem PII",
            "Diem PIII",
            "Diem Tu luan",
            "Tong diem",
            "Trang thai",
        ]
    )
    for idx, sub in enumerate(submissions, start=1):
        writer.writerow(
            [
                idx,
                sub.get("sbd", ""),
                sub.get("student_name", ""),
                sub.get("student_class", ""),
                sub.get("exam_code", ""),
                round(float(sub.get("mcq_score", 0.0)), 2),
                round(float(sub.get("tf_score", 0.0)), 2),
                round(float(sub.get("short_score", 0.0)), 2),
                round(float(sub.get("essay_score", 0.0)), 2),
                round(float(sub.get("total_score", 0.0)), 2),
                sub.get("status", ""),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")
