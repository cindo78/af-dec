# -*- coding: utf-8 -*-
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.db.database import get_conn
from app.dependencies import require_user

router = APIRouter(prefix="/api", tags=["notifications"])


@router.get("/notifications")
def api_notifications(user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT n.*, u.display_name AS actor_name, u.account AS actor_account
            FROM notifications n LEFT JOIN users u ON n.actor_id=u.id
            WHERE n.user_id=?
            ORDER BY n.id DESC
            LIMIT 100
            """,
            (user["id"],),
        ).fetchall()
        unread = conn.execute("SELECT COUNT(*) AS c FROM notifications WHERE user_id=? AND is_read=0", (user["id"],)).fetchone()["c"]
    return {
        "unread": unread,
        "notifications": [
            {
                "id": r["id"],
                "type": r["type"],
                "content": r["content"],
                "share_id": r["share_id"],
                "comment_id": r["comment_id"],
                "is_read": bool(r["is_read"]),
                "created_at": r["created_at"],
                "actor": r["actor_name"] or r["actor_account"],
            }
            for r in rows
        ],
    }


@router.post("/notifications/{notification_id}/read")
def api_mark_notification_read(notification_id: int, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        cur = conn.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (notification_id, user["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="通知不存在")
    return {"ok": True}


@router.post("/notifications/read-all")
def api_mark_all_read(user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user["id"],))
    return {"ok": True}
