# -*- coding: utf-8 -*-
"""
afdec.py
========
一个自包含的房颤（AF）检测推理文件。

功能：
1. 输入原始单导联 ECG 信号；
2. 自动完成归一化、滑窗、4 通道滤波构造、知识特征构造；
3. 加载训练好的 ECGNet 模型；
4. 输出房颤检测结果、房颤概率、窗口级概率；
5. 可选输出房颤疑似区间标注，并可保存标注图。

典型用法：
    from afdec import AFDetector

    detector = AFDetector("res/ECGNet_xxx/model/best_model.pt")
    result = detector.detect(raw_ecg, threshold=0.5)

命令行用法：
    python afdec.py --model res/ECGNet_xxx/model/best_model.pt --input one_ecg.npy
    python afdec.py --model best_model.pt --input one_ecg.csv --plot af_mark.png --json result.json

说明：
- 该文件整合了 ecgnet.py 中推理所需的 Net/BaseNet 结构；
- 整合了 util.py 中推理所需的 ECG 预处理与知识特征计算；
- 不包含训练、验证、画 ROC/PRC 等离线实验代码；
- 若你的模型是 torch.save(model) 保存的完整对象，本文件通过模块别名兼容原 ecgnet.Net 的反序列化。
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


# 兼容 torch.save(model) 时记录的模块名 ecgnet.Net / ecgnet.BaseNet。
# 只使用 afdec.py 一个文件时，torch.load 仍可找到 Net 和 BaseNet。
sys.modules.setdefault("ecgnet", sys.modules[__name__])


# ============================================================
# 1. 模型结构：来自 ecgnet.py 的推理必要部分
# ============================================================
class Net(nn.Module):
    def __init__(self, n_channel: int = 4, n_dim: int = 3000, n_split: int = 50):
        super(Net, self).__init__()

        self.n_channel = n_channel
        self.n_dim = n_dim
        self.n_split = n_split
        self.n_class = 2

        self.base_net_0 = BaseNet(self.n_dim, self.n_split)
        self.base_net_1 = BaseNet(self.n_dim, self.n_split)
        self.base_net_2 = BaseNet(self.n_dim, self.n_split)
        self.base_net_3 = BaseNet(self.n_dim, self.n_split)

        self.out_size = 8
        self.att_channel_dim = 2
        self.W_att_channel = nn.Parameter(torch.randn(self.out_size + 1, self.att_channel_dim))
        self.v_att_channel = nn.Parameter(torch.randn(self.att_channel_dim, 1))

        self.fc = nn.Linear(self.out_size, self.n_class)

        # 与原 ecgnet.py 保持一致：多头通道注意力。
        self.attn_layer = nn.MultiheadAttention(embed_dim=self.out_size, num_heads=2)

    def forward(
        self,
        x_0, x_1, x_2, x_3,
        k_beat_0, k_beat_1, k_beat_2, k_beat_3,
        k_rhythm_0, k_rhythm_1, k_rhythm_2, k_rhythm_3,
        k_freq,
    ):
        x_0, alpha_0, beta_0 = self.base_net_0(x_0, k_beat_0, k_rhythm_0)
        x_1, alpha_1, beta_1 = self.base_net_1(x_1, k_beat_1, k_rhythm_1)
        x_2, alpha_2, beta_2 = self.base_net_2(x_2, k_beat_2, k_rhythm_2)
        x_3, alpha_3, beta_3 = self.base_net_3(x_3, k_beat_3, k_rhythm_3)

        x = torch.stack([x_0, x_1, x_2, x_3], dim=1)  # [batch, 4, 8]
        batch_size, n_channel, feat_dim = x.shape

        # k_freq 输入为 [4, batch, 1]，转成 [batch, 4, 1] 后与 x 广播相加。
        k_freq = k_freq.permute(1, 0, 2)

        if k_freq.size(1) != x.size(1):
            k_freq = F.adaptive_avg_pool1d(
                k_freq.permute(0, 2, 1), x.size(1)
            ).permute(0, 2, 1)

        x_enhanced = x + k_freq  # [batch, 4, 8]

        x_input = x_enhanced.permute(1, 0, 2)  # [4, batch, 8]
        attn_out, attn_weights = self.attn_layer(x_input, x_input, x_input)
        attn_out = attn_out.permute(1, 0, 2)  # [batch, 4, 8]

        # 与原代码一致：最终使用 gama 对 4 个分支特征加权求和。
        gama = torch.mean(attn_out, dim=2, keepdim=True)  # [batch, 4, 1]
        gama = torch.sigmoid(gama)
        x_fused = torch.sum(gama * x, dim=1)  # [batch, 8]

        logits = self.fc(x_fused)
        pred = F.softmax(logits, dim=1)

        att_dic = {
            "alpha_0": alpha_0, "beta_0": beta_0,
            "alpha_1": alpha_1, "beta_1": beta_1,
            "alpha_2": alpha_2, "beta_2": beta_2,
            "alpha_3": alpha_3, "beta_3": beta_3,
            "gama": gama,
            "x_fused": x_fused,
            "logits": logits,
        }

        return pred, att_dic


class BaseNet(nn.Module):
    def __init__(self, n_dim: int, n_split: int):
        super(BaseNet, self).__init__()

        self.n_dim = n_dim
        self.n_split = n_split
        self.n_seg = int(n_dim / n_split)

        self.conv_out_channels = 64
        self.conv_kernel_size = 32
        self.conv_stride = 2
        self.conv = nn.Conv1d(
            in_channels=1,
            out_channels=self.conv_out_channels,
            kernel_size=self.conv_kernel_size,
            stride=self.conv_stride,
        )
        self.conv_k = nn.Conv1d(
            in_channels=1,
            out_channels=1,
            kernel_size=self.conv_kernel_size,
            stride=self.conv_stride,
        )

        self.att_cnn_dim = 8
        self.W_att_cnn = nn.Parameter(torch.randn(self.conv_out_channels + 1, self.att_cnn_dim))
        self.v_att_cnn = nn.Parameter(torch.randn(self.att_cnn_dim, 1))

        self.rnn_hidden_size = 32
        self.lstm = nn.LSTM(
            input_size=self.conv_out_channels,
            hidden_size=self.rnn_hidden_size,
            num_layers=1,
            batch_first=True,
            bidirectional=True,
        )

        self.att_rnn_dim = 8
        self.W_att_rnn = nn.Parameter(torch.randn(2 * self.rnn_hidden_size + 1, self.att_rnn_dim))
        self.v_att_rnn = nn.Parameter(torch.randn(self.att_rnn_dim, 1))

        self.do = nn.Dropout(p=0.5)
        self.out_size = 8
        self.fc = nn.Linear(2 * self.rnn_hidden_size, self.out_size)

    def forward(self, x, k_beat, k_rhythm):
        batch_size = x.size(0)

        # [batch, 3000] -> [batch * 60, 1, 50]
        x = x.view(-1, self.n_split).unsqueeze(1)
        k_beat = k_beat.view(-1, self.n_split).unsqueeze(1)

        x = F.relu(self.conv(x))
        k_beat = F.relu(self.conv_k(k_beat))

        # CNN attention
        x = x.permute(0, 2, 1)          # [batch*60, conv_len, 64]
        k_beat = k_beat.permute(0, 2, 1)  # [batch*60, conv_len, 1]
        tmp_x = torch.cat((x, k_beat), dim=-1)

        e = torch.matmul(tmp_x, self.W_att_cnn)
        e = torch.matmul(torch.tanh(e), self.v_att_cnn)

        n1 = torch.exp(e)
        n2 = torch.sum(torch.exp(e), dim=1, keepdim=True)
        alpha = torch.div(n1, n2)

        x = torch.sum(torch.mul(alpha, x), dim=1)  # [batch*60, 64]

        # RNN attention
        x = x.view(batch_size, self.n_seg, -1)      # [batch, 60, 64]
        k_rhythm = k_rhythm.unsqueeze(-1)           # [batch, 60, 1]

        o, _ = self.lstm(x)                         # [batch, 60, 64]
        tmp_o = torch.cat((o, k_rhythm), dim=-1)

        e = torch.matmul(tmp_o, self.W_att_rnn)
        e = torch.matmul(torch.tanh(e), self.v_att_rnn)

        n1 = torch.exp(e)
        n2 = torch.sum(torch.exp(e), dim=1, keepdim=True)
        beta = torch.div(n1, n2)                    # [batch, 60, 1]

        x = torch.sum(torch.mul(beta, o), dim=1)    # [batch, 64]
        x = F.relu(self.fc(x))
        x = self.do(x)

        return x, alpha, beta


# ============================================================
# 2. ECG 预处理：来自 util.py 的推理必要部分
# ============================================================
def _require_scipy_signal():
    try:
        from scipy.signal import butter, lfilter, periodogram
        return butter, lfilter, periodogram
    except Exception as exc:
        raise ImportError(
            "afdec.py 的 ECG 滤波和频域特征计算需要 scipy。请先安装：pip install scipy"
        ) from exc


def normalize_signal(x: np.ndarray, eps: float = 1e-8) -> np.ndarray:
    """与训练阶段一致的 z-score 归一化。"""
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    std = float(np.std(x))
    mean = float(np.mean(x))
    if std < eps:
        return x - mean
    return (x - mean) / std


def filter_channel(x: np.ndarray, fs: int = 300) -> np.ndarray:
    """
    将单导联 ECG 窗口转换为 4 通道：
        0: 原始归一化信号
        1: 低频漂移成分
        2: ECG 主要频带成分
        3: 高频噪声/高频成分
    返回：[4, len(x)]
    """
    butter, lfilter, _ = _require_scipy_signal()

    x = np.asarray(x, dtype=np.float32).reshape(-1)

    ecg_band = (0.5, 50)
    wander = (0.001, 0.5)
    noise = 50

    bandpass_list = [wander, ecg_band]
    highpass_list = [noise]

    nyquist_freq = 0.5 * fs
    filter_order = 1
    out_list = [x]

    for low_hz, high_hz in bandpass_list:
        low = low_hz / nyquist_freq
        high = high_hz / nyquist_freq
        b, a = butter(filter_order, [low, high], btype="band")
        out_list.append(lfilter(b, a, x))

    for high_hz in highpass_list:
        high = high_hz / nyquist_freq
        b, a = butter(filter_order, high, btype="high")
        out_list.append(lfilter(b, a, x))

    return np.asarray(out_list, dtype=np.float32)


def slide_windows(
    raw_ecg: np.ndarray,
    window_size: int = 3000,
    stride: int = 500,
    normalize: bool = True,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    将一条 ECG 切成多个窗口。

    返回：
        windows: [N, window_size]
        starts:  [N]，每个窗口在原始信号中的起点采样点
    """
    x = np.asarray(raw_ecg, dtype=np.float32).reshape(-1)
    if normalize:
        x = normalize_signal(x)

    if x.size < window_size:
        pad_len = window_size - x.size
        x = np.pad(x, (0, pad_len), mode="constant")

    starts = list(range(0, x.size - window_size + 1, stride))
    if not starts:
        starts = [0]

    windows = np.stack([x[s:s + window_size] for s in starts]).astype(np.float32)
    return windows, np.asarray(starts, dtype=np.int64)


def build_multichannel_windows(windows: np.ndarray, fs: int = 300) -> np.ndarray:
    """
    windows: [N, 3000]
    return:  [N, 4, 3000]
    """
    windows = np.asarray(windows, dtype=np.float32)
    out = [filter_channel(w, fs=fs) for w in windows]
    return np.asarray(out, dtype=np.float32)


def compute_beat(X: np.ndarray) -> np.ndarray:
    """
    X: [N, 4, 3000]
    return: [N, 4, 3000]
    """
    X = np.asarray(X, dtype=np.float32)
    out = np.zeros_like(X, dtype=np.float32)
    out[:, :, 1:] = np.abs(np.diff(X, axis=2))
    return out


def compute_rhythm(X: np.ndarray, n_split: int = 50) -> np.ndarray:
    """
    X: [N, 4, 3000]
    return: [N, 4, 60]，每 50 点一段的标准差
    """
    X = np.asarray(X, dtype=np.float32)
    if X.shape[2] % n_split != 0:
        raise ValueError(f"窗口长度 {X.shape[2]} 不能被 n_split={n_split} 整除。")

    cnt_split = int(X.shape[2] / n_split)
    pieces = X.reshape(X.shape[0], X.shape[1], cnt_split, n_split)
    return np.std(pieces, axis=3).astype(np.float32)


def compute_freq(X: np.ndarray, fs: int = 300) -> np.ndarray:
    """
    X: [N, 4, 3000]
    return: [N, 4, 1]，周期图功率和
    """
    _, _, periodogram = _require_scipy_signal()

    X = np.asarray(X, dtype=np.float32)
    out = np.zeros((X.shape[0], X.shape[1], 1), dtype=np.float32)
    for i in range(X.shape[0]):
        for j in range(X.shape[1]):
            _, pxx_den = periodogram(X[i, j, :], fs)
            out[i, j, 0] = np.sum(pxx_den)
    return out


def prepare_model_inputs(
    raw_ecg: np.ndarray,
    fs: int = 300,
    window_size: int = 3000,
    stride: int = 500,
    n_split: int = 50,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    原始 ECG -> 模型输入。

    返回格式均与 ecgnet.py 推理阶段一致：
        X:        [4, N, 3000]
        K_beat:   [4, N, 3000]
        K_rhythm: [4, N, 60]
        K_freq:   [4, N, 1]
        starts:   [N]
    """
    windows, starts = slide_windows(raw_ecg, window_size=window_size, stride=stride, normalize=True)

    # 先得到训练保存时的格式 [N, 4, L]
    X_ncl = build_multichannel_windows(windows, fs=fs)

    K_beat_ncl = compute_beat(X_ncl)
    K_rhythm_ncs = compute_rhythm(X_ncl, n_split=n_split)
    K_freq_nc1 = compute_freq(X_ncl, fs=fs)

    # 再转成模型 forward 使用的格式 [4, N, L]
    X = np.swapaxes(X_ncl, 0, 1).astype(np.float32)
    K_beat = np.swapaxes(K_beat_ncl, 0, 1).astype(np.float32)
    K_rhythm = np.swapaxes(K_rhythm_ncs, 0, 1).astype(np.float32)
    K_freq = np.swapaxes(K_freq_nc1, 0, 1).astype(np.float32)

    return X, K_beat, K_rhythm, K_freq, starts


# ============================================================
# 3. 房颤检测封装
# ============================================================
class AFDetector:
    """
    房颤检测器。

    最常用：
        detector = AFDetector("best_model.pt")
        result = detector.detect(raw_ecg)
    """

    def __init__(
        self,
        model_path: str,
        device: Optional[str] = None,
        fs: int = 300,
        window_size: int = 3000,
        stride: int = 500,
        n_split: int = 50,
        threshold: float = 0.5,
        aggregation: str = "mean",
    ):
        self.model_path = model_path
        self.fs = int(fs)
        self.window_size = int(window_size)
        self.stride = int(stride)
        self.n_split = int(n_split)
        self.threshold = float(threshold)
        self.aggregation = aggregation

        self.device = torch.device(
            device if device is not None else ("cuda" if torch.cuda.is_available() else "cpu")
        )

        self.model = self._load_model(model_path)
        self.model.to(self.device)
        self.model.eval()

    def _load_model(self, model_path: str) -> nn.Module:
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"模型文件不存在：{model_path}")

        # PyTorch 2.6 起 torch.load 默认 weights_only=True，完整模型对象需要显式关闭。
        try:
            obj = torch.load(model_path, map_location=self.device, weights_only=False)
        except TypeError:
            obj = torch.load(model_path, map_location=self.device)

        if isinstance(obj, nn.Module):
            return obj

        # 兼容 state_dict 或 checkpoint 格式。
        model = Net(n_channel=4, n_dim=self.window_size, n_split=self.n_split)

        if isinstance(obj, dict):
            if "state_dict" in obj:
                state_dict = obj["state_dict"]
            elif "model_state_dict" in obj:
                state_dict = obj["model_state_dict"]
            else:
                state_dict = obj

            cleaned = {}
            for k, v in state_dict.items():
                if k.startswith("module."):
                    k = k[len("module."):]
                cleaned[k] = v

            missing, unexpected = model.load_state_dict(cleaned, strict=False)
            if missing:
                print("[Warning] 加载模型时存在 missing keys:", missing)
            if unexpected:
                print("[Warning] 加载模型时存在 unexpected keys:", unexpected)
            return model

        raise TypeError(f"无法识别的模型文件内容类型：{type(obj)}")

    @staticmethod
    def _ensure_3d(arr: np.ndarray, name: str) -> np.ndarray:
        arr = np.asarray(arr, dtype=np.float32)
        if arr.ndim != 3:
            raise ValueError(f"{name} 必须是三维数组，当前形状为 {arr.shape}")
        if arr.shape[0] != 4 and arr.shape[1] == 4:
            arr = np.swapaxes(arr, 0, 1)
        if arr.shape[0] != 4:
            raise ValueError(f"{name} 的第一维必须为 4，当前形状为 {arr.shape}")
        return arr.astype(np.float32)

    @torch.no_grad()
    def predict_model_inputs(
        self,
        X: np.ndarray,
        K_beat: np.ndarray,
        K_rhythm: np.ndarray,
        K_freq: np.ndarray,
        batch_size: int = 128,
        return_attention: bool = False,
    ) -> Tuple[np.ndarray, Optional[List[Dict[str, np.ndarray]]]]:
        """
        输入已经处理好的模型输入，输出每个窗口的二分类概率。

        pred[:, 0]：非房颤概率
        pred[:, 1]：房颤概率
        """
        X = self._ensure_3d(X, "X")
        K_beat = self._ensure_3d(K_beat, "K_beat")
        K_rhythm = self._ensure_3d(K_rhythm, "K_rhythm")
        K_freq = self._ensure_3d(K_freq, "K_freq")

        n_samples = X.shape[1]
        pred_all: List[np.ndarray] = []
        att_all: List[Dict[str, np.ndarray]] = []

        for start in range(0, n_samples, batch_size):
            end = min(start + batch_size, n_samples)

            batch_input = [
                torch.tensor(X[i, start:end, :], dtype=torch.float32, device=self.device)
                for i in range(4)
            ]
            batch_K_beat = [
                torch.tensor(K_beat[i, start:end, :], dtype=torch.float32, device=self.device)
                for i in range(4)
            ]
            batch_K_rhythm = [
                torch.tensor(K_rhythm[i, start:end, :], dtype=torch.float32, device=self.device)
                for i in range(4)
            ]
            batch_K_freq = torch.tensor(K_freq[:, start:end, :], dtype=torch.float32, device=self.device)

            pred, att_dic = self.model(
                batch_input[0], batch_input[1], batch_input[2], batch_input[3],
                batch_K_beat[0], batch_K_beat[1], batch_K_beat[2], batch_K_beat[3],
                batch_K_rhythm[0], batch_K_rhythm[1], batch_K_rhythm[2], batch_K_rhythm[3],
                batch_K_freq,
            )

            pred_all.append(pred.detach().cpu().numpy())

            if return_attention:
                att_all.append({k: v.detach().cpu().numpy() for k, v in att_dic.items()})

        pred_arr = np.concatenate(pred_all, axis=0)
        return pred_arr, (att_all if return_attention else None)

    def predict_windows(
        self,
        raw_ecg: np.ndarray,
        batch_size: int = 128,
        return_attention: bool = False,
    ) -> Dict[str, Any]:
        """
        输入原始 ECG，返回每个窗口的房颤概率。
        """
        X, K_beat, K_rhythm, K_freq, starts = prepare_model_inputs(
            raw_ecg=raw_ecg,
            fs=self.fs,
            window_size=self.window_size,
            stride=self.stride,
            n_split=self.n_split,
        )

        pred, att = self.predict_model_inputs(
            X, K_beat, K_rhythm, K_freq,
            batch_size=batch_size,
            return_attention=return_attention,
        )

        af_probs = pred[:, 1]
        windows = []
        for i, start in enumerate(starts.tolist()):
            windows.append({
                "index": int(i),
                "start_sample": int(start),
                "end_sample": int(start + self.window_size),
                "start_time_sec": float(start / self.fs),
                "end_time_sec": float((start + self.window_size) / self.fs),
                "non_af_probability": float(pred[i, 0]),
                "af_probability": float(pred[i, 1]),
                "label": int(pred[i, 1] >= self.threshold),
            })

        return {
            "pred": pred,
            "af_probabilities": af_probs,
            "starts": starts,
            "windows": windows,
            "attention": att,
        }

    def _aggregate_record_probability(self, af_probs: np.ndarray) -> float:
        if af_probs.size == 0:
            return 0.0

        if self.aggregation == "mean":
            return float(np.mean(af_probs))
        if self.aggregation == "max":
            return float(np.max(af_probs))
        if self.aggregation == "median":
            return float(np.median(af_probs))
        if self.aggregation == "positive_ratio":
            return float(np.mean(af_probs >= self.threshold))

        raise ValueError(
            "aggregation 只能是 'mean'、'max'、'median' 或 'positive_ratio'"
        )

    def make_af_segments(
        self,
        starts: np.ndarray,
        af_probs: np.ndarray,
        threshold: Optional[float] = None,
        merge_gap_sec: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        基于窗口级房颤概率生成“疑似房颤区间”。

        注意：
        这是窗口级粗标注，不等同于医生逐拍精标注。
        """
        threshold = self.threshold if threshold is None else float(threshold)
        merge_gap_sec = (self.stride / self.fs) if merge_gap_sec is None else float(merge_gap_sec)

        intervals = []
        for start, prob in zip(starts.tolist(), af_probs.tolist()):
            if prob >= threshold:
                intervals.append({
                    "start_sample": int(start),
                    "end_sample": int(start + self.window_size),
                    "start_time_sec": float(start / self.fs),
                    "end_time_sec": float((start + self.window_size) / self.fs),
                    "max_probability": float(prob),
                    "mean_probability": float(prob),
                    "n_windows": 1,
                })

        if not intervals:
            return []

        merged = [intervals[0]]
        for cur in intervals[1:]:
            last = merged[-1]
            gap = cur["start_time_sec"] - last["end_time_sec"]

            if gap <= merge_gap_sec:
                old_n = last["n_windows"]
                new_n = old_n + 1
                last["end_sample"] = max(last["end_sample"], cur["end_sample"])
                last["end_time_sec"] = max(last["end_time_sec"], cur["end_time_sec"])
                last["max_probability"] = max(last["max_probability"], cur["max_probability"])
                last["mean_probability"] = (
                    last["mean_probability"] * old_n + cur["mean_probability"]
                ) / new_n
                last["n_windows"] = new_n
            else:
                merged.append(cur)

        return merged

    def detect(
        self,
        raw_ecg: np.ndarray,
        threshold: Optional[float] = None,
        batch_size: int = 128,
        return_attention: bool = False,
    ) -> Dict[str, Any]:
        """
        输入原始 ECG，直接返回诊断结果。
        """
        if threshold is not None:
            old_threshold = self.threshold
            self.threshold = float(threshold)
        else:
            old_threshold = self.threshold

        try:
            win_res = self.predict_windows(
                raw_ecg=raw_ecg,
                batch_size=batch_size,
                return_attention=return_attention,
            )

            af_probs = win_res["af_probabilities"]
            record_prob = self._aggregate_record_probability(af_probs)

            if self.aggregation == "positive_ratio":
                record_label = int(record_prob > 0)
            else:
                record_label = int(record_prob >= self.threshold)

            segments = self.make_af_segments(
                starts=win_res["starts"],
                af_probs=af_probs,
                threshold=self.threshold,
            )

            return {
                "label": record_label,
                "diagnosis": "房颤" if record_label == 1 else "正常/非房颤",
                "af_probability": float(record_prob),
                "threshold": float(self.threshold),
                "aggregation": self.aggregation,
                "n_windows": int(len(af_probs)),
                "positive_window_count": int(np.sum(af_probs >= self.threshold)),
                "positive_window_ratio": float(np.mean(af_probs >= self.threshold)) if len(af_probs) else 0.0,
                "af_segments": segments,
                "windows": win_res["windows"],
                "attention": win_res["attention"],
            }
        finally:
            self.threshold = old_threshold

    def plot_annotation(
        self,
        raw_ecg: np.ndarray,
        result: Dict[str, Any],
        save_path: str = "af_annotation.png",
        max_points: Optional[int] = None,
    ) -> str:
        """
        保存 ECG 房颤疑似区间标注图。

        红色背景区间代表窗口级疑似房颤区域。
        """
        try:
            import matplotlib.pyplot as plt
        except Exception as exc:
            raise ImportError("绘图需要 matplotlib，请先安装：pip install matplotlib") from exc

        x = np.asarray(raw_ecg, dtype=np.float32).reshape(-1)
        if max_points is not None:
            x = x[:int(max_points)]

        t = np.arange(len(x)) / self.fs

        plt.figure(figsize=(12, 4))
        plt.plot(t, x, linewidth=0.8)

        for seg in result.get("af_segments", []):
            s = seg["start_time_sec"]
            e = seg["end_time_sec"]
            if max_points is not None:
                e = min(e, max_points / self.fs)
            if s <= t[-1]:
                plt.axvspan(s, e, alpha=0.25)

        plt.xlabel("Time (s)")
        plt.ylabel("ECG amplitude")
        plt.title(
            f"AF annotation: {result.get('diagnosis')} "
            f"(AF prob={result.get('af_probability', 0):.4f})"
        )
        plt.tight_layout()
        plt.savefig(save_path, dpi=300)
        plt.close()

        return save_path


# ============================================================
# 4. 文件读取与命令行接口
# ============================================================
def load_ecg_file(path: str) -> np.ndarray:
    """
    读取常见 ECG 文件：
    - .npy
    - .csv / .txt：默认读取第一列或自动拉平成一维
    - .mat：优先读取 key='val'，否则读取第一个数值数组
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"输入文件不存在：{path}")

    ext = os.path.splitext(path)[1].lower()

    if ext == ".npy":
        arr = np.load(path)
    elif ext in [".csv", ".txt"]:
        try:
            arr = np.loadtxt(path, delimiter="," if ext == ".csv" else None)
        except Exception:
            arr = np.loadtxt(path)
    elif ext == ".mat":
        try:
            import scipy.io
        except Exception as exc:
            raise ImportError("读取 .mat 文件需要 scipy：pip install scipy") from exc

        mat = scipy.io.loadmat(path)
        if "val" in mat:
            arr = mat["val"]
        else:
            arr = None
            for k, v in mat.items():
                if k.startswith("__"):
                    continue
                if isinstance(v, np.ndarray) and np.issubdtype(v.dtype, np.number):
                    arr = v
                    break
            if arr is None:
                raise ValueError(f"{path} 中未找到数值型 ECG 数组。")
    else:
        raise ValueError(f"暂不支持的文件格式：{ext}")

    arr = np.asarray(arr, dtype=np.float32)

    # 常见 mat 格式为 [1, L]，取第一行；多列 csv 默认取第一列。
    if arr.ndim == 2:
        if 1 in arr.shape:
            arr = arr.reshape(-1)
        else:
            # 若是 [L, C]，默认取第一列；若是 [C, L] 且 C 很小，默认取第一行。
            if arr.shape[0] <= 12 and arr.shape[1] > arr.shape[0]:
                arr = arr[0, :]
            else:
                arr = arr[:, 0]

    return arr.reshape(-1).astype(np.float32)


def _to_jsonable(obj: Any) -> Any:
    """将 numpy / tensor 类型转为可 JSON 序列化对象。"""
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, (np.float32, np.float64)):
        return float(obj)
    if isinstance(obj, (np.int32, np.int64)):
        return int(obj)
    if isinstance(obj, torch.Tensor):
        return obj.detach().cpu().numpy().tolist()
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_jsonable(v) for v in obj]
    return obj


def main():
    parser = argparse.ArgumentParser(description="ECG 房颤检测推理脚本 afdec.py")
    parser.add_argument("--model", required=True, help="训练好的模型路径，如 best_model.pt 或 model_50.pt")
    parser.add_argument("--input", required=True, help="输入 ECG 文件路径，支持 .npy/.csv/.txt/.mat")
    parser.add_argument("--fs", type=int, default=300, help="采样率，默认 300 Hz")
    parser.add_argument("--window-size", type=int, default=3000, help="窗口长度，默认 3000")
    parser.add_argument("--stride", type=int, default=500, help="滑窗步长，默认 500")
    parser.add_argument("--threshold", type=float, default=0.5, help="房颤判定阈值，默认 0.5")
    parser.add_argument(
        "--aggregation",
        default="mean",
        choices=["mean", "max", "median", "positive_ratio"],
        help="记录级概率聚合方式，默认 mean",
    )
    parser.add_argument("--json", default=None, help="保存 JSON 结果路径")
    parser.add_argument("--plot", default=None, help="保存 ECG 标注图路径")
    parser.add_argument("--device", default=None, help="cuda 或 cpu；默认自动选择")
    args = parser.parse_args()

    raw_ecg = load_ecg_file(args.input)

    detector = AFDetector(
        model_path=args.model,
        device=args.device,
        fs=args.fs,
        window_size=args.window_size,
        stride=args.stride,
        threshold=args.threshold,
        aggregation=args.aggregation,
    )

    result = detector.detect(raw_ecg)

    # 控制台只打印核心结果，避免输出过长。
    summary = {
        "diagnosis": result["diagnosis"],
        "label": result["label"],
        "af_probability": result["af_probability"],
        "threshold": result["threshold"],
        "aggregation": result["aggregation"],
        "n_windows": result["n_windows"],
        "positive_window_count": result["positive_window_count"],
        "positive_window_ratio": result["positive_window_ratio"],
        "af_segments": result["af_segments"],
    }
    print(json.dumps(_to_jsonable(summary), ensure_ascii=False, indent=2))

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(_to_jsonable(result), f, ensure_ascii=False, indent=2)
        print(f"完整结果已保存：{args.json}")

    if args.plot:
        detector.plot_annotation(raw_ecg, result, save_path=args.plot)
        print(f"标注图已保存：{args.plot}")


if __name__ == "__main__":
    main()
