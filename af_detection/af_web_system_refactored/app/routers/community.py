# -*- coding: utf-8 -*-
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.db.database import get_conn, now_str
from app.dependencies import require_user
from app.schemas.community import ShareBody, CommentBody, ShareVisibilityBody
from app.services.community_service import share_dict

router = APIRouter(prefix="/api", tags=["community"])


def _notify(conn, user_id: int, actor_id: int, type_: str, content: str, share_id: int | None = None, comment_id: int | None = None):
    if user_id == actor_id:
        return
    conn.execute(
        "INSERT INTO notifications(user_id, actor_id, type, share_id, comment_id, content, is_read, created_at) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
        (user_id, actor_id, type_, share_id, comment_id, content, now_str()),
    )


@router.post("/shares")
def api_create_share(body: ShareBody, user: Dict[str, Any] = Depends(require_user)):
    title = body.title.strip()
    content = body.content.strip()
    if not title or not content:
        raise HTTPException(status_code=400, detail="标题和内容不能为空")

    if body.report_id is not None:
        with get_conn() as conn:
            row = conn.execute("SELECT id FROM reports WHERE id=? AND user_id=?", (body.report_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="只能分享自己的报告")

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO shares(user_id, report_id, title, content, anonymous, likes, is_hidden, is_deleted, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?, ?)
            """,
            (user["id"], body.report_id, title, content, int(body.anonymous), now_str(), now_str()),
        )
        share_id = int(cur.lastrowid)
    return {"ok": True, "share_id": share_id}


@router.get("/shares")
def api_list_shares(user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.*, u.account, u.display_name,
                   (SELECT COUNT(*) FROM comments c WHERE c.share_id=s.id AND c.is_deleted=0) AS comment_count
            FROM shares s JOIN users u ON s.user_id=u.id
            WHERE s.is_deleted=0 AND s.is_hidden=0
            ORDER BY s.id DESC
            """
        ).fetchall()
    return {"shares": [share_dict(r, user["id"]) for r in rows]}


@router.get("/my/shares")
def api_my_shares(user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.*, u.account, u.display_name,
                   (SELECT COUNT(*) FROM comments c WHERE c.share_id=s.id AND c.is_deleted=0) AS comment_count
            FROM shares s JOIN users u ON s.user_id=u.id
            WHERE s.is_deleted=0 AND s.user_id=?
            ORDER BY s.id DESC
            """,
            (user["id"],),
        ).fetchall()
    return {"shares": [share_dict(r, user["id"]) for r in rows]}


@router.get("/shares/{share_id}")
def api_share_detail(share_id: int, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT s.*, u.account, u.display_name,
                   (SELECT COUNT(*) FROM comments c WHERE c.share_id=s.id AND c.is_deleted=0) AS comment_count
            FROM shares s JOIN users u ON s.user_id=u.id
            WHERE s.id=? AND s.is_deleted=0
            """,
            (share_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="分享不存在")
        if row["is_hidden"] and row["user_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="分享不存在")
        comments = conn.execute(
            """
            SELECT c.*, u.account, u.display_name
            FROM comments c JOIN users u ON c.user_id=u.id
            WHERE c.share_id=? AND c.is_deleted=0
            ORDER BY c.id ASC
            """,
            (share_id,),
        ).fetchall()
    data = share_dict(row, user["id"])
    data["comments"] = [
        {
            "id": c["id"],
            "author": c["display_name"] or c["account"],
            "content": c["content"],
            "created_at": c["created_at"],
        }
        for c in comments
    ]
    return {"share": data}


@router.patch("/shares/{share_id}/visibility")
def api_set_share_visibility(share_id: int, body: ShareVisibilityBody, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE shares SET is_hidden=?, updated_at=? WHERE id=? AND user_id=? AND is_deleted=0",
            (int(body.hidden), now_str(), share_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="帖子不存在或无权操作")
    return {"ok": True, "hidden": body.hidden}


@router.delete("/shares/{share_id}")
def api_delete_share(share_id: int, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE shares SET is_deleted=1, updated_at=? WHERE id=? AND user_id=? AND is_deleted=0",
            (now_str(), share_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="帖子不存在或无权删除")
    return {"ok": True}


@router.post("/shares/{share_id}/like")
def api_like_share(share_id: int, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        share = conn.execute("SELECT * FROM shares WHERE id=? AND is_deleted=0 AND is_hidden=0", (share_id,)).fetchone()
        if not share:
            raise HTTPException(status_code=404, detail="分享不存在")
        existed = conn.execute("SELECT 1 FROM share_likes WHERE share_id=? AND user_id=?", (share_id, user["id"])).fetchone()
        if existed:
            return {"ok": True, "liked": True, "message": "你已经点过赞"}
        conn.execute("INSERT INTO share_likes(share_id, user_id, created_at) VALUES (?, ?, ?)", (share_id, user["id"], now_str()))
        conn.execute("UPDATE shares SET likes=likes+1, updated_at=? WHERE id=?", (now_str(), share_id))
        _notify(conn, share["user_id"], user["id"], "like", f"{user['display_name']} 点赞了你的帖子《{share['title']}》", share_id=share_id)
    return {"ok": True, "liked": True}


@router.post("/shares/{share_id}/comments")
def api_comment_share(share_id: int, body: CommentBody, user: Dict[str, Any] = Depends(require_user)):
    content = body.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="评论不能为空")
    with get_conn() as conn:
        share = conn.execute("SELECT * FROM shares WHERE id=? AND is_deleted=0 AND is_hidden=0", (share_id,)).fetchone()
        if not share:
            raise HTTPException(status_code=404, detail="分享不存在")
        cur = conn.execute(
            "INSERT INTO comments(share_id, user_id, content, is_deleted, created_at) VALUES (?, ?, ?, 0, ?)",
            (share_id, user["id"], content, now_str()),
        )
        comment_id = int(cur.lastrowid)
        _notify(conn, share["user_id"], user["id"], "comment", f"{user['display_name']} 评论了你的帖子《{share['title']}》", share_id=share_id, comment_id=comment_id)
    return {"ok": True, "comment_id": comment_id}
