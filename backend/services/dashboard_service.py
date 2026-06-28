"""
dashboard_service.py

首页统计服务。所有统计均支持按当前用户隔离：
- 管理员：查看全系统统计；
- 普通用户/科研人员：只统计自己的 EEG 数据、报告、推荐/干预记录；公共音乐曲库仍参与 music_count。
"""
from datetime import date, timedelta

from sqlalchemy import func, or_

from database.models import EEGDataset, EmotionResult, InterventionRecord, QualityReport, Report

try:
    from database.models import MusicTrack
except Exception:
    MusicTrack = None


DATASET_TYPE_TEXT = {
    "raw_wave": "原始波形",
    "seed_extracted_features": "科研验证数据",
    "seed_de_feature": "模型验证数据",
    "unknown": "未知格式",
    "custom": "自定义数据",
    "raw_eeg": "原始 EEG",
}

STATUS_TEXT = {
    "uploaded": "已上传",
    "quality_checked": "已质控",
    "quality_failed": "质控失败",
    "featured": "已提特征",
    "inferred": "已识别",
}


def _is_admin(user) -> bool:
    return bool(user and (getattr(user, "role", "user") or "user").lower() == "admin")


def _dataset_query(user=None):
    try:
        from utils.security import dataset_scope_query
        return dataset_scope_query(user)
    except Exception:
        q = EEGDataset.query
        if user and not _is_admin(user):
            q = q.filter(EEGDataset.user_id == user.id)
        elif not user:
            q = q.filter(False)
        return q


def _quality_query(user=None):
    q = QualityReport.query.join(EEGDataset, QualityReport.dataset_id == EEGDataset.id)
    if user and not _is_admin(user):
        q = q.filter(EEGDataset.user_id == user.id)
    elif not user:
        q = q.filter(False)
    return q


def _emotion_query(user=None):
    q = EmotionResult.query.join(EEGDataset, EmotionResult.dataset_id == EEGDataset.id)
    if user and not _is_admin(user):
        q = q.filter(EEGDataset.user_id == user.id)
    elif not user:
        q = q.filter(False)
    return q


def _report_query(user=None):
    q = Report.query.outerjoin(EEGDataset, Report.dataset_id == EEGDataset.id)
    if user and not _is_admin(user):
        q = q.filter(or_(Report.user_id == user.id, EEGDataset.user_id == user.id))
    elif not user:
        q = q.filter(False)
    return q


def _intervention_query(user=None):
    q = InterventionRecord.query
    if user and not _is_admin(user):
        q = q.filter(InterventionRecord.user_id == user.id)
    elif not user:
        q = q.filter(False)
    return q


def _music_query(user=None):
    if MusicTrack is None:
        return None
    q = MusicTrack.query
    if user and not _is_admin(user):
        q = q.filter(or_(MusicTrack.visibility == "public", MusicTrack.user_id == user.id))
    elif not user:
        q = q.filter(MusicTrack.visibility == "public")
    return q


def _safe_count_query(query):
    try:
        return query.count() if query is not None else 0
    except Exception:
        return 0


def _format_date(value):
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)[:10]


def _recent_dates(days=14):
    today = date.today()
    start = today - timedelta(days=days - 1)
    return [start + timedelta(days=i) for i in range(days)]


def _upload_trend(user=None, days=14):
    date_list = _recent_dates(days)
    date_keys = [_format_date(item) for item in date_list]
    count_map = {key: 0 for key in date_keys}
    try:
        rows = (
            _dataset_query(user)
            .with_entities(
                func.date(EEGDataset.created_at).label("day"),
                func.count(EEGDataset.id).label("count")
            )
            .filter(EEGDataset.created_at >= date_list[0])
            .group_by(func.date(EEGDataset.created_at))
            .all()
        )
        for day, count in rows:
            key = _format_date(day)
            if key in count_map:
                count_map[key] = int(count)
    except Exception:
        pass
    return {"dates": date_keys, "counts": [count_map[key] for key in date_keys]}


def _dataset_type_distribution(user=None):
    result = []
    try:
        rows = (
            _dataset_query(user)
            .with_entities(EEGDataset.dataset_type, func.count(EEGDataset.id))
            .group_by(EEGDataset.dataset_type)
            .all()
        )
        for dataset_type, count in rows:
            key = dataset_type or "unknown"
            result.append({"name": DATASET_TYPE_TEXT.get(key, key), "key": key, "value": int(count)})
    except Exception:
        pass
    return result


def _status_distribution(user=None):
    result = []
    try:
        rows = (
            _dataset_query(user)
            .with_entities(EEGDataset.status, func.count(EEGDataset.id))
            .group_by(EEGDataset.status)
            .all()
        )
        for status, count in rows:
            key = status or "unknown"
            result.append({"name": STATUS_TEXT.get(key, key), "key": key, "value": int(count)})
    except Exception:
        pass
    return result


def _quality_score_distribution(user=None):
    buckets = [
        {"name": "<60", "value": 0},
        {"name": "60-69", "value": 0},
        {"name": "70-79", "value": 0},
        {"name": "80-89", "value": 0},
        {"name": "90-100", "value": 0},
    ]
    try:
        rows = _quality_query(user).with_entities(QualityReport.score).all()
        scores = [float(row[0]) for row in rows if row[0] is not None]
    except Exception:
        scores = []
    for score in scores:
        if score < 60:
            buckets[0]["value"] += 1
        elif score < 70:
            buckets[1]["value"] += 1
        elif score < 80:
            buckets[2]["value"] += 1
        elif score < 90:
            buckets[3]["value"] += 1
        else:
            buckets[4]["value"] += 1
    return {"avg_score": round(sum(scores) / len(scores), 2) if scores else None, "buckets": buckets}


def _emotion_distribution(user=None):
    result = []
    try:
        rows = (
            _emotion_query(user)
            .with_entities(EmotionResult.emotion_label, func.count(EmotionResult.id))
            .group_by(EmotionResult.emotion_label)
            .all()
        )
        for label, count in rows:
            result.append({"name": label or "未知", "value": int(count)})
    except Exception:
        pass
    return result


def _valence_arousal_points(user=None, limit=100):
    result = []
    try:
        rows = (
            _emotion_query(user)
            .filter(EmotionResult.valence.isnot(None), EmotionResult.arousal.isnot(None))
            .order_by(EmotionResult.id.desc())
            .limit(limit)
            .all()
        )
        for row in rows:
            result.append({
                "id": row.id,
                "dataset_id": getattr(row, "dataset_id", None),
                "label": row.emotion_label or "未知",
                "valence": round(float(row.valence), 4),
                "arousal": round(float(row.arousal), 4),
                "confidence": round(float(row.confidence), 4) if getattr(row, "confidence", None) is not None else None,
                "created_at": _format_date(getattr(row, "created_at", None)),
            })
    except Exception:
        pass
    return list(reversed(result))


def _music_category_distribution(user=None):
    result = []
    q = _music_query(user)
    if q is None:
        return result
    try:
        rows = q.with_entities(MusicTrack.final_category, func.count(MusicTrack.id)).group_by(MusicTrack.final_category).all()
        for category, count in rows:
            result.append({"name": category or "未分类", "value": int(count)})
    except Exception:
        pass
    return result


def build_dashboard_summary(user=None):
    latest_quality = _quality_query(user).order_by(QualityReport.id.desc()).first()
    latest_emotion = _emotion_query(user).order_by(EmotionResult.id.desc()).first()
    music_count = _safe_count_query(_music_query(user))

    return {
        "dataset_count": _safe_count_query(_dataset_query(user)),
        "quality_count": _safe_count_query(_quality_query(user)),
        "emotion_count": _safe_count_query(_emotion_query(user)),
        "emotion_result_count": _safe_count_query(_emotion_query(user)),
        "intervention_count": _safe_count_query(_intervention_query(user)),
        "report_count": _safe_count_query(_report_query(user)),
        "music_count": music_count,
        "music_track_count": music_count,
        "latest_quality_score": latest_quality.score if latest_quality else None,
        "latest_emotion_label": latest_emotion.emotion_label if latest_emotion else "暂无",
        "charts": {
            "upload_trend": _upload_trend(user, days=14),
            "dataset_type_distribution": _dataset_type_distribution(user),
            "status_distribution": _status_distribution(user),
            "quality_score_distribution": _quality_score_distribution(user),
            "emotion_distribution": _emotion_distribution(user),
            "valence_arousal_points": _valence_arousal_points(user, limit=100),
            "music_category_distribution": _music_category_distribution(user),
        }
    }
