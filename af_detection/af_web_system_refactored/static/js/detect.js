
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

let currentReport = null;

function renderDetectReport(report) {
  currentReport = report;
  $('detectResult').classList.remove('hidden');
  const conf = report.confidence ?? 0;
  $('diagTitle').textContent = `诊断结果：${report.diagnosis}`;
  $('diagMeta').textContent = `置信度 ${(conf * 100).toFixed(2)}% · 窗口数 ${report.n_windows} · 阳性窗口比例 ${(report.positive_window_ratio * 100).toFixed(2)}%`;
  $('diagBadge').textContent = report.diagnosis;
  $('diagBadge').classList.toggle('danger', report.label === 1);
  drawECG($('ecgCanvas'), report.signal_preview, report.af_segments);
  const segs = report.af_segments || [];
  $('segmentList').innerHTML = segs.length ? segs.map((s, i) =>
    `<span class="segment-item">片段${i + 1}: ${s.start_time_sec.toFixed(2)}s - ${s.end_time_sec.toFixed(2)}s，概率 ${s.max_probability.toFixed(3)}</span>`
  ).join('') : '<span class="muted">未标注到明显疑似房颤区间。</span>';
}

async function runDetect() {
  const file = $('ecgFile').files[0];
  if (!file) return toast('请选择 CSV/TXT 心电文件');
  const fd = new FormData();
  fd.append('file', file);
  fd.append('fs', $('fsInput').value || '300');
  fd.append('threshold', $('thresholdInput').value || '0.5');
  fd.append('save_report', '1');
  $('detectBtn').disabled = true;
  $('detectBtn').textContent = '检测中...';
  try {
    const data = await api('/api/detect', { method: 'POST', body: fd });
    toast('检测完成，报告已保存');
    renderDetectReport(data.report);
  } catch (e) { toast(e.message); }
  finally { $('detectBtn').disabled = false; $('detectBtn').textContent = '上传并检测'; }
}

document.addEventListener('DOMContentLoaded', async () => {
  bindCommon('detect');
  await requireLogin();
  $('detectBtn').onclick = runDetect;
  $('shareCurrentBtn').onclick = () => {
    if (!currentReport || !currentReport.id) return toast('请先完成一次检测');
    location.href = `/community?shareReport=${currentReport.id}&diagnosis=${encodeURIComponent(currentReport.diagnosis)}`;
  };
});
