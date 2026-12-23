/**
 * View: Kỳ thi & Mẫu phiếu (Exam Builder, Answer Keys, Essay Rubrics, A4 Duplex PDF Sheet).
 */

import { api, esc, formatScore, toast } from "../api.js";

const SUBJECT_OPTIONS = [
  "Toán học",
  "Ngữ văn",
  "Tiếng Anh",
  "Vật lí",
  "Hóa học",
  "Sinh học",
  "Lịch sử",
  "Địa lí",
  "GDKT & PL",
  "Tin học",
  "Công nghệ",
  "Môn khác",
];

export async function renderExamsView(container, app) {
  const { exams } = await api.listExams();
  app.state.exams = exams;
  app.updateNavBadges();

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Kỳ thi &amp; Mẫu phiếu 2 mặt</h1>
        <p class="page-subtitle">Tạo kỳ thi cho mọi môn học, nhập đáp án &amp; barem tự luận, xuất phiếu A4 2 mặt có mã QR để in và chấm bằng máy photocopy.</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-primary" id="btn-create-exam">+ Tạo kỳ thi mới</button>
      </div>
    </div>

    ${
      exams.length === 0
        ? `<div class="surface empty-state">
            <h3>Chưa có kỳ thi nào</h3>
            <p>Bấm "Tạo kỳ thi mới" để thiết lập đáp án trắc nghiệm, barem tự luận và tải mẫu phiếu A4 2 mặt.</p>
          </div>`
        : `<div class="exam-grid">
            ${exams.map((ex) => renderExamCard(ex)).join("")}
          </div>`
    }
  `;

  container.querySelector("#btn-create-exam")?.addEventListener("click", () => {
    openExamModal(null, app);
  });

  container.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const action = btn.dataset.action;
      const id = btn.dataset.id;
      const exam = exams.find((e) => e.id === id);
      if (!exam) return;

      if (action === "edit") {
        openExamModal(exam, app);
      } else if (action === "sheet") {
        window.open(`/api/exams/${encodeURIComponent(id)}/sheet.pdf`, "_blank");
      } else if (action === "scan") {
        app.state.selectedExamId = id;
        app.navigate("scan");
      } else if (action === "grades") {
        app.state.selectedExamId = id;
        app.navigate("grading");
      } else if (action === "import-csv") {
        triggerCsvImport(exam, app);
      } else if (action === "delete") {
        if (!confirm(`Xóa kỳ thi "${exam.name}" và toàn bộ bài chấm liên quan?`)) return;
        try {
          await api.deleteExam(id);
          toast("Đã xóa kỳ thi", "ok");
          app.renderCurrentView();
        } catch (err) {
          toast(err.message, "err");
        }
      }
    });
  });
}

function renderExamCard(ex) {
  const cfg = ex.config || {};
  const isStd = ex.mode !== "printed_exam";
  const essayCount = (cfg.essay_questions || []).length;
  const studentCount = Object.keys(ex.students || {}).length;
  const keyCodes = Object.keys(ex.answer_keys || {});

  const parts = isStd
    ? [
        cfg.mcq_count ? `<span class="tag">P.I: ${cfg.mcq_count} TN</span>` : "",
        cfg.tf_count ? `<span class="tag">P.II: ${cfg.tf_count} Đ/S</span>` : "",
        cfg.short_count ? `<span class="tag">P.III: ${cfg.short_count} TLN</span>` : "",
        essayCount ? `<span class="tag tag-info">Tự luận: ${essayCount} câu</span>` : "",
      ]
    : [
        `<span class="tag tag-info">Đề in sẵn (${ex.pages_per_paper || 2} trang/bài)</span>`,
        `<span class="tag">${(cfg.printed_exam_questions || []).length} câu hỏi</span>`,
      ];

  return `
    <article class="exam-card">
      <div class="exam-card-top">
        <div>
          <h3 class="exam-title">${esc(ex.name)}</h3>
          <div class="exam-meta">
            <span><strong>${esc(ex.subject)}</strong></span>
            ${ex.grade_class ? `<span>${esc(ex.grade_class)}</span>` : ""}
            <span class="mono">Mã: ${esc(ex.id)}</span>
          </div>
        </div>
        <span class="tag ${isStd ? "tag-accent" : "tag-info"}">${isStd ? "Phiếu chuẩn 2 mặt" : "Đề in sẵn"}</span>
      </div>

      <div class="exam-structure">
        ${parts.filter(Boolean).join("")}
        <span class="tag">Thang ${formatScore(ex.max_score)}đ</span>
        ${keyCodes.length ? `<span class="tag">Mã đề: ${esc(keyCodes.join(", "))}</span>` : ""}
        ${studentCount ? `<span class="tag">${studentCount} HS</span>` : ""}
      </div>

      <div class="exam-meta">
        <span>Đã chấm: <strong>${ex.submission_count || 0}</strong> bài</span>
        ${
          ex.needs_review_count
            ? `<span class="tag tag-warn">${ex.needs_review_count} bài cần duyệt</span>`
            : `<span class="tag tag-ok">Không có bài tồn duyệt</span>`
        }
      </div>

      <div class="exam-card-actions">
        ${
          isStd
            ? `<button class="btn btn-primary btn-sm" data-action="sheet" data-id="${esc(ex.id)}">In phiếu 2 mặt (PDF)</button>`
            : ""
        }
        <button class="btn btn-sm" data-action="scan" data-id="${esc(ex.id)}">Scan &amp; Chấm</button>
        <button class="btn btn-sm" data-action="grades" data-id="${esc(ex.id)}">Bảng điểm</button>
        <button class="btn btn-sm" data-action="edit" data-id="${esc(ex.id)}">Sửa đáp án</button>
        <button class="btn btn-sm" data-action="import-csv" data-id="${esc(ex.id)}">DS học sinh</button>
        <button class="btn btn-danger btn-sm" data-action="delete" data-id="${esc(ex.id)}" title="Xóa kỳ thi">Xóa</button>
      </div>
    </article>
  `;
}

function triggerCsvImport(exam, app) {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".csv,text/csv";
  input.onchange = async () => {
    const file = input.files?.[0];
    if (!file) return;
    try {
      const res = await api.importStudentsCsv(exam.id, file);
      toast(`Đã nhập ${res.imported} học sinh (tổng ${res.total_students} HS trong danh sách)`, "ok");
      app.renderCurrentView();
    } catch (err) {
      toast(err.message, "err");
    }
  };
  input.click();
}

function openExamModal(existingExam, app) {
  const isEdit = Boolean(existingExam);
  const ex = existingExam
    ? structuredClone(existingExam)
    : {
        name: "",
        subject: "Toán học",
        school_name: app.state.settings?.school_name_default || "TRƯỜNG TRUNG CẤP PHỔ THÔNG",
        grade_class: "Khối 12",
        mode: "standard_sheet",
        pages_per_paper: 2,
        config: {
          mcq_count: 12,
          mcq_points_each: 0.25,
          tf_count: 2,
          tf_scoring: [0.1, 0.25, 0.5, 1.0],
          short_count: 2,
          short_points_each: 0.5,
          essay_questions: [
            {
              number: 1,
              title: "Câu 1",
              max_score: 2.0,
              prompt: "",
              expected_answer: "",
              rubric: "",
            },
            {
              number: 2,
              title: "Câu 2",
              max_score: 2.0,
              prompt: "",
              expected_answer: "",
              rubric: "",
            },
          ],
          printed_exam_rubric: "",
          printed_exam_questions: [
            { code: "Câu 1", type: "mcq", max_score: 0.5, expected_answer: "A", rubric: "" },
            { code: "Câu 2", type: "essay", max_score: 2.0, expected_answer: "", rubric: "" },
          ],
        },
        answer_keys: {
          "101": { mcq: {}, tf: {}, short: {} },
        },
        students: {},
      };

  const keyCodes = Object.keys(ex.answer_keys || {});
  let activeCode = keyCodes[0] || "101";
  if (!ex.answer_keys[activeCode]) {
    ex.answer_keys[activeCode] = { mcq: {}, tf: {}, short: {} };
  }

  const renderModal = () => {
    const cfg = ex.config;
    const isStd = ex.mode !== "printed_exam";
    const keySet = ex.answer_keys[activeCode] || { mcq: {}, tf: {}, short: {} };
    const mcqStr = Array.from({ length: Number(cfg.mcq_count || 0) }, (_, i) => keySet.mcq?.[String(i + 1)] || "-").join("");

    const tfLines = Array.from({ length: Number(cfg.tf_count || 0) }, (_, i) => {
      const q = keySet.tf?.[String(i + 1)] || {};
      return `${i + 1}: ${["a", "b", "c", "d"].map((s) => q[s] || "Đ").join("")}`;
    }).join("\n");

    const shortLines = Array.from({ length: Number(cfg.short_count || 0) }, (_, i) => {
      return `${i + 1}: ${keySet.short?.[String(i + 1)] || ""}`;
    }).join("\n");

    app.openModal(`
      <div class="modal-header">
        <h2>${isEdit ? "Chỉnh sửa kỳ thi &amp; đáp án" : "Tạo kỳ thi mới"}</h2>
        <button class="btn btn-sm" id="modal-close-btn">Đóng</button>
      </div>
      <div class="modal-body">
        <div class="form-grid">
          <div class="field span-2">
            <label for="ex-name">Tên kỳ thi / bài kiểm tra</label>
            <input class="input" id="ex-name" value="${esc(ex.name)}" placeholder="VD: Kiểm tra Học kỳ I — Vật lí 11" />
          </div>
          <div class="field">
            <label for="ex-subject">Môn học</label>
            <select class="select" id="ex-subject">
              ${SUBJECT_OPTIONS.map((s) => `<option value="${esc(s)}" ${ex.subject === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
            </select>
          </div>
          <div class="field">
            <label for="ex-grade">Khối / Lớp</label>
            <input class="input" id="ex-grade" value="${esc(ex.grade_class)}" placeholder="VD: Khối 12 / 11A1" />
          </div>
          <div class="field">
            <label for="ex-school">Tên trường (in trên đầu phiếu)</label>
            <input class="input" id="ex-school" value="${esc(ex.school_name)}" />
          </div>
          <div class="field">
            <label for="ex-mode">Chế độ mẫu giấy thi</label>
            <select class="select" id="ex-mode">
              <option value="standard_sheet" ${isStd ? "selected" : ""}>Phiếu chuẩn A4 2 mặt (OMR offline + AI Tự luận)</option>
              <option value="printed_exam" ${!isStd ? "selected" : ""}>Đề / Giấy thi in sẵn của giáo viên (AI Vision toàn phần)</option>
            </select>
          </div>
        </div>

        ${
          isStd
            ? `
            <div class="section-divider">1. Cấu trúc Phần Trắc nghiệm (Mặt 1 — OMR chuẩn Bộ GD 2025)</div>
            <div class="form-grid-3">
              <div class="field">
                <label for="cfg-mcq-cnt">Phần I: Số câu ABCD (0–40)</label>
                <input class="input" type="number" min="0" max="40" id="cfg-mcq-cnt" value="${cfg.mcq_count ?? 12}" />
              </div>
              <div class="field">
                <label for="cfg-mcq-pts">Điểm mỗi câu Phần I</label>
                <input class="input" type="number" step="0.05" min="0" id="cfg-mcq-pts" value="${cfg.mcq_points_each ?? 0.25}" />
              </div>
              <div class="field">
                <label for="cfg-tf-cnt">Phần II: Số câu Đúng/Sai (0–8)</label>
                <input class="input" type="number" min="0" max="8" id="cfg-tf-cnt" value="${cfg.tf_count ?? 2}" />
              </div>
              <div class="field">
                <label for="cfg-short-cnt">Phần III: Số câu Trả lời ngắn (0–6)</label>
                <input class="input" type="number" min="0" max="6" id="cfg-short-cnt" value="${cfg.short_count ?? 2}" />
              </div>
              <div class="field">
                <label for="cfg-short-pts">Điểm mỗi câu Phần III</label>
                <input class="input" type="number" step="0.05" min="0" id="cfg-short-pts" value="${cfg.short_points_each ?? 0.5}" />
              </div>
              <div class="field">
                <label for="cfg-tf-scoring">Thang điểm Đ/S (1,2,3,4 ý đúng)</label>
                <input class="input mono" id="cfg-tf-scoring" value="${(cfg.tf_scoring || [0.1, 0.25, 0.5, 1.0]).join(", ")}" />
              </div>
            </div>

            <div class="section-divider">2. Bộ đáp án theo Mã đề thi</div>
            <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center;">
              <span style="font-size:12.5px; color:var(--ink-secondary); font-weight:600;">Mã đề đang sửa:</span>
              <select class="select" id="active-key-code" style="width:130px;">
                ${Object.keys(ex.answer_keys).map((k) => `<option value="${esc(k)}" ${k === activeCode ? "selected" : ""}>Mã đề ${esc(k)}</option>`).join("")}
              </select>
              <button class="btn btn-sm" type="button" id="btn-add-key-code">+ Thêm mã đề</button>
              ${Object.keys(ex.answer_keys).length > 1 ? `<button class="btn btn-danger btn-sm" type="button" id="btn-del-key-code">Xóa mã này</button>` : ""}
            </div>
            <div class="form-grid">
              <div class="field span-2">
                <label for="key-mcq-str">Đáp án Phần I (nhập liền chuỗi A/B/C/D, VD: ABCDABCD...)</label>
                <input class="input mono" id="key-mcq-str" value="${esc(mcqStr.replace(/-/g, ""))}" placeholder="VD: ABCDACBDABCA" />
                <span class="field-hint">Tự động gán lần lượt cho Câu 1 đến Câu ${cfg.mcq_count || 0}. Có thể dán trực tiếp từ Excel/Word.</span>
              </div>
              <div class="field">
                <label for="key-tf-lines">Đáp án Phần II — Đúng/Sai (mỗi dòng 1 câu, VD: 1: ĐSĐS)</label>
                <textarea class="textarea mono" id="key-tf-lines" rows="4">${esc(tfLines)}</textarea>
              </div>
              <div class="field">
                <label for="key-short-lines">Đáp án Phần III — Trả lời ngắn (mỗi dòng 1 câu, VD: 1: 12,5)</label>
                <textarea class="textarea mono" id="key-short-lines" rows="4">${esc(shortLines)}</textarea>
              </div>
            </div>

            <div class="section-divider">3. Phần Tự luận (Mặt 2 — AI Vision chấm theo barem)</div>
            <div id="essay-questions-list" style="display:flex; flex-direction:column; gap:10px;">
              ${(cfg.essay_questions || [])
                .map(
                  (q, idx) => `
                  <div class="essay-item-card" data-essay-idx="${idx}">
                    <div style="display:flex; gap:10px; align-items:center;">
                      <input class="input" style="max-width:130px;" data-ef="title" value="${esc(q.title || `Câu ${idx + 1}`)}" placeholder="Câu 1" />
                      <input class="input" style="max-width:120px;" type="number" step="0.25" min="0" data-ef="max_score" value="${q.max_score ?? 2.0}" placeholder="Điểm" />
                      <input class="input" data-ef="prompt" value="${esc(q.prompt || "")}" placeholder="Tóm tắt yêu cầu câu hỏi (in trên tiêu đề khung tự luận Mặt 2)" />
                      <button class="btn btn-danger btn-sm" type="button" data-remove-essay="${idx}">Xóa</button>
                    </div>
                    <div class="form-grid">
                      <div class="field">
                        <label>Đáp án chuẩn</label>
                        <textarea class="textarea" data-ef="expected_answer" rows="2" placeholder="Lời giải / đáp số chuẩn...">${esc(q.expected_answer || "")}</textarea>
                      </div>
                      <div class="field">
                        <label>Barem chia điểm chi tiết</label>
                        <textarea class="textarea" data-ef="rubric" rows="2" placeholder="VD: Ý 1 (+0.5đ), Ý 2 (+1.0đ), Kết luận (+0.5đ)...">${esc(q.rubric || "")}</textarea>
                      </div>
                    </div>
                  </div>
                `
                )
                .join("")}
            </div>
            <div>
              <button class="btn btn-sm" type="button" id="btn-add-essay">+ Thêm câu tự luận</button>
            </div>
          `
            : `
            <div class="section-divider">Cấu hình chế độ Đề / Giấy thi in sẵn của giáo viên</div>
            <div class="form-grid">
              <div class="field">
                <label for="ex-pages-per-paper">Số trang scan mỗi thí sinh (1 tờ 2 mặt = 2 trang)</label>
                <input class="input" type="number" min="1" max="12" id="ex-pages-per-paper" value="${ex.pages_per_paper || 2}" />
              </div>
              <div class="field span-2">
                <label for="printed-rubric">Đáp án &amp; hướng dẫn chấm tổng quát</label>
                <textarea class="textarea" id="printed-rubric" rows="3" placeholder="Dán hướng dẫn chấm chung của đề thi...">${esc(cfg.printed_exam_rubric || "")}</textarea>
              </div>
            </div>
            <div id="printed-q-list" style="display:flex; flex-direction:column; gap:8px;">
              ${(cfg.printed_exam_questions || [])
                .map(
                  (q, idx) => `
                  <div class="essay-item-card" data-pq-idx="${idx}">
                    <div style="display:flex; gap:8px; align-items:center;">
                      <input class="input" style="max-width:110px;" data-pf="code" value="${esc(q.code || `Câu ${idx + 1}`)}" />
                      <select class="select" style="max-width:130px;" data-pf="type">
                        <option value="mcq" ${q.type === "mcq" ? "selected" : ""}>Trắc nghiệm</option>
                        <option value="essay" ${q.type !== "mcq" ? "selected" : ""}>Tự luận</option>
                      </select>
                      <input class="input" style="max-width:100px;" type="number" step="0.25" data-pf="max_score" value="${q.max_score ?? 1.0}" />
                      <input class="input" data-pf="expected_answer" value="${esc(q.expected_answer || "")}" placeholder="Đáp án" />
                      <button class="btn btn-danger btn-sm" type="button" data-remove-pq="${idx}">Xóa</button>
                    </div>
                    <input class="input" data-pf="rubric" value="${esc(q.rubric || "")}" placeholder="Barem / thang điểm chi tiết cho câu này" />
                  </div>
                `
                )
                .join("")}
            </div>
            <div>
              <button class="btn btn-sm" type="button" id="btn-add-pq">+ Thêm câu hỏi</button>
            </div>
          `
        }
      </div>
      <div class="modal-footer">
        <button class="btn" id="modal-cancel-btn">Hủy</button>
        <button class="btn btn-primary" id="modal-save-exam">${isEdit ? "Lưu thay đổi" : "Tạo kỳ thi"}</button>
      </div>
    `);

    const syncFormToObj = () => {
      const panel = document.getElementById("modal-panel");
      ex.name = panel.querySelector("#ex-name")?.value.trim() || "";
      ex.subject = panel.querySelector("#ex-subject")?.value || "Toán học";
      ex.grade_class = panel.querySelector("#ex-grade")?.value.trim() || "";
      ex.school_name = panel.querySelector("#ex-school")?.value.trim() || "";
      ex.mode = panel.querySelector("#ex-mode")?.value || "standard_sheet";

      if (ex.mode === "standard_sheet") {
        ex.pages_per_paper = 2;
        ex.config.mcq_count = Number(panel.querySelector("#cfg-mcq-cnt")?.value || 0);
        ex.config.mcq_points_each = Number(panel.querySelector("#cfg-mcq-pts")?.value || 0.25);
        ex.config.tf_count = Number(panel.querySelector("#cfg-tf-cnt")?.value || 0);
        ex.config.short_count = Number(panel.querySelector("#cfg-short-cnt")?.value || 0);
        ex.config.short_points_each = Number(panel.querySelector("#cfg-short-pts")?.value || 0.5);
        const tfRaw = (panel.querySelector("#cfg-tf-scoring")?.value || "0.1,0.25,0.5,1.0")
          .split(",")
          .map((x) => Number(x.trim()))
          .filter((x) => !Number.isNaN(x));
        if (tfRaw.length === 4) ex.config.tf_scoring = tfRaw;

        // Parse active answer key
        const mcqClean = (panel.querySelector("#key-mcq-str")?.value || "")
          .toUpperCase()
          .replace(/[^ABCD]/g, "");
        const mcqMap = {};
        for (let i = 0; i < mcqClean.length && i < 40; i++) {
          mcqMap[String(i + 1)] = mcqClean[i];
        }

        const tfMap = {};
        (panel.querySelector("#key-tf-lines")?.value || "").split("\n").forEach((line, idx) => {
          const t = line.trim();
          if (!t) return;
          const m = t.match(/^(\d+)\s*[:.\-]\s*(.+)$/);
          const qn = m ? m[1] : String(idx + 1);
          const chars = (m ? m[2] : t).toUpperCase().replace(/[^ĐDS]/g, "");
          if (chars) {
            tfMap[qn] = {};
            ["a", "b", "c", "d"].forEach((s, si) => {
              if (chars[si]) tfMap[qn][s] = chars[si] === "D" ? "Đ" : chars[si];
            });
          }
        });

        const shortMap = {};
        (panel.querySelector("#key-short-lines")?.value || "").split("\n").forEach((line, idx) => {
          const t = line.trim();
          if (!t) return;
          const m = t.match(/^(\d+)\s*[:.\-]\s*(.+)$/);
          const qn = m ? m[1] : String(idx + 1);
          const val = (m ? m[2] : t).trim();
          if (val) shortMap[qn] = val;
        });

        ex.answer_keys[activeCode] = { mcq: mcqMap, tf: tfMap, short: shortMap };

        // Parse essay questions
        const essays = [];
        panel.querySelectorAll("[data-essay-idx]").forEach((card, i) => {
          essays.push({
            number: i + 1,
            title: card.querySelector('[data-ef="title"]').value.trim() || `Câu ${i + 1}`,
            max_score: Number(card.querySelector('[data-ef="max_score"]').value || 1.0),
            prompt: card.querySelector('[data-ef="prompt"]').value.trim(),
            expected_answer: card.querySelector('[data-ef="expected_answer"]').value.trim(),
            rubric: card.querySelector('[data-ef="rubric"]').value.trim(),
          });
        });
        ex.config.essay_questions = essays;
      } else {
        ex.pages_per_paper = Number(panel.querySelector("#ex-pages-per-paper")?.value || 2);
        ex.config.printed_exam_rubric = panel.querySelector("#printed-rubric")?.value.trim() || "";
        const pqs = [];
        panel.querySelectorAll("[data-pq-idx]").forEach((card, i) => {
          pqs.push({
            code: card.querySelector('[data-pf="code"]').value.trim() || `Câu ${i + 1}`,
            type: card.querySelector('[data-pf="type"]').value || "essay",
            max_score: Number(card.querySelector('[data-pf="max_score"]').value || 1.0),
            expected_answer: card.querySelector('[data-pf="expected_answer"]').value.trim(),
            rubric: card.querySelector('[data-pf="rubric"]').value.trim(),
          });
        });
        ex.config.printed_exam_questions = pqs;
      }
    };

    const panel = document.getElementById("modal-panel");
    panel.querySelector("#modal-close-btn")?.addEventListener("click", () => app.closeModal());
    panel.querySelector("#modal-cancel-btn")?.addEventListener("click", () => app.closeModal());

    panel.querySelector("#ex-mode")?.addEventListener("change", () => {
      syncFormToObj();
      renderModal();
    });

    panel.querySelector("#active-key-code")?.addEventListener("change", (ev) => {
      syncFormToObj();
      activeCode = ev.target.value;
      renderModal();
    });

    panel.querySelector("#btn-add-key-code")?.addEventListener("click", () => {
      syncFormToObj();
      const newCode = prompt("Nhập mã đề mới (3 chữ số, VD: 102, 103):");
      if (!newCode) return;
      const clean = newCode.trim();
      if (!clean) return;
      ex.answer_keys[clean] = { mcq: {}, tf: {}, short: {} };
      activeCode = clean;
      renderModal();
    });

    panel.querySelector("#btn-del-key-code")?.addEventListener("click", () => {
      syncFormToObj();
      delete ex.answer_keys[activeCode];
      activeCode = Object.keys(ex.answer_keys)[0] || "101";
      renderModal();
    });

    panel.querySelector("#btn-add-essay")?.addEventListener("click", () => {
      syncFormToObj();
      const nextNum = (ex.config.essay_questions || []).length + 1;
      ex.config.essay_questions.push({
        number: nextNum,
        title: `Câu ${nextNum}`,
        max_score: 1.5,
        prompt: "",
        expected_answer: "",
        rubric: "",
      });
      renderModal();
    });

    panel.querySelectorAll("[data-remove-essay]").forEach((btn) => {
      btn.addEventListener("click", () => {
        syncFormToObj();
        ex.config.essay_questions.splice(Number(btn.dataset.removeEssay), 1);
        renderModal();
      });
    });

    panel.querySelector("#btn-add-pq")?.addEventListener("click", () => {
      syncFormToObj();
      const nextNum = (ex.config.printed_exam_questions || []).length + 1;
      ex.config.printed_exam_questions.push({
        code: `Câu ${nextNum}`,
        type: "essay",
        max_score: 1.0,
        expected_answer: "",
        rubric: "",
      });
      renderModal();
    });

    panel.querySelectorAll("[data-remove-pq]").forEach((btn) => {
      btn.addEventListener("click", () => {
        syncFormToObj();
        ex.config.printed_exam_questions.splice(Number(btn.dataset.removePq), 1);
        renderModal();
      });
    });

    panel.querySelector("#modal-save-exam")?.addEventListener("click", async () => {
      syncFormToObj();
      if (!ex.name) {
        toast("Vui lòng nhập tên kỳ thi", "err");
        return;
      }
      try {
        if (isEdit) {
          await api.updateExam(ex.id, ex);
          toast("Đã cập nhật kỳ thi", "ok");
        } else {
          const created = await api.createExam(ex);
          app.state.selectedExamId = created.id;
          toast("Đã tạo kỳ thi mới — sẵn sàng in phiếu 2 mặt!", "ok");
        }
        app.closeModal();
        app.renderCurrentView();
      } catch (err) {
        toast(err.message, "err");
      }
    });
  };

  renderModal();
}
