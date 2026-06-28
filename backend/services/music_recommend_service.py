"""
music_recommend_service.py

根据 EEG 情绪识别结果进行音乐推荐。

推荐逻辑：
1. 用户选择 dataset_id；
2. 系统查该 EEG 数据最新 EmotionResult；
3. 根据 emotion_label / valence / arousal / risk_level 生成推荐策略；
4. 从 MusicTrack 中根据分类和调节分数排序；
5. 保存推荐明细，返回推荐理由。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from extensions import db
from database.models import EmotionResult, InterventionRecord, MusicRecommendation, MusicTrack
from services.music_library_service import music_track_scope_query, track_to_dict


def _clip01(x: float) -> float:
    return float(max(0.0, min(1.0, x)))


def _safe_float(value, default=0.5) -> float:
    try:
        return float(value)
    except Exception:
        return float(default)


def latest_emotion_result_for_dataset(dataset_id: int) -> Optional[EmotionResult]:
    """查询指定 EEG 数据最新的情绪识别结果。"""
    return EmotionResult.query.filter_by(dataset_id=dataset_id).order_by(EmotionResult.id.desc()).first()


def build_intervention_strategy(emotion_result: EmotionResult) -> Dict:
    """把 EEG 情绪识别结果转换为音乐推荐策略。"""
    label = emotion_result.emotion_label or "中性"
    risk = emotion_result.risk_level or "low"
    valence = _safe_float(emotion_result.valence, 0.5)  # 效价
    arousal = _safe_float(emotion_result.arousal, 0.5)  # 唤醒度
    confidence = _safe_float(emotion_result.confidence, 0.5)  # 置信度

    # 默认策略：稳定维持。
    strategy = {
        "strategy_name": "稳定维持音乐推荐",
        "target": "维持当前情绪稳定，避免过强刺激。",
        "preferred_categories": ["稳定专注型", "舒缓放松型"],
        "score_weights": {"focus_score": 0.42, "relax_score": 0.28, "soothe_score": 0.18, "quality_score": 0.12},
        "duration_minutes": 10,
        "reason_template": "当前情绪接近稳定状态，优先推荐节奏平稳、能量适中的音乐。",
    }

    if "紧张" in label or risk in {"medium", "high"} or arousal >= 0.62:
        strategy = {
            "strategy_name": "舒缓降唤醒音乐推荐",
            "target": "降低唤醒度，缓解紧张与压力感。",
            "preferred_categories": ["舒缓放松型", "睡眠助眠型", "情绪安抚型"],
            "score_weights": {"relax_score": 0.42, "stress_relief_score": 0.30, "sleep_score": 0.16, "quality_score": 0.12},
            "duration_minutes": 15,
            "reason_template": "当前状态存在较高唤醒或紧张风险，优先推荐低能量、低节奏、放松分数较高的歌曲。",
        }
    elif "消极" in label or "低落" in label or valence <= 0.42:
        strategy = {
            "strategy_name": "温和情绪提升音乐推荐",
            "target": "先安抚情绪，再进行轻度积极唤醒。",
            "preferred_categories": ["情绪安抚型", "轻度激励型", "积极唤醒型"],
            "score_weights": {"soothe_score": 0.36, "positive_score": 0.28, "relax_score": 0.20, "quality_score": 0.16},
            "duration_minutes": 12,
            "reason_template": "当前状态偏消极或效价偏低，优先推荐温和安抚并带有轻度积极唤醒作用的歌曲。",
        }
    elif "积极" in label or valence >= 0.62:
        strategy = {
            "strategy_name": "积极状态维持音乐推荐",
            "target": "保持积极状态，同时避免过度兴奋。",
            "preferred_categories": ["轻度激励型", "稳定专注型", "舒缓放松型"],
            "score_weights": {"positive_score": 0.34, "focus_score": 0.28, "relax_score": 0.20, "quality_score": 0.18},
            "duration_minutes": 10,
            "reason_template": "当前状态偏积极，推荐适度积极、节奏不过强的音乐用于状态维持。",
        }

    strategy["emotion_context"] = {
        "emotion_label": label,
        "risk_level": risk,
        "valence": round(valence, 3),
        "arousal": round(arousal, 3),
        "confidence": round(confidence, 3),
    }
    return strategy

# 根据策略给每个歌曲进行打分
def _score_track(track: MusicTrack, strategy: Dict) -> Tuple[float, str]:
    weights = strategy["score_weights"]
    weighted_score = 0.0
    parts = []
    # 这意味着每首歌曲事先已经通过 score_music_for_therapy 计算好了六个分数取出来，根据本身音乐有个基础分然后乘策略权重得到一个基础分
    for key, weight in weights.items():
        value = _safe_float(getattr(track, key, 0.0), 0.0)
        weighted_score += weight * value
        parts.append(f"{key}={value:.2f}")

    # 类别加成 如果歌曲的最终分类（如“舒缓放松型”）属于当前策略推荐的首选分类列表，则直接加 0.10 分。
    category_bonus = 0.10 if track.final_category in strategy["preferred_categories"] else 0.0  
    # 如果歌曲的主标签（mood_tag，如 "relax"）也出现在它的辅助标签集合（therapy_tags）中，则加 0.05 分，表示标签一致性奖励。
    tag_bonus = 0.05 if track.mood_tag in (track.therapy_tags or "") else 0.0
    score = _clip01(weighted_score + category_bonus + tag_bonus)  # 分数压缩到【0-1】

    reason = (
        f"{strategy['reason_template']} 该歌曲属于“{track.final_category or track.mood_tag}”，"
        f"综合分数 {score:.2f}，关键特征：{', '.join(parts)}。"
    )
    return score, reason


def recommend_tracks_by_emotion(emotion_result: EmotionResult, limit: int = 6, save_record: bool = True, user=None) -> Dict:
    """根据单条 EmotionResult 推荐歌曲。"""
    strategy = build_intervention_strategy(emotion_result)  # 生成情绪治愈策略
    preferred_categories = strategy["preferred_categories"]

    candidates = music_track_scope_query(user=user, active_only=True).all()   # 获得改权限内所有待打分歌曲
    if not candidates:
        return {
            "plan": strategy,
            "tracks": [],
            "message": "歌曲库为空，请先上传歌曲。",
        }

    scored = []
    # 为每个歌曲打分，越匹配的话分数越高
    for track in candidates:
        score, reason = _score_track(track, strategy)
        # 首选分类额外前置；非首选也可作为探索推荐。
        category_rank = 0 if track.final_category in preferred_categories else 1
        scored.append((category_rank, -score, track.id, score, reason, track))
    scored.sort()
    selected = scored[:limit]

    # 善后工作，将数据保存下来
    recommendation_rows = []
    tracks_json = []
    for rank, item in enumerate(selected, start=1):
        _, _, _, score, reason, track = item
        if save_record:
            row = MusicRecommendation(
                user_id=getattr(user, 'id', None),
                dataset_id=emotion_result.dataset_id,
                emotion_result_id=emotion_result.id,
                music_id=track.id,
                recommend_score=round(score, 4),
                recommend_reason=reason,
                strategy=strategy["strategy_name"],
                rank_order=rank,
            )
            db.session.add(row)
            recommendation_rows.append(row)
        data = track_to_dict(track)
        data["recommend_score"] = round(score, 4)
        data["recommend_reason"] = reason
        data["rank_order"] = rank
        tracks_json.append(data)

    # 保留旧版 intervention_records，方便 dashboard 的“干预记录”数量继续统计。
    if save_record:
        rec = InterventionRecord(
            user_id=getattr(user, 'id', None),
            emotion_result_id=emotion_result.id,
            track_ids=",".join(str(item[-1].id) for item in selected),
            plan_name=strategy["strategy_name"],
            duration_minutes=strategy["duration_minutes"],
        )
        db.session.add(rec)
        db.session.commit()
        intervention_id = rec.id
        # flush 后 recommendation_rows 已有 id。
        recommendation_ids = [row.id for row in recommendation_rows]
    else:
        intervention_id = None
        recommendation_ids = []

    return {
        "intervention_id": intervention_id,
        "recommendation_ids": recommendation_ids,
        "plan": strategy,
        "tracks": tracks_json,
        "message": "success",
    }


def recommend_by_dataset(dataset_id: int, limit: int = 6, save_record: bool = True, user=None) -> Dict:
    """根据 EEG dataset_id 查询最新情绪识别结果并推荐歌曲。"""
    er = latest_emotion_result_for_dataset(dataset_id)
    if not er:
        raise ValueError("该 EEG 数据还没有情绪识别结果，请先完成情绪识别。")
    return recommend_tracks_by_emotion(er, limit=limit, save_record=save_record, user=user)


def get_recommendation_history(dataset_id: Optional[int] = None, limit: int = 30, user=None) -> List[Dict]:
    q = MusicRecommendation.query
    role = (getattr(user, 'role', 'user') or 'user').lower() if user else 'anonymous'
    if role != 'admin':
        q = q.filter(MusicRecommendation.user_id == getattr(user, 'id', None))
    if dataset_id is not None:
        q = q.filter(MusicRecommendation.dataset_id == dataset_id)
    rows = q.order_by(MusicRecommendation.id.desc()).limit(limit).all()
    result = []
    for row in rows:
        track = MusicTrack.query.get(row.music_id)
        result.append({
            "id": row.id,
            "dataset_id": row.dataset_id,
            "emotion_result_id": row.emotion_result_id,
            "music_id": row.music_id,
            "music": track_to_dict(track) if track else None,
            "recommend_score": row.recommend_score,
            "recommend_reason": row.recommend_reason,
            "strategy": row.strategy,
            "rank_order": row.rank_order,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })
    return result
