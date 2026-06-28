"""干预记录接口。普通用户/科研人员看自己，管理员看全部元信息。"""
from flask import Blueprint, request

from database.models import InterventionRecord, MusicTrack, EmotionResult, EEGDataset, User
from utils.response import ok
from utils.security import current_user, is_admin, login_required, permission_required

bp = Blueprint('interventions', __name__, url_prefix='/api/interventions')


def _record_to_dict(row):
    er = EmotionResult.query.get(row.emotion_result_id) if row.emotion_result_id else None
    ds = EEGDataset.query.get(er.dataset_id) if er and er.dataset_id else None
    user = User.query.get(row.user_id) if row.user_id else None
    track_ids = []
    if row.track_ids:
        for item in str(row.track_ids).split(','):
            try:
                track_ids.append(int(item))
            except Exception:
                pass
    tracks = MusicTrack.query.filter(MusicTrack.id.in_(track_ids)).all() if track_ids else []
    return {
        'id': row.id,
        'user_id': row.user_id,
        'username': user.username if user else '',
        'emotion_result_id': row.emotion_result_id,
        'dataset_id': ds.id if ds else None,
        'dataset_filename': ds.filename if ds else '',
        'emotion_label': er.emotion_label if er else '',
        'confidence': er.confidence if er else None,
        'track_ids': row.track_ids,
        'track_names': '，'.join([x.title for x in tracks]),
        'plan_name': row.plan_name,
        'duration_minutes': row.duration_minutes,
        'before_score': row.before_score,
        'after_score': row.after_score,
        'feedback': row.feedback,
        'created_at': row.created_at.isoformat() if row.created_at else '',
    }

# 获取干预记录列表
@bp.get('/list')
@login_required
@permission_required('intervention:read')
def list_records():
    user = current_user()
    limit = min(max(int(request.args.get('limit', 100)), 1), 500)
    q = InterventionRecord.query
    if not is_admin(user):
        q = q.filter(InterventionRecord.user_id == user.id)
    rows = q.order_by(InterventionRecord.id.desc()).limit(limit).all()
    return ok([_record_to_dict(row) for row in rows])
