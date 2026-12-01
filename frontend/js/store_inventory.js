import {
  apiFetch,
  escapeHtml,
  formatVND,
  getAuth,
  hasPrime,
  showToast,
  switchView,
} from "./api.js";

const FALLBACK_LAPTOP_SVG =
  "data:image/svg+xml;charset=UTF-8," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" fill="none">
      <rect width="320" height="200" rx="16" fill="#F1F5F9"/>
      <rect x="64" y="34" width="192" height="114" rx="10" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="4"/>
      <rect x="78" y="48" width="164" height="86" rx="4" fill="#E2E8F0"/>
      <path d="M44 152H276L264 168H56L44 152Z" fill="#94A3B8"/>
      <rect x="138" y="156" width="44" height="5" rx="2.5" fill="#E2E8F0"/>
      <text x="160" y="96" text-anchor="middle" fill="#64748B" font-family="Arial, sans-serif" font-size="13" font-weight="600">LaptopSOA</text>
    </svg>`
  );

const POPULAR_DISTRICTS = [
  { label: "Quận 7, TP.HCM (1449 / 20701)", districtId: 1449, wardCode: "20701" },
  { label: "Quận 1, TP.HCM (1442 / 20101)", districtId: 1442, wardCode: "20101" },
  { label: "Quận 3, TP.HCM (1444 / 20301)", districtId: 1444, wardCode: "20301" },
  { label: "Quận 5, TP.HCM (1447 / 20501)", districtId: 1447, wardCode: "20501" },
  { label: "Quận 10, TP.HCM (1452 / 21001)", districtId: 1452, wardCode: "21001" },
  { label: "Quận Bình Thạnh, TP.HCM (1458 / 21801)", districtId: 1458, wardCode: "21801" },
  { label: "TP. Thủ Đức, TP.HCM (1462 / 21601)", districtId: 1462, wardCode: "21601" },
];

const KNOWN_BRANDS = ["Lenovo", "Asus", "Dell", "HP", "MSI", "Acer", "Apple"];

const state = {
  currentView: "store",
  filters: {
    keyword: "",
    brand: "",
    minPrice: "",
    maxPrice: "",
  },
  storeProducts: [],
  productById: new Map(),
  myOrders: [],
  inventoryProducts: [],
  inventoryFilter: {
    status: "all",
    search: "",
  },
  inventoryFormMode: null, // null | "create" | "edit"
  editingProductId: null,
  activeDetailProduct: null,
  storeFetchSeq: 0,
  checkoutDraft: {
    receiver_name: "",
    receiver_phone: "",
    address: "",
    to_district_id: "1449",
    to_ward_code: "20701",
  },
};

/* ============================================================================
 * HELPERS CHUNG
 * ========================================================================== */

function safeImageUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return FALLBACK_LAPTOP_SVG;
  const trimmed = rawUrl.trim();
  if (
    trimmed.startsWith("https://") ||
    trimmed.startsWith("http://") ||
    trimmed.startsWith("/") ||
    trimmed.startsWith("data:image/")
  ) {
    return trimmed;
  }
  return FALLBACK_LAPTOP_SVG;
}

function getAvailableStock(product) {
  if (typeof product?.available_stock === "number") {
    return product.available_stock;
  }
  const total = Number(product?.total_stock || 0);
  const reserved = Number(product?.reserved_stock || 0);
  return Math.max(0, total - reserved);
}

function formatWeight(weightGram) {
  const grams = Number(weightGram);
  if (!Number.isFinite(grams) || grams <= 0) return "Chưa rõ";
  const kg = (grams / 1000).toFixed(2).replace(/\.?0+$/, "");
  return `${kg} kg (${grams.toLocaleString("vi-VN")} g)`;
}

function formatDateTime(isoString) {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return String(isoString);
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function getCartStorageKey() {
  const auth = getAuth();
  const userId = auth?.user?.id || "guest";
  return `laptop_soa_cart_${userId}`;
}

function loadCart() {
  try {
    const raw = localStorage.getItem(getCartStorageKey());
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveCart(items) {
  try {
    localStorage.setItem(getCartStorageKey(), JSON.stringify(items));
  } catch {
    // Ignore storage quota errors
  }
  syncCartCount(items);
}

function syncCartCount(items = null) {
  const countEl = document.getElementById("cart-count");
  if (!countEl) return;
  const cart = Array.isArray(items) ? items : loadCart();
  const totalQty = cart.reduce((sum, it) => sum + Number(it.quantity || 0), 0);
  countEl.textContent = String(totalQty);
}

function syncCartWithLatestProducts(products) {
  if (!Array.isArray(products) || products.length === 0) return;
  const cart = loadCart();
  if (cart.length === 0) return;

  const lookup = new Map(products.map((p) => [p.id, p]));
  let changed = false;

  const updated = cart.map((item) => {
    const fresh = lookup.get(item.product_id);
    if (!fresh) return item;
    const avail = getAvailableStock(fresh);
    const nextQty = avail > 0 ? Math.min(item.quantity, avail) : item.quantity;
    if (
      item.price !== fresh.price ||
      item.available_stock !== avail ||
      item.name !== fresh.name ||
      item.image_url !== fresh.image_url ||
      item.quantity !== nextQty
    ) {
      changed = true;
      return {
        ...item,
        name: fresh.name,
        brand: fresh.brand,
        sku: fresh.sku,
        price: fresh.price,
        image_url: fresh.image_url,
        available_stock: avail,
        quantity: nextQty,
      };
    }
    return item;
  });

  if (changed) {
    saveCart(updated);
  }
}

function addItemToCart(product, quantity) {
  if (!hasPrime(7)) {
    showToast("Tài khoản hiện tại không có quyền đặt hàng (Prime 7).", "warning");
    return false;
  }

  const available = getAvailableStock(product);
  if (available <= 0) {
    showToast("Sản phẩm đã hết hàng khả dụng.", "warning");
    return false;
  }

  const qtyToAdd = Math.max(1, Math.floor(Number(quantity) || 1));
  const cart = loadCart();
  const existing = cart.find((it) => it.product_id === product.id);

  if (existing) {
    const newQty = existing.quantity + qtyToAdd;
    if (newQty > available) {
      existing.quantity = available;
      existing.available_stock = available;
      saveCart(cart);
      showToast(
        `Đã đạt giới hạn tồn kho khả dụng (${available} máy) cho ${product.name}.`,
        "warning"
      );
      return true;
    }
    existing.quantity = newQty;
    existing.available_stock = available;
    existing.price = product.price;
    existing.image_url = product.image_url;
  } else {
    cart.push({
      product_id: product.id,
      sku: product.sku,
      name: product.name,
      brand: product.brand,
      price: product.price,
      image_url: product.image_url || null,
      available_stock: available,
      quantity: Math.min(qtyToAdd, available),
    });
  }

  saveCart(cart);
  showToast(`Đã thêm "${product.name}" vào giỏ hàng.`, "success");
  return true;
}

function getOrderStatusMeta(orderStatus) {
  const map = {
    PENDING_PAYMENT: {
      label: "Chờ thanh toán",
      classes: "bg-amber-50 text-amber-700 border-amber-200",
    },
    PAID: {
      label: "Đã thanh toán",
      classes: "bg-blue-50 text-blue-700 border-blue-200",
    },
    PACKING: {
      label: "Đang đóng gói",
      classes: "bg-indigo-50 text-indigo-700 border-indigo-200",
    },
    SHIPPING: {
      label: "Đang giao hàng",
      classes: "bg-purple-50 text-purple-700 border-purple-200",
    },
    DELIVERED: {
      label: "Đã giao hàng",
      classes: "bg-emerald-50 text-emerald-700 border-emerald-200",
    },
    CANCELLED: {
      label: "Đã hủy",
      classes: "bg-rose-50 text-rose-700 border-rose-200",
    },
  };
  return (
    map[orderStatus] || {
      label: orderStatus || "Không rõ",
      classes: "bg-slate-100 text-slate-700 border-slate-200",
    }
  );
}

/* ============================================================================
 * 1. TRANG CỬA HÀNG LAPTOP (#store-product-grid, bộ lọc, 403 Prime 2, Modal)
 * ========================================================================== */

function syncBrandFilterUI() {
  const activeBrand = state.filters.brand.toLowerCase();

  document.querySelectorAll("#quick-brand-pills .brand-pill").forEach((btn) => {
    const val = (btn.dataset.brand || "").toLowerCase();
    const isActive = val === activeBrand;
    btn.className = isActive
      ? "brand-pill px-4 py-1.5 rounded-full text-sm border border-blue-600 bg-blue-50 text-blue-700 font-medium transition"
      : "brand-pill px-4 py-1.5 rounded-full text-sm border border-slate-200 bg-white text-slate-700 hover:border-blue-400 transition";
  });

  document.querySelectorAll("#sidebar-brand-filters .sidebar-brand").forEach((btn) => {
    const val = (btn.dataset.brand || "").toLowerCase();
    const isActive = activeBrand !== "" && val === activeBrand;
    btn.className = isActive
      ? "sidebar-brand px-3 py-1.5 rounded-full border border-blue-600 bg-blue-50 text-blue-700 font-semibold transition"
      : "sidebar-brand px-3 py-1.5 rounded-full border border-slate-200 bg-white text-slate-700 hover:border-blue-500 transition";
  });
}

function resetStoreFilters() {
  state.filters.keyword = "";
  state.filters.brand = "";
  state.filters.minPrice = "";
  state.filters.maxPrice = "";

  const searchInput = document.getElementById("global-search-input");
  if (searchInput) searchInput.value = "";

  const defaultPriceRadio = document.querySelector(
    '#price-filter-list input[name="price_range"][value=""]'
  );
  if (defaultPriceRadio) defaultPriceRadio.checked = true;

  syncBrandFilterUI();
  loadStoreProducts();
}

function buildProductsQueryString() {
  const params = new URLSearchParams();
  if (state.filters.keyword) params.set("keyword", state.filters.keyword);
  if (state.filters.brand) params.set("brand", state.filters.brand);
  if (state.filters.minPrice !== "") params.set("min_price", state.filters.minPrice);
  if (state.filters.maxPrice !== "") params.set("max_price", state.filters.maxPrice);
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

function buildFilterSummaryText() {
  const parts = [];
  if (state.filters.brand) parts.push(`Hãng: ${state.filters.brand}`);
  if (state.filters.keyword) parts.push(`Từ khóa: "${state.filters.keyword}"`);
  if (state.filters.minPrice !== "" || state.filters.maxPrice !== "") {
    if (state.filters.minPrice && state.filters.maxPrice) {
      parts.push(
        `Giá: ${formatVND(state.filters.minPrice)} - ${formatVND(state.filters.maxPrice)}`
      );
    } else if (state.filters.minPrice) {
      parts.push(`Giá từ ${formatVND(state.filters.minPrice)}`);
    } else if (state.filters.maxPrice) {
      parts.push(`Giá dưới ${formatVND(state.filters.maxPrice)}`);
    }
  }
  return parts.length > 0 ? ` • ${parts.join(" | ")}` : "";
}

async function loadStoreProducts() {
  const grid = document.getElementById("store-product-grid");
  const countEl = document.getElementById("store-product-count");
  const alertEl = document.getElementById("store-permission-alert");
  if (!grid || !countEl || !alertEl) return;

  const seq = ++state.storeFetchSeq;

  alertEl.classList.add("hidden");
  alertEl.innerHTML = "";
  countEl.textContent = "Đang tải sản phẩm...";
  grid.innerHTML = `
    <div class="col-span-full bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-400">
      Đang tải danh sách laptop từ Product Service...
    </div>
  `;

  try {
    const queryString = buildProductsQueryString();
    const res = await apiFetch(`/api/v1/products${queryString}`);
    if (seq !== state.storeFetchSeq) return;
    const items = Array.isArray(res.data) ? res.data : res.data?.items || [];

    state.storeProducts = items;
    items.forEach((p) => state.productById.set(p.id, p));
    syncCartWithLatestProducts(items);

    countEl.textContent = `${items.length} sản phẩm${buildFilterSummaryText()}`;
    renderStoreGrid(items);
  } catch (err) {
    if (seq !== state.storeFetchSeq) return;
    state.storeProducts = [];
    grid.innerHTML = "";
    alertEl.classList.remove("hidden");

    if (err.status === 403) {
      const auth = getAuth();
      const email = auth?.user?.email || "Tài khoản hiện tại";
      const permProduct = auth?.user?.perm_product ?? "N/A";
      countEl.textContent = "Truy cập cửa hàng bị chặn (HTTP 403)";
      alertEl.innerHTML = `
        <div class="flex flex-col gap-2">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-md bg-rose-600 text-white text-xs font-bold">HTTP 403</span>
            <h3 class="font-bold text-sm text-rose-800">Không có quyền xem danh mục Cửa hàng (Yêu cầu Prime 2)</h3>
          </div>
          <p class="text-sm text-rose-700">${escapeHtml(err.message)}</p>
          <p class="text-xs text-rose-600 font-mono">
            Tài khoản: ${escapeHtml(email)} • perm_product = ${escapeHtml(permProduct)} • Mã lỗi: ${escapeHtml(err.errorCode || "FORBIDDEN")}
          </p>
          <p class="text-xs text-slate-600 bg-white/80 rounded-xl p-3 border border-rose-100 mt-1">
            Theo cơ chế phân quyền Số nguyên tố O(1), tài khoản quản trị IAM không mang thừa số <b>Prime 2</b> nên bị API Gateway chặn truy cập cửa hàng.
            Hãy đăng xuất về khách vãng lai hoặc đăng nhập bằng tài khoản có Prime 2 (Khách hàng / Quản lý kho) để xem laptop.
          </p>
        </div>
      `;
    } else {
      countEl.textContent = "Không thể tải sản phẩm";
      alertEl.innerHTML = `
        <p class="font-semibold text-sm">Lỗi tải danh sách laptop (HTTP ${escapeHtml(err.status || "ERR")} — ${escapeHtml(err.errorCode || "NETWORK_ERROR")})</p>
        <p class="text-xs mt-1">${escapeHtml(err.message || "Không thể kết nối tới API Gateway")}</p>
      `;
    }

    showToast(`HTTP ${err.status || "ERR"}: ${err.message}`, "error");
  }
}

function renderStoreGrid(items) {
  const grid = document.getElementById("store-product-grid");
  if (!grid) return;

  if (!items || items.length === 0) {
    const hasFilter = Boolean(
      state.filters.keyword ||
        state.filters.brand ||
        state.filters.minPrice !== "" ||
        state.filters.maxPrice !== ""
    );
    grid.innerHTML = `
      <div class="col-span-full bg-white rounded-2xl border border-slate-200 p-10 text-center space-y-3">
        <p class="text-base font-semibold text-slate-800">Không tìm thấy laptop phù hợp</p>
        <p class="text-sm text-slate-500">
          ${
            hasFilter
              ? "Thử thay đổi từ khóa, thương hiệu hoặc khoảng giá đang lọc."
              : "Chưa có sản phẩm laptop nào đang mở bán trong cơ sở dữ liệu."
          }
        </p>
        ${
          hasFilter
            ? `<button type="button" id="btn-empty-reset-filters" class="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700">Xóa toàn bộ bộ lọc</button>`
            : ""
        }
      </div>
    `;
    document
      .getElementById("btn-empty-reset-filters")
      ?.addEventListener("click", resetStoreFilters);
    return;
  }

  grid.innerHTML = items
    .map((p) => {
      const available = getAvailableStock(p);
      const specs = p.specs || {};
      const stockBadge =
        available > 0
          ? `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">Còn ${available} máy</span>`
          : `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">Hết hàng</span>`;

      const specChips = [specs.cpu, specs.ram, specs.gpu]
        .filter(Boolean)
        .map(
          (val) =>
            `<span class="inline-block px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 text-[11px] truncate max-w-full" title="${escapeHtml(val)}">${escapeHtml(val)}</span>`
        )
        .join("");

      return `
        <article
          data-open-detail="${escapeHtml(p.id)}"
          class="group bg-white rounded-2xl border border-slate-200 p-4 flex flex-col justify-between hover:shadow-lg hover:border-blue-300 transition cursor-pointer"
        >
          <div>
            <div class="relative bg-slate-50 rounded-xl p-3 mb-3 overflow-hidden">
              <div class="flex items-center justify-between gap-1 mb-2">
                <span class="px-2 py-0.5 rounded-md bg-white border border-slate-200 text-[11px] font-semibold text-slate-700">
                  ${escapeHtml(p.brand)}
                </span>
                ${stockBadge}
              </div>
              <img
                data-fallback-img="1"
                src="${escapeHtml(safeImageUrl(p.image_url))}"
                alt="${escapeHtml(p.name)}"
                class="w-full h-36 object-contain transition-transform duration-200 group-hover:scale-105"
                loading="lazy"
              />
            </div>

            <p class="text-[11px] font-mono text-slate-400 mb-1 truncate">${escapeHtml(p.sku)}</p>
            <h3 class="font-semibold text-sm text-slate-900 line-clamp-2 min-h-[2.5rem] mb-2 group-hover:text-blue-600 transition">
              ${escapeHtml(p.name)}
            </h3>

            <div class="flex flex-wrap gap-1 mb-3">
              ${specChips || `<span class="text-[11px] text-slate-400">Xem chi tiết cấu hình</span>`}
            </div>
          </div>

          <div class="pt-3 border-t border-slate-100">
            <p class="text-base font-bold text-rose-600">${formatVND(p.price)}</p>
            <div class="flex items-center justify-between mt-1.5 text-xs">
              <span class="${available > 0 ? "text-slate-500" : "text-rose-600 font-medium"}">
                ${available > 0 ? `Khả dụng: <b>${available}</b> máy` : "Tạm hết hàng"}
              </span>
              <span class="text-blue-600 font-medium group-hover:underline">Chi tiết &rarr;</span>
            </div>
          </div>
        </article>
      `;
    })
    .join("");

  grid.querySelectorAll("[data-open-detail]").forEach((card) => {
    card.addEventListener("click", () => {
      openProductDetailModal(card.dataset.openDetail);
    });
  });
}

function closeProductDetailModal() {
  const modal = document.getElementById("product-detail-modal");
  if (!modal) return;
  modal.classList.add("hidden");
  modal.innerHTML = "";
  state.activeDetailProduct = null;
}

async function openProductDetailModal(productId) {
  const modal = document.getElementById("product-detail-modal");
  if (!modal || !productId) return;

  modal.classList.remove("hidden");
  const cached = state.productById.get(productId);
  if (cached) {
    renderProductDetailModalContent(cached, true);
  } else {
    modal.innerHTML = `
      <div class="bg-white rounded-2xl max-w-3xl w-full p-8 text-center text-sm text-slate-500 shadow-xl">
        Đang tải chi tiết sản phẩm...
      </div>
    `;
  }

  try {
    const res = await apiFetch(`/api/v1/products/${encodeURIComponent(productId)}`);
    const product = res.data;
    if (product && product.id) {
      state.productById.set(product.id, product);
      state.activeDetailProduct = product;
      renderProductDetailModalContent(product, false);
    }
  } catch (err) {
    if (!cached) {
      closeProductDetailModal();
      showToast(`Không tải được chi tiết sản phẩm (${err.status}): ${err.message}`, "error");
    }
  }
}

function renderProductDetailModalContent(product, isRefreshing = false) {
  const modal = document.getElementById("product-detail-modal");
  if (!modal) return;

  const available = getAvailableStock(product);
  const specs = product.specs || {};
  const canBuy = hasPrime(7);
  const auth = getAuth();
  const inCartItem = loadCart().find((it) => it.product_id === product.id);
  const qtyInCart = inCartItem ? Number(inCartItem.quantity || 0) : 0;

  const standardSpecRows = [
    ["CPU", specs.cpu || "—"],
    ["RAM", specs.ram || "—"],
    ["Ổ cứng (Storage)", specs.storage || "—"],
    ["Card đồ họa (GPU)", specs.gpu || "—"],
    ["Màn hình (Display)", specs.display || "—"],
    ["Trọng lượng", formatWeight(specs.weight_gram)],
  ];

  const extraSpecKeys = Object.keys(specs).filter(
    (k) => !["cpu", "ram", "storage", "gpu", "display", "weight_gram"].includes(k)
  );
  extraSpecKeys.forEach((k) => {
    if (specs[k] !== undefined && specs[k] !== null && specs[k] !== "") {
      standardSpecRows.push([k, String(specs[k])]);
    }
  });

  let buySectionHtml = "";
  if (canBuy) {
    if (available > 0) {
      buySectionHtml = `
        <div class="space-y-3 pt-4 border-t border-slate-100">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <label class="text-xs font-semibold text-slate-700">Số lượng mua</label>
            <div class="flex items-center gap-2">
              <button type="button" id="detail-qty-minus" class="w-8 h-8 rounded-lg border border-slate-200 hover:bg-slate-100 font-bold text-slate-700">-</button>
              <input
                id="detail-qty-input"
                type="number"
                min="1"
                max="${available}"
                value="1"
                class="w-16 text-center py-1 rounded-lg border border-slate-200 text-sm font-semibold focus:outline-none focus:border-blue-500"
              />
              <button type="button" id="detail-qty-plus" class="w-8 h-8 rounded-lg border border-slate-200 hover:bg-slate-100 font-bold text-slate-700">+</button>
            </div>
          </div>
          ${
            qtyInCart > 0
              ? `<p class="text-xs text-blue-600">Đang có <b>${qtyInCart}</b> máy này trong giỏ hàng của bạn.</p>`
              : ""
          }
          <div class="flex gap-2">
            <button
              type="button"
              id="btn-detail-add-cart"
              class="flex-1 py-2.5 px-4 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 transition"
            >
              Thêm vào giỏ hàng
            </button>
            <button
              type="button"
              id="btn-detail-buy-now"
              class="py-2.5 px-4 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-700 transition"
            >
              Mua ngay
            </button>
          </div>
        </div>
      `;
    } else {
      buySectionHtml = `
        <div class="pt-4 border-t border-slate-100">
          <button type="button" disabled class="w-full py-2.5 rounded-xl bg-slate-200 text-slate-500 text-sm font-semibold cursor-not-allowed">
            Sản phẩm tạm hết hàng
          </button>
        </div>
      `;
    }
  } else if (!auth?.user) {
    buySectionHtml = `
      <div class="pt-4 border-t border-slate-100">
        <div class="rounded-xl bg-amber-50 border border-amber-200 p-3.5 text-xs text-amber-800 flex flex-wrap items-center justify-between gap-2">
          <span>Vui lòng đăng nhập tài khoản Khách hàng (<b>Prime 7</b>) để thêm vào giỏ và đặt mua.</span>
          <button type="button" id="btn-detail-open-login" class="px-3 py-1.5 rounded-lg bg-slate-900 text-white font-semibold hover:bg-slate-700">
            Đăng nhập
          </button>
        </div>
      </div>
    `;
  } else {
    buySectionHtml = `
      <div class="pt-4 border-t border-slate-100">
        <div class="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-600">
          Tài khoản hiện tại không có quyền đặt mua (<b>Prime 7</b>). Chỉ tài khoản mang thừa số Prime 7 mới được thêm vào giỏ và tạo đơn hàng.
        </div>
      </div>
    `;
  }

  modal.innerHTML = `
    <div class="bg-white rounded-2xl max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl relative">
      <button
        type="button"
        id="btn-close-product-detail"
        aria-label="Đóng"
        class="absolute top-4 right-4 w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold text-lg flex items-center justify-center"
      >
        &times;
      </button>

      <div class="grid grid-cols-1 md:grid-cols-12 gap-6">
        <div class="md:col-span-5 flex flex-col gap-3">
          <div class="bg-slate-50 rounded-2xl border border-slate-100 p-4 flex items-center justify-center min-h-[220px]">
            <img
              data-fallback-img="1"
              src="${escapeHtml(safeImageUrl(product.image_url))}"
              alt="${escapeHtml(product.name)}"
              class="w-full max-h-56 object-contain"
            />
          </div>
          <div class="rounded-xl bg-blue-50 border border-blue-100 p-3 text-xs text-blue-800 space-y-1">
            <p class="font-semibold">Chính sách LaptopSOA</p>
            <p>• Miễn phí giao hàng toàn quốc (Freeship 0đ)</p>
            <p>• Tự động giữ chỗ tồn kho 2 bước an toàn</p>
          </div>
        </div>

        <div class="md:col-span-7 flex flex-col justify-between space-y-4">
          <div>
            <div class="flex flex-wrap items-center gap-2 mb-1.5">
              <span class="px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 text-xs font-semibold">
                ${escapeHtml(product.brand)}
              </span>
              <span class="text-xs font-mono text-slate-400">SKU: ${escapeHtml(product.sku)}</span>
              ${
                isRefreshing
                  ? `<span class="text-[11px] text-slate-400">(đang đồng bộ kho...)</span>`
                  : ""
              }
            </div>

            <h2 class="text-xl font-bold text-slate-900 mb-2 pr-8">${escapeHtml(product.name)}</h2>

            <div class="flex flex-wrap items-baseline gap-3 mb-3">
              <span class="text-2xl font-bold text-rose-600">${formatVND(product.price)}</span>
              <span class="text-xs font-medium ${available > 0 ? "text-emerald-700 bg-emerald-50 border-emerald-200" : "text-rose-700 bg-rose-50 border-rose-200"} px-2.5 py-0.5 rounded-full border">
                ${available > 0 ? `Còn ${available} máy khả dụng` : "Hết hàng"}
              </span>
            </div>

            <div class="bg-slate-50 rounded-xl border border-slate-200 p-3.5">
              <h3 class="text-xs font-bold uppercase tracking-wide text-slate-500 mb-2">Thông số kỹ thuật chi tiết</h3>
              <dl class="divide-y divide-slate-200/70 text-xs">
                ${standardSpecRows
                  .map(
                    ([label, val]) => `
                      <div class="py-1.5 flex items-start justify-between gap-4">
                        <dt class="text-slate-500 shrink-0">${escapeHtml(label)}</dt>
                        <dd class="text-slate-900 font-medium text-right">${escapeHtml(val)}</dd>
                      </div>
                    `
                  )
                  .join("")}
              </dl>
            </div>
          </div>

          ${buySectionHtml}
        </div>
      </div>
    </div>
  `;

  document
    .getElementById("btn-close-product-detail")
    ?.addEventListener("click", closeProductDetailModal);

  document.getElementById("btn-detail-open-login")?.addEventListener("click", () => {
    closeProductDetailModal();
    document.getElementById("btn-open-auth")?.click();
  });

  const qtyInput = document.getElementById("detail-qty-input");
  const clampQty = () => {
    if (!qtyInput) return 1;
    let val = Math.floor(Number(qtyInput.value) || 1);
    if (val < 1) val = 1;
    if (val > available) val = available;
    qtyInput.value = String(val);
    return val;
  };

  document.getElementById("detail-qty-minus")?.addEventListener("click", () => {
    if (!qtyInput) return;
    qtyInput.value = String(Math.max(1, clampQty() - 1));
  });

  document.getElementById("detail-qty-plus")?.addEventListener("click", () => {
    if (!qtyInput) return;
    qtyInput.value = String(Math.min(available, clampQty() + 1));
  });

  qtyInput?.addEventListener("change", clampQty);

  document.getElementById("btn-detail-add-cart")?.addEventListener("click", () => {
    const qty = clampQty();
    if (addItemToCart(product, qty)) {
      renderProductDetailModalContent(product, false);
    }
  });

  document.getElementById("btn-detail-buy-now")?.addEventListener("click", () => {
    const qty = clampQty();
    if (addItemToCart(product, qty)) {
      closeProductDetailModal();
      openCartModal();
    }
  });
}

/* ============================================================================
 * 2. GIỎ HÀNG & ĐẶT HÀNG FREESHIP 0Đ (#btn-open-cart, #cart-count, #cart-modal)
 * ========================================================================== */

function closeCartModal() {
  const modal = document.getElementById("cart-modal");
  if (!modal) return;
  captureCheckoutDraft();
  modal.classList.add("hidden");
  modal.innerHTML = "";
}

function captureCheckoutDraft() {
  const nameEl = document.getElementById("checkout-receiver-name");
  const phoneEl = document.getElementById("checkout-receiver-phone");
  const addrEl = document.getElementById("checkout-address");
  const distEl = document.getElementById("checkout-district-id");
  const wardEl = document.getElementById("checkout-ward-code");
  if (nameEl) state.checkoutDraft.receiver_name = nameEl.value;
  if (phoneEl) state.checkoutDraft.receiver_phone = phoneEl.value;
  if (addrEl) state.checkoutDraft.address = addrEl.value;
  if (distEl) state.checkoutDraft.to_district_id = distEl.value;
  if (wardEl) state.checkoutDraft.to_ward_code = wardEl.value;
}

function openCartModal() {
  const modal = document.getElementById("cart-modal");
  if (!modal) return;
  modal.classList.remove("hidden");
  renderCartModal();
}

function updateCartItemQuantity(productId, delta) {
  const cart = loadCart();
  const target = cart.find((it) => it.product_id === productId);
  if (!target) return;

  const latest = state.productById.get(productId);
  const maxStock = latest ? getAvailableStock(latest) : Number(target.available_stock || 99);
  const nextQty = target.quantity + delta;

  if (nextQty <= 0) {
    removeCartItem(productId);
    return;
  }

  if (nextQty > maxStock) {
    showToast(`Số lượng vượt quá tồn kho khả dụng (${maxStock} máy).`, "warning");
    target.quantity = Math.max(1, maxStock);
  } else {
    target.quantity = nextQty;
  }
  target.available_stock = maxStock;

  saveCart(cart);
  captureCheckoutDraft();
  renderCartModal();
}

function removeCartItem(productId) {
  const cart = loadCart().filter((it) => it.product_id !== productId);
  saveCart(cart);
  captureCheckoutDraft();
  renderCartModal();
}

function renderCartModal() {
  const modal = document.getElementById("cart-modal");
  if (!modal) return;

  const cart = loadCart();
  const canOrder = hasPrime(7);
  const subtotal = cart.reduce(
    (sum, it) => sum + Number(it.price || 0) * Number(it.quantity || 0),
    0
  );

  const itemsHtml =
    cart.length === 0
      ? `
        <div class="rounded-2xl border border-dashed border-slate-200 p-8 text-center space-y-3">
          <p class="text-sm font-medium text-slate-700">Giỏ hàng của bạn đang trống</p>
          <p class="text-xs text-slate-400">Hãy chọn laptop từ cửa hàng để trải nghiệm đặt hàng Freeship 0đ.</p>
          <button type="button" id="btn-cart-browse" class="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700">
            Tiếp tục xem laptop
          </button>
        </div>
      `
      : `
        <div class="space-y-3">
          ${cart
            .map((it) => {
              const latest = state.productById.get(it.product_id);
              const maxStock = latest ? getAvailableStock(latest) : Number(it.available_stock || 0);
              const lineTotal = Number(it.price || 0) * Number(it.quantity || 0);
              return `
                <div class="flex gap-3 p-3 rounded-xl border border-slate-200 bg-white">
                  <img
                    data-fallback-img="1"
                    src="${escapeHtml(safeImageUrl(it.image_url))}"
                    alt="${escapeHtml(it.name)}"
                    class="w-16 h-16 rounded-lg bg-slate-50 object-contain p-1 shrink-0"
                  />
                  <div class="flex-1 min-w-0">
                    <div class="flex items-start justify-between gap-2">
                      <div>
                        <p class="text-xs font-semibold text-slate-900 line-clamp-2">${escapeHtml(it.name)}</p>
                        <p class="text-[11px] text-slate-400 font-mono">${escapeHtml(it.brand)} • ${escapeHtml(it.sku)}</p>
                      </div>
                      <button
                        type="button"
                        data-cart-remove="${escapeHtml(it.product_id)}"
                        class="text-xs text-rose-500 hover:text-rose-700 shrink-0 font-medium"
                      >
                        Xóa
                      </button>
                    </div>

                    <div class="flex flex-wrap items-center justify-between gap-2 mt-2">
                      <div>
                        <p class="text-xs font-bold text-rose-600">${formatVND(lineTotal)}</p>
                        <p class="text-[11px] text-slate-400">${formatVND(it.price)} / máy • Khả dụng: ${maxStock}</p>
                      </div>
                      <div class="flex items-center gap-1.5">
                        <button
                          type="button"
                          data-cart-dec="${escapeHtml(it.product_id)}"
                          class="w-7 h-7 rounded-lg border border-slate-200 hover:bg-slate-100 text-xs font-bold"
                        >
                          -
                        </button>
                        <span class="w-8 text-center text-xs font-semibold">${it.quantity}</span>
                        <button
                          type="button"
                          data-cart-inc="${escapeHtml(it.product_id)}"
                          class="w-7 h-7 rounded-lg border border-slate-200 hover:bg-slate-100 text-xs font-bold"
                        >
                          +
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `;

  const districtPresetOptions = POPULAR_DISTRICTS.map(
    (d) =>
      `<option value="${d.districtId}|${d.wardCode}" ${
        String(state.checkoutDraft.to_district_id) === String(d.districtId) ? "selected" : ""
      }>${escapeHtml(d.label)}</option>`
  ).join("");

  modal.innerHTML = `
    <div class="bg-white rounded-2xl max-w-4xl w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl relative">
      <button
        type="button"
        id="btn-close-cart-modal"
        aria-label="Đóng giỏ hàng"
        class="absolute top-4 right-4 w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold text-lg flex items-center justify-center"
      >
        &times;
      </button>

      <div class="mb-5 pr-8">
        <h2 class="text-xl font-bold text-slate-900">Giỏ hàng & Đặt hàng</h2>
        <p class="text-xs text-slate-500">Chính sách Freeship 0đ • Giữ kho 2 bước ngay khi xác nhận đặt mua (Prime 7)</p>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <!-- Cột trái: Danh sách món & Tổng tiền -->
        <div class="lg:col-span-7 space-y-4">
          ${itemsHtml}

          <div class="rounded-2xl bg-slate-50 border border-slate-200 p-4 space-y-2 text-sm">
            <div class="flex items-center justify-between text-slate-600">
              <span>Tạm tính (${cart.reduce((s, it) => s + Number(it.quantity || 0), 0)} sản phẩm)</span>
              <span class="font-medium text-slate-900">${formatVND(subtotal)}</span>
            </div>
            <div class="flex items-center justify-between text-slate-600">
              <span>Phí vận chuyển</span>
              <span class="font-semibold text-emerald-600">0đ (Freeship)</span>
            </div>
            <hr class="border-slate-200" />
            <div class="flex items-center justify-between text-base font-bold">
              <span class="text-slate-900">Tổng thanh toán</span>
              <span class="text-rose-600">${formatVND(subtotal)}</span>
            </div>
          </div>
        </div>

        <!-- Cột phải: Thông tin giao hàng -->
        <div class="lg:col-span-5">
          <div class="rounded-2xl border border-slate-200 p-4 bg-white">
            <h3 class="text-sm font-bold text-slate-900 mb-3">Thông tin nhận hàng (GHN)</h3>
            <div id="cart-checkout-error" class="hidden mb-3 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700"></div>

            <form id="cart-checkout-form" class="space-y-3">
              <div>
                <label class="block text-xs font-medium text-slate-700 mb-1">Họ tên người nhận *</label>
                <input
                  id="checkout-receiver-name"
                  type="text"
                  required
                  minlength="1"
                  maxlength="150"
                  value="${escapeHtml(state.checkoutDraft.receiver_name)}"
                  placeholder="Nguyễn Văn A"
                  class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label class="block text-xs font-medium text-slate-700 mb-1">Số điện thoại * (8–20 ký tự)</label>
                <input
                  id="checkout-receiver-phone"
                  type="tel"
                  required
                  minlength="8"
                  maxlength="20"
                  value="${escapeHtml(state.checkoutDraft.receiver_phone)}"
                  placeholder="0901234567"
                  class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label class="block text-xs font-medium text-slate-700 mb-1">Địa chỉ chi tiết *</label>
                <input
                  id="checkout-address"
                  type="text"
                  required
                  minlength="3"
                  value="${escapeHtml(state.checkoutDraft.address)}"
                  placeholder="19 Nguyễn Hữu Thọ, Phường Tân Phong"
                  class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label class="block text-xs font-medium text-slate-700 mb-1">Chọn nhanh Quận/Huyện TP.HCM</label>
                <select
                  id="checkout-district-preset"
                  class="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-slate-50 focus:outline-none focus:border-blue-500"
                >
                  <option value="">-- Hoặc tự nhập mã Quận / Phường bên dưới --</option>
                  ${districtPresetOptions}
                </select>
              </div>

              <div class="grid grid-cols-2 gap-2.5">
                <div>
                  <label class="block text-xs font-medium text-slate-700 mb-1">to_district_id *</label>
                  <input
                    id="checkout-district-id"
                    type="number"
                    required
                    min="1"
                    step="1"
                    value="${escapeHtml(state.checkoutDraft.to_district_id)}"
                    placeholder="1449"
                    class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label class="block text-xs font-medium text-slate-700 mb-1">to_ward_code *</label>
                  <input
                    id="checkout-ward-code"
                    type="text"
                    required
                    minlength="1"
                    maxlength="20"
                    value="${escapeHtml(state.checkoutDraft.to_ward_code)}"
                    placeholder="20701"
                    class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>

              ${
                !canOrder
                  ? `<p class="text-xs text-rose-600 bg-rose-50 border border-rose-200 rounded-xl p-2.5">
                       Tài khoản không có quyền <b>Prime 7</b> (Đặt mua đơn hàng).
                     </p>`
                  : ""
              }

              <button
                type="submit"
                id="btn-submit-order"
                ${cart.length === 0 || !canOrder ? "disabled" : ""}
                class="w-full py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed transition"
              >
                Đặt mua • ${formatVND(subtotal)} (Freeship 0đ)
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  `;

  document.getElementById("btn-close-cart-modal")?.addEventListener("click", closeCartModal);
  document.getElementById("btn-cart-browse")?.addEventListener("click", () => {
    closeCartModal();
    switchView("store");
  });

  modal.querySelectorAll("[data-cart-dec]").forEach((btn) => {
    btn.addEventListener("click", () => updateCartItemQuantity(btn.dataset.cartDec, -1));
  });
  modal.querySelectorAll("[data-cart-inc]").forEach((btn) => {
    btn.addEventListener("click", () => updateCartItemQuantity(btn.dataset.cartInc, 1));
  });
  modal.querySelectorAll("[data-cart-remove]").forEach((btn) => {
    btn.addEventListener("click", () => removeCartItem(btn.dataset.cartRemove));
  });

  document.getElementById("checkout-district-preset")?.addEventListener("change", (e) => {
    const val = e.target.value;
    if (!val) return;
    const [distId, wardCode] = val.split("|");
    const distInput = document.getElementById("checkout-district-id");
    const wardInput = document.getElementById("checkout-ward-code");
    if (distInput && distId) distInput.value = distId;
    if (wardInput && wardCode) wardInput.value = wardCode;
    captureCheckoutDraft();
  });

  document
    .getElementById("cart-checkout-form")
    ?.addEventListener("submit", handleCreateOrderSubmit);
}

async function handleCreateOrderSubmit(e) {
  e.preventDefault();
  const errorBox = document.getElementById("cart-checkout-error");
  const submitBtn = document.getElementById("btn-submit-order");

  const showCheckoutError = (msg) => {
    if (errorBox) {
      errorBox.classList.remove("hidden");
      errorBox.textContent = msg;
    }
    showToast(msg, "error");
  };

  if (errorBox) {
    errorBox.classList.add("hidden");
    errorBox.textContent = "";
  }

  if (!hasPrime(7)) {
    showCheckoutError("Bạn không có quyền đặt hàng (yêu cầu Prime 7).");
    return;
  }

  const cart = loadCart();
  if (cart.length === 0) {
    showCheckoutError("Giỏ hàng đang trống.");
    return;
  }

  captureCheckoutDraft();

  const receiverName = state.checkoutDraft.receiver_name.trim();
  const receiverPhone = state.checkoutDraft.receiver_phone.trim();
  const address = state.checkoutDraft.address.trim();
  const toDistrictId = Number(state.checkoutDraft.to_district_id);
  const toWardCode = state.checkoutDraft.to_ward_code.trim();

  if (receiverName.length < 1) {
    showCheckoutError("Vui lòng nhập họ tên người nhận.");
    return;
  }
  if (receiverPhone.length < 8 || receiverPhone.length > 20) {
    showCheckoutError("Số điện thoại phải từ 8 đến 20 ký tự.");
    return;
  }
  if (address.length < 3) {
    showCheckoutError("Địa chỉ giao hàng phải có ít nhất 3 ký tự.");
    return;
  }
  if (!Number.isInteger(toDistrictId) || toDistrictId <= 0) {
    showCheckoutError("to_district_id phải là số nguyên dương (ví dụ: 1449).");
    return;
  }
  if (toWardCode.length < 1 || toWardCode.length > 20) {
    showCheckoutError("Vui lòng nhập mã phường/xã (to_ward_code, ví dụ: 20701).");
    return;
  }

  const payload = {
    items: cart.map((it) => ({
      product_id: it.product_id,
      quantity: Number(it.quantity),
    })),
    shipping_address: {
      receiver_name: receiverName,
      receiver_phone: receiverPhone,
      address,
      to_district_id: toDistrictId,
      to_ward_code: toWardCode,
    },
  };

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = "Đang giữ kho và tạo đơn hàng...";
  }

  try {
    const res = await apiFetch("/api/v1/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    const createdOrder = res.data;
    saveCart([]);
    closeCartModal();

    showToast(
      `Đặt đơn ${createdOrder?.order_id ? createdOrder.order_id.slice(0, 8) : ""} thành công (Freeship 0đ)!`,
      "success"
    );

    // Tải lại sản phẩm để available_stock giảm ngay lập tức và chuyển sang tab Đơn của tôi
    loadStoreProducts();
    switchView("my-orders");
  } catch (err) {
    showCheckoutError(
      `Đặt hàng thất bại (HTTP ${err.status || "ERR"} - ${err.errorCode || "ERROR"}): ${err.message}`
    );
    if (submitBtn) {
      submitBtn.disabled = false;
      const subtotal = cart.reduce(
        (sum, it) => sum + Number(it.price || 0) * Number(it.quantity || 0),
        0
      );
      submitBtn.textContent = `Đặt mua • ${formatVND(subtotal)} (Freeship 0đ)`;
    }
  }
}

/* ============================================================================
 * 3. TAB ĐƠN HÀNG CỦA TÔI (#my-orders-container, Prime 11, Events VNPay & GHN)
 * ========================================================================== */

async function loadMyOrders() {
  const container = document.getElementById("my-orders-container");
  if (!container) return;

  if (!hasPrime(11)) {
    state.myOrders = [];
    container.innerHTML = `
      <div class="rounded-2xl bg-amber-50 border border-amber-200 p-5 text-amber-800 text-sm">
        Tài khoản hiện tại không có quyền xem danh sách đơn hàng cá nhân (<b>Prime 11</b>).
      </div>
    `;
    return;
  }

  container.innerHTML = `<p class="text-sm text-slate-400">Đang tải danh sách đơn hàng của bạn...</p>`;

  try {
    const res = await apiFetch("/api/v1/orders/my-orders");
    const items = Array.isArray(res.data) ? res.data : res.data?.items || [];
    state.myOrders = items;
    renderMyOrders(items);
  } catch (err) {
    container.innerHTML = `
      <div class="rounded-2xl bg-rose-50 border border-rose-200 p-5 text-rose-700 text-sm">
        <b>HTTP ${escapeHtml(err.status || "ERR")} (${escapeHtml(err.errorCode || "ERROR")}):</b>
        ${escapeHtml(err.message)}
      </div>
    `;
    showToast(`Không tải được đơn hàng (${err.status}): ${err.message}`, "error");
  }
}

function renderMyOrders(orders) {
  const container = document.getElementById("my-orders-container");
  if (!container) return;

  if (!orders || orders.length === 0) {
    container.innerHTML = `
      <div class="rounded-2xl border border-dashed border-slate-200 p-10 text-center space-y-3">
        <p class="text-base font-semibold text-slate-800">Bạn chưa có đơn hàng nào</p>
        <p class="text-xs text-slate-500">Khám phá các mẫu laptop tại cửa hàng và đặt mua với ưu đãi Freeship 0đ.</p>
        <button type="button" id="btn-my-orders-go-store" class="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700">
          Đến Cửa hàng Laptop
        </button>
      </div>
    `;
    document
      .getElementById("btn-my-orders-go-store")
      ?.addEventListener("click", () => switchView("store"));
    return;
  }

  const canPay = hasPrime(17);
  const canTrack = hasPrime(23);

  container.innerHTML = orders
    .map((order) => {
      const statusMeta = getOrderStatusMeta(order.status);
      const addr = order.shipping_address || {};
      const items = Array.isArray(order.items) ? order.items : [];
      const isPendingPayment = order.status === "PENDING_PAYMENT";
      const showTrackBtn =
        canTrack &&
        (Boolean(order.tracking_code) ||
          order.status === "SHIPPING" ||
          order.status === "DELIVERED");

      const itemsListHtml = items
        .map((it) => {
          const specs = it.specs_snapshot || {};
          const specsSummary = [specs.cpu, specs.ram, specs.storage, specs.gpu]
            .filter(Boolean)
            .join(" • ");
          const lineTotal = Number(it.unit_price_snapshot || 0) * Number(it.quantity || 0);
          return `
            <div class="flex flex-wrap items-start justify-between gap-2 py-2.5 border-b border-slate-100 last:border-b-0">
              <div class="min-w-0 flex-1">
                <p class="text-sm font-semibold text-slate-900">${escapeHtml(it.product_name_snapshot)}</p>
                <p class="text-xs text-slate-400 font-mono">SKU: ${escapeHtml(it.sku_snapshot)}</p>
                ${
                  specsSummary
                    ? `<p class="text-xs text-slate-500 mt-0.5">${escapeHtml(specsSummary)}</p>`
                    : ""
                }
              </div>
              <div class="text-right shrink-0">
                <p class="text-sm font-bold text-slate-900">${formatVND(lineTotal)}</p>
                <p class="text-xs text-slate-500">${formatVND(it.unit_price_snapshot)} &times; ${it.quantity}</p>
              </div>
            </div>
          `;
        })
        .join("");

      return `
        <div class="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm" data-order-card="${escapeHtml(order.order_id)}">
          <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
            <div>
              <p class="text-xs text-slate-400">Mã đơn hàng</p>
              <p class="text-sm font-mono font-bold text-slate-900">${escapeHtml(order.order_id)}</p>
              <p class="text-xs text-slate-500 mt-0.5">Tạo lúc: ${escapeHtml(formatDateTime(order.created_at))}</p>
            </div>
            <span class="px-3 py-1 rounded-full text-xs font-semibold border ${statusMeta.classes}">
              ${escapeHtml(statusMeta.label)} (${escapeHtml(order.status)})
            </span>
          </div>

          <div class="divide-y divide-slate-100">
            ${itemsListHtml}
          </div>

          <div class="grid grid-cols-1 md:grid-cols-12 gap-3 bg-slate-50 rounded-xl p-3.5 text-xs">
            <div class="md:col-span-7 space-y-1 text-slate-600">
              <p class="font-semibold text-slate-800">Địa chỉ nhận hàng</p>
              <p>${escapeHtml(addr.receiver_name || "—")} • ${escapeHtml(addr.receiver_phone || "—")}</p>
              <p>${escapeHtml(addr.address || "—")}</p>
              <p class="text-[11px] font-mono text-slate-400">
                District ID: ${escapeHtml(addr.to_district_id ?? "—")} • Ward Code: ${escapeHtml(addr.to_ward_code || "—")}
              </p>
              ${
                order.tracking_code
                  ? `<p class="pt-1">
                       <span class="inline-flex items-center px-2.5 py-0.5 rounded-md bg-purple-100 text-purple-800 font-mono font-semibold">
                         Mã vận đơn GHN: ${escapeHtml(order.tracking_code)}
                       </span>
                     </p>`
                  : ""
              }
            </div>

            <div class="md:col-span-5 flex flex-col justify-center md:items-end space-y-1">
              <p class="text-slate-500">Tạm tính: <span class="font-medium text-slate-800">${formatVND(order.subtotal_amount)}</span></p>
              <p class="text-slate-500">Phí vận chuyển: <span class="font-semibold text-emerald-600">${Number(order.shipping_fee || 0) === 0 ? "0đ (Freeship)" : formatVND(order.shipping_fee)}</span></p>
              <p class="text-sm font-bold text-rose-600 pt-1">Tổng tiền: ${formatVND(order.total_amount)}</p>
            </div>
          </div>

          ${
            order.cancel_reason
              ? `<div class="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
                   <b>Lý do hủy đơn:</b> ${escapeHtml(order.cancel_reason)}
                 </div>`
              : ""
          }

          <!-- Hộp nhập lý do hủy đơn (ẩn mặc định) -->
          ${
            isPendingPayment
              ? `
                <div class="hidden rounded-xl bg-amber-50 border border-amber-200 p-3.5 space-y-2.5" data-cancel-panel="${escapeHtml(order.order_id)}">
                  <p class="text-xs font-semibold text-amber-900">Xác nhận hủy đơn hàng? Tồn kho đang giữ chỗ sẽ được hoàn trả ngay lập tức.</p>
                  <input
                    type="text"
                    maxlength="500"
                    data-cancel-reason-input="${escapeHtml(order.order_id)}"
                    placeholder="Nhập lý do hủy (tùy chọn, VD: Đổi cấu hình laptop khác)..."
                    class="w-full px-3 py-2 rounded-lg border border-amber-300 bg-white text-xs text-slate-800 focus:outline-none focus:border-rose-500"
                  />
                  <div class="flex items-center gap-2">
                    <button
                      type="button"
                      data-confirm-cancel="${escapeHtml(order.order_id)}"
                      class="px-3.5 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700"
                    >
                      Xác nhận hủy đơn
                    </button>
                    <button
                      type="button"
                      data-abort-cancel="${escapeHtml(order.order_id)}"
                      class="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-slate-600 text-xs hover:bg-slate-50"
                    >
                      Quay lại
                    </button>
                  </div>
                </div>
              `
              : ""
          }

          <div class="flex flex-wrap items-center justify-end gap-2 pt-1">
            ${
              isPendingPayment && canPay
                ? `<button
                     type="button"
                     data-pay-order="${escapeHtml(order.order_id)}"
                     class="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 transition"
                   >
                     Thanh toán VNPay
                   </button>`
                : ""
            }
            ${
              isPendingPayment
                ? `<button
                     type="button"
                     data-open-cancel="${escapeHtml(order.order_id)}"
                     class="px-4 py-2 rounded-xl border border-rose-200 bg-rose-50 text-rose-700 text-xs font-semibold hover:bg-rose-100 transition"
                   >
                     Hủy đơn
                   </button>`
                : ""
            }
            ${
              showTrackBtn
                ? `<button
                     type="button"
                     data-track-order="${escapeHtml(order.order_id)}"
                     class="px-4 py-2 rounded-xl border border-purple-200 bg-purple-50 text-purple-700 text-xs font-semibold hover:bg-purple-100 transition"
                   >
                     Tra cứu vận đơn
                   </button>`
                : ""
            }
          </div>
        </div>
      `;
    })
    .join("");

  // Gắn sự kiện liên thông VNPay (Khang)
  container.querySelectorAll("[data-pay-order]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const orderId = btn.dataset.payOrder;
      window.dispatchEvent(new CustomEvent("soa:pay-order", { detail: { orderId } }));
      showToast(`Đã kích hoạt thanh toán VNPay cho đơn ${orderId.slice(0, 8)}...`, "info");
    });
  });

  // Gắn sự kiện liên thông Tra cứu vận đơn GHN (Khang)
  container.querySelectorAll("[data-track-order]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const orderId = btn.dataset.trackOrder;
      window.dispatchEvent(new CustomEvent("soa:track-order", { detail: { orderId } }));
      showToast(`Đang mở tra cứu vận đơn cho đơn ${orderId.slice(0, 8)}...`, "info");
    });
  });

  // Gắn sự kiện mở/đóng và xác nhận hủy đơn
  container.querySelectorAll("[data-open-cancel]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const orderId = btn.dataset.openCancel;
      const panel = container.querySelector(`[data-cancel-panel="${CSS.escape(orderId)}"]`);
      panel?.classList.toggle("hidden");
    });
  });

  container.querySelectorAll("[data-abort-cancel]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const orderId = btn.dataset.abortCancel;
      const panel = container.querySelector(`[data-cancel-panel="${CSS.escape(orderId)}"]`);
      panel?.classList.add("hidden");
    });
  });

  container.querySelectorAll("[data-confirm-cancel]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const orderId = btn.dataset.confirmCancel;
      const reasonInput = container.querySelector(
        `[data-cancel-reason-input="${CSS.escape(orderId)}"]`
      );
      const cancelReason = reasonInput ? reasonInput.value.trim() : "";
      await handleCancelOrder(orderId, cancelReason, btn);
    });
  });
}

async function handleCancelOrder(orderId, cancelReason, btnEl) {
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = "Đang hủy đơn...";
  }

  try {
    const body = cancelReason ? { cancel_reason: cancelReason } : {};
    await apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}/cancel`, {
      method: "POST",
      body: JSON.stringify(body),
    });

    showToast("Đã hủy đơn hàng và hoàn trả tồn kho khả dụng!", "success");
    await Promise.all([loadMyOrders(), loadStoreProducts()]);
  } catch (err) {
    showToast(
      `Không thể hủy đơn (HTTP ${err.status || "ERR"} - ${err.errorCode || "ERROR"}): ${err.message}`,
      "error"
    );
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.textContent = "Xác nhận hủy đơn";
    }
    if (err.status === 409) {
      await loadMyOrders();
    }
  }
}

/* ============================================================================
 * 4. CỔNG QUẢN LÝ KHO CHO CATALOG_MANAGER (#inventory-container, Prime 3 & 5)
 * ========================================================================== */

async function loadInventoryPortal() {
  const container = document.getElementById("inventory-container");
  if (!container) return;

  const canManageCatalog = hasPrime(3);
  const canManageStock = hasPrime(5);

  if (!canManageCatalog && !canManageStock) {
    container.innerHTML = `
      <div class="rounded-2xl bg-amber-50 border border-amber-200 p-5 text-amber-800 text-sm">
        Tài khoản hiện tại không có quyền truy cập Cổng Quản lý Kho (yêu cầu <b>Prime 3</b> hoặc <b>Prime 5</b>).
      </div>
    `;
    return;
  }

  container.innerHTML = `<p class="text-sm text-slate-400">Đang tải dữ liệu kho từ Product Service...</p>`;

  try {
    // Tải cả sản phẩm đang bán (is_active=true) và đang ẩn (is_active=false) để quản lý toàn diện
    const [activeRes, inactiveRes] = await Promise.all([
      apiFetch("/api/v1/products?is_active=true"),
      apiFetch("/api/v1/products?is_active=false"),
    ]);

    const activeItems = Array.isArray(activeRes.data)
      ? activeRes.data
      : activeRes.data?.items || [];
    const inactiveItems = Array.isArray(inactiveRes.data)
      ? inactiveRes.data
      : inactiveRes.data?.items || [];

    const mergedMap = new Map();
    [...activeItems, ...inactiveItems].forEach((p) => {
      mergedMap.set(p.id, p);
      state.productById.set(p.id, p);
    });

    const mergedList = Array.from(mergedMap.values()).sort((a, b) => {
      const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
      const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
      return tb - ta;
    });

    state.inventoryProducts = mergedList;
    renderInventoryPortal();
  } catch (err) {
    container.innerHTML = `
      <div class="rounded-2xl bg-rose-50 border border-rose-200 p-5 text-rose-700 text-sm">
        <b>HTTP ${escapeHtml(err.status || "ERR")} (${escapeHtml(err.errorCode || "ERROR")}):</b>
        ${escapeHtml(err.message)}
      </div>
    `;
    showToast(`Lỗi tải dữ liệu kho (${err.status}): ${err.message}`, "error");
  }
}

function getFilteredInventoryProducts() {
  const keyword = state.inventoryFilter.search.trim().toLowerCase();
  const statusFilter = state.inventoryFilter.status;

  return state.inventoryProducts.filter((p) => {
    if (statusFilter === "active" && !p.is_active) return false;
    if (statusFilter === "inactive" && p.is_active) return false;
    if (!keyword) return true;
    const haystack = [
      p.name,
      p.sku,
      p.brand,
      p.specs?.cpu,
      p.specs?.gpu,
      p.specs?.ram,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return haystack.includes(keyword);
  });
}

function renderInventoryFormHtml() {
  if (!hasPrime(3) || !state.inventoryFormMode) return "";

  const isEdit = state.inventoryFormMode === "edit";
  const editing = isEdit
    ? state.inventoryProducts.find((p) => p.id === state.editingProductId)
    : null;

  if (isEdit && !editing) return "";

  const specs = editing?.specs || {};
  const brandOptions = KNOWN_BRANDS.map((b) => `<option value="${escapeHtml(b)}"></option>`).join(
    ""
  );

  return `
    <div id="inventory-product-form-panel" class="mb-6 rounded-2xl border border-blue-200 bg-blue-50/40 p-5">
      <div class="flex items-center justify-between gap-2 mb-4">
        <div>
          <h3 class="text-base font-bold text-slate-900">
            ${isEdit ? `Chỉnh sửa Laptop: ${escapeHtml(editing.name)}` : "Thêm Laptop mới vào Catalog"}
          </h3>
          <p class="text-xs text-slate-500">
            ${
              isEdit
                ? `API: PUT /api/v1/products/${escapeHtml(editing.id)} (Prime 3)`
                : "API: POST /api/v1/products (Prime 3)"
            }
          </p>
        </div>
        <button
          type="button"
          id="btn-inv-close-form"
          class="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-medium text-slate-600 hover:bg-slate-50"
        >
          Đóng biểu mẫu
        </button>
      </div>

      <div id="inventory-form-error" class="hidden mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700"></div>

      <form id="inventory-product-form" class="space-y-4">
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Mã SKU *</label>
            <input
              id="inv-sku"
              type="text"
              required
              minlength="2"
              maxlength="100"
              value="${escapeHtml(editing?.sku || "")}"
              placeholder="THINKPAD-X1-G12"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          <div class="sm:col-span-2">
            <label class="block text-xs font-medium text-slate-700 mb-1">Tên Laptop *</label>
            <input
              id="inv-name"
              type="text"
              required
              minlength="2"
              maxlength="255"
              value="${escapeHtml(editing?.name || "")}"
              placeholder="Lenovo ThinkPad X1 Carbon Gen 12"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Thương hiệu *</label>
            <input
              id="inv-brand"
              type="text"
              list="inv-brand-datalist"
              required
              minlength="1"
              maxlength="100"
              value="${escapeHtml(editing?.brand || "")}"
              placeholder="Lenovo"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
            <datalist id="inv-brand-datalist">${brandOptions}</datalist>
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Giá bán (VND) *</label>
            <input
              id="inv-price"
              type="number"
              required
              min="1"
              step="1000"
              value="${editing?.price ? escapeHtml(editing.price) : ""}"
              placeholder="34990000"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          <div class="sm:col-span-2">
            <label class="block text-xs font-medium text-slate-700 mb-1">Link ảnh (image_url)</label>
            <input
              id="inv-image-url"
              type="text"
              maxlength="1000"
              value="${escapeHtml(editing?.image_url || "")}"
              placeholder="https://images.unsplash.com/..."
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>

          <div>
            ${
              isEdit
                ? `
                  <label class="block text-xs font-medium text-slate-500 mb-1">Tồn kho hiện tại</label>
                  <div class="px-3 py-2 rounded-xl border border-slate-200 bg-slate-100 text-xs text-slate-600">
                    Tổng: <b>${editing.total_stock}</b> • Đổi ở cột Prime 5
                  </div>
                `
                : `
                  <label class="block text-xs font-medium text-slate-700 mb-1">Tồn kho ban đầu *</label>
                  <input
                    id="inv-total-stock"
                    type="number"
                    required
                    min="0"
                    step="1"
                    value="10"
                    class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
                  />
                `
            }
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">CPU *</label>
            <input
              id="inv-spec-cpu"
              type="text"
              required
              value="${escapeHtml(specs.cpu || "")}"
              placeholder="Intel Core Ultra 7 155H"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">RAM *</label>
            <input
              id="inv-spec-ram"
              type="text"
              required
              value="${escapeHtml(specs.ram || "")}"
              placeholder="16GB LPDDR5x"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Ổ cứng (Storage) *</label>
            <input
              id="inv-spec-storage"
              type="text"
              required
              value="${escapeHtml(specs.storage || "")}"
              placeholder="512GB NVMe SSD"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Card đồ họa (GPU) *</label>
            <input
              id="inv-spec-gpu"
              type="text"
              required
              value="${escapeHtml(specs.gpu || "")}"
              placeholder="Intel Arc Graphics"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Màn hình (Display) *</label>
            <input
              id="inv-spec-display"
              type="text"
              required
              value="${escapeHtml(specs.display || "")}"
              placeholder="14 inch 2.8K OLED 120Hz"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-700 mb-1">Trọng lượng (gram) *</label>
            <input
              id="inv-spec-weight"
              type="number"
              required
              min="1"
              step="1"
              value="${specs.weight_gram ? escapeHtml(specs.weight_gram) : "1400"}"
              placeholder="1400"
              class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-3 pt-2">
          <label class="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
            <input
              id="inv-is-active"
              type="checkbox"
              ${editing ? (editing.is_active ? "checked" : "") : "checked"}
              class="accent-blue-600 rounded"
            />
            <span>Hiển thị sản phẩm trên Cửa hàng (is_active)</span>
          </label>

          <div class="flex items-center gap-2">
            <button
              type="button"
              id="btn-inv-cancel-form"
              class="px-4 py-2 rounded-xl border border-slate-200 bg-white text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Hủy
            </button>
            <button
              type="submit"
              id="btn-inv-submit-form"
              class="px-5 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
            >
              ${isEdit ? "Lưu thay đổi (PUT)" : "Tạo Laptop mới (POST)"}
            </button>
          </div>
        </div>
      </form>
    </div>
  `;
}

function renderInventoryPortal() {
  const container = document.getElementById("inventory-container");
  if (!container) return;

  const canManageCatalog = hasPrime(3);
  const canManageStock = hasPrime(5);
  const filteredProducts = getFilteredInventoryProducts();

  const totalUnits = state.inventoryProducts.reduce(
    (sum, p) => sum + Number(p.total_stock || 0),
    0
  );
  const totalReserved = state.inventoryProducts.reduce(
    (sum, p) => sum + Number(p.reserved_stock || 0),
    0
  );
  const totalAvailable = state.inventoryProducts.reduce(
    (sum, p) => sum + getAvailableStock(p),
    0
  );

  const tableRowsHtml =
    filteredProducts.length === 0
      ? `
        <tr>
          <td colspan="6" class="py-8 text-center text-sm text-slate-400">
            Không có sản phẩm nào phù hợp với bộ lọc kho.
          </td>
        </tr>
      `
      : filteredProducts
          .map((p) => {
            const totalStock = Number(p.total_stock || 0);
            const reservedStock = Number(p.reserved_stock || 0);
            const availableStock = getAvailableStock(p);
            const specs = p.specs || {};

            return `
              <tr class="hover:bg-slate-50/80 align-top">
                <td class="py-3 pl-4 pr-3 min-w-[240px]">
                  <div class="flex items-start gap-3">
                    <img
                      data-fallback-img="1"
                      src="${escapeHtml(safeImageUrl(p.image_url))}"
                      alt="${escapeHtml(p.name)}"
                      class="w-12 h-12 rounded-lg bg-slate-50 border border-slate-200 object-contain p-1 shrink-0"
                    />
                    <div class="min-w-0">
                      <p class="font-semibold text-slate-900 text-sm">${escapeHtml(p.name)}</p>
                      <p class="text-xs font-mono text-slate-400">${escapeHtml(p.brand)} • ${escapeHtml(p.sku)}</p>
                      <div class="mt-1 flex items-center gap-1.5">
                        ${
                          p.is_active
                            ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">Đang bán</span>`
                            : `<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 text-slate-600 border border-slate-200">Đang ẩn</span>`
                        }
                      </div>
                    </div>
                  </div>
                </td>

                <td class="py-3 pr-3 min-w-[200px]">
                  <p class="font-bold text-rose-600 text-sm">${formatVND(p.price)}</p>
                  <p class="text-[11px] text-slate-500 mt-0.5">${escapeHtml(specs.cpu || "—")} • ${escapeHtml(specs.ram || "—")}</p>
                  <p class="text-[11px] text-slate-400">${escapeHtml(specs.storage || "—")} • ${escapeHtml(specs.gpu || "—")}</p>
                </td>

                <td class="py-3 pr-3 text-center whitespace-nowrap">
                  <span class="inline-flex items-center justify-center min-w-[2.5rem] px-2.5 py-1 rounded-lg bg-slate-100 text-slate-900 font-mono font-bold text-sm">
                    ${totalStock}
                  </span>
                </td>

                <td class="py-3 pr-3 text-center whitespace-nowrap">
                  <span class="inline-flex items-center justify-center min-w-[2.5rem] px-2.5 py-1 rounded-lg font-mono font-bold text-sm ${
                    reservedStock > 0
                      ? "bg-amber-50 text-amber-700 border border-amber-200"
                      : "bg-slate-50 text-slate-400"
                  }">
                    ${reservedStock}
                  </span>
                </td>

                <td class="py-3 pr-3 text-center whitespace-nowrap">
                  <span class="inline-flex items-center justify-center min-w-[2.5rem] px-2.5 py-1 rounded-lg font-mono font-bold text-sm ${
                    availableStock > 0
                      ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                      : "bg-rose-50 text-rose-700 border border-rose-200"
                  }">
                    ${availableStock}
                  </span>
                </td>

                <td class="py-3 pr-4 text-right whitespace-nowrap min-w-[220px]">
                  <div class="flex flex-col items-end gap-2">
                    ${
                      canManageStock
                        ? `
                          <form data-stock-form="${escapeHtml(p.id)}" class="flex items-center justify-end gap-1.5">
                            <input
                              type="number"
                              min="0"
                              step="1"
                              required
                              data-stock-input="${escapeHtml(p.id)}"
                              value="${totalStock}"
                              aria-label="Tổng kho mới cho ${escapeHtml(p.name)}"
                              class="w-20 px-2 py-1 rounded-lg border border-slate-200 text-xs font-mono text-center focus:outline-none focus:border-blue-500"
                            />
                            <button
                              type="submit"
                              class="px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
                            >
                              Cập nhật kho
                            </button>
                          </form>
                        `
                        : ""
                    }
                    ${
                      canManageCatalog
                        ? `
                          <button
                            type="button"
                            data-inv-edit="${escapeHtml(p.id)}"
                            class="px-3 py-1 rounded-lg bg-slate-100 hover:bg-blue-50 hover:text-blue-700 text-xs font-medium text-slate-700"
                          >
                            Sửa thông tin & cấu hình
                          </button>
                        `
                        : ""
                    }
                  </div>
                </td>
              </tr>
            `;
          })
          .join("");

  container.innerHTML = `
    <div class="space-y-5">
      <!-- Thẻ tổng quan kho -->
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div class="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
          <p class="text-xs text-slate-500">Tổng kho (total_stock)</p>
          <p class="text-xl font-bold font-mono text-slate-900 mt-0.5">${totalUnits} <span class="text-xs font-sans font-normal text-slate-500">máy</span></p>
        </div>
        <div class="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5">
          <p class="text-xs text-amber-700">Đang giữ chỗ (reserved_stock)</p>
          <p class="text-xl font-bold font-mono text-amber-800 mt-0.5">${totalReserved} <span class="text-xs font-sans font-normal text-amber-700">máy</span></p>
        </div>
        <div class="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5">
          <p class="text-xs text-emerald-700">Khả dụng (available_stock)</p>
          <p class="text-xl font-bold font-mono text-emerald-800 mt-0.5">${totalAvailable} <span class="text-xs font-sans font-normal text-emerald-700">máy</span></p>
        </div>
      </div>

      <!-- Thanh công cụ quyền & lọc -->
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="px-2.5 py-1 rounded-full text-xs font-semibold ${
            canManageCatalog
              ? "bg-blue-50 text-blue-700 border border-blue-200"
              : "bg-slate-100 text-slate-400"
          }">
            Prime 3: ${canManageCatalog ? "Được Tạo / Sửa Laptop" : "Không có quyền"}
          </span>
          <span class="px-2.5 py-1 rounded-full text-xs font-semibold ${
            canManageStock
              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
              : "bg-slate-100 text-slate-400"
          }">
            Prime 5: ${canManageStock ? "Được Cập nhật Tồn kho" : "Không có quyền"}
          </span>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <input
            id="inv-table-search"
            type="text"
            value="${escapeHtml(state.inventoryFilter.search)}"
            placeholder="Lọc nhanh SKU / tên / hãng..."
            class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-blue-500"
          />
          <select
            id="inv-table-status"
            class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs bg-white focus:outline-none focus:border-blue-500"
          >
            <option value="all" ${state.inventoryFilter.status === "all" ? "selected" : ""}>Tất cả (${state.inventoryProducts.length})</option>
            <option value="active" ${state.inventoryFilter.status === "active" ? "selected" : ""}>Đang bán</option>
            <option value="inactive" ${state.inventoryFilter.status === "inactive" ? "selected" : ""}>Đang ẩn</option>
          </select>
          <button
            type="button"
            id="btn-inv-reload"
            class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Làm mới
          </button>
          ${
            canManageCatalog
              ? `
                <button
                  type="button"
                  id="btn-inv-open-create"
                  class="px-3.5 py-1.5 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
                >
                  + Thêm laptop mới
                </button>
              `
              : ""
          }
        </div>
      </div>

      <!-- Hộp báo lỗi nghiệp vụ tồn kho (VD: 409 INVALID_STOCK_LEVEL) -->
      <div id="inventory-stock-error" class="hidden rounded-xl bg-rose-50 border border-rose-200 p-3.5 text-xs text-rose-700"></div>

      <!-- Form Tạo / Sửa Laptop (Prime 3) -->
      ${renderInventoryFormHtml()}

      <!-- Bảng 3 cột tồn kho: Tổng kho | Đang giữ chỗ | Khả dụng -->
      <div class="overflow-x-auto border border-slate-200 rounded-2xl">
        <table class="w-full text-left text-sm">
          <thead class="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
            <tr>
              <th class="py-3 pl-4 pr-3">Sản phẩm</th>
              <th class="py-3 pr-3">Giá & Cấu hình</th>
              <th class="py-3 pr-3 text-center">Tổng kho<br/><span class="normal-case font-mono text-[10px]">(total_stock)</span></th>
              <th class="py-3 pr-3 text-center">Đang giữ chỗ<br/><span class="normal-case font-mono text-[10px]">(reserved_stock)</span></th>
              <th class="py-3 pr-3 text-center">Khả dụng<br/><span class="normal-case font-mono text-[10px]">(available_stock)</span></th>
              <th class="py-3 pr-4 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 px-4">
            ${tableRowsHtml}
          </tbody>
        </table>
      </div>
    </div>
  `;

  // Gắn sự kiện thanh công cụ
  document.getElementById("inv-table-search")?.addEventListener("input", (e) => {
    state.inventoryFilter.search = e.target.value;
    renderInventoryPortal();
    const input = document.getElementById("inv-table-search");
    if (input) {
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    }
  });

  document.getElementById("inv-table-status")?.addEventListener("change", (e) => {
    state.inventoryFilter.status = e.target.value;
    renderInventoryPortal();
  });

  document.getElementById("btn-inv-reload")?.addEventListener("click", loadInventoryPortal);

  document.getElementById("btn-inv-open-create")?.addEventListener("click", () => {
    state.inventoryFormMode = "create";
    state.editingProductId = null;
    renderInventoryPortal();
    document
      .getElementById("inventory-product-form-panel")
      ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  document.getElementById("btn-inv-close-form")?.addEventListener("click", closeInventoryForm);
  document.getElementById("btn-inv-cancel-form")?.addEventListener("click", closeInventoryForm);

  document
    .getElementById("inventory-product-form")
    ?.addEventListener("submit", handleInventoryFormSubmit);

  container.querySelectorAll("[data-inv-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.inventoryFormMode = "edit";
      state.editingProductId = btn.dataset.invEdit;
      renderInventoryPortal();
      document
        .getElementById("inventory-product-form-panel")
        ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });

  container.querySelectorAll("[data-stock-form]").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const productId = form.dataset.stockForm;
      const input = form.querySelector(`[data-stock-input="${CSS.escape(productId)}"]`);
      const nextStock = Number(input?.value);
      await handleUpdateProductStock(productId, nextStock);
    });
  });
}

function closeInventoryForm() {
  state.inventoryFormMode = null;
  state.editingProductId = null;
  renderInventoryPortal();
}

async function handleInventoryFormSubmit(e) {
  e.preventDefault();
  if (!hasPrime(3)) {
    showToast("Tài khoản không có quyền tạo/sửa sản phẩm (Prime 3).", "error");
    return;
  }

  const errorBox = document.getElementById("inventory-form-error");
  const submitBtn = document.getElementById("btn-inv-submit-form");
  const showFormError = (msg) => {
    if (errorBox) {
      errorBox.classList.remove("hidden");
      errorBox.textContent = msg;
    }
    showToast(msg, "error");
  };

  if (errorBox) {
    errorBox.classList.add("hidden");
    errorBox.textContent = "";
  }

  const sku = document.getElementById("inv-sku")?.value.trim() || "";
  const name = document.getElementById("inv-name")?.value.trim() || "";
  const brand = document.getElementById("inv-brand")?.value.trim() || "";
  const price = Number(document.getElementById("inv-price")?.value);
  const imageUrlRaw = document.getElementById("inv-image-url")?.value.trim() || "";
  const isActive = Boolean(document.getElementById("inv-is-active")?.checked);

  const specs = {
    cpu: document.getElementById("inv-spec-cpu")?.value.trim() || "",
    ram: document.getElementById("inv-spec-ram")?.value.trim() || "",
    storage: document.getElementById("inv-spec-storage")?.value.trim() || "",
    gpu: document.getElementById("inv-spec-gpu")?.value.trim() || "",
    display: document.getElementById("inv-spec-display")?.value.trim() || "",
    weight_gram: Number(document.getElementById("inv-spec-weight")?.value),
  };

  if (!Number.isFinite(price) || price <= 0) {
    showFormError("Giá bán phải là số dương lớn hơn 0.");
    return;
  }
  if (!Number.isInteger(specs.weight_gram) || specs.weight_gram <= 0) {
    showFormError("Trọng lượng (weight_gram) phải là số nguyên dương tính theo gram.");
    return;
  }

  const isEdit = state.inventoryFormMode === "edit" && Boolean(state.editingProductId);

  const payload = {
    sku,
    name,
    brand,
    price,
    image_url: imageUrlRaw || null,
    specs,
    is_active: isActive,
  };

  if (!isEdit) {
    const totalStock = Number(document.getElementById("inv-total-stock")?.value);
    if (!Number.isInteger(totalStock) || totalStock < 0) {
      showFormError("Tồn kho ban đầu phải là số nguyên lớn hơn hoặc bằng 0.");
      return;
    }
    payload.total_stock = totalStock;
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = isEdit ? "Đang lưu cập nhật..." : "Đang tạo laptop...";
  }

  try {
    if (isEdit) {
      await apiFetch(`/api/v1/products/${encodeURIComponent(state.editingProductId)}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast("Cập nhật thông tin laptop thành công!", "success");
    } else {
      await apiFetch("/api/v1/products", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Thêm laptop mới vào Catalog thành công!", "success");
    }

    state.inventoryFormMode = null;
    state.editingProductId = null;
    await Promise.all([loadInventoryPortal(), loadStoreProducts()]);
  } catch (err) {
    showFormError(
      `Thao tác thất bại (HTTP ${err.status || "ERR"} - ${err.errorCode || "ERROR"}): ${err.message}`
    );
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = isEdit ? "Lưu thay đổi (PUT)" : "Tạo Laptop mới (POST)";
    }
  }
}

async function handleUpdateProductStock(productId, newTotalStock) {
  const errorBox = document.getElementById("inventory-stock-error");
  if (errorBox) {
    errorBox.classList.add("hidden");
    errorBox.innerHTML = "";
  }

  if (!hasPrime(5)) {
    showToast("Tài khoản không có quyền điều chỉnh tồn kho (Prime 5).", "error");
    return;
  }

  if (!Number.isInteger(newTotalStock) || newTotalStock < 0) {
    showToast("Tổng tồn kho phải là số nguyên không âm (>= 0).", "warning");
    return;
  }

  try {
    const res = await apiFetch(`/api/v1/products/${encodeURIComponent(productId)}/stock`, {
      method: "PATCH",
      body: JSON.stringify({ total_stock: newTotalStock }),
    });
    const updated = res.data;
    showToast(
      `Đã cập nhật kho "${updated?.name || ""}" -> Tổng: ${updated?.total_stock}, Khả dụng: ${updated?.available_stock}`,
      "success"
    );
    await Promise.all([loadInventoryPortal(), loadStoreProducts()]);
  } catch (err) {
    const isInvalidStock = err.status === 409 || err.errorCode === "INVALID_STOCK_LEVEL";
    const errMsg = `HTTP ${err.status || "ERR"} (${err.errorCode || "ERROR"}): ${err.message}`;

    if (errorBox) {
      errorBox.classList.remove("hidden");
      errorBox.innerHTML = `
        <p class="font-bold text-rose-800">${
          isInvalidStock
            ? "Vi phạm ràng buộc tồn kho (409 INVALID_STOCK_LEVEL)"
            : "Lỗi cập nhật tồn kho"
        }</p>
        <p class="mt-0.5">${escapeHtml(errMsg)}</p>
      `;
      errorBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    showToast(errMsg, "error");
  }
}

/* ============================================================================
 * KHỞI TẠO & GẮN SỰ KIỆN TOÀN CỤC
 * ========================================================================== */

function bindStoreFilterEvents() {
  // Tìm kiếm từ khóa toàn cục
  document.getElementById("global-search-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("global-search-input");
    state.filters.keyword = input ? input.value.trim() : "";
    if (state.currentView !== "store") {
      switchView("store");
    } else {
      loadStoreProducts();
    }
  });

  // Lọc nhanh thương hiệu trên đầu trang
  document.getElementById("quick-brand-pills")?.addEventListener("click", (e) => {
    const btn = e.target.closest(".brand-pill");
    if (!btn) return;
    state.filters.brand = btn.dataset.brand || "";
    syncBrandFilterUI();
    loadStoreProducts();
  });

  // Lọc thương hiệu ở sidebar (bấm lại cùng hãng sẽ bỏ lọc)
  document.getElementById("sidebar-brand-filters")?.addEventListener("click", (e) => {
    const btn = e.target.closest(".sidebar-brand");
    if (!btn) return;
    const picked = btn.dataset.brand || "";
    state.filters.brand =
      state.filters.brand.toLowerCase() === picked.toLowerCase() ? "" : picked;
    syncBrandFilterUI();
    loadStoreProducts();
  });

  // Lọc khoảng giá
  document.getElementById("price-filter-list")?.addEventListener("change", (e) => {
    const radio = e.target.closest('input[name="price_range"]');
    if (!radio) return;
    const raw = radio.value || "";
    if (!raw) {
      state.filters.minPrice = "";
      state.filters.maxPrice = "";
    } else {
      const [minPart, maxPart] = raw.split("-");
      state.filters.minPrice = minPart || "";
      state.filters.maxPrice = maxPart || "";
    }
    loadStoreProducts();
  });

  // Xóa toàn bộ bộ lọc
  document.getElementById("btn-reset-filters")?.addEventListener("click", resetStoreFilters);

  // Tải lại cửa hàng
  document.getElementById("btn-reload-store")?.addEventListener("click", loadStoreProducts);
}

function bindModalAndFallbackEvents() {
  // Đóng modal khi bấm nền tối bên ngoài
  document.getElementById("product-detail-modal")?.addEventListener("click", (e) => {
    if (e.target.id === "product-detail-modal") closeProductDetailModal();
  });

  document.getElementById("cart-modal")?.addEventListener("click", (e) => {
    if (e.target.id === "cart-modal") closeCartModal();
  });

  // Đóng modal bằng phím Escape
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const detailModal = document.getElementById("product-detail-modal");
    const cartModal = document.getElementById("cart-modal");
    if (detailModal && !detailModal.classList.contains("hidden")) {
      closeProductDetailModal();
    }
    if (cartModal && !cartModal.classList.contains("hidden")) {
      closeCartModal();
    }
  });

  // Ảnh dự phòng SVG khi ảnh laptop lỗi tải (capture phase vì sự kiện error không nổi bọt)
  document.addEventListener(
    "error",
    (e) => {
      const target = e.target;
      if (
        target instanceof HTMLImageElement &&
        target.dataset.fallbackImg === "1" &&
        target.src !== FALLBACK_LAPTOP_SVG
      ) {
        target.src = FALLBACK_LAPTOP_SVG;
      }
    },
    true
  );
}

document.addEventListener("DOMContentLoaded", () => {
  syncBrandFilterUI();
  syncCartCount();
  bindStoreFilterEvents();
  bindModalAndFallbackEvents();

  // Mở giỏ hàng
  document.getElementById("btn-open-cart")?.addEventListener("click", openCartModal);

  // Làm mới Đơn hàng của tôi
  document.getElementById("btn-reload-my-orders")?.addEventListener("click", loadMyOrders);

  // Lắng nghe chuyển tab từ api.js -> switchView()
  window.addEventListener("soa:view-change", (e) => {
    const view = e.detail?.view || "store";
    state.currentView = view;
    if (view === "store") {
      loadStoreProducts();
    } else if (view === "my-orders") {
      loadMyOrders();
    } else if (view === "inventory") {
      loadInventoryPortal();
    }
  });

  // Lắng nghe đăng nhập / đăng xuất từ auth_iam.js
  window.addEventListener("soa:auth-change", () => {
    closeProductDetailModal();
    closeCartModal();
    state.inventoryFormMode = null;
    state.editingProductId = null;
    syncCartCount();

    if (state.currentView === "store") {
      loadStoreProducts();
    } else if (state.currentView === "my-orders") {
      loadMyOrders();
    } else if (state.currentView === "inventory") {
      loadInventoryPortal();
    }
  });

  // Tải danh sách sản phẩm lần đầu
  loadStoreProducts();
});
