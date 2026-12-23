/**
 * REST API client wrapper for Chấm Thi 2 Mặt.
 */

async function request(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let message = `Lỗi HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data.detail) message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore json parse failure
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  // Exams
  listExams: () => request("/api/exams"),
  getExam: (id) => request(`/api/exams/${encodeURIComponent(id)}`),
  createExam: (payload) =>
    request("/api/exams", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateExam: (id, payload) =>
    request(`/api/exams/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteExam: (id) =>
    request(`/api/exams/${encodeURIComponent(id)}`, { method: "DELETE" }),
  importStudentsCsv: (examId, file) => {
    const fd = new FormData();
    fd.append("file", file);
    return request(`/api/exams/${encodeURIComponent(examId)}/students/import`, {
      method: "POST",
      body: fd,
    });
  },

  // Batches & Photocopier Scan-to-Folder
  listBatches: (examId) =>
    request(examId ? `/api/batches?exam_id=${encodeURIComponent(examId)}` : "/api/batches"),
  uploadScans: (examId, files) => {
    const fd = new FormData();
    fd.append("exam_id", examId);
    for (const f of files) fd.append("files", f);
    return request("/api/batches/upload", { method: "POST", body: fd });
  },
  runDemoScan: (examId) =>
    request(`/api/batches/demo/${encodeURIComponent(examId)}`, { method: "POST" }),
  watcherStatus: () => request("/api/batches/watcher/status"),
  triggerWatcherNow: () => request("/api/batches/watcher/scan-now", { method: "POST" }),

  // Submissions & Review
  listSubmissions: (examId, status) => {
    const params = new URLSearchParams();
    if (examId) params.set("exam_id", examId);
    if (status && status !== "all") params.set("status", status);
    const qs = params.toString();
    return request(qs ? `/api/submissions?${qs}` : "/api/submissions");
  },
  getSubmission: (id) => request(`/api/submissions/${encodeURIComponent(id)}`),
  updateSubmission: (id, payload) =>
    request(`/api/submissions/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  regradeAi: (id) =>
    request(`/api/submissions/${encodeURIComponent(id)}/regrade-ai`, { method: "POST" }),
  deleteSubmission: (id) =>
    request(`/api/submissions/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // Settings
  getSettings: () => request("/api/settings"),
  updateSettings: (payload) =>
    request("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};

export function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function toast(message, type = "info") {
  const stack = document.getElementById("toast-stack");
  if (!stack) return;
  const el = document.createElement("div");
  el.className = `toast ${type === "ok" ? "toast-ok" : type === "err" ? "toast-err" : ""}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

export function formatScore(val) {
  const n = Number(val ?? 0);
  return Number.isFinite(n) ? n.toFixed(2).replace(/\.00$/, "").replace(/(\.\d)0$/, "$1") : "0";
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}
