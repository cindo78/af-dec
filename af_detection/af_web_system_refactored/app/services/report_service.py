# -*- coding: utf-8 -*-
from typing import Any, Dict
from app.db.database import json_loads


def report_summary(row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "diagnosis": row["diagnosis"],
        "label": row["label"],
        "confidence": row["confidence"],
        "signal_length": row["signal_length"],
        "fs": row["fs"],
        "n_windows": row["n_windows"],
        "created_at": row["created_at"],
    }


def report_detail(row) -> Dict[str, Any]:
    data = report_summary(row)
    data.update({
        "af_segments": json_loads(row["af_segments_json"], []),
        "windows": json_loads(row["windows_json"], []),
        "signal_preview": json_loads(row["signal_preview_json"], {}),
        "advice": row["advice"],
    })
    return data
