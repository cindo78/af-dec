# -*- coding: utf-8 -*-
import io
from typing import Any, Dict

import numpy as np
from fastapi import HTTPException


def parse_ecg_text(content: bytes, filename: str) -> np.ndarray:
    """解析用户上传的 CSV/TXT 单通道 ECG。支持逗号、空格、换行分隔。"""
    text = content.decode("utf-8", errors="ignore").strip()
    if not text:
        raise HTTPException(status_code=400, detail="文件为空")

    arr = None
    for delimiter in [",", None]:
        try:
            arr_try = np.genfromtxt(io.StringIO(text), delimiter=delimiter, dtype=np.float32)
            arr_try = np.asarray(arr_try, dtype=np.float32)
            if arr_try.size > 0:
                arr = arr_try
                break
        except Exception:
            continue

    if arr is None or arr.size == 0:
        raise HTTPException(status_code=400, detail="无法解析 ECG 文件，请上传 CSV/TXT 数值文件")

    if arr.ndim == 2:
        if 1 in arr.shape:
            arr = arr.reshape(-1)
        else:
            arr = arr[:, 0]
    else:
        arr = arr.reshape(-1)

    arr = arr[np.isfinite(arr)]
    if arr.size < 10:
        raise HTTPException(status_code=400, detail="有效 ECG 数据太少")
    return arr.astype(np.float32)


def make_signal_preview(raw_ecg: np.ndarray, fs: int, max_points: int = 6000) -> Dict[str, Any]:
    x = np.asarray(raw_ecg, dtype=np.float32).reshape(-1)
    step = max(1, int(np.ceil(len(x) / max_points)))
    idx = np.arange(0, len(x), step)
    y = x[idx]
    t = idx / float(fs)
    return {
        "fs": fs,
        "length": int(len(x)),
        "duration_sec": float(len(x) / float(fs)),
        "downsample_step": int(step),
        "time": t.astype(float).tolist(),
        "value": y.astype(float).tolist(),
    }


def health_advice(diagnosis: str, confidence: float, n_segments: int) -> str:
    if diagnosis == "房颤":
        return (
            f"系统检测到疑似房颤风险，置信度约 {confidence:.2%}，共识别到 {n_segments} 段疑似异常区间。"
            "建议尽快携带完整心电记录咨询心内科医生，必要时进一步进行动态心电图检查。"
            "本系统结果仅作辅助筛查，不能替代医生诊断。"
        )
    return (
        f"本次检测未发现明显房颤风险，模型置信度约 {confidence:.2%}。"
        "若仍存在心悸、胸闷、头晕等症状，建议继续监测并咨询医生。"
        "本系统结果仅作辅助筛查，不能替代医生诊断。"
    )
