"""
raw_eeg_service.py

原始 EEG 读取服务层。

职责：
    1. 统一读取用户上传的原始 EEG 文件；
    2. 支持 EEGLAB .mat、SEED 原始 .mat、普通 .csv/.txt/.npy/.npz；
    3. 返回统一格式 raw_data = [channels, samples]；
    4. 对 SEED 原始 .mat 的 *_eeg1 ... *_eeg15，额外记录 trial 边界和 trial 标签；
    5. 供 EEG 可视化、特征提取、质量评估等模块复用。

注意：
    这个文件只负责“读取和整理原始 EEG”，不做情绪识别，也不做模型推理。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.io import loadmat


DEFAULT_CHANNEL_NAMES = [
    "FP1", "FPZ", "FP2", "AF3", "AF4", "F7", "F5", "F3", "F1", "FZ", "F2", "F4", "F6", "F8",
    "FT7", "FC5", "FC3", "FC1", "FCZ", "FC2", "FC4", "FC6", "FT8",
    "T7", "C5", "C3", "C1", "CZ", "C2", "C4", "C6", "T8",
    "TP7", "CP5", "CP3", "CP1", "CPZ", "CP2", "CP4", "CP6", "TP8",
    "P7", "P5", "P3", "P1", "PZ", "P2", "P4", "P6", "P8",
    "PO7", "PO5", "PO3", "POZ", "PO4", "PO6", "PO8", "CB1", "O1", "OZ", "O2", "CB2",
]

# SEED 15 个电影片段的公开标签顺序：
# 原始标签：1=positive, 0=neutral, -1=negative
# 模型训练/系统内部统一转换成：0=消极, 1=中性, 2=积极
SEED_TRIAL_LABELS_RAW = [1, 0, -1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 0, 1, -1]
SEED_TRIAL_LABELS_012 = [label + 1 for label in SEED_TRIAL_LABELS_RAW]


@dataclass
class RawEEG:
    """统一的原始 EEG 数据对象。"""

    data: np.ndarray                 # [channels, samples]
    srate: Optional[float]           # 采样率，未知时为 None
    channel_names: List[str]         # 通道名
    source_type: str                 # eeglab_raw / seed_raw / raw_matrix
    selected_key: str                # EEG.data / jl_eeg1+... / raw_matrix
    original_shape: List[int]        # 原始数组形状
    metadata: Dict[str, Any]         # 其他补充信息


def _scalar(value: Any, default: Optional[float] = None) -> Optional[float]:
    """从 MATLAB 读出的数组中安全取标量。"""
    try:
        arr = np.asarray(value)
        if arr.size == 0:
            return default
        return float(arr.reshape(-1)[0])
    except Exception:
        return default


def _string(value: Any, default: str = "") -> str:
    """从 MATLAB 字符数组/对象数组中安全取字符串。"""
    try:
        arr = np.asarray(value)
        if arr.size == 0:
            return default

        item = arr.reshape(-1)[0]
        if isinstance(item, str):
            return item
        if isinstance(item, bytes):
            return item.decode("utf-8", errors="ignore")
        if isinstance(item, np.ndarray):
            if item.size == 0:
                return default
            return str(item.reshape(-1)[0])
        return str(item)
    except Exception:
        return default


def _is_numeric_array(value: Any) -> bool:
    """判断是否是非空数值型 numpy 数组。"""
    return isinstance(value, np.ndarray) and value.size > 0 and np.issubdtype(value.dtype, np.number)


def _is_seed_raw_key(key: str) -> bool:
    """
    判断 .mat 顶层变量是否像 SEED 原始 EEG trial。

    常见形式：
        jl_eeg1
        jl_eeg2
        xxx_eeg15
    """
    return bool(re.search(r"_eeg\d+$", key, flags=re.IGNORECASE))


def _trial_index_from_key(key: str) -> Optional[int]:
    """从 *_eegN 中取 trial 序号，返回 1-based index。"""
    match = re.search(r"_eeg(\d+)$", key, flags=re.IGNORECASE)
    if not match:
        return None
    try:
        return int(match.group(1))
    except Exception:
        return None


def _default_channel_names(channel_count: int) -> List[str]:
    """按通道数返回通道名，不足部分用 CHxx 补齐。"""
    names = DEFAULT_CHANNEL_NAMES[:channel_count]
    while len(names) < channel_count:
        names.append(f"CH{len(names) + 1}")
    return names


def _to_channels_samples(arr: np.ndarray) -> np.ndarray:
    """
    将原始 EEG 数组整理成 [channels, samples]。

    支持：
        [channels, samples]
        [samples, channels]
        [trials, channels, samples]
        [channels, samples, trials]

    多维数据默认取第一个 trial/epoch 做读取；SEED 多 trial 会在外层先拼接。
    """
    x = np.asarray(arr)
    x = np.squeeze(x)
    x = np.nan_to_num(x.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)

    if x.ndim == 0:
        raise ValueError(f"数据维度过低，无法作为 EEG 原始波形读取：{x.shape}")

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
        raise ValueError(f"无法整理成 [channels, samples]，当前形状：{x.shape}")

    rows, cols = x.shape

    # 如果是 [samples, channels]，转成 [channels, samples]。
    if rows > cols and cols <= 256:
        x = x.T

    return np.asarray(x, dtype=np.float32)


def _get_eeglab_struct(mat: Dict[str, Any]) -> Optional[np.void]:
    """读取 EEGLAB 格式 .mat 中的 EEG 结构体。"""
    eeg = mat.get("EEG")
    if eeg is None or not isinstance(eeg, np.ndarray):
        return None
    if not eeg.dtype.names:
        return None

    try:
        return eeg[0, 0]
    except Exception:
        return None


def _extract_eeglab_labels(eeg_struct: np.void, channel_count: int) -> List[str]:
    """从 EEGLAB 的 EEG.chanlocs 中读取通道名。"""
    labels: List[str] = []

    try:
        chanlocs = np.asarray(eeg_struct["chanlocs"]).reshape(-1)

        for item in chanlocs:
            label = ""

            if hasattr(item, "dtype") and item.dtype.names and "labels" in item.dtype.names:
                label = _string(item["labels"])
            elif isinstance(item, np.void) and item.dtype.names and "labels" in item.dtype.names:
                label = _string(item["labels"])

            labels.append(label or f"CH{len(labels) + 1}")
    except Exception:
        labels = []

    if not labels:
        labels = _default_channel_names(channel_count)

    while len(labels) < channel_count:
        labels.append(f"CH{len(labels) + 1}")

    return labels[:channel_count]


def _load_eeglab_mat(mat: Dict[str, Any], file_stem: str = '') -> Optional[RawEEG]:
    """
    读取 EEGLAB 格式：
        EEG.data: [channels, samples]
        EEG.srate: 采样率
        EEG.chanlocs: 通道名
    """
    eeg_struct = _get_eeglab_struct(mat)
    if eeg_struct is None:
        return None
    if "data" not in eeg_struct.dtype.names:
        return None

    raw = eeg_struct["data"]
    if not _is_numeric_array(raw):
        return None

    data = _to_channels_samples(raw)
    channel_count = int(data.shape[0])

    srate = _scalar(eeg_struct["srate"], None) if "srate" in eeg_struct.dtype.names else None
    names = _extract_eeglab_labels(eeg_struct, channel_count)

    # 关键补充：
    # 有些 SEED 单 trial 文件会被保存成 EEGLAB 结构体：
    #   顶层变量是 EEG，真实数据是 EEG.data
    # 但文件名仍然类似 jl_eeg1.mat、jl_eeg2.mat。
    # 这种情况下，MAT 内部没有 labelAll，但可以根据文件名中的 _eegN 推断 trial 标签。
    trial_index = _trial_index_from_key(file_stem)
    inferred_label = _seed_label_for_trial(trial_index, label_vector=None)

    if inferred_label is not None:
        trial_spans = [{
            "key": "EEG.data",
            "start": 0,
            "end": int(data.shape[1]),
            "trial_index": int(trial_index),
            "label": int(inferred_label),
        }]
        label_available = True
        label_note = (
            f"EEGLAB 单 trial 文件，根据文件名 {file_stem} 中的 trial 序号 "
            f"{trial_index} 推断 SEED 标签：{inferred_label}。"
        )
    else:
        trial_spans = []
        label_available = False
        label_note = "EEGLAB 单段原始数据未能从文件名识别 SEED trial 序号，因此不计算 ACC/Macro-F1。"

    return RawEEG(
        data=data,
        srate=srate,
        channel_names=names,
        source_type="eeglab_raw",
        selected_key="EEG.data",
        original_shape=list(np.asarray(raw).shape),
        metadata={
            "reader": "EEGLAB EEG.data",
            "srate": srate,
            "label_available": label_available,
            "label_note": label_note,
            "trial_spans": trial_spans,
            "label_vector_source": "filename_seed_trial_index" if label_available else None,
            "label_encoding": "0=消极, 1=中性, 2=积极" if label_available else None,
        },
    )


def _mat_numeric_candidates(mat: Dict[str, Any]) -> List[tuple[str, np.ndarray]]:
    """读取 .mat 顶层数值矩阵候选。"""
    candidates = []
    for key, value in mat.items():
        if key.startswith("__"):
            continue
        if _is_numeric_array(value) and np.asarray(value).ndim >= 2:
            candidates.append((key, np.asarray(value)))
    return candidates


def _load_label_vector_from_mat(mat: Dict[str, Any]) -> Optional[List[int]]:
    """
    从 .mat 中尝试读取标签向量。

    支持：
        labelAll / labels / label / y

    标签转换：
        -1/0/1 -> 0/1/2
        0/1/2  -> 保持不变
    """
    for key in ["labelAll", "labels", "label", "y"]:
        if key not in mat:
            continue

        try:
            raw = np.asarray(mat[key]).reshape(-1).astype(np.int64)
            if raw.size == 0:
                continue

            values = set(np.unique(raw).tolist())
            if values.issubset({-1, 0, 1}):
                raw = raw + 1

            return [int(x) for x in raw.tolist()]
        except Exception:
            continue

    return None


def _seed_label_for_trial(trial_index: Optional[int], label_vector: Optional[List[int]]) -> Optional[int]:
    """
    根据 trial index 获取 SEED 标签。

    优先使用文件里自带的 labelAll；
    如果没有 labelAll，则使用 SEED 公开 15 trial 标签顺序。
    """
    if trial_index is None:
        return None

    zero_index = trial_index - 1

    if label_vector is not None and 0 <= zero_index < len(label_vector):
        return int(label_vector[zero_index])

    if 0 <= zero_index < len(SEED_TRIAL_LABELS_012):
        return int(SEED_TRIAL_LABELS_012[zero_index])

    return None


def _load_seed_mat_trials(mat: Dict[str, Any]) -> Optional[RawEEG]:
    """
    读取 SEED 原始 .mat。

    如果文件中有多个 *_eegN 变量，默认把 trial 沿时间维拼接成一整段原始 EEG。
    同时记录 trial_spans：
        [
          {"key": "jl_eeg1", "start": 0, "end": 47001, "trial_index": 1, "label": 2},
          ...
        ]

    后续 feature_service.py 会根据窗口中心点落在哪个 trial span 中，为窗口分配真实标签。
    """
    candidates = [(key, arr) for key, arr in _mat_numeric_candidates(mat) if _is_seed_raw_key(key)]
    if not candidates:
        return None

    candidates.sort(key=lambda item: _trial_index_from_key(item[0]) or 999)

    label_vector = _load_label_vector_from_mat(mat)

    matrices = []
    selected_keys = []
    trial_spans = []
    cursor = 0

    for key, arr in candidates:
        matrix = _to_channels_samples(arr)
        matrices.append(matrix)
        selected_keys.append(key)

    channel_count = min(m.shape[0] for m in matrices)
    fixed_matrices = []

    for key, matrix in zip(selected_keys, matrices):
        matrix = matrix[:channel_count]
        fixed_matrices.append(matrix)

        start = cursor
        end = cursor + int(matrix.shape[1])
        trial_index = _trial_index_from_key(key)
        label = _seed_label_for_trial(trial_index, label_vector)

        trial_spans.append({
            "key": key,
            "start": start,
            "end": end,
            "trial_index": trial_index,
            "label": label,
        })

        cursor = end

    data = np.concatenate(fixed_matrices, axis=1)

    label_available = any(span.get("label") is not None for span in trial_spans)

    return RawEEG(
        data=data.astype(np.float32),
        srate=None,
        channel_names=_default_channel_names(channel_count),
        source_type="seed_raw",
        selected_key="+".join(selected_keys[:5]) + ("..." if len(selected_keys) > 5 else ""),
        original_shape=list(data.shape),
        metadata={
            "reader": "SEED *_eegN concatenated",
            "trial_keys": selected_keys,
            "trial_count": len(selected_keys),
            "trial_spans": trial_spans,
            "label_vector_source": "mat_labelAll" if label_vector is not None else "seed_default_15_trials",
            "label_available": label_available,
            "label_encoding": "0=消极, 1=中性, 2=积极",
        },
    )


def _load_plain_mat_matrix(mat: Dict[str, Any]) -> Optional[RawEEG]:
    """读取普通 .mat 中最像原始 EEG 的数值矩阵。"""
    candidates = _mat_numeric_candidates(mat)
    if not candidates:
        return None

    raw_like = []
    for key, arr in candidates:
        shape = arr.shape
        if arr.ndim >= 2 and max(shape) >= 100 and any(1 < dim <= 256 for dim in shape):
            raw_like.append((key, arr))

    if not raw_like:
        return None

    raw_like.sort(key=lambda item: item[1].size, reverse=True)
    key, arr = raw_like[0]
    data = _to_channels_samples(arr)

    return RawEEG(
        data=data,
        srate=None,
        channel_names=_default_channel_names(int(data.shape[0])),
        source_type="raw_matrix",
        selected_key=key,
        original_shape=list(np.asarray(arr).shape),
        metadata={
            "reader": "plain mat numeric matrix",
            "available_numeric_keys": [k for k, _ in candidates],
            "label_available": False,
        },
    )


def _load_mat(path: Path) -> RawEEG:
    """读取 .mat 原始 EEG。"""
    try:
        mat = loadmat(str(path))
    except NotImplementedError as exc:
        raise ValueError(
            "该 MAT 可能是 v7.3/HDF5 格式，当前接口暂未解析。"
            "请另存为 v7/v7.2 MAT，或上传 csv/npy 原始矩阵。"
        ) from exc

    eeglab = _load_eeglab_mat(mat, file_stem=path.stem)
    if eeglab is not None:
        return eeglab

    seed = _load_seed_mat_trials(mat)
    if seed is not None:
        return seed

    plain = _load_plain_mat_matrix(mat)
    if plain is not None:
        return plain

    raise ValueError(
        "没有找到原始 EEG 波形。请上传 EEGLAB 的 EEG.data、"
        "SEED 的 *_eegN，或通道×采样点格式的原始矩阵。"
    )


def _load_csv_or_txt(path: Path) -> RawEEG:
    """读取 csv/txt 原始 EEG 矩阵。"""
    delimiter = "," if path.suffix.lower() == ".csv" else None

    try:
        arr = np.loadtxt(str(path), delimiter=delimiter)
    except Exception:
        arr = np.loadtxt(str(path), delimiter=delimiter, skiprows=1)

    data = _to_channels_samples(arr)

    return RawEEG(
        data=data,
        srate=None,
        channel_names=_default_channel_names(int(data.shape[0])),
        source_type="raw_matrix",
        selected_key="raw_matrix",
        original_shape=list(np.asarray(arr).shape),
        metadata={"reader": path.suffix.lower(), "label_available": False},
    )


def _load_npy(path: Path) -> RawEEG:
    """读取 npy 原始 EEG 矩阵。"""
    arr = np.load(str(path), allow_pickle=False)
    data = _to_channels_samples(arr)

    return RawEEG(
        data=data,
        srate=None,
        channel_names=_default_channel_names(int(data.shape[0])),
        source_type="raw_matrix",
        selected_key="raw_matrix",
        original_shape=list(np.asarray(arr).shape),
        metadata={"reader": ".npy", "label_available": False},
    )


def _load_npz(path: Path) -> RawEEG:
    """读取 npz 中第一个可用数值矩阵。"""
    pack = np.load(str(path), allow_pickle=False)
    keys = list(pack.keys())
    if not keys:
        raise ValueError("NPZ 文件为空。")

    for key in keys:
        arr = pack[key]
        if _is_numeric_array(arr):
            data = _to_channels_samples(arr)
            return RawEEG(
                data=data,
                srate=None,
                channel_names=_default_channel_names(int(data.shape[0])),
                source_type="raw_matrix",
                selected_key=key,
                original_shape=list(np.asarray(arr).shape),
                metadata={"reader": ".npz", "available_keys": keys, "label_available": False},
            )

    raise ValueError("NPZ 文件中没有可用的原始 EEG 数值矩阵。")


def load_raw_eeg(file_path: str | Path, override_srate: Optional[float] = None) -> RawEEG:
    """
    对外统一入口：读取原始 EEG 文件。

    参数：
        file_path:
            上传文件路径。
        override_srate:
            如果文件本身没有采样率，可以通过接口参数传入，例如 200。

    返回：
        RawEEG，其中 data 一定是 [channels, samples]。
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"原始 EEG 文件不存在：{path}")

    suffix = path.suffix.lower()

    if suffix == ".mat":
        raw = _load_mat(path)
    elif suffix in [".csv", ".txt"]:
        raw = _load_csv_or_txt(path)
    elif suffix == ".npy":
        raw = _load_npy(path)
    elif suffix == ".npz":
        raw = _load_npz(path)
    else:
        raise ValueError(f"暂不支持读取 {suffix} 原始 EEG 文件。")

    if override_srate is not None:
        raw.srate = float(override_srate)
        raw.metadata["srate_overridden"] = True

    raw.data = np.nan_to_num(raw.data.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)

    if raw.data.ndim != 2:
        raise ValueError(f"读取后的原始 EEG 不是二维矩阵：{raw.data.shape}")

    return raw
