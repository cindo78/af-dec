
function drawECG(canvas, signal, segments) {
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const time = signal.time || [];
  const value = signal.value || [];
  if (time.length < 2 || value.length < 2) {
    ctx.fillStyle = '#64748b';
    ctx.fillText('无可绘制的 ECG 信号', 20, 30);
    return;
  }
  const tMin = time[0];
  const tMax = time[time.length - 1];
  let yMin = Math.min(...value);
  let yMax = Math.max(...value);
  if (yMax === yMin) { yMax += 1; yMin -= 1; }
  const pad = 35;
  const xScale = (t) => pad + (t - tMin) / (tMax - tMin) * (w - 2 * pad);
  const yScale = (y) => h - pad - (y - yMin) / (yMax - yMin) * (h - 2 * pad);
  ctx.strokeStyle = '#e2e8f0'; ctx.lineWidth = 1;
  for (let i = 0; i <= 8; i++) { const x = pad + i * (w - 2 * pad) / 8; ctx.beginPath(); ctx.moveTo(x, pad); ctx.lineTo(x, h - pad); ctx.stroke(); }
  for (let i = 0; i <= 5; i++) { const y = pad + i * (h - 2 * pad) / 5; ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w - pad, y); ctx.stroke(); }
  ctx.fillStyle = 'rgba(220, 38, 38, 0.18)';
  (segments || []).forEach(seg => {
    const s = Math.max(seg.start_time_sec, tMin);
    const e = Math.min(seg.end_time_sec, tMax);
    if (e <= tMin || s >= tMax) return;
    ctx.fillRect(xScale(s), pad, xScale(e) - xScale(s), h - 2 * pad);
  });
  ctx.strokeStyle = '#111827'; ctx.lineWidth = 1.2; ctx.beginPath();
  ctx.moveTo(xScale(time[0]), yScale(value[0]));
  for (let i = 1; i < time.length; i++) ctx.lineTo(xScale(time[i]), yScale(value[i]));
  ctx.stroke();
  ctx.fillStyle = '#64748b'; ctx.font = '12px sans-serif';
  ctx.fillText(`${tMin.toFixed(1)}s`, pad, h - 10);
  ctx.fillText(`${tMax.toFixed(1)}s`, w - pad - 40, h - 10);
  ctx.fillText('红色区域：疑似房颤片段', pad, 20);
}

async function loadReports() {
  try {
    const data = await api('/api/reports');
    const list = $('reportList');
    if (!data.reports.length) { list.innerHTML = '<div class="muted">暂无历史报告。</div>'; return; }
    list.innerHTML = data.reports.map(r => `
      <div class="list-item" onclick="loadReportDetail(${r.id})">
        <div class="list-title">${r.title}</div>
        <div class="list-meta">${r.created_at} · ${r.diagnosis} · 置信度 ${(r.confidence * 100).toFixed(2)}%</div>
      </div>`).join('');
  } catch (e) { toast(e.message); }
}

window.loadReportDetail = async function(id) {
  try {
    const data = await api(`/api/reports/${id}`);
    const r = data.report;
    $('reportDetail').classList.remove('muted');
    $('reportDetail').innerHTML = `
      <div class="report-kv"><b>报告编号</b><span>${r.id}</span></div>
      <div class="report-kv"><b>检测时间</b><span>${r.created_at}</span></div>
      <div class="report-kv"><b>诊断结果</b><span>${r.diagnosis}</span></div>
      <div class="report-kv"><b>置信度</b><span>${(r.confidence * 100).toFixed(2)}%</span></div>
      <div class="report-kv"><b>信号长度</b><span>${r.signal_length} 点，采样率 ${r.fs}Hz</span></div>
      <div class="report-kv"><b>窗口数量</b><span>${r.n_windows}</span></div>
      <div class="report-kv"><b>房颤片段</b><span>${(r.af_segments || []).length} 段</span></div>
      <div class="report-kv"><b>健康建议</b><span>${r.advice}</span></div>
      <canvas id="detailCanvas" width="760" height="300"></canvas>
      <div class="actions"><button class="secondary" onclick="shareReport(${r.id}, '${r.diagnosis}')">分享报告</button><button class="danger" onclick="deleteReport(${r.id})">删除报告</button></div>`;
    drawECG($('detailCanvas'), r.signal_preview, r.af_segments);
  } catch (e) { toast(e.message); }
}

window.deleteReport = async function(id) {
  if (!confirm('确定删除这份报告吗？')) return;
  try { await api(`/api/reports/${id}`, { method: 'DELETE' }); toast('报告已删除'); $('reportDetail').innerHTML = '请选择左侧报告查看详情。'; loadReports(); }
  catch (e) { toast(e.message); }
}
window.shareReport = (id, diagnosis) => location.href = `/community?shareReport=${id}&diagnosis=${encodeURIComponent(diagnosis)}`;

async function updateProfile() {
  const display_name = $('newDisplayName').value.trim() || null;
  const password = $('newPassword').value.trim() || null;
  if (!display_name && !password) return toast('请输入要修改的内容');
  if (password && !/^\d{6,}$/.test(password)) return toast('新密码必须是至少6位数字');
  try {
    await api('/api/me', { method: 'PUT', body: JSON.stringify({ display_name, password }) });
    toast('个人信息已更新');
    $('newDisplayName').value = ''; $('newPassword').value = '';
    await requireLogin();
  } catch (e) { toast(e.message); }
}

document.addEventListener('DOMContentLoaded', async () => {
  bindCommon('reports');
  const user = await requireLogin();
  $('accountText').textContent = user.account;
  $('displayNameText').textContent = user.display_name;
  $('updateProfileBtn').onclick = updateProfile;
  loadReports();
});
