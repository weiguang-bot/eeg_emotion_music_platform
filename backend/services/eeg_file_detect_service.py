"""
eeg_file_detect_service.py

EEG 上传文件自动识别服务。

目的：
    用户不需要知道 DE、de_LDS、ExtractedFeatures 等概念。
    上传后由后端自动判断文件属于哪一类，再决定能做哪些功能。

识别类型：
    raw_wave:
        原始 EEG 波形，例如 EEGLAB EEG.data、csv/npy 原始矩阵。
        可做波形可视化；可做情绪预测，但通常没有真实标签，因此不显示 ACC/Macro-F1。

    seed_extracted_features:
        SEED 官方/预处理后的 ExtractedFeatures 文件，含 de_LDS1 ~ de_LDS15。
        后端可自动转成 DE + labelAll，再进入模型验证流程，可显示 ACC/Macro-F1。

    seed_de_feature:
        已经是模型训练格式的文件，含 DE + labelAll。
        直接按训练脚本处理，可显示 ACC/Macro-F1。

    unknown:
        暂不识别。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import scipy.io as sio


def _safe_mat_keys(path: Path) -> List[str]:
    """读取 .mat 顶层变量名。"""
    mat = sio.loadmat(str(path), verify_compressed_data_integrity=False)
    return [k for k in mat.keys() if not k.startswith("__")]


def _mat_has_eeg_data(path: Path) -> bool:
    """判断是否是 EEGLAB 风格的 EEG.data。"""
    try:
        mat = sio.loadmat(str(path), verify_compressed_data_integrity=False)
        eeg = mat.get("EEG")
        if eeg is None or not isinstance(eeg, np.ndarray):
            return False
        if not eeg.dtype.names:
            return False
        eeg_struct = eeg[0, 0]
        return "data" in eeg_struct.dtype.names
    except Exception:
        return False


def _mat_numeric_raw_like(path: Path) -> bool:
    """
    判断 .mat 是否可能是普通原始 EEG 矩阵。
    条件较宽：至少一个二维以上数值矩阵，且存在像通道数的轴和较长采样轴。
    """
    try:
        mat = sio.loadmat(str(path), verify_compressed_data_integrity=False)
        for key, value in mat.items():
            if key.startswith("__"):
                continue
            if not isinstance(value, np.ndarray):
                continue
            if value.size == 0 or not np.issubdtype(value.dtype, np.number):
                continue
            shape = value.shape
            if len(shape) >= 2 and max(shape) >= 100 and any(1 < dim <= 256 for dim in shape):
                return True
        return False
    except Exception:
        return False


def detect_eeg_file_type(file_path: str | Path) -> Dict[str, Any]:
    """
    自动识别上传的 EEG 文件类型。

    返回字段：
        dataset_type:
            raw_wave / seed_extracted_features / seed_de_feature / unknown
        display_type:
            给前端看的中文类型名
        can_preview_wave:
            是否能画原始波形
        can_extract_feature:
            是否能提取模型输入特征
        can_infer:
            是否能做情绪识别
        can_validate:
            是否有标签，可显示 ACC/Macro-F1
        message:
            给前端/日志看的解释
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    base = {
        "dataset_type": "unknown",
        "display_type": "未知格式",
        "can_preview_wave": False,
        "can_extract_feature": False,
        "can_infer": False,
        "can_validate": False,
        "message": "系统暂未识别该文件格式。",
        "detected_keys": [],
    }

    if not path.exists():
        base["message"] = f"文件不存在：{path}"
        return base

    # csv/txt/npy 默认认为是原始波形矩阵。
    if suffix in [".csv", ".txt", ".npy"]:
        return {
            **base,
            "dataset_type": "raw_wave",
            "display_type": "原始波形",
            "can_preview_wave": True,
            "can_extract_feature": True,
            "can_infer": True,
            "can_validate": False,
            "message": "系统识别为原始 EEG 波形数据：可绘制波形，可做无标签情绪预测；没有真实标签时不显示 ACC/Macro-F1。",
        }

    if suffix == ".npz":
        try:
            pack = np.load(str(path), allow_pickle=True)
            keys = list(pack.keys())
            if ("DE" in keys or "features" in keys) and ("labelAll" in keys or "labels" in keys):
                return {
                    **base,
                    "dataset_type": "seed_de_feature",
                    "display_type": "模型验证数据",
                    "can_preview_wave": False,
                    "can_extract_feature": True,
                    "can_infer": True,
                    "can_validate": True,
                    "message": "系统识别为已处理的模型验证数据：可直接进行情绪识别并计算 ACC/Macro-F1。",
                    "detected_keys": keys,
                }
            return {
                **base,
                "dataset_type": "raw_wave",
                "display_type": "原始波形",
                "can_preview_wave": True,
                "can_extract_feature": True,
                "can_infer": True,
                "can_validate": False,
                "message": "系统识别为 npz 数值数据，按原始波形/无标签数据处理。",
                "detected_keys": keys,
            }
        except Exception as exc:
            return {**base, "message": f"NPZ 文件识别失败：{exc}"}

    if suffix != ".mat":
        return base

    try:
        keys = _safe_mat_keys(path)
    except Exception as exc:
        return {**base, "message": f"MAT 文件读取失败：{exc}"}

    key_set = set(keys)
    de_lds_keys = sorted([k for k in keys if k.startswith("de_LDS")])

    # C：已经有 DE + labelAll。
    if "DE" in key_set and "labelAll" in key_set:
        return {
            **base,
            "dataset_type": "seed_de_feature",
            "display_type": "模型验证数据",
            "can_preview_wave": False,
            "can_extract_feature": True,
            "can_infer": True,
            "can_validate": True,
            "message": "系统识别为已处理的 SEED DE 验证数据：可直接进行情绪识别并计算 ACC/Macro-F1。",
            "detected_keys": keys,
        }

    # B：ExtractedFeatures，包含 de_LDS trial 特征。
    if len(de_lds_keys) > 0:
        return {
            **base,
            "dataset_type": "seed_extracted_features",
            "display_type": "科研验证数据",
            "can_preview_wave": False,
            "can_extract_feature": True,
            "can_infer": True,
            "can_validate": True,
            "message": "系统识别为 SEED ExtractedFeatures 科研验证数据：后台会自动转换为 DE + labelAll，再进行模型验证。",
            "detected_keys": keys,
        }

    # A：EEGLAB 原始波形。
    if _mat_has_eeg_data(path):
        return {
            **base,
            "dataset_type": "raw_wave",
            "display_type": "原始波形",
            "can_preview_wave": True,
            "can_extract_feature": True,
            "can_infer": True,
            "can_validate": False,
            "message": "系统识别为 EEGLAB 原始 EEG 波形：可绘制波形，可做无标签情绪预测；没有真实标签时不显示 ACC/Macro-F1。",
            "detected_keys": keys,
        }

    # 普通矩阵原始波形。
    if _mat_numeric_raw_like(path):
        return {
            **base,
            "dataset_type": "raw_wave",
            "display_type": "原始波形",
            "can_preview_wave": True,
            "can_extract_feature": True,
            "can_infer": True,
            "can_validate": False,
            "message": "系统识别为普通原始 EEG 矩阵：可绘制波形，可做无标签情绪预测；没有真实标签时不显示 ACC/Macro-F1。",
            "detected_keys": keys,
        }

    return {
        **base,
        "message": "MAT 文件已读取，但没有发现 EEG.data、de_LDS* 或 DE + labelAll。",
        "detected_keys": keys,
    }
