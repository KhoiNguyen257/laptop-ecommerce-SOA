import {
  API_BASE,
  apiFetch,
  escapeHtml,
  formatVND,
  hasPrime,
  showToast,
} from "./api.js";

const LAST_MOCK_IPN_KEY = "laptop_soa_last_mock_ipn";

const opsState = {
  activeSubTab: "orders", // orders | transactions | fee
  orderStatusFilter: "",
  orders: [],
  transactions: [],
  txStatusFilter: "",
  txOrderIdFilter: "",
  lastWebhookOrderCode: "",
  lastWebhookToken: "dev-ghn-webhook-secret",
  lastCallbackLog: "",
};

function resolveApiUrl(url) {
  const trimmed = String(url || "").trim();
  if (!trimmed) return "";
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  return `${API_BASE}${trimmed.startsWith("/") ? trimmed : `/${trimmed}`}`;
}

function formatTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

function statusBadgeHtml(status) {
  const styles = {
    PENDING_PAYMENT: "bg-amber-50 text-amber-700 border-amber-200",
    PAID: "bg-sky-50 text-sky-700 border-sky-200",
    PACKING: "bg-indigo-50 text-indigo-700 border-indigo-200",
    SHIPPING: "bg-purple-50 text-purple-700 border-purple-200",
    DELIVERED: "bg-emerald-50 text-emerald-700 border-emerald-200",
    CANCELLED: "bg-rose-50 text-rose-700 border-rose-200",
    INITIATED: "bg-amber-50 text-amber-700 border-amber-200",
    SUCCESS: "bg-emerald-50 text-emerald-700 border-emerald-200",
    FAILED: "bg-rose-50 text-rose-700 border-rose-200",
    READY_TO_PICK: "bg-sky-50 text-sky-700 border-sky-200",
    DELIVERING: "bg-purple-50 text-purple-700 border-purple-200",
    RETURNED: "bg-rose-50 text-rose-700 border-rose-200",
  };
  const cls = styles[status] || "bg-slate-100 text-slate-700 border-slate-200";
  return `<span class="px-2.5 py-0.5 rounded-full text-xs font-semibold border ${cls}">${escapeHtml(status)}</span>`;
}

function ensureDynamicModal(id) {
  let el = document.getElementById(id);
  if (!el) {
    el = document.createElement("div");
    el.id = id;
    el.className = "hidden fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4";
    el.addEventListener("click", (e) => {
      if (e.target === el) {
        el.classList.add("hidden");
        el.innerHTML = "";
      }
    });
    document.body.appendChild(el);
  }
  return el;
}

function closeDynamicModal(id) {
  const el = document.getElementById(id);
  if (el) {
    el.classList.add("hidden");
    el.innerHTML = "";
  }
}

/* ============================================================================
 * 1. LUỒNG THANH TOÁN VNPAY (Lắng nghe sự kiện soa:pay-order từ store_inventory.js)
 * ========================================================================== */

async function handlePayOrder(orderId) {
  if (!hasPrime(17)) {
    showToast("Tài khoản không có quyền khởi tạo thanh toán (Prime 17).", "warning");
    return;
  }

  try {
    const res = await apiFetch("/api/v1/payments/create", {
      method: "POST",
      body: JSON.stringify({ order_id: orderId }),
    });
    const d = res.data || {};
    const isMock = d.provider === "VNPAY_MOCK" || String(d.payment_url || "").includes("/vnpay-ipn");

    if (isMock && d.payment_url) {
      localStorage.setItem(LAST_MOCK_IPN_KEY, d.payment_url);
    }

    openPaymentModal(d, isMock);
  } catch (err) {
    showToast(`Không tạo được phiên thanh toán (${err.status}): ${err.message}`, "error");
  }
}

function openPaymentModal(txData, isMock) {
  const modal = ensureDynamicModal("soa-payment-modal");
  modal.classList.remove("hidden");

  const queryPart = String(txData.payment_url || "").split("?")[1] || "";

  modal.innerHTML = `
    <div class="bg-white rounded-2xl max-w-xl w-full p-6 shadow-2xl relative space-y-4">
      <button type="button" id="btn-close-pay-modal" class="absolute top-4 right-4 w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold">&times;</button>

      <div>
        <span class="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-50 text-sky-700 border border-sky-200">
          ${escapeHtml(txData.provider || "VNPAY")} • Bước 1 hoàn tất (${escapeHtml(txData.status)})
        </span>
        <h3 class="text-lg font-bold text-slate-900 mt-2">Phiên Thanh toán VNPay</h3>
        <p class="text-xs text-slate-500">Số tiền được Payment Service lấy trực tiếp từ Order Service để chống sửa giá.</p>
      </div>

      <div class="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs space-y-1.5">
        <div class="flex justify-between"><span class="text-slate-500">Mã đơn hàng:</span><span class="font-mono font-semibold">${escapeHtml(txData.order_id)}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Mã tham chiếu (vnp_TxnRef):</span><span class="font-mono font-semibold">${escapeHtml(txData.vnp_txn_ref)}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Số tiền thanh toán:</span><span class="text-sm font-bold text-rose-600">${formatVND(txData.amount)}</span></div>
      </div>

      ${
        isMock
          ? `
            <div class="rounded-xl bg-emerald-50/70 border border-emerald-200 p-4 space-y-3">
              <p class="text-xs font-semibold text-emerald-900">
                Đang ở chế độ <code>PAYMENT_MODE=mock</code> (Chữ ký HMAC-SHA512 thật, test không cần mạng Sandbox):
              </p>
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <button type="button" id="btn-mock-ipn-ok" class="py-2 px-3 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700">
                  1. Gửi IPN Thành công (Chốt PAID)
                </button>
                <button type="button" id="btn-mock-ipn-dup" class="py-2 px-3 rounded-xl bg-sky-600 text-white text-xs font-semibold hover:bg-sky-700">
                  2. Gửi lặp IPN (Test RspCode 02)
                </button>
                <button type="button" id="btn-mock-ipn-bad" class="py-2 px-3 rounded-xl bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700">
                  3. Giả mạo chữ ký (Test RspCode 97)
                </button>
                <a href="./payment-result.html?${escapeHtml(queryPart)}" target="_blank" class="py-2 px-3 rounded-xl bg-white border border-slate-300 text-slate-700 text-xs font-semibold text-center hover:bg-slate-50">
                  4. Mở trang vnpay-return
                </a>
              </div>
              <pre id="mock-ipn-output" class="hidden p-3 rounded-xl bg-slate-900 text-emerald-300 text-[11px] overflow-x-auto"></pre>
            </div>
          `
          : `
            <div class="space-y-2">
              <a href="${escapeHtml(txData.payment_url)}" class="block w-full text-center py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700">
                Chuyển sang cổng VNPay Sandbox
              </a>
              <p class="text-[11px] text-slate-400 text-center">Sau khi thanh toán, VNPay sẽ chuyển trình duyệt về trang <code>payment-result.html</code>.</p>
            </div>
          `
      }
    </div>
  `;

  document.getElementById("btn-close-pay-modal")?.addEventListener("click", () => {
    closeDynamicModal("soa-payment-modal");
  });

  if (isMock) {
    const outBox = document.getElementById("mock-ipn-output");
    const callMockIpn = async (url, label) => {
      try {
        const resp = await fetch(resolveApiUrl(url));
        const body = await resp.json().catch(() => ({}));
        outBox.classList.remove("hidden");
        outBox.textContent = `[${label}] HTTP ${resp.status}\n${JSON.stringify(body, null, 2)}`;

        if (body.RspCode === "00") {
          showToast("IPN thành công (RspCode 00): Đơn đã chuyển PAID & trừ kho thật!", "success");
          document.getElementById("btn-reload-my-orders")?.click();
          document.getElementById("btn-reload-store")?.click();
        } else if (body.RspCode === "02") {
          showToast("Idempotency hoạt động (RspCode 02): Đơn đã chốt trước đó, không trừ kho lần 2.", "info");
        } else {
          showToast(`VNPay IPN từ chối (RspCode ${body.RspCode}): ${body.Message}`, "warning");
        }
      } catch (err) {
        showToast(`Lỗi gọi IPN: ${err.message}`, "error");
      }
    };

    document.getElementById("btn-mock-ipn-ok")?.addEventListener("click", () => {
      callMockIpn(txData.payment_url, "IPN HỢP LỆ");
    });

    document.getElementById("btn-mock-ipn-dup")?.addEventListener("click", () => {
      callMockIpn(txData.payment_url, "IPN LẶP (IDEMPOTENCY)");
    });

    document.getElementById("btn-mock-ipn-bad")?.addEventListener("click", () => {
      const tampered = String(txData.payment_url).replace(/vnp_SecureHash=[^&]+/, "vnp_SecureHash=TAMPERED_INVALID_HASH");
      callMockIpn(tampered, "GIẢ MẠO CHỮ KÝ");
    });
  }
}

/* ============================================================================
 * 2. TRA CỨU VẬN ĐƠN GHN (Lắng nghe sự kiện soa:track-order)
 * ========================================================================== */

async function handleTrackOrder(orderId) {
  if (!hasPrime(23)) {
    showToast("Tài khoản không có quyền tra cứu vận đơn (Prime 23).", "warning");
    return;
  }

  try {
    const res = await apiFetch(`/api/v1/deliveries/shipments/${encodeURIComponent(orderId)}`);
    openTrackingModal(res.data);
  } catch (err) {
    showToast(`Không tra cứu được vận đơn (${err.status}): ${err.message}`, "error");
  }
}

function openTrackingModal(shipment) {
  const modal = ensureDynamicModal("soa-tracking-modal");
  modal.classList.remove("hidden");

  const addr = shipment.receiver_info || {};
  const logs = Array.isArray(shipment.raw_webhook_logs) ? shipment.raw_webhook_logs : [];

  modal.innerHTML = `
    <div class="bg-white rounded-2xl max-w-xl w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl relative space-y-4">
      <button type="button" id="btn-close-track-modal" class="absolute top-4 right-4 w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 font-bold">&times;</button>

      <div class="flex items-center justify-between pr-8">
        <div>
          <p class="text-xs text-slate-400">Mã vận đơn (${escapeHtml(shipment.provider)})</p>
          <h3 class="text-lg font-mono font-bold text-slate-900">${escapeHtml(shipment.tracking_code)}</h3>
        </div>
        ${statusBadgeHtml(shipment.status)}
      </div>

      <div class="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs space-y-1.5">
        <div class="flex justify-between"><span class="text-slate-500">Mã đơn hàng:</span><span class="font-mono">${escapeHtml(shipment.order_id)}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Người nhận:</span><span class="font-medium">${escapeHtml(addr.receiver_name || "—")} (${escapeHtml(addr.receiver_phone || "—")})</span></div>
        <div class="flex justify-between gap-4"><span class="text-slate-500 shrink-0">Địa chỉ:</span><span class="text-right">${escapeHtml(addr.address || "—")}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Khối lượng kiện:</span><span>${escapeHtml(shipment.weight_gram)} g</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Cước vận hành GHN (đối soát):</span><span class="font-semibold text-slate-900">${formatVND(shipment.shipping_fee)} (Khách Freeship 0đ)</span></div>
      </div>

      <div>
        <h4 class="text-xs font-bold uppercase text-slate-500 mb-2">Nhật ký Webhook từ GHN (${logs.length})</h4>
        ${
          logs.length === 0
            ? `<p class="text-xs text-slate-400 bg-slate-50 rounded-xl p-3">Chưa có sự kiện Webhook nào được gửi về.</p>`
            : `<div class="space-y-2">
                ${logs
                  .map(
                    (log) => `
                    <div class="rounded-xl border border-slate-200 p-2.5 text-xs bg-white">
                      <div class="flex justify-between text-slate-500 mb-1">
                        <span>Trạng thái: <b class="text-slate-800">${escapeHtml(log.payload?.Status || "—")}</b></span>
                        <span>${escapeHtml(formatTime(log.received_at))}</span>
                      </div>
                      <code class="text-[11px] text-slate-500 break-all">${escapeHtml(JSON.stringify(log.payload))}</code>
                    </div>`
                  )
                  .join("")}
              </div>`
        }
      </div>
    </div>
  `;

  document.getElementById("btn-close-track-modal")?.addEventListener("click", () => {
    closeDynamicModal("soa-tracking-modal");
  });
}

/* ============================================================================
 * 3. CỔNG ĐIỀU PHỐI ĐƠN HÀNG, GHN & ĐỐI SOÁT VNPAY (#operations-container)
 * ========================================================================== */

async function loadOperationsPortal() {
  const container = document.getElementById("operations-container");
  if (!container) return;

  const canOrders = hasPrime(13);
  const canTx = hasPrime(19);
  const canFeeOrTrack = hasPrime(23);
  const canShip = hasPrime(29);

  if (!canOrders && !canTx && !canShip) {
    container.innerHTML = `
      <div class="rounded-2xl bg-amber-50 border border-amber-200 p-5 text-amber-800 text-sm">
        Tài khoản hiện tại không có quyền điều phối (yêu cầu Prime 13, 19 hoặc 29).
      </div>
    `;
    return;
  }

  if (opsState.activeSubTab === "orders" && !canOrders) {
    opsState.activeSubTab = canTx ? "transactions" : "fee";
  }

  const jobs = [];
  if (canOrders) {
    const qs = opsState.orderStatusFilter ? `?status=${encodeURIComponent(opsState.orderStatusFilter)}` : "";
    jobs.push(
      apiFetch(`/api/v1/orders${qs}`).then((r) => {
        opsState.orders = Array.isArray(r.data) ? r.data : r.data?.items || [];
      })
    );
  }
  if (canTx) {
    const params = new URLSearchParams();
    if (opsState.txStatusFilter) params.set("status", opsState.txStatusFilter);
    if (opsState.txOrderIdFilter) params.set("order_id", opsState.txOrderIdFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    jobs.push(
      apiFetch(`/api/v1/payments/transactions${qs}`).then((r) => {
        opsState.transactions = Array.isArray(r.data) ? r.data : [];
      })
    );
  }

  try {
    await Promise.all(jobs);
  } catch (err) {
    showToast(`Lỗi tải dữ liệu Điều phối (${err.status}): ${err.message}`, "error");
  }

  renderOperationsPortal({ canOrders, canTx, canFeeOrTrack, canShip });
}

function renderOperationsPortal(perms) {
  const container = document.getElementById("operations-container");
  if (!container) return;

  const lastMockUrl = localStorage.getItem(LAST_MOCK_IPN_KEY) || "";

  const tabBtn = (id, label, visible) => {
    if (!visible) return "";
    const active = opsState.activeSubTab === id;
    return `
      <button type="button" data-ops-tab="${id}" class="px-4 py-2 rounded-xl text-xs font-semibold transition ${
        active ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
      }">
        ${label}
      </button>
    `;
  };

  let mainContent = "";

  if (opsState.activeSubTab === "orders" && perms.canOrders) {
    const rows =
      opsState.orders.length === 0
        ? `<tr><td colspan="5" class="py-8 text-center text-sm text-slate-400">Chưa có đơn hàng nào khớp bộ lọc.</td></tr>`
        : opsState.orders
            .map((o) => {
              const addr = o.shipping_address || {};
              const canPack = o.status === "PAID" && perms.canOrders;
              const canCreateShip = (o.status === "PAID" || o.status === "PACKING") && perms.canShip;
              return `
                <tr class="hover:bg-slate-50 align-top">
                  <td class="py-3 pl-4 pr-3">
                    <p class="font-mono text-xs font-bold text-slate-900">${escapeHtml(o.order_id)}</p>
                    <p class="text-[11px] text-slate-400">${escapeHtml(formatTime(o.created_at))}</p>
                    ${
                      o.tracking_code
                        ? `<p class="mt-1 text-[11px] font-mono text-purple-700 font-semibold">GHN: ${escapeHtml(o.tracking_code)}</p>`
                        : ""
                    }
                  </td>
                  <td class="py-3 pr-3 text-xs">
                    <p class="font-semibold text-slate-800">${escapeHtml(addr.receiver_name || "—")}</p>
                    <p class="text-slate-500">${escapeHtml(addr.receiver_phone || "—")}</p>
                    <p class="text-slate-400 line-clamp-2 max-w-[200px]">${escapeHtml(addr.address || "—")}</p>
                  </td>
                  <td class="py-3 pr-3 text-xs font-bold text-rose-600 whitespace-nowrap">${formatVND(o.total_amount)}</td>
                  <td class="py-3 pr-3 whitespace-nowrap">${statusBadgeHtml(o.status)}</td>
                  <td class="py-3 pr-4 text-right">
                    <div class="flex flex-wrap justify-end gap-1.5">
                      ${
                        canPack
                          ? `<button type="button" data-pack-order="${escapeHtml(o.order_id)}" class="px-2.5 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700">Đóng gói</button>`
                          : ""
                      }
                      ${
                        canCreateShip
                          ? `<button type="button" data-ship-order="${escapeHtml(o.order_id)}" class="px-2.5 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700">Tạo vận đơn GHN</button>`
                          : ""
                      }
                      ${
                        o.tracking_code && perms.canFeeOrTrack
                          ? `<button type="button" data-ops-track="${escapeHtml(o.order_id)}" class="px-2.5 py-1.5 rounded-lg bg-purple-50 text-purple-700 border border-purple-200 text-xs font-semibold hover:bg-purple-100">Xem vận đơn</button>`
                          : ""
                      }
                      ${
                        o.tracking_code
                          ? `<button type="button" data-fill-webhook="${escapeHtml(o.tracking_code)}" class="px-2.5 py-1.5 rounded-lg bg-slate-100 text-slate-700 text-xs hover:bg-slate-200">Nạp mã Webhook</button>`
                          : ""
                      }
                    </div>
                  </td>
                </tr>
              `;
            })
            .join("");

    mainContent = `
      <div class="space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <label class="text-xs text-slate-600 font-medium">Lọc trạng thái:</label>
            <select id="ops-order-status-filter" class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs bg-white">
              <option value="" ${opsState.orderStatusFilter === "" ? "selected" : ""}>Tất cả</option>
              <option value="PENDING_PAYMENT" ${opsState.orderStatusFilter === "PENDING_PAYMENT" ? "selected" : ""}>PENDING_PAYMENT</option>
              <option value="PAID" ${opsState.orderStatusFilter === "PAID" ? "selected" : ""}>PAID</option>
              <option value="PACKING" ${opsState.orderStatusFilter === "PACKING" ? "selected" : ""}>PACKING</option>
              <option value="SHIPPING" ${opsState.orderStatusFilter === "SHIPPING" ? "selected" : ""}>SHIPPING</option>
              <option value="DELIVERED" ${opsState.orderStatusFilter === "DELIVERED" ? "selected" : ""}>DELIVERED</option>
              <option value="CANCELLED" ${opsState.orderStatusFilter === "CANCELLED" ? "selected" : ""}>CANCELLED</option>
            </select>
          </div>
          <div class="flex items-center gap-2">
            <label class="text-xs text-slate-500">Khối lượng mặc định (g):</label>
            <input id="ops-default-weight" type="number" min="500" max="30000" value="2500" class="w-24 px-2.5 py-1 rounded-lg border border-slate-200 text-xs font-mono" />
            <button type="button" id="btn-ops-reload" class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs hover:bg-slate-50">Làm mới</button>
          </div>
        </div>

        <div class="overflow-x-auto border border-slate-200 rounded-2xl">
          <table class="w-full text-left text-sm">
            <thead class="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th class="py-3 pl-4 pr-3">Đơn hàng / Vận đơn</th>
                <th class="py-3 pr-3">Người nhận</th>
                <th class="py-3 pr-3">Tổng tiền</th>
                <th class="py-3 pr-3">Trạng thái</th>
                <th class="py-3 pr-4 text-right">Thao tác điều phối</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">${rows}</tbody>
          </table>
        </div>
      </div>
    `;
  } else if (opsState.activeSubTab === "transactions" && perms.canTx) {
    const txRows =
      opsState.transactions.length === 0
        ? `<tr><td colspan="6" class="py-8 text-center text-sm text-slate-400">Chưa có giao dịch thanh toán nào.</td></tr>`
        : opsState.transactions
            .map(
              (tx) => `
              <tr class="hover:bg-slate-50 text-xs">
                <td class="py-3 pl-4 pr-3 font-mono font-semibold text-slate-900">${escapeHtml(tx.vnp_txn_ref)}</td>
                <td class="py-3 pr-3 font-mono text-slate-500">${escapeHtml(tx.order_id)}</td>
                <td class="py-3 pr-3 font-bold text-rose-600">${formatVND(tx.amount)}</td>
                <td class="py-3 pr-3">${escapeHtml(tx.provider)}</td>
                <td class="py-3 pr-3">${statusBadgeHtml(tx.status)}</td>
                <td class="py-3 pr-4 text-right font-mono text-slate-500">${escapeHtml(tx.vnp_transaction_no || "—")}</td>
              </tr>`
            )
            .join("");

    mainContent = `
      <div class="space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <select id="ops-tx-status-filter" class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs bg-white">
              <option value="" ${opsState.txStatusFilter === "" ? "selected" : ""}>Tất cả trạng thái</option>
              <option value="INITIATED" ${opsState.txStatusFilter === "INITIATED" ? "selected" : ""}>INITIATED</option>
              <option value="SUCCESS" ${opsState.txStatusFilter === "SUCCESS" ? "selected" : ""}>SUCCESS</option>
              <option value="FAILED" ${opsState.txStatusFilter === "FAILED" ? "selected" : ""}>FAILED</option>
            </select>
            <input id="ops-tx-order-filter" type="text" value="${escapeHtml(opsState.txOrderIdFilter)}" placeholder="Lọc theo UUID order_id..." class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs w-64" />
            <button type="button" id="btn-ops-tx-search" class="px-3 py-1.5 rounded-xl bg-blue-600 text-white text-xs font-semibold">Lọc</button>
          </div>
          <button type="button" id="btn-ops-reload" class="px-3 py-1.5 rounded-xl border border-slate-200 text-xs hover:bg-slate-50">Làm mới</button>
        </div>

        <div class="overflow-x-auto border border-slate-200 rounded-2xl">
          <table class="w-full text-left text-sm">
            <thead class="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th class="py-3 pl-4 pr-3">vnp_TxnRef</th>
                <th class="py-3 pr-3">Order ID</th>
                <th class="py-3 pr-3">Số tiền</th>
                <th class="py-3 pr-3">Cổng</th>
                <th class="py-3 pr-3">Trạng thái</th>
                <th class="py-3 pr-4 text-right">Mã GD VNPay</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">${txRows}</tbody>
          </table>
        </div>
      </div>
    `;
  } else if (opsState.activeSubTab === "fee" && perms.canFeeOrTrack) {
    mainContent = `
      <form id="ops-fee-form" class="max-w-lg space-y-3 bg-slate-50 rounded-2xl border border-slate-200 p-4">
        <h3 class="text-sm font-bold text-slate-900">Ước tính cước vận chuyển GHN (Prime 23)</h3>
        <div class="grid grid-cols-3 gap-2">
          <div>
            <label class="block text-xs text-slate-600 mb-1">to_district_id</label>
            <input id="fee-district" type="number" required value="1449" class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs" />
          </div>
          <div>
            <label class="block text-xs text-slate-600 mb-1">to_ward_code</label>
            <input id="fee-ward" type="text" required value="20701" class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs" />
          </div>
          <div>
            <label class="block text-xs text-slate-600 mb-1">weight_gram</label>
            <input id="fee-weight" type="number" required value="2500" class="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs" />
          </div>
        </div>
        <button type="submit" class="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700">
          Tính cước GHN
        </button>
        <div id="ops-fee-result" class="hidden rounded-xl bg-white border border-slate-200 p-3 text-xs"></div>
      </form>
    `;
  }

  container.innerHTML = `
    <div class="space-y-6">
      <!-- Thanh sub-tabs -->
      <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-100">
        <div class="flex flex-wrap gap-2">
          ${tabBtn("orders", "1. Điều phối & Vận đơn (Prime 13, 29)", perms.canOrders)}
          ${tabBtn("transactions", "2. Đối soát VNPay (Prime 19)", perms.canTx)}
          ${tabBtn("fee", "3. Tính cước GHN (Prime 23)", perms.canFeeOrTrack)}
        </div>
      </div>

      ${mainContent}

      <!-- HỘP MÔ PHỎNG CALLBACK 2 CHIỀU (DEMO LOCAL) -->
      <div class="rounded-2xl border border-sky-200 bg-sky-50/50 p-5 space-y-4">
        <div>
          <h3 class="text-sm font-bold text-slate-900">Hộp Mô phỏng Callback 2 Chiều (Dành cho Demo Local)</h3>
          <p class="text-xs text-slate-500">Minh họa luồng Server-to-Server chiều về từ GHN Webhook & VNPay IPN cùng cơ chế chống xử lý lặp (Idempotency).</p>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <!-- GHN Webhook Simulator -->
          <div class="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <h4 class="text-xs font-bold uppercase text-purple-700">A. Giả lập GHN Webhook (POST /deliveries/ghn-webhook)</h4>
            <div class="grid grid-cols-2 gap-2">
              <input id="sim-ghn-code" type="text" value="${escapeHtml(opsState.lastWebhookOrderCode)}" placeholder="Mã vận đơn (VD: GHNMOCK...)" class="px-3 py-2 rounded-lg border border-slate-200 text-xs font-mono" />
              <input id="sim-ghn-token" type="text" value="${escapeHtml(opsState.lastWebhookToken)}" placeholder="X-GHN-Token" class="px-3 py-2 rounded-lg border border-slate-200 text-xs font-mono" />
            </div>
            <div class="flex flex-wrap gap-2">
              <button type="button" data-sim-ghn="delivering" class="px-3 py-1.5 rounded-lg bg-sky-600 text-white text-xs font-semibold hover:bg-sky-700">delivering</button>
              <button type="button" data-sim-ghn="delivered" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700">delivered (Hoàn tất)</button>
              <button type="button" data-sim-ghn="returned" class="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700">returned (Hoàn kho)</button>
              <button type="button" id="btn-sim-ghn-bad-token" class="px-3 py-1.5 rounded-lg bg-slate-200 text-slate-700 text-xs font-semibold hover:bg-slate-300">Sai Token (401)</button>
            </div>
          </div>

          <!-- VNPay IPN Simulator -->
          <div class="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
            <h4 class="text-xs font-bold uppercase text-blue-700">B. Giả lập VNPay IPN (GET /payments/vnpay-ipn)</h4>
            <input id="sim-vnpay-url" type="text" value="${escapeHtml(lastMockUrl)}" placeholder="Dán payment_url chế độ mock..." class="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs font-mono" />
            <div class="flex flex-wrap gap-2">
              <button type="button" id="btn-sim-ipn-valid" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700">Gửi IPN hợp lệ (00 / 02)</button>
              <button type="button" id="btn-sim-ipn-tamper" class="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700">Sai chữ ký (97)</button>
            </div>
          </div>
        </div>

        <pre id="sim-callback-log" class="${opsState.lastCallbackLog ? "" : "hidden"} p-3.5 rounded-xl bg-slate-900 text-emerald-300 text-xs overflow-x-auto">${escapeHtml(opsState.lastCallbackLog)}</pre>
      </div>
    </div>
  `;

  bindOperationsEvents();
}

function bindOperationsEvents() {
  document.querySelectorAll("[data-ops-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      opsState.activeSubTab = btn.dataset.opsTab;
      loadOperationsPortal();
    });
  });

  document.getElementById("btn-ops-reload")?.addEventListener("click", loadOperationsPortal);

  document.getElementById("ops-order-status-filter")?.addEventListener("change", (e) => {
    opsState.orderStatusFilter = e.target.value;
    loadOperationsPortal();
  });

  document.getElementById("btn-ops-tx-search")?.addEventListener("click", () => {
    opsState.txStatusFilter = document.getElementById("ops-tx-status-filter")?.value || "";
    opsState.txOrderIdFilter = document.getElementById("ops-tx-order-filter")?.value.trim() || "";
    loadOperationsPortal();
  });

  // Đóng gói đơn (Prime 13)
  document.querySelectorAll("[data-pack-order]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const orderId = btn.dataset.packOrder;
      try {
        await apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}/pack`, { method: "PATCH" });
        showToast(`Đã chuyển đơn ${orderId.slice(0, 8)} sang PACKING!`, "success");
        await loadOperationsPortal();
      } catch (err) {
        showToast(`Lỗi đóng gói (${err.status}): ${err.message}`, "error");
      }
    });
  });

  // Tạo vận đơn GHN (Prime 29)
  document.querySelectorAll("[data-ship-order]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const orderId = btn.dataset.shipOrder;
      const weight = Number(document.getElementById("ops-default-weight")?.value || 2500);
      try {
        const res = await apiFetch("/api/v1/deliveries/shipments", {
          method: "POST",
          body: JSON.stringify({ order_id: orderId, weight_gram: weight }),
        });
        const d = res.data || {};
        opsState.lastWebhookOrderCode = d.tracking_code || "";
        showToast(
          `Tạo vận đơn ${d.tracking_code} thành công! Cước đối soát GHN: ${formatVND(d.shipping_fee)}`,
          "success"
        );
        await loadOperationsPortal();
      } catch (err) {
        showToast(`Lỗi tạo vận đơn (${err.status}): ${err.message}`, "error");
      }
    });
  });

  document.querySelectorAll("[data-ops-track]").forEach((btn) => {
    btn.addEventListener("click", () => handleTrackOrder(btn.dataset.opsTrack));
  });

  document.querySelectorAll("[data-fill-webhook]").forEach((btn) => {
    btn.addEventListener("click", () => {
      opsState.lastWebhookOrderCode = btn.dataset.fillWebhook;
      const input = document.getElementById("sim-ghn-code");
      if (input) input.value = opsState.lastWebhookOrderCode;
      showToast(`Đã nạp mã vận đơn ${opsState.lastWebhookOrderCode} vào hộp Webhook`, "info");
    });
  });

  // Form tính cước GHN
  document.getElementById("ops-fee-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const out = document.getElementById("ops-fee-result");
    try {
      const res = await apiFetch("/api/v1/deliveries/calculate-fee", {
        method: "POST",
        body: JSON.stringify({
          to_district_id: Number(document.getElementById("fee-district").value),
          to_ward_code: document.getElementById("fee-ward").value.trim(),
          weight_gram: Number(document.getElementById("fee-weight").value),
        }),
      });
      const d = res.data || {};
      out.classList.remove("hidden");
      out.innerHTML = `<b>${escapeHtml(d.provider)}</b>: <span class="text-rose-600 font-bold">${formatVND(d.shipping_fee)}</span> — ${escapeHtml(d.note || "")}`;
    } catch (err) {
      showToast(`Lỗi tính cước (${err.status}): ${err.message}`, "error");
    }
  });

  // Hộp mô phỏng GHN Webhook
  const logBox = document.getElementById("sim-callback-log");
  const sendGhnWebhook = async (statusVal, overrideToken = null) => {
    const code = document.getElementById("sim-ghn-code")?.value.trim();
    const token = overrideToken ?? (document.getElementById("sim-ghn-token")?.value.trim() || "");
    if (!code) {
      showToast("Vui lòng nhập hoặc nạp mã vận đơn GHN trước.", "warning");
      return;
    }
    opsState.lastWebhookOrderCode = code;
    if (overrideToken === null) opsState.lastWebhookToken = token;

    try {
      const resp = await fetch(`${API_BASE}/api/v1/deliveries/ghn-webhook`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-GHN-Token": token,
        },
        body: JSON.stringify({ OrderCode: code, Status: statusVal }),
      });
      const body = await resp.json().catch(() => ({}));
      const logText = `[GHN WEBHOOK: ${statusVal}] HTTP ${resp.status}\n${JSON.stringify(body, null, 2)}`;
      opsState.lastCallbackLog = logText;
      if (logBox) {
        logBox.classList.remove("hidden");
        logBox.textContent = logText;
      }

      if (resp.ok) {
        showToast(body.message || "Đã xử lý GHN Webhook", "success");
        await loadOperationsPortal();
        document.getElementById("btn-reload-store")?.click();
      } else {
        showToast(`Webhook bị từ chối (${resp.status}): ${body.message || body.error_code}`, "error");
      }
    } catch (err) {
      showToast(`Lỗi gửi Webhook: ${err.message}`, "error");
    }
  };

  document.querySelectorAll("[data-sim-ghn]").forEach((btn) => {
    btn.addEventListener("click", () => sendGhnWebhook(btn.dataset.simGhn));
  });
  document.getElementById("btn-sim-ghn-bad-token")?.addEventListener("click", () => {
    sendGhnWebhook("delivered", "WRONG_GHN_TOKEN");
  });

  // Hộp mô phỏng VNPay IPN
  const triggerVnpaySim = async (tamper) => {
    let url = document.getElementById("sim-vnpay-url")?.value.trim();
    if (!url) {
      showToast("Chưa có URL IPN mock. Hãy bấm Thanh toán VNPay ở tab Đơn của tôi trước.", "warning");
      return;
    }
    if (tamper) {
      url = url.replace(/vnp_SecureHash=[^&]+/, "vnp_SecureHash=INVALID_SIGNATURE_TEST");
    }
    try {
      const resp = await fetch(resolveApiUrl(url));
      const body = await resp.json().catch(() => ({}));
      const logText = `[VNPAY IPN ${tamper ? "SAI CHỮ KÝ" : "HỢP LỆ"}] HTTP ${resp.status}\n${JSON.stringify(body, null, 2)}`;
      opsState.lastCallbackLog = logText;
      if (logBox) {
        logBox.classList.remove("hidden");
        logBox.textContent = logText;
      }
      showToast(`VNPay IPN trả về RspCode ${body.RspCode}: ${body.Message}`, body.RspCode === "00" ? "success" : "info");
      if (body.RspCode === "00") {
        await loadOperationsPortal();
      }
    } catch (err) {
      showToast(`Lỗi gọi VNPay IPN: ${err.message}`, "error");
    }
  };

  document.getElementById("btn-sim-ipn-valid")?.addEventListener("click", () => triggerVnpaySim(false));
  document.getElementById("btn-sim-ipn-tamper")?.addEventListener("click", () => triggerVnpaySim(true));
}

/* ============================================================================
 * 4. ĐĂNG KÝ SỰ KIỆN DÙNG CHUNG
 * ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  window.addEventListener("soa:pay-order", (e) => {
    if (e.detail?.orderId) handlePayOrder(e.detail.orderId);
  });

  window.addEventListener("soa:track-order", (e) => {
    if (e.detail?.orderId) handleTrackOrder(e.detail.orderId);
  });

  window.addEventListener("soa:view-change", (e) => {
    if (e.detail?.view === "operations") {
      loadOperationsPortal();
    }
  });

  window.addEventListener("soa:auth-change", () => {
    const opsSection = document.getElementById("view-operations");
    if (opsSection && !opsSection.classList.contains("hidden")) {
      loadOperationsPortal();
    }
  });
});