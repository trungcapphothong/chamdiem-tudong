/**
 * Main SPA controller for Chấm Thi 2 Mặt.
 */

import { api, toast } from "./api.js";
import { renderExamsView } from "./views/exams.js";
import { renderScanView } from "./views/scan.js";
import { renderGradingView } from "./views/grading.js";
import { renderReviewView } from "./views/review.js";
import { renderSettingsView } from "./views/settings.js";

const app = {
  state: {
    currentView: "exams",
    exams: [],
    submissions: [],
    selectedExamId: null,
    reviewSubmissionId: null,
    gradeFilter: "all",
    gradeSearch: "",
    settings: null,
  },

  async init() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.navigate(btn.dataset.view);
      });
    });

    const backdrop = document.getElementById("modal-backdrop");
    backdrop?.addEventListener("click", (ev) => {
      if (ev.target === backdrop) this.closeModal();
    });

    await this.refreshStatusSidebar();
    await this.renderCurrentView();

    // Gently keep sidebar watcher status fresh every 12s
    setInterval(() => this.refreshStatusSidebar(), 12000);
  },

  navigate(viewName) {
    this.state.currentView = viewName;
    document.querySelectorAll(".nav-item").forEach((btn) => {
      const target = viewName === "review" ? "grading" : viewName;
      btn.classList.toggle("active", btn.dataset.view === target);
    });
    this.renderCurrentView();
  },

  openReview(subId) {
    this.state.reviewSubmissionId = subId;
    this.navigate("review");
  },

  async renderCurrentView() {
    const container = document.getElementById("view-container");
    if (!container) return;
    try {
      switch (this.state.currentView) {
        case "exams":
          await renderExamsView(container, this);
          break;
        case "scan":
          await renderScanView(container, this);
          break;
        case "grading":
          await renderGradingView(container, this);
          break;
        case "review":
          await renderReviewView(container, this);
          break;
        case "settings":
          await renderSettingsView(container, this);
          break;
        default:
          await renderExamsView(container, this);
      }
    } catch (err) {
      toast(err.message || "Không thể tải dữ liệu", "err");
      container.innerHTML = `<div class="surface empty-state"><h3>Đã xảy ra lỗi</h3><p>${err.message}</p></div>`;
    }
  },

  openModal(html) {
    const backdrop = document.getElementById("modal-backdrop");
    const panel = document.getElementById("modal-panel");
    panel.innerHTML = html;
    backdrop.classList.remove("hidden");
  },

  closeModal() {
    document.getElementById("modal-backdrop")?.classList.add("hidden");
  },

  updateNavBadges() {
    const reviewTotal = (this.state.exams || []).reduce(
      (sum, e) => sum + Number(e.needs_review_count || 0),
      0
    );
    const badge = document.getElementById("nav-review-badge");
    if (!badge) return;
    if (reviewTotal > 0) {
      badge.textContent = String(reviewTotal);
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  },

  async refreshStatusSidebar() {
    try {
      const [settings, watcher] = await Promise.all([
        api.getSettings(),
        api.watcherStatus(),
      ]);
      this.state.settings = settings;

      const dot = document.getElementById("watcher-dot");
      const label = document.getElementById("watcher-label");
      const lanUrl = document.getElementById("lan-url-display");
      const aiStatus = document.getElementById("ai-status-display");

      if (dot && label) {
        dot.className = `dot ${watcher.auto_watch_enabled ? "dot-ok" : "dot-muted"}`;
        label.textContent = watcher.auto_watch_enabled
          ? `Scan-to-Folder: Đang nghe (${watcher.processed_count})`
          : "Scan-to-Folder: Tạm dừng";
      }
      if (lanUrl) lanUrl.textContent = settings.lan_url || window.location.origin;
      if (aiStatus) {
        aiStatus.textContent = settings.gemini_api_key_set
          ? `AI Tự luận: ${settings.gemini_model}`
          : "AI Tự luận: Chế độ thủ công (chưa có Key)";
      }
    } catch {
      // ignore transient poll errors
    }
  },
};

document.addEventListener("DOMContentLoaded", () => {
  app.init();
});
