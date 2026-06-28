"""
seed_de_convert_service.py

SEED ExtractedFeatures 转换服务。

作用：
    将 SEED/ExtractedFeatures 文件中的 de_LDS1 ~ de_LDS15
    转换成你训练脚本需要的：
        DE:       [N, 62, 5]
        labelAll: [N]

这部分逻辑来自你的 conver_SEED_DE.py：
    - de_LDSi 常见形状是 [62, N, 5]；
    - 转成 [N, 62, 5]；
    - 按 SEED 三分类 15 trial 标签顺序生成 labelAll。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import scipy.io as sio


LABEL_SEED3 = {
    1: [2, 1, 0, 0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0],
    2: [2, 1, 0, 0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0],
    3: [2, 1, 0, 0, 1, 2, 0, 1, 2, 2, 1, 0, 1, 2, 0],
}


def sort_trial_keys(keys: List[str]) -> List[str]:
    """按 de_LDS 后面的 trial 编号排序。"""
    def trial_idx(k: str) -> int:
        m = re.search(r"de_LDS(\d+)$", k)
        return int(m.group(1)) if m else 9999
    return sorted(keys, key=trial_idx)


def to_n_c_b(arr: np.ndarray) -> np.ndarray:
    """
    把单个 trial 特征统一转成 [N, 62, 5]。

    常见输入：
        [62, N, 5] -> [N, 62, 5]
    """
    arr = np.asarray(arr)

    if arr.ndim != 3:
        raise ValueError(f"trial 特征不是 3 维，实际 shape={arr.shape}")

    shape = arr.shape

    if shape[0] == 62 and shape[2] == 5:
        return np.transpose(arr, (1, 0, 2)).astype(np.float32)

    if shape[1] == 62 and shape[2] == 5:
        return arr.astype(np.float32)

    axes = list(range(3))
    ch_axis = None
    band_axis = None

    for i, s in enumerate(shape):
        if s == 62 and ch_axis is None:
            ch_axis = i
        if s == 5 and band_axis is None:
            band_axis = i

    if ch_axis is None or band_axis is None:
        raise ValueError(f"无法识别通道轴/频带轴，shape={shape}")

    n_axis = [a for a in axes if a not in (ch_axis, band_axis)][0]
    out = np.transpose(arr, (n_axis, ch_axis, band_axis)).astype(np.float32)

    if out.shape[1] != 62 or out.shape[2] != 5:
        raise ValueError(f"转换后形状异常：{out.shape}，原始 shape={shape}")

    return out


def convert_extracted_features_to_de_label(
    src_file: str | Path,
    session: int = 1,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """
    将单个 SEED ExtractedFeatures 文件转成 DE + labelAll。

    参数：
        src_file:
            上传的 ExtractedFeatures .mat 文件。
        session:
            SEED session 编号，1/2/3。三分类标签顺序当前相同，但仍保留参数。

    返回：
        DE:
            [N, 62, 5]
        labelAll:
            [N]
        meta:
            转换摘要。
    """
    path = Path(src_file)
    mat = sio.loadmat(str(path), verify_compressed_data_integrity=False)

    trial_keys = [k for k in mat.keys() if k.startswith("de_LDS")]
    trial_keys = sort_trial_keys(trial_keys)

    if len(trial_keys) != 15:
        raise ValueError(f"{path.name} 中 de_LDS trial 数不是 15，而是 {len(trial_keys)}。")

    if int(session) not in LABEL_SEED3:
        raise ValueError(f"session 必须是 1/2/3，当前为：{session}")

    labels = LABEL_SEED3[int(session)]

    all_trials = []
    all_labels = []
    trial_shapes = {}

    for idx, key in enumerate(trial_keys):
        x = to_n_c_b(mat[key])
        y = np.full((x.shape[0],), labels[idx], dtype=np.int64)

        all_trials.append(x)
        all_labels.append(y)
        trial_shapes[key] = list(x.shape)

    DE = np.concatenate(all_trials, axis=0).astype(np.float32)
    labelAll = np.concatenate(all_labels, axis=0).astype(np.int64)

    meta = {
        "source_file": str(path),
        "session": int(session),
        "trial_keys": trial_keys,
        "trial_count": len(trial_keys),
        "trial_shapes_after_convert": trial_shapes,
        "DE_shape": list(DE.shape),
        "labelAll_shape": list(labelAll.shape),
        "label_distribution": {
            str(int(c)): int(np.sum(labelAll == c))
            for c in sorted(np.unique(labelAll).tolist())
        },
        "converter": "seed_de_convert_service.convert_extracted_features_to_de_label",
    }

    return DE, labelAll, meta
