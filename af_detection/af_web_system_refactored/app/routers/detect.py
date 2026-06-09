# -*- coding: utf-8 -*-
import os
from typing import Any, Dict

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.db.database import get_conn, json_dumps, now_str
from app.dependencies import require_user
from app.services.ecg_service import parse_ecg_text, make_signal_preview, health_advice
from model_service import detector_service

router = APIRouter(prefix="/api", tags=["detect"])


@router.post("/detect")
async def api_detect(
    file: UploadFile = File(...),
    fs: int = Form(300),
    threshold: float = Form(0.5),
    save_report: int = Form(1),
    user: Dict[str, Any] = Depends(require_user),
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in [".csv", ".txt"]:
        raise HTTPException(status_code=400, detail="目前 Web 上传仅支持 .csv/.txt 单通道 ECG 文件")

    content = await file.read()
    raw_ecg = parse_ecg_text(content, file.filename or "ecg.txt")

    try:
        result = detector_service.detect(raw_ecg, fs=fs, threshold=threshold)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"模型推理失败：{exc}")

    confidence = float(result["af_probability"] if result["label"] == 1 else 1.0 - result["af_probability"])
    signal_preview = make_signal_preview(raw_ecg, fs=fs)
    advice = health_advice(result["diagnosis"], confidence, len(result.get("af_segments", [])))

    report = {
        "user": {"id": user["id"], "display_name": user["display_name"], "account": user["account"]},
        "filename": file.filename,
        "detect_time": now_str(),
        "signal_info": {"length": int(len(raw_ecg)), "fs": int(fs), "duration_sec": float(len(raw_ecg) / float(fs))},
        "diagnosis": result["diagnosis"],
        "label": result["label"],
        "af_probability": float(result["af_probability"]),
        "confidence": confidence,
        "threshold": float(threshold),
        "n_windows": result["n_windows"],
        "positive_window_count": result["positive_window_count"],
        "positive_window_ratio": result["positive_window_ratio"],
        "af_segments": result.get("af_segments", []),
        "windows": result.get("windows", []),
        "signal_preview": signal_preview,
        "advice": advice,
    }

    report_id = None
    if save_report:
        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO reports(
                    user_id, title, diagnosis, label, confidence, signal_length, fs, n_windows,
                    af_segments_json, windows_json, signal_preview_json, advice, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user["id"],
                    f"{file.filename or 'ECG'} - {result['diagnosis']}",
                    result["diagnosis"],
                    int(result["label"]),
                    confidence,
                    int(len(raw_ecg)),
                    int(fs),
                    int(result["n_windows"]),
                    json_dumps(report["af_segments"]),
                    json_dumps(report["windows"]),
                    json_dumps(signal_preview),
                    advice,
                    report["detect_time"],
                ),
            )
            report_id = int(cur.lastrowid)
            report["id"] = report_id

    return {"ok": True, "report_id": report_id, "report": report}
