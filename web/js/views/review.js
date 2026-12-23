/**
 * View: Trình duyệt & Phúc khảo bài thi Song song (Side-by-Side Paper Inspector).
 */

import { api, esc, formatScore, toast } from "../api.js";

export async function renderReviewView(container, app) {
  const subId = app.state.reviewSubmissionId;
  if (!subId) {
    app.navigate("grading");
    return;
  }

  const sub = await api.getSubmission(subId);
  const exam = await api.getExam(sub.exam_id);
  const siblings = app.state.submissions?.length
    ? app.state.submissions
    : (await api.listSubmissions(sub.exam_id)).submissions;
  app.state.submissions = siblings;

  const idxInList = siblings.findIndex((s) => s.id === sub.id);
  const prevSub = idxInList > 0 ? siblings[idxInList - 1] : null;
  const nextSub = idxInList >= 0 && idxInList < siblings.length - 1 ? siblings[idxInList + 1] : null;

  const pages = sub.pages || {};
  const availableViews = [];
  if (pages.front_overlay) availableViews.push({ id: "overlay", label: "Mặt 1 · Lớp phủ OMR", path: pages.front_overlay });
  if (pages.front_warped) availableViews.push({ id: "warped", label: "Mặt 1 · Đã căn thẳng", path: pages.front_warped });
  if (pages.front_raw) availableViews.push({ id: "raw", label: "Mặt 1 · Ảnh scan gốc", path: pages.front_raw });
  (pages.back_pages || []).forEach((p, i) => {
    availableViews.push({ id: `back_${i}`, label: `Mặt ${i + 2} · Tự luận`, path: p });
  });

  let activeViewId = availableViews[0]?.id || "";
  let zoom = 1.0;
  let rotation = 0;

  const details = structuredClone(sub.details || {});
  const isPrinted = exam.mode === "printed_exam";

  const draw = () => {
    const activeView = availableViews.find((v) => v.id === activeViewId) || availableViews[0];

    container.innerHTML = `
      <div class="page-header">
        <div>
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:4px;">
            <button class="btn btn-sm" id="btn-back-grades">← Quay lại Bảng điểm</button>
            <span class="tag">${esc(exam.name)}</span>
            <span class="tag ${sub.status === "needs_review" ? "tag-warn" : sub.status === "reviewed" ? "tag-ok" : "tag-accent"}">
              ${sub.status === "needs_review" ? "Cần duyệt" : sub.status === "reviewed" ? "Đã duyệt" : "Chấm tự động"}
            </span>
          </div>
          <h1>Bài #${sub.paper_index} · SBD ${esc(sub.sbd || "—")} ${sub.student_name ? `— ${esc(sub.student_name)}` : ""}</h1>
        </div>
        <div class="header-actions">
          <button class="btn btn-sm" id="btn-prev-sub" ${!prevSub ? "disabled" : ""}>← Bài trước</button>
          <button class="btn btn-sm" id="btn-next-sub" ${!nextSub ? "disabled" : ""}>Bài tiếp →</button>
          <button class="btn btn-sm" id="btn-regrade-ai">Chấm lại AI</button>
          <button class="btn btn-primary" id="btn-save-reviewed">Lưu &amp; Đã duyệt</button>
        </div>
      </div>

      <div class="review-layout">
        <!-- Left: Interactive Scanned Sheet Viewer -->
        <section class="paper-viewer">
          <div class="viewer-toolbar">
            <div class="filter-tabs">
              ${availableViews
                .map(
                  (v) =>
                    `<button class="filter-tab ${v.id === activeViewId ? "active" : ""}" data-view-tab="${esc(v.id)}">${esc(v.label)}</button>`
                )
                .join("")}
            </div>
            <div style="display:flex; gap:5px; align-items:center;">
              <button class="btn btn-sm" id="btn-zoom-out">−</button>
              <span class="mono" style="font-size:12px; min-width:44px; text-align:center;" id="zoom-label">${Math.round(zoom * 100)}%</span>
              <button class="btn btn-sm" id="btn-zoom-in">+</button>
              <button class="btn btn-sm" id="btn-rotate">Xoay 90°</button>
            </div>
          </div>
          <div class="viewer-stage" id="viewer-stage">
            ${
              activeView
                ? `<img id="paper-img" src="/media/papers/${encodeURI(activeView.path)}" alt="${esc(activeView.label)}" style="width:${Math.round(100 * zoom)}%; transform:rotate(${rotation}deg);" />`
                : `<div style="color:#cbd5e1; padding:40px;">Không có ảnh bài scan.</div>`
            }
          </div>
        </section>

        <!-- Right: Editable Scores, OMR Answers & Essay AI Reasoning -->
        <section class="review-panel">
          ${
            (sub.review_reasons || []).length
              ? `<div class="alert-box">
                  <strong>Lý do hệ thống đánh dấu Cần duyệt:</strong>
                  <ul>${sub.review_reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
                </div>`
              : ""
          }

          <!-- Student Info & Total Score -->
          <div class="surface surface-pad">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
              <strong style="font-size:14.5px;">Thông tin thí sinh &amp; Tổng điểm</strong>
              <div style="font-size:22px; font-weight:700; color:var(--accent);" id="live-total-score">
                ${formatScore(sub.total_score)} / ${formatScore(sub.max_score)}đ
              </div>
            </div>
            <div class="form-grid">
              <div class="field">
                <label for="rev-sbd">Số báo danh</label>
                <input class="input mono" id="rev-sbd" value="${esc(sub.sbd || "")}" />
              </div>
              <div class="field">
                <label for="rev-code">Mã đề</label>
                <input class="input mono" id="rev-code" value="${esc(sub.exam_code || "")}" />
              </div>
              <div class="field">
                <label for="rev-name">Họ và tên</label>
                <input class="input" id="rev-name" value="${esc(sub.student_name || "")}" />
              </div>
              <div class="field">
                <label for="rev-class">Lớp</label>
                <input class="input" id="rev-class" value="${esc(sub.student_class || "")}" />
              </div>
            </div>
          </div>

          ${isPrinted ? renderPrintedReviewSection(details) : renderStandardReviewSections(details, pages)}

          <!-- Teacher Note -->
          <div class="surface surface-pad">
            <div class="field">
              <label for="rev-note">Ghi chú của giáo viên / phúc khảo</label>
              <textarea class="textarea" id="rev-note" rows="2" placeholder="Nhập ghi chú nếu có chỉnh sửa điểm...">${esc(sub.teacher_note || "")}</textarea>
            </div>
            <div style="display:flex; justify-content:space-between; margin-top:12px;">
              <button class="btn btn-danger btn-sm" id="btn-delete-sub">Xóa bài này</button>
              <div style="display:flex; gap:8px;">
                <button class="btn btn-sm" id="btn-save-draft">Lưu tạm</button>
                <button class="btn btn-primary btn-sm" id="btn-save-reviewed-bottom">Lưu &amp; Đánh dấu Đã duyệt</button>
              </div>
            </div>
          </div>
        </section>
      </div>
    `;

    bindEvents();
  };

  const renderStandardReviewSections = (det, pgs) => {
    const mcq = det.mcq || [];
    const tf = det.tf || [];
    const shortList = det.short || [];
    const essays = det.essay || [];
    const cropMap = Object.fromEntries((pgs.essay_crops || []).map((c) => [c.number, c.path]));

    return `
      ${
        mcq.length
          ? `<div class="surface surface-pad">
              <div style="display:flex; justify-content:space-between; margin-bottom:10px;">
                <strong>Phần I — Trắc nghiệm (${mcq.length} câu)</strong>
                <span class="mono" style="font-weight:700; color:var(--accent);">${formatScore(sub.mcq_score)}đ</span>
              </div>
              <div class="mcq-grid-edit">
                ${mcq
                  .map((q, i) => {
                    const cls =
                      q.status === "multiple" || q.status === "faint" || q.status === "ambiguous"
                        ? "warn"
                        : q.is_correct
                          ? "ok"
                          : "wrong";
                    return `
                      <div class="mcq-cell ${cls}">
                        <span><strong>C${q.question}</strong> <small style="color:var(--ink-muted)">(${esc(q.correct_answer || "?")})</small></span>
                        <select data-mcq-idx="${i}">
                          ${["", "A", "B", "C", "D"]
                            .map((opt) => `<option value="${opt}" ${q.student_answer === opt ? "selected" : ""}>${opt || "—"}</option>`)
                            .join("")}
                        </select>
                      </div>
                    `;
                  })
                  .join("")}
              </div>
            </div>`
          : ""
      }

      ${
        tf.length
          ? `<div class="surface surface-pad">
              <div style="display:flex; justify-content:space-between; margin-bottom:10px;">
                <strong>Phần II — Đúng / Sai (${tf.length} câu)</strong>
                <span class="mono" style="font-weight:700; color:var(--accent);">${formatScore(sub.tf_score)}đ</span>
              </div>
              <div style="display:flex; flex-direction:column; gap:8px;">
                ${tf
                  .map(
                    (q, qi) => `
                    <div style="border:1px solid var(--border); border-radius:var(--radius-sm); padding:8px 10px; display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px;">
                      <strong>Câu ${q.question}</strong>
                      <div style="display:flex; gap:8px; flex-wrap:wrap;">
                        ${["a", "b", "c", "d"]
                          .map((s) => {
                            const it = q.sub_items?.[s] || {};
                            return `<label style="font-size:12px; display:inline-flex; align-items:center; gap:4px;">
                              <span>${s})</span>
                              <select data-tf-q="${qi}" data-tf-sub="${s}" style="border:1px solid var(--border-strong); border-radius:4px; padding:2px 4px; font-weight:600;">
                                <option value="" ${!it.student_answer ? "selected" : ""}>—</option>
                                <option value="Đ" ${it.student_answer === "Đ" ? "selected" : ""}>Đ</option>
                                <option value="S" ${it.student_answer === "S" ? "selected" : ""}>S</option>
                              </select>
                              <small style="color:${it.is_correct ? "var(--ok)" : "var(--danger)"}">${it.is_correct ? "✓" : `(${it.correct_answer || "?"})`}</small>
                            </label>`;
                          })
                          .join("")}
                      </div>
                      <span class="mono" style="font-weight:600;">${formatScore(q.score)}đ</span>
                    </div>
                  `
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      ${
        shortList.length
          ? `<div class="surface surface-pad">
              <div style="display:flex; justify-content:space-between; margin-bottom:10px;">
                <strong>Phần III — Trả lời ngắn (${shortList.length} câu)</strong>
                <span class="mono" style="font-weight:700; color:var(--accent);">${formatScore(sub.short_score)}đ</span>
              </div>
              <div class="form-grid">
                ${shortList
                  .map(
                    (q, si) => `
                    <div class="field">
                      <label>Câu ${q.question} (Đáp án: <span class="mono">${esc(q.correct_answer || "—")}</span>)</label>
                      <input class="input mono" data-short-idx="${si}" value="${esc(q.student_answer || "")}" />
                    </div>
                  `
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      ${
        essays.length
          ? `<div class="surface surface-pad" style="display:flex; flex-direction:column; gap:12px;">
              <div style="display:flex; justify-content:space-between; align-items:center;">
                <strong>Phần Tự luận (${essays.length} câu — Mặt 2)</strong>
                <span class="mono" style="font-weight:700; color:var(--accent);">${formatScore(sub.essay_score)}đ</span>
              </div>
              ${essays
                .map((eq, ei) => {
                  const cropPath = cropMap[eq.number];
                  return `
                    <div class="essay-item-card">
                      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                        <div>
                          <strong>${esc(eq.title || `Câu ${eq.number}`)}</strong>
                          <span class="tag ${eq.needs_review ? "tag-warn" : "tag-ok"}" style="margin-left:6px;">
                            ${eq.graded_by?.startsWith("ai:") ? `AI · ${Math.round((eq.confidence || 0) * 100)}%` : "Chấm thủ công"}
                          </span>
                        </div>
                        <div style="display:flex; align-items:center; gap:6px;">
                          <input class="input mono" type="number" step="0.25" min="0" max="${eq.max_score}" style="width:82px; text-align:right; font-weight:700;" data-essay-score="${ei}" value="${eq.score ?? 0}" />
                          <span class="mono" style="font-size:12.5px; color:var(--ink-muted);">/ ${formatScore(eq.max_score)}đ</span>
                        </div>
                      </div>
                      ${
                        cropPath
                          ? `<img class="essay-crop-thumb" src="/media/papers/${encodeURI(cropPath)}" alt="Ảnh cắt ${esc(eq.title)}" data-switch-back="1" title="Bấm để xem toàn bộ Mặt 2" />`
                          : ""
                      }
                      ${
                        eq.transcribed_text
                          ? `<div class="ai-transcript"><strong>AI đọc bài làm:</strong>\n${esc(eq.transcribed_text)}</div>`
                          : ""
                      }
                      ${
                        (eq.criteria_breakdown || []).length
                          ? `<ul style="margin:0; padding-left:18px; font-size:12px; color:var(--ink-secondary);">
                              ${eq.criteria_breakdown.map((c) => `<li>${esc(c)}</li>`).join("")}
                            </ul>`
                          : ""
                      }
                      <div class="field">
                        <label>Nhận xét / giải trình điểm</label>
                        <textarea class="textarea" rows="2" style="min-height:52px;" data-essay-feedback="${ei}">${esc(eq.feedback || "")}</textarea>
                      </div>
                    </div>
                  `;
                })
                .join("")}
            </div>`
          : ""
      }
    `;
  };

  const renderPrintedReviewSection = (det) => {
    const items = det.printed_items || [];
    return `
      <div class="surface surface-pad" style="display:flex; flex-direction:column; gap:10px;">
        <strong>Chi tiết chấm trực tiếp trên đề in sẵn (${items.length} câu)</strong>
        ${
          items.length === 0
            ? `<p style="color:var(--ink-muted); margin:0;">Chưa có dữ liệu từng câu. Hãy nhập Gemini API Key trong Cài đặt rồi bấm "Chấm lại AI".</p>`
            : items
                .map(
                  (it, i) => `
                  <div class="essay-item-card">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                      <div>
                        <strong>${esc(it.code)}</strong>
                        <span class="tag">${it.type === "mcq" ? "Trắc nghiệm" : "Tự luận"}</span>
                      </div>
                      <div style="display:flex; align-items:center; gap:6px;">
                        <input class="input mono" type="number" step="0.25" min="0" max="${it.max_score}" style="width:82px; text-align:right; font-weight:700;" data-printed-score="${i}" value="${it.score ?? 0}" />
                        <span class="mono" style="font-size:12px; color:var(--ink-muted);">/ ${formatScore(it.max_score)}đ</span>
                      </div>
                    </div>
                    <div style="font-size:12.5px; color:var(--ink-secondary);">
                      <strong>Bài làm HS:</strong> ${esc(it.student_answer || "—")}
                    </div>
                    <input class="input" data-printed-feedback="${i}" value="${esc(it.feedback || "")}" placeholder="Nhận xét..." />
                  </div>
                `
                )
                .join("")
        }
      </div>
    `;
  };

  const collectAndSave = async (targetStatus) => {
    const sbd = container.querySelector("#rev-sbd")?.value.trim() || "";
    const exam_code = container.querySelector("#rev-code")?.value.trim() || "";
    const student_name = container.querySelector("#rev-name")?.value.trim() || "";
    const student_class = container.querySelector("#rev-class")?.value.trim() || "";
    const teacher_note = container.querySelector("#rev-note")?.value.trim() || "";

    if (!isPrinted) {
      const cfg = exam.config || {};
      const tfScoring = cfg.tf_scoring || [0.1, 0.25, 0.5, 1.0];

      // Update MCQ
      container.querySelectorAll("[data-mcq-idx]").forEach((sel) => {
        const i = Number(sel.dataset.mcqIdx);
        const q = details.mcq[i];
        q.student_answer = sel.value;
        q.is_correct = Boolean(q.correct_answer && q.student_answer === q.correct_answer);
        q.score = q.is_correct ? Number(q.max_score || cfg.mcq_points_each || 0.25) : 0;
        q.status = "manual";
      });

      // Update TF
      container.querySelectorAll("[data-tf-q]").forEach((sel) => {
        const qi = Number(sel.dataset.tfQ);
        const subKey = sel.dataset.tfSub;
        const it = details.tf[qi].sub_items[subKey];
        it.student_answer = sel.value;
        it.is_correct = Boolean(it.correct_answer && it.student_answer === it.correct_answer);
      });
      (details.tf || []).forEach((q) => {
        const cnt = ["a", "b", "c", "d"].filter((s) => q.sub_items?.[s]?.is_correct).length;
        q.correct_count = cnt;
        q.score = cnt > 0 ? Number(tfScoring[cnt - 1] ?? 0) : 0;
      });

      // Update Short
      container.querySelectorAll("[data-short-idx]").forEach((inp) => {
        const si = Number(inp.dataset.shortIdx);
        const q = details.short[si];
        q.student_answer = inp.value.trim();
        const a = q.student_answer.replace(",", ".");
        const b = String(q.correct_answer || "").trim().replace(",", ".");
        q.is_correct = Boolean(a && b && (a === b || (!Number.isNaN(Number(a)) && !Number.isNaN(Number(b)) && Math.abs(Number(a) - Number(b)) < 1e-6)));
        q.score = q.is_correct ? Number(q.max_score || cfg.short_points_each || 0.5) : 0;
      });

      // Update Essay
      container.querySelectorAll("[data-essay-score]").forEach((inp) => {
        const ei = Number(inp.dataset.essayScore);
        details.essay[ei].score = Math.max(0, Math.min(Number(details.essay[ei].max_score || 10), Number(inp.value || 0)));
        details.essay[ei].needs_review = false;
      });
      container.querySelectorAll("[data-essay-feedback]").forEach((inp) => {
        const ei = Number(inp.dataset.essayFeedback);
        details.essay[ei].feedback = inp.value.trim();
      });
    } else {
      container.querySelectorAll("[data-printed-score]").forEach((inp) => {
        const i = Number(inp.dataset.printedScore);
        details.printed_items[i].score = Number(inp.value || 0);
        details.printed_items[i].needs_review = false;
      });
      container.querySelectorAll("[data-printed-feedback]").forEach((inp) => {
        const i = Number(inp.dataset.printedFeedback);
        details.printed_items[i].feedback = inp.value.trim();
      });
    }

    try {
      const updated = await api.updateSubmission(sub.id, {
        sbd,
        exam_code,
        student_name,
        student_class,
        teacher_note,
        status: targetStatus,
        details,
      });
      toast(`Đã lưu điểm bài #${updated.paper_index} (${formatScore(updated.total_score)}đ)`, "ok");
      app.updateNavBadges();
      if (targetStatus === "reviewed" && nextSub) {
        app.openReview(nextSub.id);
      } else {
        app.openReview(sub.id);
      }
    } catch (err) {
      toast(err.message, "err");
    }
  };

  const bindEvents = () => {
    container.querySelector("#btn-back-grades")?.addEventListener("click", () => app.navigate("grading"));
    container.querySelector("#btn-prev-sub")?.addEventListener("click", () => prevSub && app.openReview(prevSub.id));
    container.querySelector("#btn-next-sub")?.addEventListener("click", () => nextSub && app.openReview(nextSub.id));

    container.querySelectorAll("[data-view-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeViewId = btn.dataset.viewTab;
        rotation = 0;
        draw();
      });
    });

    container.querySelectorAll("[data-switch-back]").forEach((img) => {
      img.addEventListener("click", () => {
        const backTab = availableViews.find((v) => v.id.startsWith("back_"));
        if (backTab) {
          activeViewId = backTab.id;
          draw();
        }
      });
    });

    container.querySelector("#btn-zoom-in")?.addEventListener("click", () => {
      zoom = Math.min(2.4, zoom + 0.2);
      draw();
    });
    container.querySelector("#btn-zoom-out")?.addEventListener("click", () => {
      zoom = Math.max(0.5, zoom - 0.2);
      draw();
    });
    container.querySelector("#btn-rotate")?.addEventListener("click", () => {
      rotation = (rotation + 90) % 360;
      draw();
    });

    container.querySelector("#btn-save-reviewed")?.addEventListener("click", () => collectAndSave("reviewed"));
    container.querySelector("#btn-save-reviewed-bottom")?.addEventListener("click", () => collectAndSave("reviewed"));
    container.querySelector("#btn-save-draft")?.addEventListener("click", () => collectAndSave(sub.status));

    container.querySelector("#btn-regrade-ai")?.addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      btn.textContent = "AI đang chấm...";
      try {
        await api.regradeAi(sub.id);
        toast("AI đã chấm lại hoàn tất!", "ok");
        app.openReview(sub.id);
      } catch (err) {
        toast(err.message, "err");
        btn.disabled = false;
        btn.textContent = "Chấm lại AI";
      }
    });

    container.querySelector("#btn-delete-sub")?.addEventListener("click", async () => {
      if (!confirm("Xóa bài thi này khỏi bảng điểm?")) return;
      try {
        await api.deleteSubmission(sub.id);
        toast("Đã xóa bài thi", "ok");
        app.navigate("grading");
      } catch (err) {
        toast(err.message, "err");
      }
    });
  };

  draw();
}
