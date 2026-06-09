# -*- coding: utf-8 -*-
from typing import Any, Dict


def share_dict(row, current_user_id: int | None = None) -> Dict[str, Any]:
    is_owner = current_user_id is not None and row["user_id"] == current_user_id
    author = "匿名用户" if row["anonymous"] else (row["display_name"] or row["account"])
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "author": author,
        "author_id": None if row["anonymous"] and not is_owner else row["user_id"],
        "report_id": row["report_id"],
        "likes": row["likes"],
        "comment_count": row["comment_count"],
        "anonymous": bool(row["anonymous"]),
        "is_hidden": bool(row["is_hidden"]),
        "is_owner": is_owner,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
