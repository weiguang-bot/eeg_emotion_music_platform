"""
audio_feature_service.py

歌曲音频特征提取与调节型分类服务。

这一版修正了“看起来分析了，其实没有真实分析”的问题：
1. wav：即使没有 librosa，也会用 scipy 读取波形并计算能量、BPM、频谱特征；
2. mp3/flac/m4a/ogg/aac：需要安装 librosa 才能做真实分析；
3. 如果环境无法解析音频，不再用默认分数伪装成真实结果，而是返回 analysis_quality=not_analyzed，前端会提示用户。

第一版推荐系统不强制训练音乐模型，采用：
用户手动分类优先 + 真实音频特征评分 + 情绪调节规则。
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

try:
    import librosa  # type: ignore
except Exception:  # pragma: no cover
    librosa = None

try:
    from scipy.io import wavfile  # type: ignore
except Exception:  # pragma: no cover
    wavfile = None


CATEGORY_META = {
    "舒缓放松型": {
        "tag": "relax",
        "desc": "低节奏、低能量、适合紧张或高唤醒状态下放松。",
    },
    "情绪安抚型": {
        "tag": "soothe",
        "desc": "旋律温和、刺激较弱，适合消极或低落状态下安抚。",
    },
    "积极唤醒型": {
        "tag": "activate",
        "desc": "节奏和能量适中偏高，适合低唤醒、低积极状态下温和激活。",
    },
    "稳定专注型": {
        "tag": "focus",
        "desc": "节奏稳定、能量适中，适合中性状态维持和专注场景。",
    },
    "睡眠助眠型": {
        "tag": "sleep",
        "desc": "节奏慢、能量低、适合睡前放松和低刺激干预。",
    },
    "轻度激励型": {
        "tag": "positive",
        "desc": "积极但不过强刺激，适合轻微低落时逐步提升情绪。",
    },
}

DEFAULT_FEATURES = {
    "duration": 0.0,
    "tempo": 0.0,
    "energy": 0.0,
    "loudness": 0.0,
    "rms": 0.0,
    "zero_crossing_rate": 0.0,
    "spectral_centroid": 0.0,
    "spectral_bandwidth": 0.0,
    "rolloff": 0.0,
}

ZERO_SCORES = {
    "relax_score": 0.0,
    "soothe_score": 0.0,
    "positive_score": 0.0,
    "focus_score": 0.0,
    "sleep_score": 0.0,
    "stress_relief_score": 0.0,
}


def _safe_float(value, default=0.0) -> float:
    try:
        x = float(value)
        if math.isnan(x) or math.isinf(x):
            return float(default)
        return x
    except Exception:
        return float(default)


def _clip01(value: float) -> float:
    return float(max(0.0, min(1.0, value)))


def _normalize_audio(y: np.ndarray) -> np.ndarray:
    """把音频数组统一成单声道 float32，并尽量归一化到 [-1, 1]。"""
    y = np.asarray(y)
    if y.ndim > 1:
        # scipy 读取 wav 时通常是 [samples, channels]，这里转为单声道。
        y = np.mean(y, axis=1)
    if np.issubdtype(y.dtype, np.integer):
        max_val = np.iinfo(y.dtype).max
        y = y.astype(np.float32) / max(max_val, 1)
    else:
        y = y.astype(np.float32)
    y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0)
    if y.size == 0:
        return np.zeros(1, dtype=np.float32)
    peak = float(np.max(np.abs(y)))
    if peak > 1.5:
        y = y / peak
    return y.astype(np.float32)


def _estimate_tempo_from_envelope(y: np.ndarray, sr: int) -> float:
    """无 librosa 时的轻量 BPM 估计，只用于排序和展示，不作为专业音乐学 BPM。"""
    if y.size < sr:
        return 0.0
    hop_seconds = 0.05
    hop = max(int(sr * hop_seconds), 1)
    frame = max(int(sr * 0.10), hop)
    env = []
    for start in range(0, len(y) - frame, hop):
        chunk = y[start:start + frame]
        env.append(float(np.mean(np.abs(chunk))))
    env = np.asarray(env, dtype=np.float32)
    if env.size < 8 or float(np.std(env)) < 1e-6:
        return 0.0
    env = env - np.mean(env)
    corr = np.correlate(env, env, mode="full")[env.size - 1:]
    min_bpm, max_bpm = 50, 170
    min_lag = max(int((60.0 / max_bpm) / hop_seconds), 1)
    max_lag = min(int((60.0 / min_bpm) / hop_seconds), corr.size - 1)
    if max_lag <= min_lag:
        return 0.0
    lag = int(np.argmax(corr[min_lag:max_lag]) + min_lag)
    bpm = 60.0 / (lag * hop_seconds)
    return float(max(40.0, min(190.0, bpm)))

# 提取音频的特征，包括  时长、BPM、能量、响度、RMS、过零率、频谱质心、频谱带宽、滚降点（在论文中已经证明了指标的有效性）
def _extract_with_librosa(path: str) -> Dict:
    """使用 librosa 进行真实音频分析，支持 mp3/wav/flac 等多种格式。"""
    y, sr = librosa.load(path, sr=None, mono=True)  # 加载音乐
    y = _normalize_audio(y)               # 将音频多通道转换为单通道
    duration = float(librosa.get_duration(y=y, sr=sr))   # 计算总时长
    rms_arr = librosa.feature.rms(y=y)[0]    # 计算均方根能量
    rms = float(np.mean(rms_arr)) if rms_arr.size else 0.0   # 总体的 RMS 值
    energy = _clip01(rms * 8.0)
    loudness = float(20.0 * np.log10(max(rms, 1e-6)))   # 计算响度
    zcr = float(np.mean(librosa.feature.zero_crossing_rate(y)[0]))   # 过零率，即波形符号变化的频率。
    centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)[0]))   # 频谱质心，代表频率的“重心”，反映声音的明亮程度。
    bandwidth = float(np.mean(librosa.feature.spectral_bandwidth(y=y, sr=sr)[0]))  # 频谱带宽，表示频率围绕质心的分散程度。
    rolloff = float(np.mean(librosa.feature.spectral_rolloff(y=y, sr=sr)[0]))  # 滚降频率，即 85% 能量所在的频率。
    tempo = 0.0
    try:
        # 新版 librosa 推荐 beat_track；部分版本返回数组，所以这里做兼容。
        tempo_val = librosa.beat.tempo(y=y, sr=sr)
        tempo = float(np.asarray(tempo_val).flatten()[0])
    except Exception:
        tempo = _estimate_tempo_from_envelope(y, int(sr))
    return {
        "duration": _safe_float(duration),
        "tempo": _safe_float(tempo),
        "energy": _clip01(energy),
        "loudness": _safe_float(loudness),
        "rms": _safe_float(rms),
        "zero_crossing_rate": _safe_float(zcr),
        "spectral_centroid": _safe_float(centroid),
        "spectral_bandwidth": _safe_float(bandwidth),
        "rolloff": _safe_float(rolloff),
        "backend": "librosa",
        "analysis_quality": "audio_analyzed",
        "analysis_warning": "",
    }


def _extract_with_scipy_wav(path: str) -> Dict:
    """未安装 librosa 时，使用 scipy 对 wav 做真实波形分析。"""
    if wavfile is None:
        data = dict(DEFAULT_FEATURES)
        data.update({
            "backend": "metadata_only",
            "analysis_quality": "not_analyzed",
            "analysis_warning": "当前环境没有 scipy，无法解析 wav 音频。",
        })
        return data

    sr, data = wavfile.read(path)
    y = _normalize_audio(data)
    duration = float(len(y) / max(int(sr), 1))
    rms = float(np.sqrt(np.mean(np.square(y)))) if y.size else 0.0
    energy = _clip01(rms * 8.0)
    loudness = float(20.0 * np.log10(max(rms, 1e-6)))
    zcr = float(np.mean(np.abs(np.diff(np.signbit(y)).astype(np.float32)))) if y.size > 2 else 0.0

    # 取前 60 秒做频谱分析，避免长音频上传时太慢。
    sample = y[: min(y.size, int(sr) * 60)]
    if sample.size < 16:
        centroid = bandwidth = rolloff = 0.0
    else:
        spectrum = np.abs(np.fft.rfft(sample)) + 1e-8
        freqs = np.fft.rfftfreq(sample.size, d=1.0 / max(int(sr), 1))
        centroid = float(np.sum(freqs * spectrum) / np.sum(spectrum))
        bandwidth = float(np.sqrt(np.sum(((freqs - centroid) ** 2) * spectrum) / np.sum(spectrum)))
        cumsum = np.cumsum(spectrum)
        idx = int(np.searchsorted(cumsum, 0.85 * cumsum[-1]))
        rolloff = float(freqs[min(idx, freqs.size - 1)])

    tempo = _estimate_tempo_from_envelope(y, int(sr))
    return {
        "duration": _safe_float(duration),
        "tempo": _safe_float(tempo),
        "energy": _clip01(energy),
        "loudness": _safe_float(loudness),
        "rms": _safe_float(rms),
        "zero_crossing_rate": _safe_float(zcr),
        "spectral_centroid": _safe_float(centroid),
        "spectral_bandwidth": _safe_float(bandwidth),
        "rolloff": _safe_float(rolloff),
        "backend": "scipy_wav",
        "analysis_quality": "audio_analyzed",
        "analysis_warning": "当前使用 scipy 对 wav 做轻量真实分析；安装 librosa 后可支持更多格式和更完整特征。",
    }


def extract_audio_features(path: str) -> Dict:
    """提取音频基础特征。无法解析时明确标记 not_analyzed，不再伪造默认分析结果。"""
    p = Path(path)
    if not p.exists():
        data = dict(DEFAULT_FEATURES)
        data.update({
            "backend": "file_not_found",
            "analysis_quality": "not_analyzed",
            "analysis_warning": "服务器未找到歌曲文件。",
        })
        return data

    suffix = p.suffix.lower()
    # 提取音频特征
    try:
        if librosa is not None:
            return _extract_with_librosa(str(p))
        if suffix == ".wav":
            return _extract_with_scipy_wav(str(p))

        data = dict(DEFAULT_FEATURES)
        data.update({
            "backend": "metadata_only",
            "analysis_quality": "not_analyzed",
            "analysis_warning": "当前环境未安装 librosa，非 wav 格式只能入库和播放，不能做真实音频特征分析。请安装 librosa，或上传 wav 文件。",
        })
        return data
    except Exception as exc:
        data = dict(DEFAULT_FEATURES)
        data.update({
            "backend": "extract_failed",
            "analysis_quality": "not_analyzed",
            "analysis_warning": f"音频分析失败：{exc}",
        })
        return data



'''
舒缓放松型分数 relax_score：慢节奏 + 低能量 + 低噪音 + 不刺耳 → 放松。
情绪安抚型分数 sleep_score：更强调慢节奏和低能量（减少亮度影响）→ 助眠。
积极唤醒型（包含轻度激励）分数 focus_score：中等节奏 + 中等能量 + 低噪音 + 中等亮度 → 专注。
稳定专注型分数 positive_score：快节奏 + 高能量 + 明亮 + 中等节奏 → 积极唤醒。
睡眠助眠型分数 soothe_score：放松 + 专注 + 低能量 → 安抚情绪。
压力缓解型（综合性）分数 stress_relief_score：放松 + 助眠 + 低噪音 → 减压。
'''
def score_music_for_therapy(features: Dict) -> Dict:
    """根据真实音频特征计算情绪调节分数；未分析音频时返回 0 分，并由前端提示。"""
    if features.get("analysis_quality") != "audio_analyzed":
        return dict(ZERO_SCORES, score_valid=False, score_source="not_analyzed")

    tempo = _safe_float(features.get("tempo"), 0.0)
    # 如果轻量 BPM 估计失败，用 80 作为中性节奏，不影响其他真实特征。
    tempo_for_score = tempo if tempo > 0 else 80.0
    energy = _clip01(_safe_float(features.get("energy"), 0.0))
    zcr = _clip01(_safe_float(features.get("zero_crossing_rate"), 0.0) * 4.0)
    centroid = _safe_float(features.get("spectral_centroid"), 0.0)
    brightness = _clip01((centroid - 500.0) / 4500.0) if centroid > 0 else 0.35

    slow = _clip01((95.0 - tempo_for_score) / 55.0)
    medium = _clip01(1.0 - abs(tempo_for_score - 85.0) / 55.0)
    fast = _clip01((tempo_for_score - 80.0) / 70.0)
    low_energy = 1.0 - energy
    low_noise = 1.0 - zcr

    relax_score = _clip01(0.42 * slow + 0.34 * low_energy + 0.16 * low_noise + 0.08 * (1.0 - brightness))
    sleep_score = _clip01(0.52 * slow + 0.34 * low_energy + 0.14 * low_noise)
    focus_score = _clip01(0.40 * medium + 0.25 * (1.0 - abs(energy - 0.45) / 0.45) + 0.20 * low_noise + 0.15 * (1.0 - abs(brightness - 0.45)))
    positive_score = _clip01(0.36 * fast + 0.30 * energy + 0.20 * brightness + 0.14 * medium)
    soothe_score = _clip01(0.45 * relax_score + 0.30 * focus_score + 0.25 * low_energy)
    stress_relief_score = _clip01(0.52 * relax_score + 0.28 * sleep_score + 0.20 * low_noise)

    return {
        "relax_score": round(relax_score, 4),
        "soothe_score": round(soothe_score, 4),
        "positive_score": round(positive_score, 4),
        "focus_score": round(focus_score, 4),
        "sleep_score": round(sleep_score, 4),
        "stress_relief_score": round(stress_relief_score, 4),
        "score_valid": True,
        "score_source": "audio_features",
    }

# 选取一个分数最大的作为判断音乐属于什么类型
def infer_category_from_scores(scores: Dict) -> Tuple[str, str]:
    """根据最高调节分数推断歌曲分类和内部标签。"""
    if not scores.get("score_valid"):
        return "待人工确认", "unknown"

    mapping = [
        ("睡眠助眠型", "sleep_score"),
        ("舒缓放松型", "relax_score"),
        ("情绪安抚型", "soothe_score"),
        ("稳定专注型", "focus_score"),
        ("积极唤醒型", "positive_score"),
        ("轻度激励型", "positive_score"),
    ]
    best_category, best_key = max(mapping, key=lambda item: _safe_float(scores.get(item[1]), 0.0))
    if best_key == "positive_score" and _safe_float(scores.get("positive_score"), 0.0) < 0.72:
        best_category = "轻度激励型"
    return best_category, CATEGORY_META[best_category]["tag"]


def build_music_analysis(path: str, user_category: str | None = None) -> Dict:
    """完整音乐分析入口。"""
    features = extract_audio_features(path)   # 提取声音特征
    scores = score_music_for_therapy(features)   # 根据提取的特征，计算六个类型的分数
    auto_category, auto_tag = infer_category_from_scores(scores)  # 根据计算出的分数自动判断出一个歌曲那个最大的标签

    # 用户手动更改歌曲标签
    if user_category and user_category in CATEGORY_META:
        final_category = user_category
        final_tag = CATEGORY_META[user_category]["tag"]
    else:
        final_category = auto_category
        final_tag = CATEGORY_META.get(auto_category, {}).get("tag", "unknown")

    # 一首歌曲可以有多个标签
    therapy_tags = {final_tag, auto_tag}
    if scores.get("score_valid"):
        if scores["relax_score"] >= 0.62:
            therapy_tags.add("relax")
        if scores["soothe_score"] >= 0.62:
            therapy_tags.add("soothe")
        if scores["focus_score"] >= 0.62:
            therapy_tags.add("focus")
        if scores["sleep_score"] >= 0.62:
            therapy_tags.add("sleep")
        if scores["positive_score"] >= 0.62:
            therapy_tags.add("activate")
    therapy_tags = sorted(therapy_tags - {"", "unknown"})

    if final_category in CATEGORY_META:
        category_description = CATEGORY_META[final_category]["desc"]
    else:
        category_description = "当前歌曲尚未完成真实音频分析，请手动指定分类，或安装 librosa 后重新分析。"

    return {
        "features": features,
        "scores": scores,
        "auto_category": auto_category,
        "final_category": final_category,
        "mood_tag": final_tag,
        "therapy_tags": therapy_tags,
        "category_description": category_description,
        "analysis_backend": features.get("backend", "unknown"),
        "analysis_quality": features.get("analysis_quality", "not_analyzed"),
        "analysis_warning": features.get("analysis_warning", ""),
        "score_valid": bool(scores.get("score_valid")),
        "score_source": scores.get("score_source", "unknown"),
    }
