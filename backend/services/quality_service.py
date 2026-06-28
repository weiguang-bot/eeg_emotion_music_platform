"""
quality_service.py

更严格版：系统数据质量评估服务。

本文件实现“分层 + 更精准质控”：

1. raw_wave 原始 EEG 波形：
   评估真正的脑电信号质量：
   - 文件可读性、通道数、时长
   - NaN / Inf
   - 平直通道、低方差通道
   - 掉线/零值片段
   - 极端幅值、尖峰、导数突变
   - 通道方差离群
   - 频带能量分布
   - 工频干扰比例 50Hz/60Hz 邻域
   - 高频噪声比例

2. seed_extracted_features 科研验证数据：
   评估 SEED ExtractedFeatures 文件完整性：
   - de_LDS trial 数量
   - 每个 trial 是否能转成 [N, 62, 5]
   - NaN / Inf
   - 全零 trial
   - 特征方差是否过小
   - trial 样本数是否异常
   - 标签映射是否完整

3. seed_de_feature 模型验证数据：
   评估 DE + labelAll 模型输入有效性：
   - DE / labelAll 是否存在
   - DE 是否能整理为 [N, 62, 5]
   - labelAll 数量是否匹配
   - 标签取值是否合法
   - NaN / Inf
   - 全零/低方差特征
   - 类别分布是否严重失衡

评分原则：
   之前的版本偏“可用性检查”，只要格式对，分数就很高。
   本版改成“风险加权评分”，会对伪迹、噪声、低方差、标签异常等进行更明显扣分。
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional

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


def _get_backend_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_file_path(file_path: str) -> Path:
    path = Path(file_path)
    if not path.is_absolute():
        path = _get_backend_dir() / path
    return path


def _safe_float(value: Any, digits: int = 4) -> float:
    try:
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return 0.0
        return round(value, digits)
    except Exception:
        return 0.0


def _clip_score(score: float) -> float:
    return round(max(0.0, min(100.0, float(score))), 1)


def _level_from_score(score: float) -> str:
    if score >= 85:
        return "good"
    if score >= 70:
        return "fair"
    if score >= 50:
        return "warning"
    return "bad"


def _level_text(level: str) -> str:
    mapping = {
        "good": "质量良好",
        "fair": "基本可用",
        "warning": "存在风险",
        "bad": "质量较差",
    }
    return mapping.get(level, "未知")


def _check_item(name: str, passed: bool, message: str, severity: str = "info", value: Any = None) -> Dict[str, Any]:
    item = {
        "name": name,
        "passed": bool(passed),
        "severity": severity,
        "message": message,
    }
    if value is not None:
        item["value"] = value
    return item


def _deduct(score: float, amount: float) -> float:
    return max(0.0, float(score) - float(amount))


def _mat_keys(file_path: Path) -> List[str]:
    mat = sio.loadmat(str(file_path), verify_compressed_data_integrity=False)
    return [k for k in mat.keys() if not k.startswith("__")]


def _load_mat(file_path: Path) -> Dict[str, Any]:
    return sio.loadmat(str(file_path), verify_compressed_data_integrity=False)


def _infer_dataset_type(dataset: EEGDataset, file_path: Path) -> Dict[str, Any]:
    dataset_type = getattr(dataset, "dataset_type", None)
    display_type = getattr(dataset, "display_type", None)

    if dataset_type and dataset_type != "unknown":
        return {
            "dataset_type": dataset_type,
            "display_type": display_type or dataset_type,
            "message": getattr(dataset, "detect_message", "") or "",
        }

    return detect_eeg_file_type(file_path)


def _label_distribution(labels: np.ndarray) -> Dict[str, int]:
    labels = np.asarray(labels).reshape(-1).astype(np.int64)
    names = {
        -1: "消极(-1)",
        0: "消极/中性(0)",
        1: "中性/积极(1)",
        2: "积极(2)",
    }
    result = {}
    for v in sorted(np.unique(labels).tolist()):
        result[names.get(int(v), str(int(v)))] = int(np.sum(labels == v))
    return result


def _frequency_metrics(raw_data: np.ndarray, srate: float) -> Dict[str, Any]:
    """
    计算频域质控指标。

    返回：
        band_energy_ratio:
            1-50Hz 总能量内的五频带占比。
        line_noise_ratio_50:
            49-51Hz 能量 / 1-50Hz 总能量。
        line_noise_ratio_60:
            59-61Hz 能量 / 1-70Hz 总能量，若采样率不足则为 0。
        high_freq_ratio:
            45-50Hz 能量 / 1-50Hz 总能量。
    """
    x = np.asarray(raw_data, dtype=np.float32)

    # 最多抽 60 秒，避免接口太慢。
    max_samples = int(min(x.shape[1], max(1, int(srate * 60))))
    x = x[:, :max_samples]

    nperseg = min(1024, x.shape[1])
    if nperseg < 16:
        return {
            "band_energy_ratio": {},
            "line_noise_ratio_50": 0.0,
            "line_noise_ratio_60": 0.0,
            "high_freq_ratio": 0.0,
        }

    freqs, psd = welch(x, fs=float(srate), nperseg=nperseg, axis=1)

    def _ratio(low: float, high: float, total_low: float, total_high: float) -> float:
        total_high = min(total_high, srate / 2.0 - 1e-6)
        high = min(high, srate / 2.0 - 1e-6)
        if high <= low or total_high <= total_low:
            return 0.0

        total_mask = (freqs >= total_low) & (freqs <= total_high)
        mask = (freqs >= low) & (freqs <= high)

        if not np.any(total_mask) or not np.any(mask):
            return 0.0

        total_power = np.trapz(psd[:, total_mask], freqs[total_mask], axis=1) + 1e-8
        power = np.trapz(psd[:, mask], freqs[mask], axis=1)
        return _safe_float(np.mean(power / total_power))

    bands = {
        "delta": (1.0, 4.0),
        "theta": (4.0, 8.0),
        "alpha": (8.0, 14.0),
        "beta": (14.0, 31.0),
        "gamma": (31.0, 50.0),
    }

    band_ratio = {}
    for name, (low, high) in bands.items():
        band_ratio[name] = _ratio(low, high, 1.0, 50.0)

    return {
        "band_energy_ratio": band_ratio,
        "line_noise_ratio_50": _ratio(49.0, 51.0, 1.0, 50.0),
        "line_noise_ratio_60": _ratio(59.0, 61.0, 1.0, 70.0),
        "high_freq_ratio": _ratio(45.0, 50.0, 1.0, 50.0),
    }


def _robust_artifact_metrics(data: np.ndarray) -> Dict[str, Any]:
    """
    用鲁棒统计检测幅值异常和尖峰。

    不假设单位是 μV，因为用户上传数据单位可能不统一。
    只看相对于自身分布的异常程度。
    """
    x = np.asarray(data, dtype=np.float32)
    x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)

    # 最多抽前 60 秒对应数据，降低计算。
    # 这里不知道采样率，用全部也可接受；为了稳，限制最大 200*60。
    max_samples = min(x.shape[1], 12000)
    x = x[:, :max_samples]

    median = np.median(x, axis=1, keepdims=True)
    mad = np.median(np.abs(x - median), axis=1, keepdims=True)
    robust_sigma = 1.4826 * mad
    robust_sigma[robust_sigma < 1e-8] = 1.0

    robust_z = np.abs((x - median) / robust_sigma)

    outlier_ratio = float(np.mean(robust_z > 8.0))
    severe_outlier_ratio = float(np.mean(robust_z > 12.0))

    # 导数突变检测。
    dx = np.diff(x, axis=1)
    dx_med = np.median(dx, axis=1, keepdims=True)
    dx_mad = np.median(np.abs(dx - dx_med), axis=1, keepdims=True)
    dx_sigma = 1.4826 * dx_mad
    dx_sigma[dx_sigma < 1e-8] = 1.0

    dz = np.abs((dx - dx_med) / dx_sigma)
    spike_ratio = float(np.mean(dz > 10.0))

    # 零值/近零比例，检测掉线或补零。
    near_zero_ratio = float(np.mean(np.abs(x) < 1e-8))

    # 饱和/削顶：某些值大量重复出现在极值附近。
    flat_top_ratio = 0.0
    try:
        q999 = np.percentile(np.abs(x), 99.9)
        if q999 > 1e-8:
            flat_top_ratio = float(np.mean(np.abs(x) >= q999))
    except Exception:
        flat_top_ratio = 0.0

    return {
        "robust_outlier_ratio": _safe_float(outlier_ratio, 6),
        "severe_outlier_ratio": _safe_float(severe_outlier_ratio, 6),
        "spike_ratio": _safe_float(spike_ratio, 6),
        "near_zero_ratio": _safe_float(near_zero_ratio, 6),
        "flat_top_ratio": _safe_float(flat_top_ratio, 6),
    }


def _evaluate_raw_wave_quality(dataset: EEGDataset, file_path: Path, detect: Dict[str, Any]) -> Dict[str, Any]:
    """
    更严格的原始 EEG 波形质控。
    """
    score = 100.0
    checks: List[Dict[str, Any]] = []
    suggestions: List[str] = []

    if load_raw_eeg is None:
        return {
            "quality_type": "raw_wave_quality",
            "dataset_type": "raw_wave",
            "display_type": "原始 EEG 信号质量评估",
            "score": 0,
            "level": "bad",
            "level_text": "质量较差",
            "summary": "系统缺少 raw_eeg_service.load_raw_eeg，无法读取原始波形。",
            "checks": [
                _check_item("原始波形读取服务", False, "缺少 raw_eeg_service.py 或 load_raw_eeg 函数。", "error")
            ],
            "suggestions": ["请确认 backend/services/raw_eeg_service.py 存在，并且包含 load_raw_eeg。"],
        }

    raw = load_raw_eeg(file_path)
    data = np.asarray(raw.data, dtype=np.float32)
    srate = float(raw.srate or 200.0)

    channel_count, sample_count = data.shape
    duration_sec = sample_count / max(srate, 1.0)

    checks.append(_check_item(
        "文件读取",
        True,
        f"成功读取原始 EEG：{channel_count} 通道 × {sample_count} 采样点。",
        "success",
        {"shape": [int(channel_count), int(sample_count)], "srate": srate}
    ))

    # 通道数。
    if channel_count == NUM_CHANNELS:
        checks.append(_check_item("通道数检查", True, "通道数为 62，与模型默认通道数一致。", "success", channel_count))
    elif channel_count > NUM_CHANNELS:
        score = _deduct(score, 8)
        checks.append(_check_item("通道数检查", False, f"通道数为 {channel_count}，多于 62，后续可能截取前 62 通道。", "warning", channel_count))
        suggestions.append("通道数多于 62，建议确认通道顺序与训练数据完全一致。")
    else:
        score = _deduct(score, 25)
        checks.append(_check_item("通道数检查", False, f"通道数为 {channel_count}，少于 62。", "error", channel_count))
        suggestions.append("通道数不足会明显影响模型输入，建议上传完整 62 通道数据。")

    # 时长。
    if duration_sec >= 30:
        checks.append(_check_item("采样时长检查", True, f"数据时长约 {duration_sec:.2f} 秒。", "success"))
    elif duration_sec >= 10:
        score = _deduct(score, 8)
        checks.append(_check_item("采样时长检查", False, f"数据时长约 {duration_sec:.2f} 秒，偏短。", "warning"))
        suggestions.append("数据时长偏短，特征估计可能不稳定，建议上传更长 EEG 片段。")
    else:
        score = _deduct(score, 20)
        checks.append(_check_item("采样时长检查", False, f"数据时长仅 {duration_sec:.2f} 秒，过短。", "error"))
        suggestions.append("数据过短，建议至少上传 30 秒以上片段，科研验证建议使用完整 trial。")

    # NaN/Inf。
    nan_count = int(np.isnan(data).sum())
    inf_count = int(np.isinf(data).sum())
    if nan_count == 0 and inf_count == 0:
        checks.append(_check_item("NaN/Inf 检查", True, "未发现 NaN 或 Inf。", "success"))
    else:
        score = _deduct(score, 30)
        checks.append(_check_item(
            "NaN/Inf 检查",
            False,
            f"发现 NaN={nan_count}, Inf={inf_count}。",
            "error",
            {"nan": nan_count, "inf": inf_count}
        ))
        suggestions.append("存在缺失值或无穷值，建议先修复数据或重新导出。")

    data_clean = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0)

    # 平直/低方差通道。
    std_per_channel = np.std(data_clean, axis=1)
    std_median = float(np.median(std_per_channel)) if len(std_per_channel) > 0 else 0.0

    flat_channels = np.where(std_per_channel < 1e-8)[0].tolist()
    if std_median > 1e-8:
        low_var_channels = np.where(std_per_channel < 0.1 * std_median)[0].tolist()
        high_var_channels = np.where(std_per_channel > 8.0 * std_median)[0].tolist()
    else:
        low_var_channels = list(range(channel_count))
        high_var_channels = []

    if not flat_channels and len(low_var_channels) == 0:
        checks.append(_check_item("平直/低方差通道检查", True, "未发现明显平直或低方差通道。", "success"))
    else:
        deduct = min(30, 8 * len(flat_channels) + 3 * len(low_var_channels))
        score = _deduct(score, deduct)
        checks.append(_check_item(
            "平直/低方差通道检查",
            False,
            f"发现平直通道 {len(flat_channels)} 个，低方差通道 {len(low_var_channels)} 个。",
            "error" if flat_channels else "warning",
            {"flat_channels": flat_channels[:30], "low_var_channels": low_var_channels[:30]}
        ))
        suggestions.append("存在平直或低方差通道，建议检查电极接触、坏道或数据导出过程。")

    if len(high_var_channels) == 0:
        checks.append(_check_item("高方差通道检查", True, "未发现明显高方差离群通道。", "success"))
    else:
        score = _deduct(score, min(18, 3 * len(high_var_channels)))
        checks.append(_check_item(
            "高方差通道检查",
            False,
            f"发现 {len(high_var_channels)} 个高方差离群通道。",
            "warning",
            high_var_channels[:30]
        ))
        suggestions.append("高方差通道可能包含运动伪迹、肌电或接触不良，建议进一步检查。")

    # 鲁棒伪迹指标。
    artifact = _robust_artifact_metrics(data_clean)
    outlier_ratio = artifact["robust_outlier_ratio"]
    severe_ratio = artifact["severe_outlier_ratio"]
    spike_ratio = artifact["spike_ratio"]
    near_zero_ratio = artifact["near_zero_ratio"]

    if outlier_ratio <= 0.005 and severe_ratio <= 0.001 and spike_ratio <= 0.005:
        checks.append(_check_item("尖峰/异常幅值检查", True, "鲁棒统计下未发现明显尖峰或异常幅值。", "success", artifact))
    else:
        # 更严格扣分。
        deduct = 0.0
        if outlier_ratio > 0.005:
            deduct += min(18, outlier_ratio * 1000)
        if severe_ratio > 0.001:
            deduct += min(15, severe_ratio * 2000)
        if spike_ratio > 0.005:
            deduct += min(15, spike_ratio * 1000)
        score = _deduct(score, deduct)
        checks.append(_check_item(
            "尖峰/异常幅值检查",
            False,
            "检测到一定比例的鲁棒离群点或导数突变，可能存在眼电、肌电、运动伪迹或坏点。",
            "warning" if deduct < 20 else "error",
            artifact
        ))
        suggestions.append("建议对原始 EEG 进行伪迹检测、坏点修复、ICA/滤波或人工检查。")

    if near_zero_ratio <= 0.05:
        checks.append(_check_item("掉线/补零比例检查", True, "近零值比例正常。", "success", near_zero_ratio))
    else:
        score = _deduct(score, min(25, near_zero_ratio * 80))
        checks.append(_check_item(
            "掉线/补零比例检查",
            False,
            f"近零值比例为 {near_zero_ratio:.4f}，可能存在掉线、补零或无效片段。",
            "warning",
            near_zero_ratio
        ))
        suggestions.append("近零值比例偏高，建议检查是否存在数据掉线或长时间无效片段。")

    # 频域噪声。
    freq = _frequency_metrics(data_clean, srate=srate)
    band_ratio = freq.get("band_energy_ratio", {})
    line50 = float(freq.get("line_noise_ratio_50", 0.0))
    line60 = float(freq.get("line_noise_ratio_60", 0.0))
    high_freq = float(freq.get("high_freq_ratio", 0.0))

    checks.append(_check_item("频带能量概览", True, "已计算频带能量占比。", "info", band_ratio))

    if line50 <= 0.08 and line60 <= 0.08:
        checks.append(_check_item("工频干扰检查", True, "50Hz/60Hz 邻域能量占比未明显偏高。", "success", {"line50": line50, "line60": line60}))
    else:
        score = _deduct(score, 12)
        checks.append(_check_item(
            "工频干扰检查",
            False,
            "50Hz 或 60Hz 邻域能量占比偏高，可能存在工频干扰。",
            "warning",
            {"line50": line50, "line60": line60}
        ))
        suggestions.append("建议检查工频干扰，必要时使用陷波滤波或改善采集环境。")

    if high_freq <= 0.25:
        checks.append(_check_item("高频噪声检查", True, "45–50Hz 高频能量占比未明显偏高。", "success", high_freq))
    else:
        score = _deduct(score, 10)
        checks.append(_check_item(
            "高频噪声检查",
            False,
            "45–50Hz 高频能量占比偏高，可能存在肌电或高频噪声。",
            "warning",
            high_freq
        ))
        suggestions.append("高频噪声偏高，建议检查肌电伪迹或做适当滤波。")

    # 额外：评分封顶规则，避免“有硬伤仍高分”。
    if channel_count < NUM_CHANNELS or nan_count > 0 or inf_count > 0 or len(flat_channels) > 0:
        score = min(score, 75.0)
    if duration_sec < 10 or len(flat_channels) >= 5:
        score = min(score, 60.0)

    score = _clip_score(score)
    level = _level_from_score(score)
    summary = f"原始 EEG 信号质量评估完成，综合评分 {score:.1f}，结论：{_level_text(level)}。"

    if not suggestions:
        suggestions.append("数据质量整体较好，可继续进行波形查看、特征提取和情绪预测。")

    return {
        "quality_type": "raw_wave_quality",
        "dataset_type": "raw_wave",
        "display_type": "原始 EEG 信号质量评估",
        "score": score,
        "level": level,
        "level_text": _level_text(level),
        "summary": summary,
        "checks": checks,
        "suggestions": suggestions,
        "metrics": {
            "channel_count": int(channel_count),
            "sample_count": int(sample_count),
            "srate": srate,
            "duration_sec": _safe_float(duration_sec),
            "std_median": _safe_float(std_median),
            "flat_channels": flat_channels,
            "low_var_channels": low_var_channels[:50],
            "high_var_channels": high_var_channels[:50],
            "artifact": artifact,
            "frequency": freq,
        },
        "detect": detect,
    }


def _evaluate_seed_extracted_features_quality(dataset: EEGDataset, file_path: Path, detect: Dict[str, Any]) -> Dict[str, Any]:
    """
    更严格的 SEED ExtractedFeatures 完整性检查。
    """
    score = 100.0
    checks: List[Dict[str, Any]] = []
    suggestions: List[str] = []

    if to_n_c_b is None:
        return {
            "quality_type": "seed_extracted_features_integrity",
            "dataset_type": "seed_extracted_features",
            "display_type": "科研验证数据完整性检查",
            "score": 0,
            "level": "bad",
            "level_text": "质量较差",
            "summary": "系统缺少 seed_de_convert_service.to_n_c_b，无法检查 de_LDS 特征。",
            "checks": [_check_item("转换服务检查", False, "缺少 seed_de_convert_service.py 或 to_n_c_b 函数。", "error")],
            "suggestions": ["请确认 backend/services/seed_de_convert_service.py 已经放入项目。"],
        }

    mat = _load_mat(file_path)
    keys = [k for k in mat.keys() if not k.startswith("__")]
    de_lds_keys = sorted(
        [k for k in keys if k.startswith("de_LDS")],
        key=lambda x: int(x.replace("de_LDS", "")) if x.replace("de_LDS", "").isdigit() else 999
    )

    if len(de_lds_keys) == 15:
        checks.append(_check_item("de_LDS trial 完整性", True, "检测到完整的 de_LDS1~de_LDS15。", "success", de_lds_keys))
    else:
        missing = [f"de_LDS{i}" for i in range(1, 16) if f"de_LDS{i}" not in de_lds_keys]
        score = _deduct(score, 35)
        checks.append(_check_item(
            "de_LDS trial 完整性",
            False,
            f"检测到 {len(de_lds_keys)} 个 de_LDS trial，期望 15 个。",
            "error",
            {"found": de_lds_keys, "missing": missing}
        ))
        suggestions.append("SEED ExtractedFeatures 应包含 de_LDS1~de_LDS15，trial 缺失会影响标签和精度计算。")

    total_samples = 0
    bad_trials = []
    trial_shapes = {}
    nan_total = 0
    inf_total = 0
    zero_trials = []
    low_var_trials = []
    sample_counts = []

    for key in de_lds_keys:
        try:
            arr = to_n_c_b(mat[key])
            trial_shapes[key] = list(arr.shape)
            sample_counts.append(int(arr.shape[0]))
            total_samples += int(arr.shape[0])

            nan_total += int(np.isnan(arr).sum())
            inf_total += int(np.isinf(arr).sum())

            arr_clean = np.nan_to_num(arr)
            if np.allclose(arr_clean, 0):
                zero_trials.append(key)
            if float(np.std(arr_clean)) < 1e-8:
                low_var_trials.append(key)

            if arr.ndim != 3 or arr.shape[1:] != (NUM_CHANNELS, NUM_BANDS):
                bad_trials.append(key)
        except Exception:
            bad_trials.append(key)

    if not bad_trials and de_lds_keys:
        checks.append(_check_item("特征形状检查", True, "所有 de_LDS trial 均可转为 [N, 62, 5]。", "success", trial_shapes))
    else:
        score = _deduct(score, 30)
        checks.append(_check_item(
            "特征形状检查",
            False,
            "部分 de_LDS trial 无法转为 [N, 62, 5]。",
            "error",
            {"bad_trials": bad_trials, "trial_shapes": trial_shapes}
        ))
        suggestions.append("请确认 de_LDS 特征维度是否为 [62,N,5] 或 [N,62,5]。")

    if nan_total == 0 and inf_total == 0:
        checks.append(_check_item("NaN/Inf 检查", True, "未发现 NaN 或 Inf。", "success"))
    else:
        score = _deduct(score, 30)
        checks.append(_check_item(
            "NaN/Inf 检查",
            False,
            f"发现 NaN={nan_total}, Inf={inf_total}。",
            "error",
            {"nan": nan_total, "inf": inf_total}
        ))
        suggestions.append("特征中存在 NaN/Inf，建议重新生成 ExtractedFeatures。")

    if not zero_trials and not low_var_trials:
        checks.append(_check_item("全零/低方差特征检查", True, "未发现全零或极低方差 trial。", "success"))
    else:
        score = _deduct(score, min(25, 8 * len(zero_trials) + 5 * len(low_var_trials)))
        checks.append(_check_item(
            "全零/低方差特征检查",
            False,
            "部分 trial 特征全零或方差过低。",
            "warning",
            {"zero_trials": zero_trials, "low_var_trials": low_var_trials}
        ))
        suggestions.append("全零或低方差 trial 可能是预处理失败或文件损坏。")

    if total_samples > 0:
        checks.append(_check_item("样本数量检查", True, f"共检测到 {total_samples} 个特征样本。", "success", total_samples))
    else:
        score = _deduct(score, 35)
        checks.append(_check_item("样本数量检查", False, "没有检测到可用特征样本。", "error"))

    if sample_counts:
        median_samples = float(np.median(sample_counts))
        abnormal_trials = [
            de_lds_keys[i]
            for i, n in enumerate(sample_counts)
            if median_samples > 0 and (n < 0.5 * median_samples or n > 2.0 * median_samples)
        ]
        if not abnormal_trials:
            checks.append(_check_item("trial 样本数一致性", True, "各 trial 样本数未发现明显异常。", "success", sample_counts))
        else:
            score = _deduct(score, min(15, 3 * len(abnormal_trials)))
            checks.append(_check_item(
                "trial 样本数一致性",
                False,
                "部分 trial 样本数与其他 trial 差异过大。",
                "warning",
                {"sample_counts": sample_counts, "abnormal_trials": abnormal_trials}
            ))
            suggestions.append("部分 trial 样本数异常，建议确认文件是否完整或预处理是否中断。")

    # 若存在硬伤，限制最高分。
    if len(de_lds_keys) != 15 or bad_trials or nan_total > 0 or inf_total > 0:
        score = min(score, 75.0)
    if len(de_lds_keys) < 10 or total_samples == 0:
        score = min(score, 50.0)

    score = _clip_score(score)
    level = _level_from_score(score)
    summary = f"SEED ExtractedFeatures 完整性检查完成，综合评分 {score:.1f}，结论：{_level_text(level)}。"

    if not suggestions:
        suggestions.append("科研验证数据完整性较好，可继续转换为 DE + labelAll 并进行模型验证。")

    return {
        "quality_type": "seed_extracted_features_integrity",
        "dataset_type": "seed_extracted_features",
        "display_type": "SEED 特征完整性检查",
        "score": score,
        "level": level,
        "level_text": _level_text(level),
        "summary": summary,
        "checks": checks,
        "suggestions": suggestions,
        "metrics": {
            "de_lds_trial_count": len(de_lds_keys),
            "total_samples": int(total_samples),
            "sample_counts": sample_counts,
            "nan_count": nan_total,
            "inf_count": inf_total,
            "zero_trials": zero_trials,
            "low_var_trials": low_var_trials,
            "trial_shapes": trial_shapes,
        },
        "detect": detect,
    }


def _ensure_de_shape(arr: np.ndarray) -> np.ndarray:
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

    raise ValueError(f"DE 无法整理为 [N, 62, 5]，当前 shape={x.shape}")


def _evaluate_seed_de_feature_quality(dataset: EEGDataset, file_path: Path, detect: Dict[str, Any]) -> Dict[str, Any]:
    """
    更严格的 DE + labelAll 模型输入质量检查。
    """
    score = 100.0
    checks: List[Dict[str, Any]] = []
    suggestions: List[str] = []

    suffix = file_path.suffix.lower()
    keys: List[str] = []

    DE = None
    labels = None

    if suffix == ".mat":
        mat = _load_mat(file_path)
        keys = [k for k in mat.keys() if not k.startswith("__")]

        if "DE" in mat:
            DE = mat["DE"]
            checks.append(_check_item("DE 变量检查", True, "检测到 DE 变量。", "success"))
        else:
            score = _deduct(score, 40)
            checks.append(_check_item("DE 变量检查", False, "未检测到 DE 变量。", "error", keys))
            suggestions.append("模型验证数据必须包含 DE 变量。")

        if "labelAll" in mat:
            labels = np.asarray(mat["labelAll"]).reshape(-1).astype(np.int64)
            checks.append(_check_item("labelAll 检查", True, "检测到 labelAll 标签。", "success"))
        else:
            score = _deduct(score, 25)
            checks.append(_check_item("labelAll 检查", False, "未检测到 labelAll，无法计算 ACC/Macro-F1。", "warning"))
            suggestions.append("如果需要显示 ACC/Macro-F1，请上传包含 labelAll 的数据。")

    elif suffix == ".npz":
        pack = np.load(str(file_path), allow_pickle=True)
        keys = list(pack.keys())

        if "DE" in pack:
            DE = pack["DE"]
        elif "features" in pack:
            DE = pack["features"]

        if DE is not None:
            checks.append(_check_item("DE/features 变量检查", True, "检测到 DE/features 变量。", "success"))
        else:
            score = _deduct(score, 40)
            checks.append(_check_item("DE/features 变量检查", False, "未检测到 DE 或 features。", "error", keys))

        if "labelAll" in pack:
            labels = np.asarray(pack["labelAll"]).reshape(-1).astype(np.int64)
            checks.append(_check_item("labelAll 检查", True, "检测到 labelAll 标签。", "success"))
        elif "labels" in pack:
            labels = np.asarray(pack["labels"]).reshape(-1).astype(np.int64)
            checks.append(_check_item("labels 检查", True, "检测到 labels 标签。", "success"))
        else:
            score = _deduct(score, 25)
            checks.append(_check_item("标签检查", False, "未检测到 labelAll/labels，无法计算 ACC/Macro-F1。", "warning"))

    else:
        score = 0
        checks.append(_check_item("文件格式检查", False, f"模型输入质量检查暂不支持 {suffix}。", "error"))

    de_shape = None
    nan_count = 0
    inf_count = 0
    label_dist = None
    low_var_ratio = 0.0
    class_imbalance_ratio = None

    if DE is not None:
        try:
            de_fixed = _ensure_de_shape(DE)
            de_shape = list(de_fixed.shape)

            checks.append(_check_item("DE 形状检查", True, f"DE 可整理为 {de_shape}。", "success", de_shape))

            if de_fixed.shape[0] < 30:
                score = _deduct(score, 12)
                checks.append(_check_item("样本数检查", False, f"DE 样本数为 {de_fixed.shape[0]}，偏少。", "warning"))
                suggestions.append("样本数偏少，验证指标不稳定，建议使用完整被试/完整 session 数据。")
            else:
                checks.append(_check_item("样本数检查", True, f"DE 样本数为 {de_fixed.shape[0]}。", "success"))

            nan_count = int(np.isnan(de_fixed).sum())
            inf_count = int(np.isinf(de_fixed).sum())

            if nan_count == 0 and inf_count == 0:
                checks.append(_check_item("NaN/Inf 检查", True, "DE 中未发现 NaN 或 Inf。", "success"))
            else:
                score = _deduct(score, 30)
                checks.append(_check_item(
                    "NaN/Inf 检查",
                    False,
                    f"DE 中发现 NaN={nan_count}, Inf={inf_count}。",
                    "error",
                    {"nan": nan_count, "inf": inf_count}
                ))
                suggestions.append("DE 中存在 NaN/Inf，建议重新生成特征。")

            de_clean = np.nan_to_num(de_fixed)
            if np.allclose(de_clean, 0):
                score = _deduct(score, 35)
                checks.append(_check_item("全零特征检查", False, "DE 特征几乎全为 0。", "error"))
                suggestions.append("DE 特征全零，模型无法正常判断情绪。")
            else:
                checks.append(_check_item("全零特征检查", True, "DE 不是全零特征。", "success"))

            feature_std = np.std(de_clean.reshape(de_clean.shape[0], -1), axis=0)
            low_var_ratio = float(np.mean(feature_std < 1e-8))
            if low_var_ratio <= 0.1:
                checks.append(_check_item("低方差特征比例", True, "低方差特征比例正常。", "success", _safe_float(low_var_ratio)))
            else:
                score = _deduct(score, min(20, low_var_ratio * 50))
                checks.append(_check_item(
                    "低方差特征比例",
                    False,
                    f"低方差特征比例为 {low_var_ratio:.4f}，可能存在无效通道或异常特征。",
                    "warning",
                    _safe_float(low_var_ratio)
                ))
                suggestions.append("低方差特征比例偏高，建议检查 DE 生成过程和通道有效性。")

            if labels is not None:
                if len(labels) == de_fixed.shape[0]:
                    checks.append(_check_item("标签数量一致性", True, "labelAll 数量与 DE 样本数一致。", "success"))
                else:
                    score = _deduct(score, 30)
                    checks.append(_check_item(
                        "标签数量一致性",
                        False,
                        f"标签数量 {len(labels)} 与 DE 样本数 {de_fixed.shape[0]} 不一致。",
                        "error"
                    ))
                    suggestions.append("标签数量不一致会导致 ACC/Macro-F1 计算无效。")

                unique = sorted(np.unique(labels).tolist())
                if set(unique).issubset({-1, 0, 1}) or set(unique).issubset({0, 1, 2}):
                    checks.append(_check_item("标签取值检查", True, f"标签取值合法：{unique}", "success"))
                    label_dist = _label_distribution(labels)

                    counts = np.array(list(label_dist.values()), dtype=np.float32)
                    if len(counts) >= 2 and counts.min() > 0:
                        class_imbalance_ratio = float(counts.max() / counts.min())
                        if class_imbalance_ratio <= 3.0:
                            checks.append(_check_item("类别分布检查", True, "类别分布未发现严重失衡。", "success", label_dist))
                        else:
                            score = _deduct(score, 10)
                            checks.append(_check_item(
                                "类别分布检查",
                                False,
                                "类别分布存在明显失衡，验证指标可能偏置。",
                                "warning",
                                label_dist
                            ))
                            suggestions.append("类别分布失衡会影响 ACC/Macro-F1 解释，建议使用完整 SEED trial 或报告 Macro-F1。")
                else:
                    score = _deduct(score, 15)
                    checks.append(_check_item("标签取值检查", False, f"标签取值异常：{unique}", "warning"))
                    suggestions.append("SEED 三分类标签通常应为 -1/0/1 或 0/1/2。")
        except Exception as exc:
            score = _deduct(score, 40)
            checks.append(_check_item("DE 形状检查", False, str(exc), "error"))
            suggestions.append("请确认 DE 是否为 [N,62,5] 或可转换为该形状。")

    # 硬伤封顶。
    if DE is None:
        score = min(score, 40.0)
    if labels is None:
        score = min(score, 82.0)
    if nan_count > 0 or inf_count > 0:
        score = min(score, 70.0)

    score = _clip_score(score)
    level = _level_from_score(score)
    summary = f"模型输入数据质量检查完成，综合评分 {score:.1f}，结论：{_level_text(level)}。"

    if not suggestions:
        suggestions.append("模型输入数据格式较好，可继续进行情绪识别和验证指标计算。")

    return {
        "quality_type": "seed_de_feature_integrity",
        "dataset_type": "seed_de_feature",
        "display_type": "模型输入有效性检查",
        "score": score,
        "level": level,
        "level_text": _level_text(level),
        "summary": summary,
        "checks": checks,
        "suggestions": suggestions,
        "metrics": {
            "available_keys": keys,
            "de_shape": de_shape,
            "nan_count": nan_count,
            "inf_count": inf_count,
            "label_distribution": label_dist,
            "low_var_ratio": _safe_float(low_var_ratio),
            "class_imbalance_ratio": _safe_float(class_imbalance_ratio) if class_imbalance_ratio else None,
        },
        "detect": detect,
    }


def evaluate_quality(dataset_id: int) -> Dict[str, Any]:
    """
    统一质控入口。
    """
    dataset = EEGDataset.query.get(int(dataset_id))
    if dataset is None:
        raise ValueError("数据集不存在，无法进行质量评估。")

    file_path = _resolve_file_path(dataset.file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"数据文件不存在：{file_path}")

    detect = _infer_dataset_type(dataset, file_path)
    dataset_type = detect.get("dataset_type") or getattr(dataset, "dataset_type", "unknown") or "unknown"

    if dataset_type == "raw_wave":
        result = _evaluate_raw_wave_quality(dataset, file_path, detect)
    elif dataset_type == "seed_extracted_features":
        result = _evaluate_seed_extracted_features_quality(dataset, file_path, detect)
    elif dataset_type == "seed_de_feature":
        result = _evaluate_seed_de_feature_quality(dataset, file_path, detect)
    else:
        result = {
            "quality_type": "unknown_quality",
            "dataset_type": dataset_type,
            "display_type": "未知格式检查",
            "score": 0,
            "level": "bad",
            "level_text": "质量较差",
            "summary": detect.get("message") or "系统暂未识别该文件格式，无法完成质量评估。",
            "checks": [
                _check_item("文件类型识别", False, detect.get("message") or "未知格式。", "error")
            ],
            "suggestions": ["请上传原始 EEG 波形、SEED ExtractedFeatures 或包含 DE+labelAll 的模型验证数据。"],
            "metrics": {},
            "detect": detect,
        }

    result["dataset_id"] = int(dataset.id)
    result["filename"] = dataset.filename
    result["file_path"] = str(file_path)
    result["status_recommendation"] = "quality_checked" if result.get("score", 0) >= 50 else "quality_failed"

    return result


def evaluate_quality_summary(dataset_id: int) -> Dict[str, Any]:
    return evaluate_quality(dataset_id)
