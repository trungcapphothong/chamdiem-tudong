/**
 * View: Bảng điểm & Duyệt bài (Gradebook, Distribution Analytics, Review Queue, Excel/CSV Export).
 */

import { api, esc, formatScore, toast } from "../api.js";

export async function renderGradingView(container, app) {
  const { exams } = await api.listExams();
  app.state.exams = exams;
  app.updateNavBadges();

  if (!exams.length) {
    container.innerHTML = `<div class="surface empty-state"><h3>Chưa có kỳ thi</h3><p>Hãy tạo kỳ thi và tải bài scan lên trước.</p></div>`;
    return;
  }

  if (!app.state.selectedExamId || !exams.some((e) => e.id === app.state.selectedExamId)) {
    app.state.selectedExamId = exams[0].id;
  }
  const exam = exams.find((e) => e.id === app.state.selectedExamId);
  const filterStatus = app.state.gradeFilter || "all";
  const searchQuery = (app.state.gradeSearch || "").trim().toLowerCase();

  const { submissions } = await api.listSubmissions(exam.id);
  app.state.submissions = submissions;

  const filtered = submissions.filter((s) => {
    if (filterStatus !== "all" && s.status !== filterStatus) return false;
    if (searchQuery) {
      const hay = `${s.sbd} ${s.student_name} ${s.student_class} ${s.exam_code}`.toLowerCase();
      if (!hay.includes(searchQuery)) return false;
    }
    return true;
  });

  // Compute statistics
  const total = submissions.length;
  const reviewCount = submissions.filter((s) => s.status === "needs_review").length;
  const maxSc = Number(exam.max_score || 10);
  const avg = total ? submissions.reduce((a, b) => a + Number(b.total_score || 0), 0) / total : 0;
  const passCount = submissions.filter((s) => Number(s.total_score || 0) >= maxSc * 0.5).length;

  const bands = [
    { label: "Xuất sắc (≥9)", color: "#0f5c4d", count: 0 },
    { label: "Giỏi (8–<9)", color: "#15803d", count: 0 },
    { label: "Khá (6.5–<8)", color: "#2563eb", count: 0 },
    { label: "TB (5–<6.5)", color: "#d97706", count: 0 },
    { label: "Yếu (<5)", color: "#be123c", count: 0 },
  ];
  for (const s of submissions) {
    const ratio = Number(s.total_score || 0) / Math.max(maxSc, 0.01);
    if (ratio >= 0.9) bands[0].count++;
    else if (ratio >= 0.8) bands[1].count++;
    else if (ratio >= 0.65) bands[2].count++;
    else if (ratio >= 0.5) bands[3].count++;
    else bands[4].count++;
  }

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Bảng điểm &amp; Duyệt bài</h1>
        <p class="page-subtitle">Bấm vào từng bài thi để đối chiếu ảnh scan 2 mặt song song, sửa điểm hoặc bấm AI chấm lại tự luận.</p>
      </div>
      <div class="header-actions">
        <select class="select" id="grade-exam-select" style="min-width:250px;">
          ${exams.map((e) => `<option value="${esc(e.id)}" ${e.id === exam.id ? "selected" : ""}>${esc(e.name)}</option>`).join("")}
        </select>
        <a class="btn btn-primary" href="/api/exams/${encodeURIComponent(exam.id)}/export.xlsx">Xuất Excel (.xlsx)</a>
        <a class="btn" href="/api/exams/${encodeURIComponent(exam.id)}/export.csv">Xuất CSV</a>
      </div>
    </div>

    <div class="kpi-strip">
      <div class="kpi-tile">
        <div class="kpi-label">Tổng số bài đã chấm</div>
        <div class="kpi-value">${total}</div>
        <div class="kpi-sub">Thang điểm tối đa: ${formatScore(maxSc)}đ</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">Điểm trung bình</div>
        <div class="kpi-value">${total ? avg.toFixed(2) : "—"}</div>
        <div class="kpi-sub">Đạt ≥50%: ${total ? Math.round((passCount * 100) / total) : 0}% (${passCount} bài)</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">Bài cần giáo viên duyệt</div>
        <div class="kpi-value" style="color:${reviewCount ? "var(--warn)" : "var(--ok)"}">${reviewCount}</div>
        <div class="kpi-sub">${reviewCount ? "SBD mờ, tô 2 ô hoặc tự luận cần kiểm tra" : "Tất cả bài đều rõ ràng"}</div>
      </div>
      <div class="kpi-tile">
        <div class="kpi-label">Chế độ chấm</div>
        <div class="kpi-value" style="font-size:17px; padding-top:4px;">${exam.mode === "printed_exam" ? "Đề in sẵn (AI)" : "Phiếu 2 mặt (OMR+AI)"}</div>
        <div class="kpi-sub">${esc(exam.subject)}</div>
      </div>
    </div>

    ${
      total > 0
        ? `<div class="surface surface-pad" style="margin-bottom:18px; padding:14px 18px;">
            <div style="font-size:12.5px; font-weight:700; color:var(--ink-secondary);">Phổ điểm (${total} thí sinh)</div>
            <div class="dist-bar">
              ${bands
                .filter((b) => b.count > 0)
                .map(
                  (b) =>
                    `<div style="width:${(b.count * 100) / total}%; background:${b.color};" title="${b.label}: ${b.count} bài"></div>`
                )
                .join("")}
            </div>
            <div class="dist-legend">
              ${bands
                .map(
                  (b) =>
                    `<span><i class="swatch" style="background:${b.color}"></i>${b.label}: <strong>${b.count}</strong></span>`
                )
                .join("")}
            </div>
          </div>`
        : ""
    }

    <section class="surface">
      <div class="toolbar">
        <div class="filter-tabs">
          <button class="filter-tab ${filterStatus === "all" ? "active" : ""}" data-filter="all">Tất cả (${total})</button>
          <button class="filter-tab ${filterStatus === "needs_review" ? "active" : ""}" data-filter="needs_review">Cần duyệt (${reviewCount})</button>
          <button class="filter-tab ${filterStatus === "graded" ? "active" : ""}" data-filter="graded">Tự động (${submissions.filter((s) => s.status === "graded").length})</button>
          <button class="filter-tab ${filterStatus === "reviewed" ? "active" : ""}" data-filter="reviewed">Đã duyệt (${submissions.filter((s) => s.status === "reviewed").length})</button>
        </div>
        <div style="display:flex; gap:8px; align-items:center;">
          <input class="input" id="grade-search" style="width:240px;" placeholder="Tìm SBD, Họ tên, Lớp..." value="${esc(app.state.gradeSearch || "")}" />
        </div>
      </div>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>#</th>
              <th>SBD</th>
              <th>Họ và tên</th>
              <th>Lớp</th>
              <th>Mã đề</th>
              <th class="num-cell">TN P.I</th>
              <th class="num-cell">Đ/S P.II</th>
              <th class="num-cell">TLN P.III</th>
              <th class="num-cell">Tự luận</th>
              <th class="num-cell">Tổng điểm</th>
              <th>Trạng thái</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${
              filtered.length === 0
                ? `<tr><td colspan="12" style="text-align:center; padding:34px; color:var(--ink-muted);">
                    ${total === 0 ? "Chưa có bài thi nào được scan cho kỳ thi này. Chuyển sang mục <strong>Scan &amp; Chấm bài</strong> để tải PDF hoặc chạy thử bản mẫu." : "Không tìm thấy bài thi phù hợp bộ lọc."}
                  </td></tr>`
                : filtered
                    .map((s) => {
                      const badge =
                        s.status === "needs_review"
                          ? `<span class="tag tag-warn">Cần duyệt</span>`
                          : s.status === "reviewed"
                            ? `<span class="tag tag-ok">Đã duyệt</span>`
                            : `<span class="tag tag-accent">Tự động</span>`;
                      return `
                        <tr class="clickable ${s.status === "needs_review" ? "row-warn" : ""}" data-open-sub="${esc(s.id)}">
                          <td class="mono">${s.paper_index}</td>
                          <td class="mono"><strong>${esc(s.sbd || "—")}</strong></td>
                          <td>${esc(s.student_name || "Chưa khớp danh sách")}</td>
                          <td>${esc(s.student_class || "—")}</td>
                          <td class="mono">${esc(s.exam_code || "—")}</td>
                          <td class="num-cell">${formatScore(s.mcq_score)}</td>
                          <td class="num-cell">${formatScore(s.tf_score)}</td>
                          <td class="num-cell">${formatScore(s.short_score)}</td>
                          <td class="num-cell">${formatScore(s.essay_score)}</td>
                          <td class="num-cell"><strong style="font-size:14.5px; color:var(--accent);">${formatScore(s.total_score)}</strong></td>
                          <td>${badge}</td>
                          <td>
                            <button class="btn btn-sm" data-open-sub="${esc(s.id)}">Soi bài</button>
                          </td>
                        </tr>
                      `;
                    })
                    .join("")
            }
          </tbody>
        </table>
      </div>
    </section>
  `;

  container.querySelector("#grade-exam-select")?.addEventListener("change", (ev) => {
    app.state.selectedExamId = ev.target.value;
    app.renderCurrentView();
  });

  container.querySelectorAll("[data-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      app.state.gradeFilter = btn.dataset.filter;
      app.renderCurrentView();
    });
  });

  const searchEl = container.querySelector("#grade-search");
  searchEl?.addEventListener("input", () => {
    app.state.gradeSearch = searchEl.value;
    app.renderCurrentView();
  });

  container.querySelectorAll("[data-open-sub]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.stopPropagation();
      app.openReview(el.dataset.openSub);
    });
  });
}
