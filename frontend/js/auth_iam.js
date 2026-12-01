import {
  apiFetch,
  clearAuth,
  escapeHtml,
  getAuth,
  hasPrime,
  saveAuth,
  showToast,
  switchView,
} from "./api.js";

function renderMobileRoleBar() {
  const mobileBar = document.getElementById("mobile-role-bar");
  const desktopNav = document.getElementById("role-navbar");
  if (!mobileBar || !desktopNav) return;

  const visibleButtons = Array.from(desktopNav.querySelectorAll("[data-nav]")).filter(
    (btn) => !btn.classList.contains("hidden")
  );

  mobileBar.innerHTML = visibleButtons
    .map((btn) => {
      const isActive = btn.classList.contains("bg-blue-50");
      return `
        <button
          type="button"
          data-nav="${escapeHtml(btn.dataset.nav)}"
          class="px-2.5 py-1 rounded-lg ${
            isActive
              ? "bg-blue-50 text-blue-600 font-semibold"
              : "text-slate-600 hover:bg-slate-100"
          }"
        >
          ${escapeHtml(btn.textContent.trim())}
        </button>`;
    })
    .join("");

  mobileBar.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.nav));
  });
}

function renderAuthUI() {
  const auth = getAuth();
  const authArea = document.getElementById("auth-area");
  const btnCart = document.getElementById("btn-open-cart");

  // Ẩn/hiện thanh điều hướng bằng phép chia lấy dư số nguyên tố (KHÔNG dùng chuỗi role)
  document.getElementById("nav-my-orders").classList.toggle("hidden", !hasPrime(11));
  document
    .getElementById("nav-inventory")
    .classList.toggle("hidden", !(hasPrime(3) || hasPrime(5)));
  document
    .getElementById("nav-operations")
    .classList.toggle("hidden", !(hasPrime(13) || hasPrime(19) || hasPrime(29)));
  document.getElementById("nav-iam").classList.toggle("hidden", !hasPrime(31));
  btnCart.classList.toggle("hidden", !hasPrime(7));

  renderMobileRoleBar();

  if (auth?.user) {
    authArea.innerHTML = `
      <div class="hidden sm:flex flex-col items-end leading-tight">
        <span class="text-xs font-semibold text-slate-800">${escapeHtml(auth.user.email)}</span>
        <span class="text-[11px] font-mono text-blue-600">${escapeHtml(auth.user.role_name || "User")} • perm=${escapeHtml(auth.user.perm_product)}</span>
      </div>
      <button id="btn-logout" class="px-3 py-1.5 rounded-full border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-100">
        Đăng xuất
      </button>
    `;
    document.getElementById("btn-logout").addEventListener("click", () => {
      clearAuth();
      showToast("Đã đăng xuất tài khoản", "info");
      renderAuthUI();
      switchView("store");
      window.dispatchEvent(new CustomEvent("soa:auth-change"));
    });
  } else {
    authArea.innerHTML = `
      <button id="btn-open-auth" class="px-4 py-1.5 rounded-full bg-slate-900 text-white text-sm font-medium hover:bg-slate-700">
        Đăng nhập
      </button>
    `;
    document.getElementById("btn-open-auth").addEventListener("click", openAuthModal);
  }
}

function openAuthModal() {
  document.getElementById("auth-modal").classList.remove("hidden");
}

function closeAuthModal() {
  document.getElementById("auth-modal").classList.add("hidden");
}

function toggleAuthTab(mode) {
  const isLogin = mode === "login";
  document.getElementById("login-form").classList.toggle("hidden", !isLogin);
  document.getElementById("register-form").classList.toggle("hidden", isLogin);

  const tabLogin = document.getElementById("tab-login");
  const tabReg = document.getElementById("tab-register");
  tabLogin.className = isLogin
    ? "flex-1 py-2 rounded-xl bg-blue-50 text-blue-600 font-semibold text-sm"
    : "flex-1 py-2 rounded-xl text-slate-500 font-medium text-sm hover:bg-slate-50";
  tabReg.className = !isLogin
    ? "flex-1 py-2 rounded-xl bg-blue-50 text-blue-600 font-semibold text-sm"
    : "flex-1 py-2 rounded-xl text-slate-500 font-medium text-sm hover:bg-slate-50";
}

async function loadIamDashboard(preserveUserId = null) {
  if (!hasPrime(31)) return;
  const userSelect = document.getElementById("iam-target-user");
  const permSelect = document.getElementById("iam-target-permission");
  const prevUserId = preserveUserId ?? userSelect?.value ?? "";
  const prevPermCode = permSelect?.value ?? "";

  try {
    const [permRes, usersRes] = await Promise.all([
      apiFetch("/api/v1/auth/permissions"),
      apiFetch("/api/v1/auth/users"),
    ]);

    const permissions = permRes.data || [];
    const users = usersRes.data || [];

    // 1. Render bảng ánh xạ mã quyền 1000+ <-> Số nguyên tố
    document.getElementById("iam-permissions-tbody").innerHTML = permissions
      .map(
        (p) => `
        <tr class="hover:bg-slate-50">
          <td class="py-2.5 pr-3 font-mono font-semibold text-blue-600">${p.code}</td>
          <td class="py-2.5 pr-3 font-mono font-bold text-slate-900">${p.prime_value}</td>
          <td class="py-2.5 pr-3"><span class="px-2 py-0.5 rounded-md bg-slate-100 text-xs">${escapeHtml(p.service_domain)}</span></td>
          <td class="py-2.5 text-slate-600">${escapeHtml(p.description)}</td>
        </tr>`
      )
      .join("");

    // Dropdown mã quyền
    permSelect.innerHTML = permissions
      .map(
        (p) =>
          `<option value="${p.code}">[${p.code} | Prime ${p.prime_value}] ${escapeHtml(p.description)}</option>`
      )
      .join("");

    // 2. Render bảng tài khoản
    document.getElementById("iam-users-tbody").innerHTML = users
      .map(
        (u) => `
        <tr class="hover:bg-slate-50">
          <td class="py-2.5 pr-3 font-medium text-slate-900">${escapeHtml(u.email)}</td>
          <td class="py-2.5 pr-3">${escapeHtml(u.role_name)} (#${u.role_id})</td>
          <td class="py-2.5 pr-3 font-mono font-semibold text-blue-600">${escapeHtml(u.perm_product)}</td>
          <td class="py-2.5 pr-3 font-mono text-xs text-slate-400">${escapeHtml(u.id)}</td>
          <td class="py-2.5 text-right">
            <button data-pick-user="${escapeHtml(u.id)}" class="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-blue-50 hover:text-blue-600 text-xs font-medium">
              Chọn
            </button>
          </td>
        </tr>`
      )
      .join("");

    // Dropdown tài khoản
    userSelect.innerHTML = users
      .map(
        (u) =>
          `<option value="${escapeHtml(u.id)}">${escapeHtml(u.email)} — ${escapeHtml(u.role_name)} (perm=${escapeHtml(u.perm_product)})</option>`
      )
      .join("");

    // Giữ lại đúng tài khoản và mã quyền đang chọn sau khi reload
    if (prevUserId && users.some((u) => String(u.id) === String(prevUserId))) {
      userSelect.value = prevUserId;
    }
    if (prevPermCode && permissions.some((p) => String(p.code) === String(prevPermCode))) {
      permSelect.value = prevPermCode;
    }

    document.querySelectorAll("[data-pick-user]").forEach((btn) => {
      btn.addEventListener("click", () => {
        userSelect.value = btn.dataset.pickUser;
        showToast("Đã chọn tài khoản vào biểu mẫu cấp/thu hồi quyền", "info");
      });
    });
  } catch (err) {
    showToast(`Lỗi tải dữ liệu IAM (${err.status}): ${err.message}`, "error");
  }
}

async function handlePermissionChange(action) {
  const userId = document.getElementById("iam-target-user").value;
  const permissionCode = Number(document.getElementById("iam-target-permission").value);
  if (!userId || !permissionCode) {
    showToast("Vui lòng chọn đầy đủ tài khoản và mã quyền", "warning");
    return;
  }

  try {
    const res = await apiFetch(`/api/v1/auth/users/${userId}/permissions`, {
      method: "PATCH",
      body: JSON.stringify({ action, permission_code: permissionCode }),
    });
    const d = res.data;
    const op = action === "GRANT" ? "×" : "÷";
    const mathBox = document.getElementById("iam-math-result");
    mathBox.classList.remove("hidden");
    mathBox.innerHTML = `
      <strong>${escapeHtml(d.email)}</strong> | ${action} mã <b>${d.permission_code}</b> (Prime <b>${d.prime_value}</b>)<br/>
      Kết quả toán học: <code>${d.old_perm_product}</code> ${op} <code>${d.prime_value}</code> ➔ <code class="text-blue-700 font-bold">${d.new_perm_product}</code>
      ${d.old_perm_product === d.new_perm_product ? " <i>(Lũy đẳng — không thay đổi vì đã có/chưa có quyền này)</i>" : ""}
    `;
    showToast(`Đã ${action} quyền ${d.permission_code} thành công!`, "success");
    await loadIamDashboard(userId);
  } catch (err) {
    showToast(`Lỗi ${action} (${err.status}): ${err.message}`, "error");
  }
}

// Khởi tạo sự kiện khi DOM sẵn sàng
document.addEventListener("DOMContentLoaded", () => {
  renderAuthUI();

  // Sự kiện chuyển tab
  document.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.nav));
  });
  document.getElementById("btn-logo-home").addEventListener("click", () => switchView("store"));

  // Modal Đăng nhập / Đăng ký
  document.getElementById("btn-close-auth").addEventListener("click", closeAuthModal);
  document.getElementById("tab-login").addEventListener("click", () => toggleAuthTab("login"));
  document.getElementById("tab-register").addEventListener("click", () => toggleAuthTab("register"));

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;
    try {
      const res = await apiFetch("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      saveAuth(res.data);
      closeAuthModal();
      renderAuthUI();
      showToast(`Xin chào ${res.data.user.email} (perm=${res.data.user.perm_product})`, "success");

      // Nếu là IAM_Admin thì chuyển thẳng vào Cổng IAM (vẫn có thể bấm thử tab Cửa hàng để test 403)
      if (hasPrime(31)) {
        switchView("iam");
      } else {
        switchView("store");
      }
      window.dispatchEvent(new CustomEvent("soa:auth-change"));
    } catch (err) {
      showToast(`Đăng nhập thất bại (${err.status}): ${err.message}`, "error");
    }
  });

  document.getElementById("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("reg-email").value.trim();
    const password = document.getElementById("reg-password").value;
    try {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      showToast("Đăng ký thành công! Vui lòng đăng nhập.", "success");
      document.getElementById("login-email").value = email;
      document.getElementById("login-password").value = "";
      toggleAuthTab("login");
    } catch (err) {
      showToast(`Đăng ký thất bại (${err.status}): ${err.message}`, "error");
    }
  });

  // Form IAM tạo nhân sự
  document.getElementById("iam-create-user-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/v1/auth/users", {
        method: "POST",
        body: JSON.stringify({
          email: document.getElementById("iam-new-email").value.trim(),
          password: document.getElementById("iam-new-password").value,
          role_id: Number(document.getElementById("iam-new-role").value),
        }),
      });
      showToast(`Đã tạo ${res.data.email} (perm=${res.data.perm_product})`, "success");
      e.target.reset();
      await loadIamDashboard(res.data.id);
    } catch (err) {
      showToast(`Không tạo được tài khoản (${err.status}): ${err.message}`, "error");
    }
  });

  document.getElementById("btn-iam-grant").addEventListener("click", () => handlePermissionChange("GRANT"));
  document.getElementById("btn-iam-revoke").addEventListener("click", () => handlePermissionChange("REVOKE"));
  document.getElementById("btn-reload-iam").addEventListener("click", () => loadIamDashboard());

  window.addEventListener("soa:view-change", (e) => {
    if (e.detail?.view === "iam") {
      loadIamDashboard();
    }
  });
});