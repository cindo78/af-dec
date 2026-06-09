async function loadNotifications() {
  try {
    const data = await api('/api/notifications');
    $('unreadCount').textContent = data.unread;
    $('notificationList').innerHTML = data.notifications.length ? data.notifications.map(n => `
      <div class="list-item notification-item ${n.is_read ? '' : 'unread'}">
        <div class="list-title">${n.type === 'like' ? '点赞通知' : '评论通知'} ${n.is_read ? '' : '<span class="status-pill">未读</span>'}</div>
        <div class="list-meta">${n.created_at}</div>
        <p>${n.content}</p>
        <div class="actions">
          ${n.share_id ? `<button class="ghost" onclick="location.href='/community?openShare=${n.share_id}'">查看帖子</button>` : ''}
          ${n.is_read ? '' : `<button onclick="markRead(${n.id})">标为已读</button>`}
        </div>
      </div>`).join('') : '<div class="muted">暂无通知。</div>';
  } catch (e) { toast(e.message); }
}
window.markRead = async function(id) { try { await api(`/api/notifications/${id}/read`, { method: 'POST' }); loadNotifications(); } catch (e) { toast(e.message); } }
async function markAllRead() { try { await api('/api/notifications/read-all', { method: 'POST' }); toast('已全部标为已读'); loadNotifications(); } catch (e) { toast(e.message); } }

document.addEventListener('DOMContentLoaded', async () => {
  bindCommon('notifications');
  await requireLogin();
  $('markAllReadBtn').onclick = markAllRead;
  loadNotifications();
});
