/**
 * View: Scan & Chấm bài (Duplex Photocopier Scan-to-Folder Hub + PDF Upload + Live Demo).
 */

import { api, esc, formatDateTime, toast } from "../api.js";

export async function renderScanView(container, app) {
  const [{ exams }, watcherInfo, { batches }] = await Promise.all([
    api.listExams(),
    api.watcherStatus(),
    api.listBatches(),
  ]);
  app.state.exams = exams;
  if (!app.state.selectedExamId && exams.length) {
    app.state.selectedExamId = exams[0].id;
  }
  const selectedExam = exams.find((e) => e.id === app.state.selectedExamId) || exams[0];

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Scan 2 mặt &amp; Chấm bài tự động</h1>
        <p class="page-subtitle">Nhận file PDF scan tự động 2 mặt từ máy photocopy qua thư mục mạng LAN (Scan-to-Folder) hoặc tải trực tiếp từ máy tính.</p>
      </div>
      <div class="header-actions">
        ${
          selectedExam
            ? `<button class="btn" id="btn-run-demo">Chạy thử bản scan 2 mặt mẫu (3 HS)</button>`
            : ""
        }
      </div>
    </div>

    <div class="two-col">
      <!-- Left: Manual Upload + Active Exam -->
      <section class="surface">
        <div class="surface-header">
          <h2>1. Tải file PDF / ảnh scan 2 mặt lên chấm ngay</h2>
        </div>
        <div class="surface-pad" style="display:flex; flex-direction:column; gap:16px;">
          <div class="field">
            <label for="scan-exam-select">Chọn kỳ thi để chấm</label>
            <select class="select" id="scan-exam-select">
              ${exams
                .map(
                  (e) =>
                    `<option value="${esc(e.id)}" ${selectedExam && e.id === selectedExam.id ? "selected" : ""}>${esc(e.name)} (${esc(e.subject)} · ${e.mode === "printed_exam" ? "Đề in sẵn" : "Phiếu chuẩn"})</option>`
                )
                .join("")}
            </select>
          </div>

          <div class="dropzone" id="upload-dropzone" tabindex="0">
            <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="var(--accent)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
              <polyline points="17 8 12 3 7 8"/>
              <line x1="12" y1="3" x2="12" y2="15"/>
            </svg>
            <div class="dropzone-title">Kéo thả file PDF nhiều trang từ máy photocopy vào đây</div>
            <div class="dropzone-hint">Hỗ trợ PDF scan 2 mặt (hàng chục/trăm thí sinh trong 1 file), PNG, JPG, TIFF · Tự động xoay chiều &amp; tách từng thí sinh bằng mã QR</div>
            <input type="file" id="scan-file-input" class="hidden" multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" />
          </div>

          <div id="upload-progress" class="hidden" style="background:var(--accent-soft); padding:12px 14px; border-radius:var(--radius-md); color:var(--accent); font-weight:600;">
            Đang tách trang 2 mặt, căn góc OMR và chấm bài... Vui lòng chờ giây lát.
          </div>
        </div>
      </section>

      <!-- Right: Live Scan-to-Folder Photocopier Monitor -->
      <section class="surface">
        <div class="surface-header">
          <h2>2. Nhận tự động từ máy photocopy (LAN)</h2>
          <span class="tag ${watcherInfo.auto_watch_enabled ? "tag-ok" : "tag-warn"}">
            ${watcherInfo.auto_watch_enabled ? "Đang lắng nghe" : "Đang tạm dừng"}
          </span>
        </div>
        <div class="surface-pad" style="display:flex; flex-direction:column; gap:14px;">
          <div class="field">
            <label>Thư mục Scan-to-Folder (chia sẻ SMB/FTP cho máy photo)</label>
            <div class="input mono" style="background:var(--bg-muted); font-size:12px; word-break:break-all;">${esc(watcherInfo.inbox_dir)}</div>
          </div>

          <div class="field">
            <label for="watch-exam-select">Kỳ thi mặc định khi file không có mã QR</label>
            <select class="select" id="watch-exam-select">
              <option value="">— Tự nhận diện theo mã QR trên phiếu —</option>
              ${exams
                .map(
                  (e) =>
                    `<option value="${esc(e.id)}" ${watcherInfo.active_watch_exam_id === e.id ? "selected" : ""}>${esc(e.name)}</option>`
                )
                .join("")}
            </select>
            <span class="field-hint">Với Phiếu chuẩn 2 mặt có QR, hệ thống tự định tuyến đúng kỳ thi ngay cả khi thầy quét trộn nhiều môn.</span>
          </div>

          <div style="background:var(--bg-muted); border:1px solid var(--border); border-radius:var(--radius-md); padding:11px 13px; font-size:12.5px;">
            <div><strong>Trạng thái gần nhất:</strong> ${esc(watcherInfo.last_event)}</div>
            <div style="color:var(--ink-muted); margin-top:3px;">
              File đang chờ trong thư mục: <strong>${watcherInfo.pending_files.length}</strong> · Đã tự chấm: <strong>${watcherInfo.processed_count}</strong> lượt
            </div>
          </div>

          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm" id="btn-scan-folder-now">Quét thư mục ngay</button>
            <button class="btn btn-sm" id="btn-toggle-watch">
              ${watcherInfo.auto_watch_enabled ? "Tạm dừng tự động" : "Bật lắng nghe tự động"}
            </button>
          </div>
        </div>
      </section>
    </div>

    <!-- Batch History -->
    <section class="surface" style="margin-top:20px;">
      <div class="surface-header">
        <h2>Lịch sử các lô bài đã scan &amp; chấm</h2>
        <button class="btn btn-sm" id="btn-refresh-batches">Làm mới</button>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>File scan</th>
              <th>Kỳ thi</th>
              <th>Nguồn</th>
              <th class="num-cell">Số trang</th>
              <th class="num-cell">Số bài</th>
              <th>Trạng thái</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${
              batches.length === 0
                ? `<tr><td colspan="8" style="text-align:center; color:var(--ink-muted); padding:28px;">Chưa có lô scan nào. Hãy tải file PDF 2 mặt hoặc bấm "Chạy thử bản scan 2 mặt mẫu" ở góc phải trên.</td></tr>`
                : batches
                    .map((b) => {
                      const ex = exams.find((e) => e.id === b.exam_id);
                      const srcMap = {
                        upload: "Tải lên Web",
                        scan_folder: "Máy photocopy LAN",
                        demo: "Bản scan mẫu",
                      };
                      const stTag =
                        b.status === "completed"
                          ? `<span class="tag tag-ok">Hoàn tất</span>`
                          : b.status === "failed"
                            ? `<span class="tag tag-danger" title="${esc(b.error_message)}">Lỗi</span>`
                            : `<span class="tag tag-warn">Đang xử lý...</span>`;
                      return `
                        <tr>
                          <td>${formatDateTime(b.created_at)}</td>
                          <td class="mono" style="font-size:12px;">${esc(b.filename)}</td>
                          <td>${esc(ex ? ex.name : b.exam_id)}</td>
                          <td><span class="tag">${srcMap[b.source] || b.source}</span></td>
                          <td class="num-cell">${b.total_pages}</td>
                          <td class="num-cell">${b.processed_papers}/${b.total_papers}</td>
                          <td>${stTag}</td>
                          <td>
                            <button class="btn btn-sm" data-open-grades="${esc(b.exam_id)}">Xem điểm</button>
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

  const examSelect = container.querySelector("#scan-exam-select");
  examSelect?.addEventListener("change", () => {
    app.state.selectedExamId = examSelect.value;
  });

  const handleFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    const examId = examSelect?.value;
    if (!examId) {
      toast("Vui lòng tạo hoặc chọn kỳ thi trước", "err");
      return;
    }
    if (!files.length) return;

    const prog = container.querySelector("#upload-progress");
    prog.classList.remove("hidden");
    try {
      const res = await api.uploadScans(examId, files);
      toast(`Chấm xong ${res.submissions.length} bài thi từ ${files.length} file!`, "ok");
      app.state.selectedExamId = examId;
      app.navigate("grading");
    } catch (err) {
      toast(err.message, "err");
      prog.classList.add("hidden");
    }
  };

  const dropzone = container.querySelector("#upload-dropzone");
  const fileInput = container.querySelector("#scan-file-input");

  dropzone?.addEventListener("click", () => fileInput.click());
  fileInput?.addEventListener("change", () => handleFiles(fileInput.files));
  dropzone?.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("drag-over");
  });
  dropzone?.addEventListener("dragleave", () => dropzone.classList.remove("drag-over"));
  dropzone?.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("drag-over");
    handleFiles(e.dataTransfer.files);
  });

  container.querySelector("#btn-run-demo")?.addEventListener("click", async (ev) => {
    const examId = examSelect?.value;
    if (!examId) return;
    const btn = ev.currentTarget;
    btn.disabled = true;
    btn.textContent = "Đang tạo PDF 2 mặt & chấm thử...";
    try {
      const res = await api.runDemoScan(examId);
      toast(`Đã tạo & chấm xong ${res.submissions.length} bài mẫu (gồm bài nghiêng & lật ngược 180°)!`, "ok");
      app.state.selectedExamId = examId;
      app.navigate("grading");
    } catch (err) {
      toast(err.message, "err");
      btn.disabled = false;
      btn.textContent = "Chạy thử bản scan 2 mặt mẫu (3 HS)";
    }
  });

  container.querySelector("#watch-exam-select")?.addEventListener("change", async (ev) => {
    try {
      await api.updateSettings({ active_watch_exam_id: ev.target.value });
      toast("Đã cập nhật kỳ thi mặc định cho Scan-to-Folder", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  });

  container.querySelector("#btn-scan-folder-now")?.addEventListener("click", async () => {
    try {
      const res = await api.triggerWatcherNow();
      toast(res.last_event || "Đã quét thư mục Scan-to-Folder", "ok");
      app.renderCurrentView();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  container.querySelector("#btn-toggle-watch")?.addEventListener("click", async () => {
    try {
      await api.updateSettings({ auto_watch_enabled: !watcherInfo.auto_watch_enabled });
      app.refreshStatusSidebar();
      app.renderCurrentView();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  container.querySelector("#btn-refresh-batches")?.addEventListener("click", () => {
    app.renderCurrentView();
  });

  container.querySelectorAll("[data-open-grades]").forEach((btn) => {
    btn.addEventListener("click", () => {
      app.state.selectedExamId = btn.dataset.openGrades;
      app.navigate("grading");
    });
  });
}
