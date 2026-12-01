export const API_BASE = "http://localhost:8000";

const AUTH_STORAGE_KEY = "laptop_soa_auth";

export function getAuth() {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveAuth(authData) {
  localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(authData));
}

export function clearAuth() {
  localStorage.removeItem(AUTH_STORAGE_KEY);
}

/**
 * Kiểm tra quyền thuần toán học: perm_product % requiredPrime === 0
 * Dùng BigInt để chống tràn số nguyên 53-bit của JS khi hệ thống mở rộng.
 */
export function hasPrime(requiredPrime) {
  const auth = getAuth();
  const perm = auth?.user?.perm_product;
  if (!perm) return false;
  try {
    return BigInt(perm) % BigInt(requiredPrime) === 0n;
  } catch {
    return false;
  }
}

export function formatVND(amount) {
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
  }).format(Number(amount || 0));
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const colors = {
    success: "bg-emerald-600 text-white",
    error: "bg-rose-600 text-white",
    warning: "bg-amber-500 text-white",
    info: "bg-slate-800 text-white",
  };

  const toast = document.createElement("div");
  toast.className = `px-4 py-3 rounded-xl shadow-lg text-sm font-medium max-w-md transition-all ${colors[type] || colors.info}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.classList.add("opacity-0");
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

export async function apiFetch(path, options = {}) {
  const auth = getAuth();
  const headers = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(options.headers || {}),
  };

  if (auth?.access_token) {
    headers["Authorization"] = `Bearer ${auth.access_token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const payload = await res.json().catch(() => ({}));

  if (!res.ok) {
    const err = new Error(payload.message || `HTTP ${res.status}`);
    err.status = res.status;
    err.errorCode = payload.error_code || "HTTP_ERROR";
    err.details = payload.details || null;
    throw err;
  }

  return payload;
}

export function switchView(viewName) {
  document.querySelectorAll("[data-view]").forEach((section) => {
    section.classList.toggle("hidden", section.dataset.view !== viewName);
  });

  document.querySelectorAll("[data-nav]").forEach((btn) => {
    const isActive = btn.dataset.nav === viewName;
    btn.classList.toggle("bg-blue-50", isActive);
    btn.classList.toggle("text-blue-600", isActive);
    btn.classList.toggle("font-semibold", isActive);
    btn.classList.toggle("text-slate-600", !isActive);
  });

  // Phát sự kiện để store_inventory.js (Tuấn) và pay_delivery.js (Khang) tự nạp dữ liệu
  window.dispatchEvent(new CustomEvent("soa:view-change", { detail: { view: viewName } }));
}