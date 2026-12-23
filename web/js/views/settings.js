/**
 * View: Cài đặt & Kết nối máy photocopy (Gemini AI, OMR Sensitivity, Scan-to-Folder SMB Guide).
 */

import { api, esc, toast } from "../api.js";

export async function renderSettingsView(container, app) {
  const s = await api.getSettings();
  app.state.settings = s;

  container.innerHTML = `
    <div class="page-header">
      <div>
        <h1>Cài đặt &amp; Hướng dẫn máy photocopy</h1>
        <p class="page-subtitle">Cấu hình khóa AI Gemini để chấm tự luận, độ nhạy OMR và thiết lập Scan 2 mặt tự động qua mạng LAN trường học.</p>
      </div>
    </div>

    <div class="two-col">
      <!-- Left: Form -->
      <section class="surface">
        <div class="surface-header">
          <h2>Cấu hình hệ thống</h2>
        </div>
        <div class="surface-pad" style="display:flex; flex-direction:column; gap:16px;">
          <div class="field">
            <label for="set-school">Tên trường mặc định (in trên đầu phiếu A4)</label>
            <input class="input" id="set-school" value="${esc(s.school_name_default)}" />
          </div>

          <div class="section-divider">AI Vision chấm Tự luận &amp; Đề in sẵn (Gemini)</div>
          <div class="field">
            <label for="set-gemini-key">
              Gemini API Key
              ${
                s.gemini_api_key_set
                  ? `<span class="tag tag-ok" style="margin-left:6px;">Đã lưu: ${esc(s.gemini_api_key_masked)}</span>`
                  : `<span class="tag tag-warn" style="margin-left:6px;">Chưa nhập (chỉ chạy OMR offline)</span>`
              }
            </label>
            <input class="input mono" type="password" id="set-gemini-key" placeholder="${s.gemini_api_key_set ? "Để trống để giữ khóa cũ, hoặc dán khóa mới..." : "Dán AIza... từ Google AI Studio"}" />
            <span class="field-hint">Khóa được lưu cục bộ trong SQLite trên máy chủ trường học. Có thể lấy miễn phí/trả phí tại aistudio.google.com.</span>
          </div>

          <div class="form-grid">
            <div class="field">
              <label for="set-gemini-model">Mô hình Gemini Vision</label>
              <select class="select" id="set-gemini-model">
                ${["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]
                  .map((m) => `<option value="${m}" ${s.gemini_model === m ? "selected" : ""}>${m}</option>`)
                  .join("")}
              </select>
            </div>
            <div class="field">
              <label for="set-omr-thresh">Ngưỡng đậm tô OMR (${s.omr_fill_threshold})</label>
              <input class="input" type="number" step="0.02" min="0.20" max="0.65" id="set-omr-thresh" value="${s.omr_fill_threshold}" />
              <span class="field-hint">Mặc định 0.34. Giảm xuống 0.28 nếu HS tô bút chì nhạt.</span>
            </div>
          </div>

          <div class="section-divider">Kết nối mạng LAN &amp; Thư mục Scan-to-Folder</div>
          <div class="field">
            <label for="set-inbox">Đường dẫn thư mục nhận file scan từ máy photocopy</label>
            <input class="input mono" id="set-inbox" value="${esc(s.scan_inbox_dir)}" />
          </div>
          <div class="field">
            <label>Địa chỉ truy cập trong mạng LAN trường học</label>
            <div class="input mono" style="background:var(--bg-muted);">${esc(s.lan_url)}</div>
            <span class="field-hint">Giáo viên trong cùng Wi-Fi/LAN trường học mở địa chỉ này trên trình duyệt để xem điểm &amp; duyệt bài.</span>
          </div>

          <div style="display:flex; gap:8px; justify-content:flex-end;">
            ${s.gemini_api_key_set ? `<button class="btn btn-danger btn-sm" id="btn-clear-key">Xóa API Key</button>` : ""}
            <button class="btn btn-primary" id="btn-save-settings">Lưu cấu hình</button>
          </div>
        </div>
      </section>

      <!-- Right: Photocopier Setup Guide -->
      <section class="surface">
        <div class="surface-header">
          <h2>Hướng dẫn cài máy photocopy Scan 2 mặt</h2>
        </div>
        <div class="surface-pad" style="display:flex; flex-direction:column; gap:14px;">
          <p style="margin:0; font-size:13px; color:var(--ink-secondary);">
            Áp dụng cho mọi máy photocopy có khay nạp giấy tự động 2 mặt (<strong>ARDF / SPDF</strong>) của <strong>Ricoh, Toshiba, Canon, Konica Minolta, Xerox</strong>:
          </p>
          <div class="guide-steps">
            <div class="guide-step">
              <div class="guide-num">BƯỚC 01</div>
              <h4>Chia sẻ thư mục Scan</h4>
              <p>Chia sẻ (Share SMB) thư mục <code class="mono">scan_inbox</code> trên máy tính phòng khảo thí với quyền Đọc/Ghi cho máy photocopy.</p>
            </div>
            <div class="guide-step">
              <div class="guide-num">BƯỚC 02</div>
              <h4>Thông số Scan tối ưu</h4>
              <p>Chọn <strong>2-Sided (Duplex)</strong> · Định dạng <strong>Multi-page PDF</strong> · Độ phân giải <strong>200 DPI</strong> · Chế độ <strong>Grayscale</strong> (xám).</p>
            </div>
            <div class="guide-step">
              <div class="guide-num">BƯỚC 03</div>
              <h4>Tắt xóa trang trắng (nếu có)</h4>
              <p>Với chế độ Đề in sẵn, giữ nguyên 2 mặt đều nhau. Với Phiếu chuẩn có QR, hệ thống tự nhận diện Mặt 1/Mặt 2 và tự xoay ngược 180°.</p>
            </div>
            <div class="guide-step">
              <div class="guide-num">BƯỚC 04</div>
              <h4>Đặt cả xấp &amp; bấm Start</h4>
              <p>Đặt 40–100 bài thi vào khay nạp tự động, chọn nút tắt "ChamThi" trên màn hình máy photo. Hệ thống sẽ tự chấm sau 3 giây!</p>
            </div>
          </div>
        </div>
      </section>
    </div>
  `;

  container.querySelector("#btn-save-settings")?.addEventListener("click", async () => {
    const payload = {
      school_name_default: container.querySelector("#set-school").value.trim(),
      gemini_model: container.querySelector("#set-gemini-model").value,
      omr_fill_threshold: Number(container.querySelector("#set-omr-thresh").value || 0.34),
      scan_inbox_dir: container.querySelector("#set-inbox").value.trim(),
    };
    const keyVal = container.querySelector("#set-gemini-key").value.trim();
    if (keyVal) payload.gemini_api_key = keyVal;

    try {
      const updated = await api.updateSettings(payload);
      app.state.settings = updated;
      app.refreshStatusSidebar();
      toast("Đã lưu cấu hình hệ thống", "ok");
      app.renderCurrentView();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  container.querySelector("#btn-clear-key")?.addEventListener("click", async () => {
    if (!confirm("Xóa Gemini API Key khỏi hệ thống?")) return;
    try {
      await api.updateSettings({ gemini_api_key: "__CLEAR__" });
      toast("Đã xóa Gemini API Key", "ok");
      app.refreshStatusSidebar();
      app.renderCurrentView();
    } catch (err) {
      toast(err.message, "err");
    }
  });
}
