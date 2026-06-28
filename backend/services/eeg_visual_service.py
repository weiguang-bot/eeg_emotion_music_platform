"""
eeg_visual_service.py

EEG 数据可视化服务。

目标：
    前端不再只显示“原始波形图”，而是根据数据类型和用户选择的可视化方式返回不同数据：

    raw_wave:
        - waveform: 原始多通道波形
        - psd: Welch 功率谱密度图

    seed_extracted_features:
        - feature_heatmap: 通道 × 频带 DE/de_LDS 热力图
        - band_summary: 五频带均值统计
        - trial_trend: trial 级频带趋势
        - label_distribution: 标签分布

    seed_de_feature:
        - feature_heatmap: 通道 × 频带 DE 热力图
        - band_summary: 五频带均值统计
        - label_distribution: 标签分布

说明：
    1. 原始波形才画 waveform / PSD。
    2. DE/de_LDS 特征不是原始时间波形，因此画热力图、频带统计和 trial 趋势更严谨。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import scipy.io as sio
from scipy.signal import welch

from database.models import EEGDataset
from services.eeg_file_detect_service import detect_eeg_file_type

try:
    from services.raw_eeg_service import load_raw_eeg
except Exception:
    load_raw_eeg = None

try:
    from services.seed_de_convert_service import to_n_c_b
except Exception:
    to_n_c_b = None


NUM_CHANNELS = 62
NUM_BANDS = 5
BAND_NAMES = ["Delta", "Theta", "Alpha", "Beta", "Gamma"]

SEED_LABELS_012 = [2, 1, 0, 0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0]
LABEL_TEXT = {
    -1: "消极",
    0: "消极/中性",
    1: "中性/积极",
    2: "积极",
}


def _get_backend_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_file_path(file_path: str) -> Path:
    path = Path(file_path)
    if not path.is_absolute():
        path = _get_backend_dir() / path
    return path


def _safe_float(value: Any, digits: int = 6) -> float:
    try:
        value = float(value)
        if np.isnan(value) or np.isinf(value):
            return 0.0
        return round(value, digits)
    except Exception:
        return 0.0


def _dataset_type(dataset: EEGDataset, file_path: Path) -> Dict[str, Any]:
    dtype = getattr(dataset, "dataset_type", None)
    if dtype and dtype != "unknown":
        return {
            "dataset_type": dtype,
            "display_type": getattr(dataset, "display_type", None) or dtype,
            "message": getattr(dataset, "detect_message", "") or "",
        }
    return detect_eeg_file_type(file_path)


def _downsample_indices(total: int, max_points: int) -> np.ndarray:
    if total <= 0:
        return np.array([], dtype=np.int64)
    if max_points <= 0 or total <= max_points:
        return np.arange(total, dtype=np.int64)
    return np.linspace(0, total - 1, int(max_points)).astype(np.int64)


def _channel_names(count: int) -> List[str]:
    return [f"CH{i + 1}" for i in range(int(count))]


def _label_distribution(labels: np.ndarray) -> Dict[str, int]:
    labels = np.asarray(labels).reshape(-1).astype(np.int64)
    result = {}
    for value in sorted(np.unique(labels).tolist()):
        label = LABEL_TEXT.get(int(value), str(int(value)))
        result[label] = int(np.sum(labels == value))
    return result


def _fix_feature_shape(arr: np.ndarray) -> np.ndarray:
    """
    整理 DE/de_LDS 为 [N, 62, 5]。
    """
    x = np.asarray(arr, dtype=np.float32)
    x = np.squeeze(x)

    if x.ndim == 4 and x.shape[1:] == (1, NUM_CHANNELS, NUM_BANDS):
        return x[:, 0, :, :]

    if x.ndim == 3:
        if x.shape[1:] == (NUM_CHANNELS, NUM_BANDS):
            return x
        if x.shape[0] == NUM_CHANNELS and x.shape[2] == NUM_BANDS:
            return np.transpose(x, (1, 0, 2))
        if x.shape[0] == NUM_CHANNELS and x.shape[1] == NUM_BANDS:
            return np.transpose(x, (2, 0, 1))

    if x.ndim == 2 and x.shape[1] == NUM_CHANNELS * NUM_BANDS:
        return x.reshape(-1, NUM_CHANNELS, NUM_BANDS)

    raise ValueError(f"特征形状无法整理为 [N,62,5]，当前形状：{x.shape}")


def _mat_trial_index(key: str) -> int:
    match = re.search(r"de_LDS(\d+)$", key)
    if match:
        return int(match.group(1))
    return 9999


def _load_seed_de_feature(file_path: Path) -> Tuple[np.ndarray, Optional[np.ndarray], Dict[str, Any]]:
    """
    读取包含 DE + labelAll 的文件。
    """
    suffix = file_path.suffix.lower()

    if suffix == ".mat":
        mat = sio.loadmat(str(file_path), verify_compressed_data_integrity=False)
        keys = [k for k in mat.keys() if not k.startswith("__")]

        if "DE" not in mat:
            raise ValueError(f"文件中没有 DE 变量，当前变量：{keys}")

        features = _fix_feature_shape(mat["DE"])
        labels = np.asarray(mat["labelAll"]).reshape(-1).astype(np.int64) if "labelAll" in mat else None

        return features, labels, {
            "input_format": "seed_de_feature",
            "available_keys": keys,
            "selected_key": "DE",
            "feature_shape": list(features.shape),
            "label_key": "labelAll" if labels is not None else None,
        }

    if suffix == ".npz":
        pack = np.load(str(file_path), allow_pickle=True)
        keys = list(pack.keys())

        selected_key = "DE" if "DE" in keys else "features" if "features" in keys else None
        if not selected_key:
            raise ValueError(f"NPZ 中没有 DE 或 features，当前变量：{keys}")

        features = _fix_feature_shape(pack[selected_key])

        labels = None
        if "labelAll" in pack:
            labels = np.asarray(pack["labelAll"]).reshape(-1).astype(np.int64)
        elif "labels" in pack:
            labels = np.asarray(pack["labels"]).reshape(-1).astype(np.int64)

        return features, labels, {
            "input_format": "seed_de_feature_npz",
            "available_keys": keys,
            "selected_key": selected_key,
            "feature_shape": list(features.shape),
            "label_key": "labelAll/labels" if labels is not None else None,
        }

    raise ValueError(f"暂不支持 {suffix} 作为 DE 特征文件。")


def _load_seed_extracted_features(file_path: Path) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any], List[Dict[str, Any]]]:
    """
    读取 SEED ExtractedFeatures 文件中的 de_LDS1~de_LDS15。

    返回：
        features_all: [N,62,5]
        labels_all: [N]
        meta: 摘要
        trial_trend: 每个 trial 的五频带均值趋势
    """
    if to_n_c_b is None:
        raise RuntimeError("缺少 seed_de_convert_service.to_n_c_b，无法解析 de_LDS 特征。")

    mat = sio.loadmat(str(file_path), verify_compressed_data_integrity=False)
    keys = [k for k in mat.keys() if not k.startswith("__")]
    de_keys = sorted([k for k in keys if k.startswith("de_LDS")], key=_mat_trial_index)

    if not de_keys:
        raise ValueError("文件中没有 de_LDS1~de_LDS15，无法做特征可视化。")

    all_features = []
    all_labels = []
    trial_trend = []
    trial_shapes = {}

    for key in de_keys:
        trial_index = _mat_trial_index(key)
        feat = to_n_c_b(mat[key]).astype(np.float32)  # [N,62,5]
        all_features.append(feat)
        trial_shapes[key] = list(feat.shape)

        if 1 <= trial_index <= len(SEED_LABELS_012):
            label = SEED_LABELS_012[trial_index - 1]
            all_labels.append(np.full((feat.shape[0],), label, dtype=np.int64))
        else:
            label = None

        band_values = np.mean(np.abs(feat), axis=(0, 1)).astype(float).tolist()
        trial_trend.append({
            "trial": int(trial_index) if trial_index != 9999 else len(trial_trend) + 1,
            "key": key,
            "sample_count": int(feat.shape[0]),
            "label": label,
            "band_values": [_safe_float(v, 6) for v in band_values],
        })

    features_all = np.concatenate(all_features, axis=0)
    labels_all = np.concatenate(all_labels, axis=0) if all_labels else None

    meta = {
        "input_format": "seed_extracted_features",
        "selected_key": "de_LDS",
        "available_keys": keys,
        "trial_keys": de_keys,
        "trial_shapes": trial_shapes,
        "feature_shape": list(features_all.shape),
    }

    return features_all, labels_all, meta, trial_trend


def _feature_heatmap_payload(
    dataset: EEGDataset,
    file_path: Path,
    detect: Dict[str, Any],
    features: np.ndarray,
    labels: Optional[np.ndarray],
    meta: Dict[str, Any],
) -> Dict[str, Any]:
    """
    构建通道 × 频带热力图数据。
    """
    mean_feature = np.mean(features, axis=0)  # [62,5]
    abs_mean = np.abs(mean_feature)
    channels = _channel_names(mean_feature.shape[0])

    heatmap_data = []
    for ch_idx in range(mean_feature.shape[0]):
        for band_idx in range(mean_feature.shape[1]):
            heatmap_data.append([band_idx, ch_idx, _safe_float(mean_feature[ch_idx, band_idx], 6)])

    band_summary = np.mean(abs_mean, axis=0)
    channel_summary = np.mean(abs_mean, axis=1)

    label_distribution = _label_distribution(labels) if labels is not None else None

    return {
        "visual_type": "feature_heatmap",
        "dataset_type": detect.get("dataset_type"),
        "display_type": detect.get("display_type"),
        "filename": dataset.filename,
        "title": "通道 × 频带特征热力图",
        "subtitle": "颜色表示各通道在五个频带上的平均 DE/de_LDS 特征值。",
        "bands": BAND_NAMES,
        "channels": channels,
        "heatmap_data": heatmap_data,
        "feature_matrix": [[_safe_float(v, 6) for v in row] for row in mean_feature.tolist()],
        "value_min": _safe_float(np.min(mean_feature), 6),
        "value_max": _safe_float(np.max(mean_feature), 6),
        "band_summary": [_safe_float(v, 6) for v in band_summary.tolist()],
        "channel_summary": [_safe_float(v, 6) for v in channel_summary.tolist()],
        "feature_shape": list(features.shape),
        "label_distribution": label_distribution,
        "meta": meta,
    }


def _band_summary_payload(
    dataset: EEGDataset,
    file_path: Path,
    detect: Dict[str, Any],
    features: np.ndarray,
    labels: Optional[np.ndarray],
    meta: Dict[str, Any],
) -> Dict[str, Any]:
    abs_feat = np.abs(features)
    band_values = np.mean(abs_feat, axis=(0, 1))
    band_std = np.std(abs_feat, axis=(0, 1))

    channel_values = np.mean(abs_feat, axis=(0, 2))
    top_indices = np.argsort(channel_values)[::-1][:10]

    return {
        "visual_type": "band_summary",
        "dataset_type": detect.get("dataset_type"),
        "display_type": detect.get("display_type"),
        "filename": dataset.filename,
        "title": "五频带特征统计",
        "subtitle": "统计 Delta/Theta/Alpha/Beta/Gamma 五个频带的平均特征强度。",
        "bands": BAND_NAMES,
        "band_values": [_safe_float(v, 6) for v in band_values.tolist()],
        "band_std": [_safe_float(v, 6) for v in band_std.tolist()],
        "top_channels": [
            {
                "name": f"CH{int(idx) + 1}",
                "value": _safe_float(channel_values[int(idx)], 6),
            }
            for idx in top_indices
        ],
        "feature_shape": list(features.shape),
        "label_distribution": _label_distribution(labels) if labels is not None else None,
        "meta": meta,
    }


def _trial_trend_payload(
    dataset: EEGDataset,
    file_path: Path,
    detect: Dict[str, Any],
    features: np.ndarray,
    labels: Optional[np.ndarray],
    meta: Dict[str, Any],
    trial_trend: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    trial 趋势图。

    如果是 ExtractedFeatures，优先使用真实 trial 结构；
    如果是 DE 文件，没有 trial 边界，就按样本顺序分成最多 15 段做趋势概览。
    """
    if not trial_trend:
        n = features.shape[0]
        split_count = min(15, max(1, n))
        indices = np.array_split(np.arange(n), split_count)
        trial_trend = []
        for i, idx in enumerate(indices, start=1):
            if len(idx) == 0:
                continue
            segment = features[idx]
            band_values = np.mean(np.abs(segment), axis=(0, 1))
            label = None
            if labels is not None and len(labels) == n:
                values, counts = np.unique(labels[idx], return_counts=True)
                label = int(values[int(np.argmax(counts))])
            trial_trend.append({
                "trial": i,
                "key": f"segment_{i}",
                "sample_count": int(len(idx)),
                "label": label,
                "band_values": [_safe_float(v, 6) for v in band_values.tolist()],
            })

    return {
        "visual_type": "trial_trend",
        "dataset_type": detect.get("dataset_type"),
        "display_type": detect.get("display_type"),
        "filename": dataset.filename,
        "title": "trial / 分段频带趋势",
        "subtitle": "横轴为 trial 或样本分段，纵轴为五频带平均特征强度。",
        "bands": BAND_NAMES,
        "trial_trend": trial_trend,
        "feature_shape": list(features.shape),
        "label_distribution": _label_distribution(labels) if labels is not None else None,
        "meta": meta,
    }


def _label_distribution_payload(
    dataset: EEGDataset,
    file_path: Path,
    detect: Dict[str, Any],
    features: np.ndarray,
    labels: Optional[np.ndarray],
    meta: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "visual_type": "label_distribution",
        "dataset_type": detect.get("dataset_type"),
        "display_type": detect.get("display_type"),
        "filename": dataset.filename,
        "title": "标签分布图",
        "subtitle": "如果数据包含真实标签，则展示各类样本数量。",
        "bands": BAND_NAMES,
        "label_distribution": _label_distribution(labels) if labels is not None else None,
        "feature_shape": list(features.shape),
        "meta": meta,
    }


def _raw_waveform_payload(
    dataset: EEGDataset,
    file_path: Path,
    detect: Dict[str, Any],
    max_channels: int,
    max_points: int,
) -> Dict[str, Any]:
    if load_raw_eeg is None:
        raise RuntimeError("缺少 raw_eeg_service.load_raw_eeg，无法读取原始 EEG 波形。")

    raw = load_raw_eeg(file_path)
    data = np.asarray(raw.data, dtype=np.float32)

    channel_count, sample_count = data.shape
    used_channels = min(int(max_channels), channel_count)
    idx = _downsample_indices(sample_count, int(max_points))

    preview = data[:used_channels, :][:, idx]
    channels = []
    for i in range(used_channels):
        values = preview[i]
        channels.append({
            "name": raw.channel_names[i] if i < len(raw.channel_names) else f"CH{i + 1}",
            "values": [_safe_float(v, 6) for v in values.tolist()],
            "mean": _safe_float(np.mean(values), 6),
            "std": _safe_float(np.std(values), 6),
        })

    if raw.srate:
        x_axis = [_safe_float(i / float(raw.srate), 6) for i in idx.tolist()]
        x_label = "Time (s)"
    else:
        x_axis = [int(i) for i in idx.tolist()]
        x_label = "Sample Index"

    topomap_values = np.mean(np.abs(data[:used_channels, :]), axis=1)

    return {
        "visual_type": "waveform",
        "dataset_type": detect.get("dataset_type"),
        "display_type": detect.get("display_type"),
        "filename": dataset.filename,
        "title": "多通道原始 EEG 波形",
        "subtitle": "仅对原始 EEG 波形数据展示。网页端只做降采样和视觉错位，不修改原始文件。",
        "source_type": raw.source_type,
        "selected_key": raw.selected_key,
        "original_shape": raw.original_shape,
        "preview_shape": [used_channels, int(len(idx))],
        "channel_count": int(channel_count),
        "sample_count": int(sample_count),
        "srate": raw.srate,
        "x_axis": x_axis,
        "x_label": x_label,
        "channels": channels,
        "topomap_values": [_safe_float(v, 6) for v in topomap_values.tolist()],
        "meta": raw.metadata,
    }


def _raw_psd_payload(
    dataset: EEGDataset,
    file_path: Path,
    detect: Dict[str, Any],
    max_channels: int,
) -> Dict[str, Any]:
    if load_raw_eeg is None:
        raise RuntimeError("缺少 raw_eeg_service.load_raw_eeg，无法读取原始 EEG 波形。")

    raw = load_raw_eeg(file_path)
    data = np.asarray(raw.data, dtype=np.float32)

    channel_count, sample_count = data.shape
    srate = float(raw.srate or 200.0)
    used_channels = min(int(max_channels), channel_count)

    # 最多用前 120 秒，避免太慢。
    max_samples = min(sample_count, int(srate * 120))
    data_use = data[:used_channels, :max_samples]

    nperseg = min(1024, data_use.shape[1])
    if nperseg < 16:
        raise ValueError("数据太短，无法计算稳定 PSD。")

    freqs, psd = welch(data_use, fs=srate, nperseg=nperseg, axis=1)
    mask = (freqs >= 0.5) & (freqs <= min(60.0, srate / 2.0 - 1e-6))
    freqs = freqs[mask]
    psd = psd[:, mask]

    # log10 便于展示。
    log_psd = 10.0 * np.log10(psd + 1e-12)
    avg_psd = np.mean(log_psd, axis=0)

    channel_psd = []
    for i in range(used_channels):
        channel_psd.append({
            "name": raw.channel_names[i] if i < len(raw.channel_names) else f"CH{i + 1}",
            "values": [_safe_float(v, 6) for v in log_psd[i].tolist()],
        })

    band_power = {}
    for name, low, high in [
        ("Delta", 1.0, 4.0),
        ("Theta", 4.0, 8.0),
        ("Alpha", 8.0, 14.0),
        ("Beta", 14.0, 31.0),
        ("Gamma", 31.0, min(50.0, srate / 2.0 - 1e-6)),
    ]:
        band_mask = (freqs >= low) & (freqs <= high)
        if np.any(band_mask):
            band_power[name] = _safe_float(np.mean(avg_psd[band_mask]), 6)
        else:
            band_power[name] = 0.0

    return {
        "visual_type": "psd",
        "dataset_type": detect.get("dataset_type"),
        "display_type": detect.get("display_type"),
        "filename": dataset.filename,
        "title": "功率谱密度图（Welch PSD）",
        "subtitle": "用于观察原始 EEG 的频域结构、工频干扰和高频噪声。",
        "source_type": raw.source_type,
        "selected_key": raw.selected_key,
        "channel_count": int(channel_count),
        "used_channels": int(used_channels),
        "sample_count": int(sample_count),
        "srate": srate,
        "frequencies": [_safe_float(v, 6) for v in freqs.tolist()],
        "average_psd": [_safe_float(v, 6) for v in avg_psd.tolist()],
        "channel_psd": channel_psd,
        "band_power": band_power,
        "x_label": "Frequency (Hz)",
        "y_label": "Power/Frequency (dB/Hz)",
        "meta": raw.metadata,
    }


def _load_feature_by_dataset_type(file_path: Path, detect: Dict[str, Any]) -> Tuple[np.ndarray, Optional[np.ndarray], Dict[str, Any], Optional[List[Dict[str, Any]]]]:
    dtype = detect.get("dataset_type")
    if dtype == "seed_extracted_features":
        features, labels, meta, trial_trend = _load_seed_extracted_features(file_path)
        return features, labels, meta, trial_trend

    if dtype == "seed_de_feature":
        features, labels, meta = _load_seed_de_feature(file_path)
        return features, labels, meta, None

    raise ValueError("当前文件不是特征数据，无法生成特征可视化。")


def build_visual_payload(
    dataset_id: int,
    visual_type: str = "auto",
    max_channels: int = 32,
    max_points: int = 1200,
) -> Dict[str, Any]:
    """
    统一可视化入口。
    """
    dataset = EEGDataset.query.get(int(dataset_id))
    if dataset is None:
        raise ValueError("数据集不存在。")

    file_path = _resolve_file_path(dataset.file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"数据文件不存在：{file_path}")

    detect = _dataset_type(dataset, file_path)
    dtype = detect.get("dataset_type", "unknown")
    visual_type = visual_type or "auto"

    if visual_type == "auto":
        visual_type = "waveform" if dtype == "raw_wave" else "feature_heatmap"

    if dtype == "raw_wave":
        if visual_type == "waveform":
            return _raw_waveform_payload(dataset, file_path, detect, max_channels=max_channels, max_points=max_points)
        if visual_type == "psd":
            return _raw_psd_payload(dataset, file_path, detect, max_channels=max_channels)

        raise ValueError("原始波形数据仅支持：原始波形图、PSD 频谱图。")

    if dtype in ["seed_extracted_features", "seed_de_feature"]:
        features, labels, meta, trial_trend = _load_feature_by_dataset_type(file_path, detect)

        if visual_type == "feature_heatmap":
            return _feature_heatmap_payload(dataset, file_path, detect, features, labels, meta)
        if visual_type == "band_summary":
            return _band_summary_payload(dataset, file_path, detect, features, labels, meta)
        if visual_type == "trial_trend":
            return _trial_trend_payload(dataset, file_path, detect, features, labels, meta, trial_trend=trial_trend)
        if visual_type == "label_distribution":
            return _label_distribution_payload(dataset, file_path, detect, features, labels, meta)

        raise ValueError("特征数据仅支持：特征热力图、频带统计、trial 趋势、标签分布。")

    raise ValueError(detect.get("message") or "未知数据类型，无法生成可视化。")
