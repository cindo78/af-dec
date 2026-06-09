let currentUser = null;
const $ = (id) => document.getElementById(id);

function toast(msg) {
  const t = $('toast');
  if (!t) return alert(msg);
  t.textContent = msg;
  t.classList.remove('hidden');
  setTimeout(() => t.classList.add('hidden'), 3200);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    credentials: 'include',
    headers: options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || '请求失败');
  return data;
}

async function requireLogin() {
  try {
    const data = await api('/api/me');
    currentUser = data.user;
    const status = $('userStatus');
    if (status) status.textContent = `已登录：${currentUser.display_name}`;
    return currentUser;
  } catch (e) {
    location.href = '/login';
  }
}

async function logout() {
  try { await api('/api/logout', { method: 'POST' }); } catch (_) {}
  location.href = '/login';
}

function setActiveNav(key) {
  document.querySelectorAll('[data-nav]').forEach(a => {
    a.classList.toggle('active', a.dataset.nav === key);
  });
}

function bindCommon(navKey) {
  setActiveNav(navKey);
  const btn = $('logoutBtn');
  if (btn) btn.onclick = logout;
}
