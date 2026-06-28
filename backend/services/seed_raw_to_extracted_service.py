"""
seed_raw_to_extracted_service.py

原始 EEG 波形 -> 类 SEED ExtractedFeatures 的 de_movingAve / de_LDS 服务。

设计目的：
    用户上传原始 EEG 波形后，后端尽量按照 SEED 论文/官方说明中的特征提取流程，
    生成类似 ExtractedFeatures 文件中的 de_LDS1、de_LDS2、... 这种 trial 特征，
    再交给 feature_service.py 转为模型输入 [N, 1, 62, 5]。

重要说明：
    1. 该实现是“论文级高度还原版”，不是 SEED 官方源码。
    2. SEED 官方公开页面和论文说明了：
       - 原始 EEG 预处理到 200Hz；
       - 带通滤波；
       - 1 秒无重叠 Hanning 窗/STFT；
       - 五个频带提取 DE；
       - LDS 用于平滑/滤除无关成分。
    3. 但官方没有公开完整 raw EEG -> de_LDS 的全部 MATLAB 参数，
       尤其 LDS 的状态空间参数和人工伪迹剔除细节。
    4. 因此，本文件可以让系统“统一上传原始数据并后台处理”成为可实现流程，
       但如果你要和官方 ExtractedFeatures 达到逐值完全一致，还需要官方原始预处理代码或直接使用官方 ExtractedFeatures。

输出格式：
    {
        "de_movingAve1": np.ndarray,  # [62, W, 5]
        "de_LDS1": np.ndarray,        # [62, W, 5]
        ...
    }

后续 feature_service.py 会优先使用 de_LDS，并转成：
    DE:       [N, 62, 5]
    labelAll: [N]
"""

from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import scipy.io as sio
from scipy.signal import butter, filtfilt, get_window, periodogram, resample_poly


NUM_CHANNELS = 62
NUM_BANDS = 5
TARGET_SRATE = 200.0

# SEED 原始三分类论文常用频带：
# delta 1-3, theta 4-7, alpha 8-13, beta 14-30, gamma 31-50
# 注意：SEED-IV/后续页面常见写法是 1-4, 4-8, 8-14, 14-31, 31-50。
# 你的当前模型是 SEED 三分类，因此默认用原始论文的 1-3/4-7/8-13/14-30/31-50。
SEED2015_BANDS = (
    ("delta", 1.0, 3.0),
    ("theta", 4.0, 7.0),
    ("alpha", 8.0, 13.0),
    ("beta", 14.0, 30.0),
    ("gamma", 31.0, 50.0),
)

# SEED 三分类 15 trial 标签：
# 原始语义：1=positive, 0=neutral, -1=negative
# 模型内部：0=消极, 1=中性, 2=积极
SEED_LABELS_012 = [2, 1, 0, 0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0]


def _is_numeric_array(value: Any) -> bool:
    return isinstance(value, np.ndarray) and value.size > 0 and np.issubdtype(value.dtype, np.number)


def _trial_index_from_key(key: str) -> Optional[int]:
    """
    从变量名或文件名中识别 trial 序号。

    支持：
        cz_eeg1
        jl_eeg1
        eeg1
        de_LDS1
    """
    m = re.search(r"(?:_eeg|eeg|de_LDS)(\d+)$", key, flags=re.IGNORECASE)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


def _sort_trial_keys(keys: List[str]) -> List[str]:
    def idx(key: str) -> int:
        value = _trial_index_from_key(key)
        return value if value is not None else 9999
    return sorted(keys, key=idx)


def _to_channels_samples(arr: np.ndarray) -> np.ndarray:
    """
    将 EEG 原始波形整理为 [channels, samples]。
    """
    x = np.asarray(arr)
    x = np.squeeze(x)
    x = np.nan_to_num(x.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)

    if x.ndim == 1:
        return x.reshape(1, -1)

    if x.ndim > 2:
        shape = x.shape
        sample_axis = int(np.argmax(shape))
        channel_axes = [i for i, dim in enumerate(shape) if 1 < dim <= 256 and i != sample_axis]
        channel_axis = channel_axes[0] if channel_axes else (0 if sample_axis != 0 else 1)

        slicer = [0] * x.ndim
        slicer[channel_axis] = slice(None)
        slicer[sample_axis] = slice(None)
        x = x[tuple(slicer)]

    if x.ndim != 2:
        raise ValueError(f"无法整理为 [channels, samples]，当前 shape={x.shape}")

    rows, cols = x.shape
    if rows > cols and cols <= 256:
        x = x.T

    return x.astype(np.float32)


def _fix_channel_count(data: np.ndarray, target_channels: int = NUM_CHANNELS) -> np.ndarray:
    """
    修正通道数为 62。
    """
    x = np.asarray(data, dtype=np.float32)
    if x.ndim != 2:
        raise ValueError(f"EEG 数据必须为 [channels, samples]，当前 shape={x.shape}")

    channels, samples = x.shape
    if channels == target_channels:
        return x
    if channels > target_channels:
        return x[:target_channels]

    padded = np.zeros((target_channels, samples), dtype=np.float32)
    padded[:channels] = x
    return padded


def _scalar(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        arr = np.asarray(value)
        if arr.size == 0:
            return default
        return float(arr.reshape(-1)[0])
    except Exception:
        return default


def _read_eeglab_struct(mat: Dict[str, Any]) -> Optional[Tuple[np.ndarray, Optional[float]]]:
    """
    读取 EEGLAB 风格 EEG.data。
    """
    eeg = mat.get("EEG")
    if eeg is None or not isinstance(eeg, np.ndarray) or not eeg.dtype.names:
        return None

    try:
        eeg_struct = eeg[0, 0]
    except Exception:
        return None

    if "data" not in eeg_struct.dtype.names:
        return None

    data = _to_channels_samples(eeg_struct["data"])
    srate = _scalar(eeg_struct["srate"], None) if "srate" in eeg_struct.dtype.names else None
    return data, srate


def _read_raw_trials_from_mat(file_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    从 .mat 中读取原始 trial。

    优先级：
        1. 顶层变量 *_eeg1 ... *_eeg15；
        2. EEGLAB EEG.data 单 trial；
        3. 普通数值矩阵单 trial。
    """
    mat = sio.loadmat(str(file_path), verify_compressed_data_integrity=False)
    keys = [k for k in mat.keys() if not k.startswith("__")]

    trial_keys = [k for k in keys if re.search(r"_eeg\d+$", k, flags=re.IGNORECASE)]
    trial_keys = _sort_trial_keys(trial_keys)

    trials: List[Dict[str, Any]] = []

    if trial_keys:
        for key in trial_keys:
            trial_index = _trial_index_from_key(key)
            data = _to_channels_samples(mat[key])
            trials.append({
                "key": key,
                "trial_index": trial_index,
                "data": data,
                "srate": None,
            })

        return trials, {
            "reader": "top_level_seed_raw_trials",
            "available_keys": keys,
            "trial_count": len(trials),
        }

    eeglab = _read_eeglab_struct(mat)
    if eeglab is not None:
        data, srate = eeglab
        trial_index = _trial_index_from_key(file_path.stem)
        trials.append({
            "key": "EEG.data",
            "trial_index": trial_index,
            "data": data,
            "srate": srate,
        })
        return trials, {
            "reader": "eeglab_single_trial",
            "available_keys": keys,
            "trial_count": 1,
            "trial_index_from_filename": trial_index,
        }

    # 普通矩阵单 trial。
    numeric_candidates = []
    for key in keys:
        value = mat[key]
        if _is_numeric_array(value) and np.asarray(value).ndim >= 2:
            arr = np.asarray(value)
            shape = arr.shape
            if max(shape) >= 100 and any(1 < dim <= 256 for dim in shape):
                numeric_candidates.append((key, arr))

    if numeric_candidates:
        numeric_candidates.sort(key=lambda item: item[1].size, reverse=True)
        key, arr = numeric_candidates[0]
        trials.append({
            "key": key,
            "trial_index": _trial_index_from_key(file_path.stem),
            "data": _to_channels_samples(arr),
            "srate": None,
        })
        return trials, {
            "reader": "plain_numeric_matrix_single_trial",
            "available_keys": keys,
            "selected_key": key,
            "trial_count": 1,
        }

    raise ValueError("没有在 .mat 中找到可用于原始波形 DE 提取的 EEG 数据。")


def _read_raw_trials(file_path: str | Path, srate: Optional[float] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    读取原始 EEG trial 列表。
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".mat":
        trials, meta = _read_raw_trials_from_mat(path)
    elif suffix == ".npy":
        data = _to_channels_samples(np.load(str(path), allow_pickle=False))
        trials = [{"key": "raw_matrix", "trial_index": None, "data": data, "srate": srate}]
        meta = {"reader": ".npy_raw_matrix", "trial_count": 1}
    elif suffix in [".csv", ".txt"]:
        delimiter = "," if suffix == ".csv" else None
        try:
            arr = np.loadtxt(str(path), delimiter=delimiter)
        except Exception:
            arr = np.loadtxt(str(path), delimiter=delimiter, skiprows=1)
        data = _to_channels_samples(arr)
        trials = [{"key": "raw_matrix", "trial_index": None, "data": data, "srate": srate}]
        meta = {"reader": f"{suffix}_raw_matrix", "trial_count": 1}
    else:
        raise ValueError(f"暂不支持从 {suffix} 文件中读取原始 EEG。")

    # 覆盖采样率。
    if srate is not None:
        for trial in trials:
            trial["srate"] = float(srate)

    return trials, meta


def _resample_to_target(data: np.ndarray, source_srate: Optional[float], target_srate: float = TARGET_SRATE) -> Tuple[np.ndarray, float, bool]:
    """
    将数据重采样到 200Hz。
    """
    if source_srate is None:
        # SEED 提供的预处理 raw mat 通常已经是 200Hz；如果不知道，默认按 200Hz。
        return data.astype(np.float32), target_srate, False

    source_srate = float(source_srate)
    if abs(source_srate - target_srate) < 1e-6:
        return data.astype(np.float32), target_srate, False

    ratio = Fraction(target_srate / source_srate).limit_denominator(1000)
    resampled = resample_poly(data, up=ratio.numerator, down=ratio.denominator, axis=1)
    return resampled.astype(np.float32), target_srate, True


def _bandpass_filter(data: np.ndarray, srate: float, low: float = 0.3, high: float = 50.0, order: int = 4) -> np.ndarray:
    """
    带通滤波，默认 0.3-50Hz，对齐 SEED 原始三分类论文描述。
    """
    nyq = 0.5 * float(srate)
    low_norm = max(float(low) / nyq, 1e-6)
    high_norm = min(float(high) / nyq, 0.999999)

    if high_norm <= low_norm:
        return data.astype(np.float32)

    b, a = butter(order, [low_norm, high_norm], btype="bandpass")
    return filtfilt(b, a, data, axis=1).astype(np.float32)


def _de_from_epoch(epoch: np.ndarray, srate: float, bands=SEED2015_BANDS, nfft: int = 256) -> np.ndarray:
    """
    计算一个 1 秒 epoch 的 DE 特征，输出 [62, 5]。

    实现依据：
        - 1 秒 Hanning 窗；
        - 256-point STFT/periodogram；
        - 每个频带积分得到 band power；
        - DE = 0.5 * ln(2*pi*e*band_power)。
    """
    epoch = np.asarray(epoch, dtype=np.float32)
    window = get_window("hann", epoch.shape[1], fftbins=True)

    freqs, psd = periodogram(
        epoch,
        fs=float(srate),
        window=window,
        nfft=int(nfft),
        detrend="constant",
        axis=1,
        scaling="density",
    )

    out = np.zeros((NUM_CHANNELS, NUM_BANDS), dtype=np.float32)
    eps = 1e-8

    for band_idx, (_, low, high) in enumerate(bands):
        high = min(float(high), float(srate) / 2.0 - 1e-6)
        mask = (freqs >= float(low)) & (freqs <= high)
        if not np.any(mask):
            continue

        band_power = np.trapz(psd[:, mask], freqs[mask], axis=1)
        band_power = np.maximum(band_power, eps)
        out[:, band_idx] = (0.5 * np.log(2.0 * np.pi * np.e * band_power)).astype(np.float32)

    return out


def _extract_de_moving_ave(data: np.ndarray, srate: float, window_sec: float = 1.0) -> np.ndarray:
    """
    原始 EEG -> de_movingAve-like 特征。

    返回：
        [62, W, 5]
    """
    data = _fix_channel_count(data, NUM_CHANNELS)

    win = int(round(float(window_sec) * float(srate)))
    step = win  # non-overlap
    if data.shape[1] < win:
        raise ValueError(f"trial 太短，无法切出 1 秒窗口：samples={data.shape[1]}, win={win}")

    starts = np.arange(0, data.shape[1] - win + 1, step, dtype=np.int64)
    features = np.zeros((NUM_CHANNELS, len(starts), NUM_BANDS), dtype=np.float32)

    for i, start in enumerate(starts):
        epoch = data[:, start:start + win]
        features[:, i, :] = _de_from_epoch(epoch, srate=srate)

    return features


def _moving_average(features: np.ndarray, radius: int = 2) -> np.ndarray:
    """
    简单移动平均平滑，输入/输出 [62, W, 5]。
    """
    if radius <= 0 or features.shape[1] <= 1:
        return features.astype(np.float32)

    x = np.asarray(features, dtype=np.float32)
    out = np.zeros_like(x)
    w = x.shape[1]

    for t in range(w):
        left = max(0, t - radius)
        right = min(w, t + radius + 1)
        out[:, t, :] = x[:, left:right, :].mean(axis=1)

    return out.astype(np.float32)


def _lds_smooth(features: np.ndarray, process_var: float = 1e-4, obs_var: float = 1e-2) -> np.ndarray:
    """
    简化 LDS/Kalman 平滑，输入/输出 [62, W, 5]。

    说明：
        官方论文只说明使用 LDS 滤除无关成分并建模情绪动态，
        未公开完整 LDS 参数。这里采用每个通道-频带独立的一维
        Kalman filter + RTS smoother 作为工程化近似。
    """
    x = np.asarray(features, dtype=np.float32)
    c, w, b = x.shape
    out = np.zeros_like(x)

    q = float(process_var)
    r = float(obs_var)

    for ch in range(c):
        for band in range(b):
            y = x[ch, :, band].astype(np.float64)

            # Forward Kalman filter
            x_pred = np.zeros(w, dtype=np.float64)
            p_pred = np.zeros(w, dtype=np.float64)
            x_filt = np.zeros(w, dtype=np.float64)
            p_filt = np.zeros(w, dtype=np.float64)

            x_filt[0] = y[0]
            p_filt[0] = 1.0

            for t in range(1, w):
                x_pred[t] = x_filt[t - 1]
                p_pred[t] = p_filt[t - 1] + q

                k = p_pred[t] / (p_pred[t] + r)
                x_filt[t] = x_pred[t] + k * (y[t] - x_pred[t])
                p_filt[t] = (1.0 - k) * p_pred[t]

            # Backward RTS smoother
            x_smooth = np.copy(x_filt)
            p_smooth = np.copy(p_filt)

            for t in range(w - 2, -1, -1):
                denom = p_pred[t + 1] if p_pred[t + 1] > 1e-12 else 1e-12
                gain = p_filt[t] / denom
                x_smooth[t] = x_filt[t] + gain * (x_smooth[t + 1] - x_pred[t + 1])
                p_smooth[t] = p_filt[t] + gain * gain * (p_smooth[t + 1] - p_pred[t + 1])

            out[ch, :, band] = x_smooth.astype(np.float32)

    return out.astype(np.float32)


def raw_wave_to_extracted_features(
    file_path: str | Path,
    srate: Optional[float] = None,
    target_srate: float = TARGET_SRATE,
    bandpass_low: float = 0.3,
    bandpass_high: float = 50.0,
    window_sec: float = 1.0,
    moving_average_radius: int = 2,
    lds_process_var: float = 1e-4,
    lds_obs_var: float = 1e-2,
) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
    """
    原始 EEG 波形 -> 类 ExtractedFeatures 字典。

    返回：
        extracted:
            {
                "de_movingAve1": [62, W, 5],
                "de_LDS1": [62, W, 5],
                ...
            }
        meta:
            处理摘要。
    """
    path = Path(file_path)
    trials, read_meta = _read_raw_trials(path, srate=srate)

    extracted: Dict[str, np.ndarray] = {}
    trial_meta: List[Dict[str, Any]] = []

    for i, trial in enumerate(trials, start=1):
        trial_index = trial.get("trial_index") or i
        key = trial.get("key") or f"trial{trial_index}"

        data = _to_channels_samples(trial["data"])
        data = _fix_channel_count(data, NUM_CHANNELS)

        data, used_srate, resampled = _resample_to_target(
            data,
            source_srate=trial.get("srate"),
            target_srate=float(target_srate),
        )

        data = _bandpass_filter(
            data,
            srate=used_srate,
            low=float(bandpass_low),
            high=float(bandpass_high),
        )

        de_raw = _extract_de_moving_ave(data, srate=used_srate, window_sec=float(window_sec))
        de_moving = _moving_average(de_raw, radius=int(moving_average_radius))
        de_lds = _lds_smooth(
            de_moving,
            process_var=float(lds_process_var),
            obs_var=float(lds_obs_var),
        )

        extracted[f"de_movingAve{trial_index}"] = de_moving.astype(np.float32)
        extracted[f"de_LDS{trial_index}"] = de_lds.astype(np.float32)

        label = None
        if 1 <= int(trial_index) <= len(SEED_LABELS_012):
            label = int(SEED_LABELS_012[int(trial_index) - 1])

        trial_meta.append({
            "input_key": key,
            "trial_index": int(trial_index),
            "label_012": label,
            "samples_after_resample": int(data.shape[1]),
            "srate": float(used_srate),
            "resampled": bool(resampled),
            "de_shape": list(de_lds.shape),
        })

    meta = {
        "source_file": str(path),
        "reader": read_meta,
        "method": "paper_reconstructed_seed_raw_to_de_movingAve_de_LDS",
        "target_srate": float(target_srate),
        "bandpass": [float(bandpass_low), float(bandpass_high)],
        "window_sec": float(window_sec),
        "stft_nfft": 256,
        "stft_window": "hann",
        "overlap": 0,
        "bands": [
            {"name": name, "low": low, "high": high}
            for name, low, high in SEED2015_BANDS
        ],
        "moving_average_radius": int(moving_average_radius),
        "lds": {
            "type": "independent_1d_kalman_rts_smoother",
            "process_var": float(lds_process_var),
            "obs_var": float(lds_obs_var),
            "note": "近似 LDS；官方完整参数未公开，不能保证与官方 ExtractedFeatures 逐值一致。",
        },
        "trial_meta": trial_meta,
        "warning": (
            "这是根据 SEED 论文/官方说明高度还原的 raw->ExtractedFeatures 流程。"
            "如需论文实验完全可复现，建议优先使用 SEED 官方 ExtractedFeatures。"
        ),
    }

    return extracted, meta


def save_extracted_features_mat(
    extracted: Dict[str, np.ndarray],
    save_path: str | Path,
    meta: Optional[Dict[str, Any]] = None,
) -> str:
    """
    可选：保存成类似 ExtractedFeatures 的 .mat 文件，方便调试。
    """
    path = Path(save_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    payload: Dict[str, Any] = dict(extracted)
    if meta is not None:
        payload["preprocess_meta_json"] = np.array(str(meta), dtype=object)

    sio.savemat(str(path), payload)
    return str(path)
