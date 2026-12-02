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

const iamState = {
  users: [],
  permissions: [],
};

function hasPrimeValue(permProduct, primeValue) {
  try {
    const p = BigInt(permProduct);
    const q = BigInt(primeValue);
    return p >= 1n && q >= 2n && p % q === 0n;
  } catch {
    return false;
  }
}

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
        <span class="text-[11px] text-blue-600 font-medium">${escapeHtml(auth.user.role_name || "Người dùng")} • Mã quyền: <span class="font-mono">${escapeHtml(auth.user.perm_product)}</span></span>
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

function updateIamLivePreview() {
  const previewBox = document.getElementById("iam-live-preview");
  const userSelect = document.getElementById("iam-target-user");
  const permSelect = document.getElementById("iam-target-permission");
  if (!previewBox || !userSelect || !permSelect) return;

  const user = iamState.users.find((u) => String(u.id) === String(userSelect.value));
  const perm = iamState.permissions.find((p) => String(p.code) === String(permSelect.value));

  if (!user || !perm) {
    previewBox.innerHTML = `Chọn tài khoản và chức năng để xem trước trạng thái quyền hiện tại.`;
    return;
  }

  const alreadyHas = hasPrimeValue(user.perm_product, perm.prime_value);
  const currentVal = BigInt(user.perm_product);
  const primeVal = BigInt(perm.prime_value);

  if (alreadyHas) {
    const afterRevoke = currentVal / primeVal;
    previewBox.innerHTML = `
      <div class="flex flex-wrap items-center gap-2">
        <span class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-semibold text-[11px]">ĐANG CÓ QUYỀN NÀY</span>
        <span class="text-slate-700"><b>${escapeHtml(user.email)}</b> đã được phép thực hiện chức năng này.</span>
      </div>
      <p class="text-slate-500">
        • Bấm <b>Thu hồi quyền (Revoke)</b> để khóa lại chức năng này (<code>${currentVal} ÷ ${primeVal} = ${afterRevoke}</code>).
      </p>
    `;
  } else {
    const afterGrant = currentVal * primeVal;
    previewBox.innerHTML = `
      <div class="flex flex-wrap items-center gap-2">
        <span class="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-semibold text-[11px]">CHƯA CÓ QUYỀN NÀY</span>
        <span class="text-slate-700"><b>${escapeHtml(user.email)}</b> hiện chưa có chức năng này.</span>
      </div>
      <p class="text-slate-500">
        • Bấm <b>Cấp quyền (Grant)</b> để mở khóa chức năng này (<code>${currentVal} × ${primeVal} = ${afterGrant}</code>).
      </p>
    `;
  }
}

function renderUserPermissionBadges(permProduct) {
  const matched = iamState.permissions.filter((p) => hasPrimeValue(permProduct, p.prime_value));
  if (matched.length === 0) return `<span class="text-xs text-slate-400">Chưa có quyền</span>`;
  return `
    <div class="flex flex-wrap gap-1 max-w-md">
      ${matched
        .map(
          (p) =>
            `<span title="${escapeHtml(p.description)}" class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[11px] font-mono">${p.code}</span>`
        )
        .join("")}
    </div>
  `;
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
    iamState.permissions = permissions;
    iamState.users = users;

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

    permSelect.innerHTML = permissions
      .map(
        (p) =>
          `<option value="${p.code}">[${p.code}] ${escapeHtml(p.description)} — Số nguyên tố ${p.prime_value}</option>`
      )
      .join("");

    document.getElementById("iam-users-tbody").innerHTML = users
      .map(
        (u) => `
        <tr class="hover:bg-slate-50 align-middle">
          <td class="py-2.5 pr-3">
            <p class="font-medium text-slate-900">${escapeHtml(u.email)}</p>
            <p class="text-[11px] font-mono text-slate-400" title="${escapeHtml(u.id)}">ID: ${escapeHtml(String(u.id).slice(0, 8))}...</p>
          </td>
          <td class="py-2.5 pr-3 font-medium text-slate-700">${escapeHtml(u.role_name)}</td>
          <td class="py-2.5 pr-3 font-mono font-semibold text-blue-600">${escapeHtml(u.perm_product)}</td>
          <td class="py-2.5 pr-3">${renderUserPermissionBadges(u.perm_product)}</td>
          <td class="py-2.5 text-right">
            <button data-pick-user="${escapeHtml(u.id)}" class="px-3 py-1 rounded-lg bg-slate-100 hover:bg-blue-50 hover:text-blue-600 text-xs font-medium">
              Chọn sửa quyền
            </button>
          </td>
        </tr>`
      )
      .join("");

    userSelect.innerHTML = users
      .map(
        (u) =>
          `<option value="${escapeHtml(u.id)}">${escapeHtml(u.email)} — ${escapeHtml(u.role_name)}</option>`
      )
      .join("");

    if (prevUserId && users.some((u) => String(u.id) === String(prevUserId))) {
      userSelect.value = prevUserId;
    }
    if (prevPermCode && permissions.some((p) => String(p.code) === String(prevPermCode))) {
      permSelect.value = prevPermCode;
    }

    updateIamLivePreview();

    document.querySelectorAll("[data-pick-user]").forEach((btn) => {
      btn.addEventListener("click", () => {
        userSelect.value = btn.dataset.pickUser;
        updateIamLivePreview();
        document
          .getElementById("iam-update-perm-form")
          ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        showToast("Đã chọn tài khoản vào mục Cấp & Thu hồi quyền", "info");
      });
    });
  } catch (err) {
    showToast(`Lỗi tải dữ liệu phân quyền: ${err.message}`, "error");
  }
}

async function handlePermissionChange(action) {
  const userId = document.getElementById("iam-target-user").value;
  const permissionCode = Number(document.getElementById("iam-target-permission").value);
  if (!userId || !permissionCode) {
    showToast("Vui lòng chọn đầy đủ tài khoản và chức năng", "warning");
    return;
  }

  try {
    const res = await apiFetch(`/api/v1/auth/users/${userId}/permissions`, {
      method: "PATCH",
      body: JSON.stringify({ action, permission_code: permissionCode }),
    });
    const d = res.data;
    const isGrant = action === "GRANT";
    const op = isGrant ? "×" : "÷";
    const actionLabel = isGrant ? "Cấp quyền" : "Thu hồi quyền";
    const mathBox = document.getElementById("iam-math-result");
    mathBox.classList.remove("hidden");
    mathBox.innerHTML = `
      <p class="font-semibold text-slate-900">
        Đã ${actionLabel.toLowerCase()} mã ${d.permission_code} cho ${escapeHtml(d.email)}
      </p>
      <p class="mt-1 font-mono text-slate-700">
        Mã tích quyền: ${d.old_perm_product} ${op} ${d.prime_value} ➔ <b class="text-blue-700">${d.new_perm_product}</b>
        ${
          String(d.old_perm_product) === String(d.new_perm_product)
            ? `<span class="font-sans text-slate-500"> • Không đổi vì tài khoản ${isGrant ? "đã có sẵn" : "chưa có"} quyền này.</span>`
            : ""
        }
      </p>
    `;
    showToast(`${actionLabel} thành công!`, "success");
    await loadIamDashboard(userId);
  } catch (err) {
    showToast(`Không thể cập nhật quyền: ${err.message}`, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  renderAuthUI();

  document.querySelectorAll("[data-nav]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.nav));
  });
  document.getElementById("btn-logo-home").addEventListener("click", () => switchView("store"));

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
      showToast(`Đăng nhập thành công: ${res.data.user.email}`, "success");

      if (hasPrime(31)) {
        switchView("iam");
      } else {
        switchView("store");
      }
      window.dispatchEvent(new CustomEvent("soa:auth-change"));
    } catch (err) {
      showToast(`Đăng nhập thất bại: ${err.message}`, "error");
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
      showToast(`Đăng ký thất bại: ${err.message}`, "error");
    }
  });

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
      showToast(`Đã tạo tài khoản ${res.data.email}`, "success");
      e.target.reset();
      await loadIamDashboard(res.data.id);
    } catch (err) {
      showToast(`Không tạo được tài khoản: ${err.message}`, "error");
    }
  });

  document.getElementById("iam-target-user")?.addEventListener("change", updateIamLivePreview);
  document.getElementById("iam-target-permission")?.addEventListener("change", updateIamLivePreview);
  document.getElementById("btn-iam-grant").addEventListener("click", () => handlePermissionChange("GRANT"));
  document.getElementById("btn-iam-revoke").addEventListener("click", () => handlePermissionChange("REVOKE"));
  document.getElementById("btn-reload-iam").addEventListener("click", () => loadIamDashboard());

  window.addEventListener("soa:view-change", (e) => {
    if (e.detail?.view === "iam") {
      loadIamDashboard();
    }
  });
});