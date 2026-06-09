document.addEventListener('DOMContentLoaded', async () => {
  bindCommon('home');
  await requireLogin();
});
