"""
emotion.py

情绪识别接口层。

前端只需要点“情绪识别”：
    - 没有特征缓存时，自动调用 feature_service；
    - 如果是验证数据，返回 ACC/Macro-F1；
    - 如果是普通原始 EEG，返回情绪预测，validation_metrics 为 null。
"""

import os

from flask import Blueprint, request

from extensions import db
from database.models import EEGDataset, QualityReport, EmotionResult, FeatureRecord
from services.feature_service import VALID_FEATURE_TYPES, extract_feature_summary
from services.emotion_service import infer_emotion
from utils.response import ok, fail
from utils.security import ensure_dataset_access, login_required, permission_required


bp = Blueprint('emotion', __name__, url_prefix='/api/emotion')


_EMOTION_RESULT_COLUMNS = {
    'emotion_label',
    'valence',
    'arousal',
    'risk_level',
    'confidence',
    'model_version',
    'explanation',
}


def _get_json():
    return request.get_json(silent=True) or {}


def _int_arg(body, key, default):
    try:
        return int(body.get(key, default))
    except Exception:
        return default


def _latest_feature_record(dataset_id: int):
    return (
        FeatureRecord.query
        .filter_by(dataset_id=dataset_id)
        .order_by(FeatureRecord.id.desc())
        .first()
    )


def _feature_file_exists(feature_path: str) -> bool:
    return bool(feature_path) and os.path.exists(feature_path)


def _is_usable_feature_record(record: FeatureRecord) -> bool:
    if record is None:
        return False
    if record.feature_type not in VALID_FEATURE_TYPES:
        return False
    if not _feature_file_exists(record.feature_path):
        return False
    return True


def _create_feature_record(dataset: EEGDataset, body: dict):
    summary = extract_feature_summary(
        dataset_id=dataset.id,
        data_key=body.get('data_key'),
        session=body.get('session'),
        srate=body.get('srate'),
        window_sec=body.get('window_sec', 1.0),
        step_sec=body.get('step_sec', 1.0),
        max_windows=body.get('max_windows', 2048),
        force_reextract=True,
    )

    record = FeatureRecord(
        dataset_id=dataset.id,
        feature_type=summary['feature_type'],
        shape_info=summary['shape_info'],
        feature_path=summary.get('feature_path'),
        summary_json=summary,
    )

    dataset.status = 'featured'
    detected = summary.get('detected_file') or {}
    if hasattr(dataset, 'dataset_type') and detected.get('dataset_type'):
        dataset.dataset_type = detected.get('dataset_type')

    db.session.add(record)
    db.session.flush()
    return record


@bp.post('/infer/<int:dataset_id>')
@login_required
@permission_required('emotion:infer')
def infer(dataset_id):
    """
    执行情绪识别。

    可选 JSON：
        {
            "auto_extract_feature": true,
            "force_extract_feature": false,
            "session": 1,
            "max_trials": 2048,
            "force_reload_model": false
        }
    """
    dataset, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    body = _get_json()

    q = (
        QualityReport.query
        .filter_by(dataset_id=dataset_id)
        .order_by(QualityReport.id.desc())
        .first()
    )
    quality_score = q.score if q else 75

    auto_extract_feature = bool(body.get('auto_extract_feature', True))
    force_extract_feature = bool(body.get('force_extract_feature', False))

    try:
        feature_record = _latest_feature_record(dataset_id)
        created_feature = False

        if force_extract_feature or not _is_usable_feature_record(feature_record):
            if not auto_extract_feature:
                return fail('尚未提取特征，请先调用 /api/features/extract/<dataset_id>', status=400)
            feature_record = _create_feature_record(dataset, body)
            created_feature = True

        result = infer_emotion(
            dataset,
            quality_score=quality_score,
            feature_path=feature_record.feature_path,
            max_trials=_int_arg(body, 'max_trials', 2048),
            force_reload_model=bool(body.get('force_reload_model', False)),
        )
    except Exception as exc:
        db.session.rollback()
        return fail(f'情绪识别失败：{str(exc)}', status=400)

    save_payload = {
        key: value for key, value in result.items() if key in _EMOTION_RESULT_COLUMNS
    }

    row = EmotionResult(dataset_id=dataset_id, **save_payload)
    dataset.status = 'inferred'

    db.session.add(row)
    db.session.commit()

    return ok({
        'emotion_result_id': row.id,
        'feature_record_id': feature_record.id,
        'feature_created_on_the_fly': created_feature,
        **result,
    })


@bp.post('/batch-infer')
@login_required
@permission_required('emotion:batch')
def batch_infer():
    """科研人员批量情绪识别。只处理当前用户有权访问的数据。"""
    body = _get_json()
    dataset_ids = body.get('dataset_ids') or []
    if not isinstance(dataset_ids, list) or not dataset_ids:
        return fail('请选择需要批量识别的数据', status=400)

    results = []
    for dataset_id in dataset_ids:
        try:
            dataset_id = int(dataset_id)
            dataset, error = ensure_dataset_access(dataset_id, '数据集')
            if error:
                results.append({'dataset_id': dataset_id, 'success': False, 'message': '无权访问或数据不存在'})
                continue

            q = QualityReport.query.filter_by(dataset_id=dataset_id).order_by(QualityReport.id.desc()).first()
            quality_score = q.score if q else 75
            feature_record = _latest_feature_record(dataset_id)
            created_feature = False
            if bool(body.get('force_extract_feature', False)) or not _is_usable_feature_record(feature_record):
                feature_record = _create_feature_record(dataset, body)
                created_feature = True

            result = infer_emotion(
                dataset,
                quality_score=quality_score,
                feature_path=feature_record.feature_path,
                max_trials=_int_arg(body, 'max_trials', 2048),
                force_reload_model=bool(body.get('force_reload_model', False)),
            )
            save_payload = {key: value for key, value in result.items() if key in _EMOTION_RESULT_COLUMNS}
            row = EmotionResult(dataset_id=dataset_id, **save_payload)
            dataset.status = 'inferred'
            db.session.add(row)
            db.session.flush()
            results.append({
                'dataset_id': dataset_id,
                'success': True,
                'emotion_result_id': row.id,
                'feature_record_id': feature_record.id,
                'feature_created_on_the_fly': created_feature,
                **result,
            })
        except Exception as exc:
            db.session.rollback()
            results.append({'dataset_id': dataset_id, 'success': False, 'message': str(exc)})
    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f'批量情绪识别保存失败：{str(exc)}', status=400)
    return ok({'items': results}, '批量情绪识别完成')
