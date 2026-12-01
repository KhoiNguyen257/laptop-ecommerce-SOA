import { apiFetch, escapeHtml, formatVND, showToast } from "./api.js";

const DEFAULT_IMG = "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=600&q=80";

async function loadProductsBasic() {
  const grid = document.getElementById("store-product-grid");
  const countEl = document.getElementById("store-product-count");
  const alertEl = document.getElementById("store-permission-alert");

  alertEl.classList.add("hidden");
  grid.innerHTML = `<p class="col-span-full text-sm text-slate-400">Đang gọi GET /api/v1/products...</p>`;

  try {
    const res = await apiFetch("/api/v1/products");
    const items = Array.isArray(res.data) ? res.data : res.data?.items || [];
    countEl.textContent = `${items.length} sản phẩm`;

    if (items.length === 0) {
      grid.innerHTML = `<div class="col-span-full bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-500">Chưa có laptop nào trong MongoDB. Hãy dùng tài khoản Catalog_Manager thêm sản phẩm hoặc chạy seed dữ liệu.</div>`;
      return;
    }

    grid.innerHTML = items
      .map(
        (p) => `
        <div class="bg-white rounded-2xl border border-slate-200 p-4 flex flex-col justify-between hover:shadow-md transition">
          <div>
            <img src="${escapeHtml(p.image_url || DEFAULT_IMG)}" alt="${escapeHtml(p.name)}" class="w-full h-40 object-contain mb-3 rounded-lg bg-slate-50 p-2" />
            <p class="text-xs text-slate-400 mb-1">${escapeHtml(p.brand)} • ${escapeHtml(p.sku)}</p>
            <h3 class="font-semibold text-sm text-slate-900 line-clamp-2 mb-2">${escapeHtml(p.name)}</h3>
          </div>
          <div>
            <p class="text-base font-bold text-rose-600">${formatVND(p.price)}</p>
            <p class="text-xs text-slate-500 mt-1">Còn khả dụng: <b>${p.available_stock ?? (p.total_stock - (p.reserved_stock || 0))}</b> máy</p>
          </div>
        </div>`
      )
      .join("");
  } catch (err) {
    countEl.textContent = "Không thể tải sản phẩm";
    grid.innerHTML = "";
    alertEl.classList.remove("hidden");
    alertEl.innerHTML = `<b>HTTP ${err.status} (${escapeHtml(err.errorCode)}):</b> ${escapeHtml(err.message)}`;
    showToast(`HTTP ${err.status}: ${err.message}`, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadProductsBasic();
  document.getElementById("btn-reload-store")?.addEventListener("click", loadProductsBasic);
  window.addEventListener("soa:auth-change", loadProductsBasic);
  window.addEventListener("soa:view-change", (e) => {
    if (e.detail?.view === "store") loadProductsBasic();
  });
});