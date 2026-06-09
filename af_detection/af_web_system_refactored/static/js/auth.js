const accountRe = /^\d{11}$/;
const passwordRe = /^\d{6,}$/;

function validAccount(account) { return accountRe.test(account); }
function validPassword(password) { return passwordRe.test(password); }

async function login() {
  const account = $('account').value.trim();
  const password = $('password').value.trim();
  if (!validAccount(account)) return toast('账号必须是11位数字');
  if (!validPassword(password)) return toast('密码必须是至少6位数字');
  try {
    await api('/api/login', { method: 'POST', body: JSON.stringify({ account, password }) });
    toast('登录成功');
    setTimeout(() => location.href = '/home', 300);
  } catch (e) { toast(e.message); }
}

function openRegisterModal() {
  $('registerModal').classList.remove('hidden');
  $('regAccount').value = '';
  $('regDisplayName').value = '';
  $('regPassword').value = '';
  $('regPassword2').value = '';
  setTimeout(() => $('regAccount').focus(), 100);
}
function closeRegisterModal() { $('registerModal').classList.add('hidden'); }

async function register() {
  const account = $('regAccount').value.trim();
  const display_name = $('regDisplayName').value.trim();
  const password = $('regPassword').value.trim();
  const password2 = $('regPassword2').value.trim();
  if (!validAccount(account)) return toast('注册账号必须是11位数字');
  if (!display_name || display_name.length > 20) return toast('用户名/昵称长度应为1到20个字符');
  if (!validPassword(password)) return toast('注册密码必须是至少6位数字');
  if (password !== password2) return toast('两次输入的密码不一致');
  try {
    await api('/api/register', { method: 'POST', body: JSON.stringify({ account, password, display_name }) });
    toast('注册成功，请在登录框中登录');
    closeRegisterModal();
    $('account').value = account;
    $('password').value = '';
    $('password').focus();
  } catch (e) { toast(e.message); }
}

async function checkAlreadyLoggedIn() {
  try {
    await api('/api/me');
    location.href = '/home';
  } catch (_) {}
}

document.addEventListener('DOMContentLoaded', () => {
  $('loginBtn').onclick = login;
  $('openRegisterBtn').onclick = openRegisterModal;
  $('registerSubmitBtn').onclick = register;
  $('registerCancelBtn').onclick = closeRegisterModal;
  $('registerModalClose').onclick = closeRegisterModal;
  $('registerModal').onclick = (e) => { if (e.target.id === 'registerModal') closeRegisterModal(); };
  checkAlreadyLoggedIn();
});
