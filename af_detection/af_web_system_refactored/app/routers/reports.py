# -*- coding: utf-8 -*-
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.db.database import get_conn
from app.dependencies import require_user
from app.services.report_service import report_summary, report_detail

router = APIRouter(prefix="/api", tags=["reports"])


@router.get("/reports")
def api_reports(user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM reports WHERE user_id=? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
    return {"reports": [report_summary(r) for r in rows]}


@router.get("/reports/{report_id}")
def api_report_detail(report_id: int, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM reports WHERE id=? AND user_id=?",
            (report_id, user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="报告不存在")
    return {"report": report_detail(row)}


@router.delete("/reports/{report_id}")
def api_delete_report(report_id: int, user: Dict[str, Any] = Depends(require_user)):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM reports WHERE id=? AND user_id=?", (report_id, user["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="报告不存在")
    return {"ok": True}
