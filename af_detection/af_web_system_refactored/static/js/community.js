let selectedShareId = null;

async function createShare() {
  const title = $('shareTitle').value.trim();
  const content = $('shareContent').value.trim();
  if (!title || !content) return toast('请填写标题和内容');
  const reportId = $('shareTitle').dataset.reportId ? Number($('shareTitle').dataset.reportId) : null;
  try {
    await api('/api/shares', { method: 'POST', body: JSON.stringify({ title, content, anonymous: $('shareAnon').checked, report_id: reportId }) });
    toast('分享已发布');
    $('shareTitle').value = ''; $('shareContent').value = ''; $('shareAnon').checked = false; delete $('shareTitle').dataset.reportId;
    loadShares(); loadMyShares();
  } catch (e) { toast(e.message); }
}

function shareItemHtml(s, includeOwnerActions=false) {
  const status = s.is_hidden ? '<span class="status-pill hidden-post">已隐藏</span>' : '<span class="status-pill">公开</span>';
  const actions = includeOwnerActions ? `<div class="actions">
    <button class="ghost" onclick="event.stopPropagation(); setShareHidden(${s.id}, ${!s.is_hidden})">${s.is_hidden ? '取消隐藏' : '隐藏'}</button>
    <button class="danger" onclick="event.stopPropagation(); deleteShare(${s.id})">删除</button>
  </div>` : '';
  return `<div class="list-item" onclick="loadShareDetail(${s.id})">
    <div class="list-title">${s.title} ${includeOwnerActions ? status : ''}</div>
    <div class="list-meta">${s.author} · ${s.created_at} · ${s.likes} 赞 · ${s.comment_count} 评论</div>
    <p>${s.content.slice(0, 90)}${s.content.length > 90 ? '...' : ''}</p>${actions}
  </div>`;
}

async function loadShares() {
  try {
    const data = await api('/api/shares');
    $('shareList').innerHTML = data.shares.length ? data.shares.map(s => shareItemHtml(s)).join('') : '<div class="muted">暂无公开分享。</div>';
  } catch (e) { toast(e.message); }
}
async function loadMyShares() {
  try {
    const data = await api('/api/my/shares');
    $('myShareList').innerHTML = data.shares.length ? data.shares.map(s => shareItemHtml(s, true)).join('') : '<div class="muted">你还没有发布帖子。</div>';
  } catch (e) { toast(e.message); }
}

window.loadShareDetail = async function(id) {
  selectedShareId = id;
  try {
    const data = await api(`/api/shares/${id}`);
    const s = data.share;
    $('shareDetail').classList.remove('hidden');
    $('shareDetail').innerHTML = `<h2>${s.title}</h2>
      <p class="muted">${s.author} · ${s.created_at} · ${s.likes} 赞</p>
      <p>${s.content}</p>
      <div class="actions"><button onclick="likeShare(${s.id})">点赞</button></div>
      <div class="comment-box"><h3>评论</h3>
      <div>${s.comments.map(c => `<div class="list-item"><b>${c.author}</b> <span class="muted">${c.created_at}</span><p>${c.content}</p></div>`).join('') || '<p class="muted">暂无评论</p>'}</div>
      <div class="actions"><input id="commentInput" placeholder="写一条评论" /><button onclick="commentShare(${s.id})">发布评论</button></div></div>`;
  } catch (e) { toast(e.message); }
}

window.likeShare = async function(id) {
  try { await api(`/api/shares/${id}/like`, { method: 'POST' }); toast('已点赞'); loadShareDetail(id); loadShares(); loadMyShares(); }
  catch (e) { toast(e.message); }
}
window.commentShare = async function(id) {
  const content = $('commentInput').value.trim();
  if (!content) return toast('评论不能为空');
  try { await api(`/api/shares/${id}/comments`, { method: 'POST', body: JSON.stringify({ content }) }); toast('评论已发布'); loadShareDetail(id); loadShares(); loadMyShares(); }
  catch (e) { toast(e.message); }
}
window.setShareHidden = async function(id, hidden) {
  try { await api(`/api/shares/${id}/visibility`, { method: 'PATCH', body: JSON.stringify({ hidden }) }); toast(hidden ? '帖子已隐藏' : '帖子已恢复公开'); loadShares(); loadMyShares(); }
  catch (e) { toast(e.message); }
}
window.deleteShare = async function(id) {
  if (!confirm('确定删除这条帖子吗？')) return;
  try { await api(`/api/shares/${id}`, { method: 'DELETE' }); toast('帖子已删除'); loadShares(); loadMyShares(); if (selectedShareId === id) $('shareDetail').classList.add('hidden'); }
  catch (e) { toast(e.message); }
}

document.addEventListener('DOMContentLoaded', async () => {
  bindCommon('community');
  await requireLogin();
  const params = new URLSearchParams(location.search);
  if (params.get('shareReport')) {
    $('shareTitle').value = `我的房颤检测报告：${params.get('diagnosis') || ''}`;
    $('shareContent').value = `我刚完成一次 ECG 房颤检测，结果为：${params.get('diagnosis') || ''}。这里分享一下检测体验和健康管理记录。`;
    $('shareTitle').dataset.reportId = params.get('shareReport');
  }
  $('createShareBtn').onclick = createShare;
  loadShares(); loadMyShares();
});
