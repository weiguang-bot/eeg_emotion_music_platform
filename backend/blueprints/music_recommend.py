from flask import Blueprint, request

'''
歌曲推荐模块
'''

from database.models import EmotionResult, MusicFeedback
from extensions import db
from services.music_recommend_service import (
    get_recommendation_history,
    recommend_by_dataset,
    recommend_tracks_by_emotion,
)
from utils.response import ok, fail
from utils.security import current_user, ensure_dataset_access, login_required, permission_required

bp = Blueprint("music_recommend", __name__, url_prefix="/api/music/recommend")


# 根据eeg数据id推荐歌曲，这里面会自动识别情绪的
@bp.post("/by-dataset/<int:dataset_id>")
@login_required
@permission_required('music:recommend')
def recommend_dataset(dataset_id: int):
    """根据当前用户可访问的 EEG dataset_id 的最新情绪识别结果推荐音乐。"""
    _, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    body = request.get_json(force=True, silent=True) or {}
    limit = int(body.get("limit", 6))
    save_record = bool(body.get("save_record", True))
    try:
        result = recommend_by_dataset(dataset_id, limit=limit, save_record=save_record, user=current_user())
    except Exception as exc:
        return fail(str(exc), status=400)
    return ok(result)

# 根据eeg情绪结果推荐歌曲
@bp.post("/by-emotion-result/<int:emotion_result_id>")
@login_required
@permission_required('music:recommend')
def recommend_emotion_result(emotion_result_id: int):
    er = EmotionResult.query.get(emotion_result_id)
    if not er:
        return fail("情绪识别结果不存在", status=404)
    _, error = ensure_dataset_access(er.dataset_id, '数据集')
    if error:
        return error

    body = request.get_json(force=True, silent=True) or {}
    limit = int(body.get("limit", 6))
    save_record = bool(body.get("save_record", True))
    try:
        result = recommend_tracks_by_emotion(er, limit=limit, save_record=save_record, user=current_user())
    except Exception as exc:
        return fail(str(exc), status=400)
    return ok(result)

# 歌曲推荐历史
@bp.get("/history")
@login_required
@permission_required('music:recommend')
def history():
    """推荐历史，可选 dataset_id。"""
    dataset_id = request.args.get("dataset_id")
    if dataset_id:
        _, error = ensure_dataset_access(int(dataset_id), '数据集')
        if error:
            return error
    limit = int(request.args.get("limit", 30))
    data = get_recommendation_history(int(dataset_id) if dataset_id else None, limit=limit, user=current_user())
    return ok(data)

# 用户对推荐歌曲的反馈
@bp.post("/feedback")
@login_required
@permission_required('music:recommend')
def feedback():
    body = request.get_json(force=True, silent=True) or {}
    music_id = body.get("music_id")
    if not music_id:
        return fail("缺少 music_id", status=400)
    row = MusicFeedback(
        user_id=current_user().id,
        recommendation_id=body.get("recommendation_id"),
        music_id=music_id,
        user_rating=body.get("user_rating"),
        liked=body.get("liked"),
        played_duration=body.get("played_duration"),
        feedback_text=body.get("feedback_text"),
    )
    db.session.add(row)
    db.session.commit()
    return ok({"id": row.id}, "反馈已保存")
