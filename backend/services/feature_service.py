"""
feature_service.py

模型输入特征提取服务。

后端自动识别三种上传文件：
    A. raw_wave:
        原始 EEG 波形。现在会先按论文级高度还原流程生成类 ExtractedFeatures 的 de_LDS，
        再转为 DE + labelAll，最后输入模型。
        如果能识别 trial 序号，会生成 labels 并可计算 ACC/Macro-F1；
        如果不能识别真实标签，则只输出预测结果。

    B. seed_extracted_features:
        SEED ExtractedFeatures 文件，含 de_LDS1 ~ de_LDS15。
        后台自动转成 DE + labelAll，再按训练脚本处理，可显示 ACC/Macro-F1。

    C. seed_de_feature:
        已有 DE + labelAll。
        直接按训练脚本处理，可显示 ACC/Macro-F1。

训练一致性：
    对 B/C，严格对齐你的训练脚本：
        DE: [N, 62, 5]
        labelAll: [N]
        DE.reshape(N, 310)
        per_file_zscore(axis=0)
        reshape(N, 62, 5)
        expand -> [N, 1, 62, 5]

    对 A，raw->de_LDS 是论文级重建，不是官方源码逐值复刻。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import scipy.io as sio

from database.models import EEGDataset
from services.eeg_file_detect_service import detect_eeg_file_type
from services.seed_de_convert_service import convert_extracted_features_to_de_label, to_n_c_b
from services.seed_raw_to_extracted_service import raw_wave_to_extracted_features


NUM_CHANNELS = 62
NUM_BANDS = 5
BAND_NAMES = ["Delta", "Theta", "Alpha", "Beta", "Gamma"]

EXACT_FEATURE_VERSION = "SEED-Auto-DE-62x5-LA-CTMixer-per-file-zscore"
RAW_RECON_FEATURE_VERSION = "RawWave-ReconstructedSEED-DE-62x5-LA-CTMixer-per-file-zscore"
VALID_FEATURE_TYPES = {EXACT_FEATURE_VERSION, RAW_RECON_FEATURE_VERSION}

# 兼容旧 emotion.py 的导入习惯。
FEATURE_VERSION = EXACT_FEATURE_VERSION

SEED_LABELS_012 = [2, 1, 0, 0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0]


def _get_backend_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def _feature_cache_dir() -> Path:
    cache_dir = _get_backend_dir() / "feature_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _converted_cache_dir() -> Path:
    cache_dir = _get_backend_dir() / "converted_feature_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _resolve_file_path(file_path: str) -> Path:
    path = Path(file_path)
    if not path.is_absolute():
        path = _get_backend_dir() / path
    return path


def _parse_session(value: Any, default: int = 1) -> int:
    if value is None:
        return default
    text = str(value)
    for candidate in ["1", "2", "3"]:
        if candidate in text:
            return int(candidate)
    return default


def normalize_labels_for_ce(labels: np.ndarray) -> np.ndarray:
    labels = np.asarray(labels).reshape(-1).astype(np.int64)
    unique = sorted(np.unique(labels).tolist())
    if unique == [-1, 0, 1]:
        labels = labels + 1
    return labels.astype(np.int64)


def per_file_zscore(data_2d: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    data_2d = np.asarray(data_2d, dtype=np.float32)
    mean = data_2d.mean(axis=0, keepdims=True)
    std = data_2d.std(axis=0, keepdims=True)
    std = np.where(std < eps, 1.0, std)
    return (data_2d - mean) / std


def _load_de_label_from_seed_de_file(
    file_path: Path,
    data_key: Optional[str] = None,
) -> Tuple[np.ndarray, Optional[np.ndarray], Dict[str, Any]]:
    suffix = file_path.suffix.lower()

    if suffix == ".mat":
        mat = sio.loadmat(str(file_path), verify_compressed_data_integrity=False)
        keys = [k for k in mat.keys() if not k.startswith("__")]
        selected_key = data_key or "DE"

        if selected_key not in mat:
            raise ValueError(f"文件中没有 {selected_key}，当前可用变量为：{keys}")

        DE = np.asarray(mat[selected_key], dtype=np.float32)
        labels = np.asarray(mat["labelAll"]).reshape(-1).astype(np.int64) if "labelAll" in mat else None

        return DE, labels, {
            "input_format": "seed_de_feature",
            "selected_key": selected_key,
            "label_key": "labelAll" if labels is not None else None,
            "available_keys": keys,
            "raw_de_shape": list(DE.shape),
        }

    if suffix == ".npz":
        pack = np.load(str(file_path), allow_pickle=True)
        keys = list(pack.keys())
        selected_key = data_key or ("DE" if "DE" in keys else "features")
        if selected_key not in pack:
            raise ValueError(f"npz 中没有 {selected_key}，当前可用变量为：{keys}")

        DE = np.asarray(pack[selected_key], dtype=np.float32)
        labels = None
        if "labelAll" in pack:
            labels = np.asarray(pack["labelAll"]).reshape(-1).astype(np.int64)
        elif "labels" in pack:
            labels = np.asarray(pack["labels"]).reshape(-1).astype(np.int64)

        return DE, labels, {
            "input_format": "seed_de_feature_npz",
            "selected_key": selected_key,
            "label_key": "labelAll/labels" if labels is not None else None,
            "available_keys": keys,
            "raw_de_shape": list(DE.shape),
        }

    raise ValueError(f"当前模型验证数据建议使用 .mat/.npz，暂不支持 {suffix}")


def _ensure_n_62_5(data: np.ndarray) -> np.ndarray:
    arr = np.asarray(data, dtype=np.float32)
    arr = np.squeeze(arr)
    arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)

    if arr.ndim == 4 and arr.shape[1:] == (1, NUM_CHANNELS, NUM_BANDS):
        return arr[:, 0, :, :].astype(np.float32)

    if arr.ndim == 3:
        if arr.shape[1:] == (NUM_CHANNELS, NUM_BANDS):
            return arr.astype(np.float32)
        if arr.shape[0] == NUM_CHANNELS and arr.shape[2] == NUM_BANDS:
            return np.transpose(arr, (1, 0, 2)).astype(np.float32)
        if arr.shape[0] == NUM_CHANNELS and arr.shape[1] == NUM_BANDS:
            return np.transpose(arr, (2, 0, 1)).astype(np.float32)

    if arr.ndim == 2 and arr.shape[1] == NUM_CHANNELS * NUM_BANDS:
        return arr.reshape(-1, NUM_CHANNELS, NUM_BANDS).astype(np.float32)

    raise ValueError(f"无法整理成 [N, 62, 5]，当前形状：{arr.shape}")


def _label_distribution(labels: Optional[np.ndarray]) -> Optional[Dict[str, int]]:
    if labels is None:
        return None
    names = {0: "消极", 1: "中性", 2: "积极"}
    return {
        names.get(int(label), str(label)): int(np.sum(labels == label))
        for label in sorted(np.unique(labels).tolist())
    }


def _band_energy_summary(features_3d: np.ndarray) -> Dict[str, float]:
    abs_raw = np.abs(features_3d)
    return {name: round(float(np.mean(abs_raw[:, :, i])), 4) for i, name in enumerate(BAND_NAMES)}


def _region_summary(features_3d: np.ndarray) -> Dict[str, float]:
    abs_raw = np.abs(features_3d)
    return {
        "frontal": round(float(np.mean(abs_raw[:, :16, :])), 4),
        "temporal": round(float(np.mean(abs_raw[:, 16:32, :])), 4),
        "parietal": round(float(np.mean(abs_raw[:, 32:48, :])), 4),
        "occipital": round(float(np.mean(abs_raw[:, 48:, :])), 4),
    }


def _prepare_model_features(DE: np.ndarray, labels: Optional[np.ndarray]) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    features_raw = _ensure_n_62_5(DE)

    labels_out = None
    if labels is not None:
        labels_out = normalize_labels_for_ce(labels)
        if len(labels_out) != features_raw.shape[0]:
            raise ValueError(f"标签数量 {len(labels_out)} 与 DE 样本数 {features_raw.shape[0]} 不一致。")

    data_2d = features_raw.reshape(features_raw.shape[0], -1)
    data_2d = per_file_zscore(data_2d)
    features_norm = data_2d.reshape(-1, NUM_CHANNELS, NUM_BANDS).astype(np.float32)
    model_features = features_norm[:, np.newaxis, :, :].astype(np.float32)
    return features_raw, model_features, labels_out


def _de_label_from_reconstructed_extracted(extracted: Dict[str, np.ndarray]) -> Tuple[np.ndarray, Optional[np.ndarray], Dict[str, Any]]:
    """
    将 raw_wave_to_extracted_features 生成的 de_LDS* 转成 DE + labelAll。
    """
    keys = [k for k in extracted.keys() if k.startswith("de_LDS")]
    if not keys:
        raise ValueError("raw->ExtractedFeatures 后没有生成 de_LDS*。")

    def trial_idx(k: str) -> int:
        import re
        m = re.search(r"de_LDS(\d+)$", k)
        return int(m.group(1)) if m else 9999

    keys = sorted(keys, key=trial_idx)

    all_de = []
    all_labels = []
    label_available = True
    shapes = {}

    for key in keys:
        idx = trial_idx(key)
        x = to_n_c_b(extracted[key])  # [N, 62, 5]
        all_de.append(x)
        shapes[key] = list(x.shape)

        if 1 <= idx <= len(SEED_LABELS_012):
            y = np.full((x.shape[0],), SEED_LABELS_012[idx - 1], dtype=np.int64)
            all_labels.append(y)
        else:
            label_available = False

    DE = np.concatenate(all_de, axis=0).astype(np.float32)
    labels = np.concatenate(all_labels, axis=0).astype(np.int64) if label_available and all_labels else None

    meta = {
        "input_format": "raw_wave_reconstructed_extracted_features",
        "selected_feature": "de_LDS",
        "trial_keys": keys,
        "trial_shapes": shapes,
        "DE_shape": list(DE.shape),
        "label_available": labels is not None,
        "note": "原始波形先重建 de_LDS，再转成 DE + labelAll。",
    }

    return DE, labels, meta


def extract_feature_summary(
    dataset_id: int,
    data_key: Optional[str] = None,
    session: Optional[int] = None,
    srate: Optional[float] = None,
    window_sec: float = 1.0,
    step_sec: float = 1.0,
    max_windows: int = 2048,
    force_reextract: bool = True,
    **kwargs: Any,
) -> Dict[str, Any]:
    """
    自动提取模型输入特征。
    """
    del step_sec
    del max_windows
    del force_reextract
    del kwargs

    start = time.perf_counter()

    dataset = EEGDataset.query.get(int(dataset_id))
    if dataset is None:
        raise ValueError("数据集不存在，无法提取特征。")

    file_path = _resolve_file_path(dataset.file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"上传文件不存在：{file_path}")

    detect = detect_eeg_file_type(file_path)
    dtype = detect.get("dataset_type", "unknown")
    session_id = int(session or _parse_session(getattr(dataset, "session_name", None), default=1))

    if dtype == "seed_de_feature":
        DE, labels, load_meta = _load_de_label_from_seed_de_file(file_path, data_key=data_key)
        feature_version = EXACT_FEATURE_VERSION
        feature_source = "seed_de_feature_exact"

    elif dtype == "seed_extracted_features":
        DE, labels, convert_meta = convert_extracted_features_to_de_label(file_path, session=session_id)
        load_meta = {
            "input_format": "seed_extracted_features",
            "feature_source": "converted_de_LDS_to_DE_labelAll",
            "convert_meta": convert_meta,
        }
        feature_version = EXACT_FEATURE_VERSION
        feature_source = "seed_extracted_features_exact"

    elif dtype == "raw_wave":
        extracted, raw_to_extracted_meta = raw_wave_to_extracted_features(
            file_path=file_path,
            srate=None if srate in [None, "", 0, "0"] else float(srate),
            window_sec=float(window_sec),
        )
        DE, labels, recon_meta = _de_label_from_reconstructed_extracted(extracted)

        # 可选保存一份类 ExtractedFeatures，方便你检查。
        converted_path = _converted_cache_dir() / f"dataset_{dataset.id}_reconstructed_extracted_features.mat"
        sio.savemat(str(converted_path), extracted)

        load_meta = {
            "input_format": "raw_wave",
            "feature_source": "paper_reconstructed_raw_to_de_LDS",
            "raw_to_extracted_meta": raw_to_extracted_meta,
            "reconstructed_extracted_mat": str(converted_path),
            "recon_meta": recon_meta,
            "warning": "该 raw->de_LDS 为论文级高度还原版，不保证与官方 ExtractedFeatures 逐值完全一致。",
        }
        feature_version = RAW_RECON_FEATURE_VERSION
        feature_source = "raw_wave_reconstructed_seed_de_LDS"

    else:
        raise ValueError(
            f"无法从该文件提取模型特征：{detect.get('message')}"
            "请上传原始 EEG 波形、SEED ExtractedFeatures 或包含 DE+labelAll 的验证数据。"
        )

    features_raw, model_features, labels_out = _prepare_model_features(DE, labels)
    features_norm = model_features[:, 0, :, :]

    cache_dir = _feature_cache_dir()
    feature_path = cache_dir / f"dataset_{dataset.id}_{feature_version.replace('/', '_')}.npz"
    label_dist = _label_distribution(labels_out)

    meta = {
        "dataset_id": int(dataset.id),
        "source_file": str(file_path),
        "detected_file": detect,
        "feature_type": feature_version,
        "feature_version": feature_version,
        "feature_source": feature_source,
        "model_input": "[N, 1, 62, 5]",
        "load_meta": load_meta,
        "raw_feature_shape": list(features_raw.shape),
        "model_input_shape": list(model_features.shape),
        "label_available": labels_out is not None,
        "label_distribution": label_dist,
        "normalization": {
            "name": "per_file_zscore_axis0",
            "description": "把 DE reshape 为 [N, 310]，按 axis=0 做 z-score，再恢复为 [N, 1, 62, 5]，与训练脚本一致。",
            "eps": 1e-6,
        },
        "validation_note": (
            "有真实标签，可显示 ACC/Macro-F1。"
            if labels_out is not None
            else "无真实标签，正式系统只显示情绪预测，不显示 ACC/Macro-F1。"
        ),
    }

    save_payload = {
        "features": model_features.astype(np.float32),
        "features_3d": features_norm.astype(np.float32),
        "raw_de_features": features_raw.astype(np.float32),
        "metadata_json": np.array(json.dumps(meta, ensure_ascii=False)),
    }
    if labels_out is not None:
        save_payload["labels"] = labels_out.astype(np.int64)

    np.savez_compressed(str(feature_path), **save_payload)

    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "feature_type": feature_version,
        "shape_info": f"{model_features.shape[0]} × 1 × 62 × 5",
        "feature_path": str(feature_path),
        "band_energy": _band_energy_summary(features_raw),
        "region_summary": _region_summary(features_raw),
        "preprocess": {
            "detected_type": dtype,
            "display_type": detect.get("display_type"),
            "feature_source": feature_source,
            "normalization": "per-file zscore axis=0，与训练代码一致",
            "label_available": labels_out is not None,
            "label_distribution": label_dist,
            "feature_cache": str(feature_path),
            "elapsed_ms": round(elapsed_ms, 3),
            "message": detect.get("message"),
        },
        "model_input_shape": list(model_features.shape),
        "raw_feature_shape": list(features_raw.shape),
        "feature_version": feature_version,
        "label_available": labels_out is not None,
        "label_distribution": label_dist,
        "detected_file": detect,
    }
