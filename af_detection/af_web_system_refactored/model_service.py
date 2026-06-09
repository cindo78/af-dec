# -*- coding: utf-8 -*-
"""
model_service.py
对 afdec.py 的 AFDetector 进行延迟加载封装，避免应用启动时找不到模型直接崩溃。
"""
import os
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from afdec import AFDetector

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = BASE_DIR / "models" / "best_model.pt"


class DetectorService:
    def __init__(self):
        self.detector: Optional[AFDetector] = None
        self.loaded_path: Optional[str] = None
        self.loaded_fs: Optional[int] = None

    def get_detector(self, model_path: Optional[str] = None, fs: int = 300) -> AFDetector:
        path = Path(model_path or os.environ.get("AF_MODEL_PATH") or DEFAULT_MODEL_PATH)
        if not path.exists():
            raise FileNotFoundError(
                f"未找到模型文件：{path}。请把训练好的模型放到 models/best_model.pt，"
                "或设置环境变量 AF_MODEL_PATH 指向你的模型。"
            )
        path_str = str(path)
        if self.detector is None or self.loaded_path != path_str or self.loaded_fs != fs:
            self.detector = AFDetector(model_path=path_str, fs=fs)
            self.loaded_path = path_str
            self.loaded_fs = fs
        return self.detector

    def detect(self, raw_ecg: np.ndarray, fs: int = 300, threshold: float = 0.5) -> Dict[str, Any]:
        detector = self.get_detector(fs=fs)
        return detector.detect(raw_ecg, threshold=threshold)


detector_service = DetectorService()
