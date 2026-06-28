"""
quality.py

数据质量评估接口层。

接口：
    POST /api/quality/evaluate/<dataset_id>
        执行质量评估，并写入 QualityReport。

    GET /api/quality/latest/<dataset_id>
        获取最近一次质量评估结果。

    GET /api/quality/list/<dataset_id>
        获取该数据最近若干次质量评估记录。

说明：
    质量评估采用分层策略：
        raw_wave                -> 原始 EEG 信号质量评估
        seed_extracted_features -> SEED 特征完整性检查
        seed_de_feature         -> 模型输入有效性检查
"""

from flask import Blueprint

from extensions import db
from database.models import EEGDataset, QualityReport
from services.quality_service import evaluate_quality
from utils.response import ok, fail
from utils.security import ensure_dataset_access, login_required, permission_required


bp = Blueprint('quality', __name__, url_prefix='/api/quality')


def _quality_report_columns():
    """读取 QualityReport 实际存在的字段，兼容你的旧表结构。"""
    try:
        return set(QualityReport.__table__.columns.keys())
    except Exception:
        return set()


def _build_quality_report(dataset_id, result):
    """
    根据 QualityReport 模型实际字段创建记录。

    这样即使你的 QualityReport 字段名略有不同，也尽量不报错。
    常见字段：
        dataset_id
        score
        level
        summary_json / report_json / detail_json
    """
    columns = _quality_report_columns()
    payload = {}

    if 'dataset_id' in columns:
        payload['dataset_id'] = dataset_id

    if 'score' in columns:
        payload['score'] = float(result.get('score', 0))

    if 'level' in columns:
        payload['level'] = result.get('level')

    if 'quality_type' in columns:
        payload['quality_type'] = result.get('quality_type')

    # 兼容不同 JSON 字段名。
    for json_field in ['summary_json', 'report_json', 'detail_json', 'result_json']:
        if json_field in columns:
            payload[json_field] = result
            break

    # 如果你的模型里有 conclusion/summary 之类字段，也顺手写入。
    if 'summary' in columns:
        payload['summary'] = result.get('summary')
    if 'conclusion' in columns:
        payload['conclusion'] = result.get('summary')

    return QualityReport(**payload)


def _report_to_dict(row):
    """把 QualityReport 转成前端可用 dict。"""
    if row is None:
        return None

    data = {
        'id': getattr(row, 'id', None),
        'dataset_id': getattr(row, 'dataset_id', None),
        'score': getattr(row, 'score', None),
        'level': getattr(row, 'level', None),
        'created_at': row.created_at.isoformat() if getattr(row, 'created_at', None) else '',
    }

    detail = None
    for json_field in ['summary_json', 'report_json', 'detail_json', 'result_json']:
        if hasattr(row, json_field):
            detail = getattr(row, json_field)
            break

    if isinstance(detail, dict):
        data.update(detail)
    else:
        data['detail'] = detail

    return data


@bp.post('/evaluate/<int:dataset_id>')
@login_required
@permission_required('quality:evaluate')
def evaluate(dataset_id):
    """
    执行数据质量评估。
    """
    dataset, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    try:
        result = evaluate_quality(dataset_id)
    except Exception as exc:
        db.session.rollback()
        return fail(f'质量评估失败：{str(exc)}', status=400)

    try:
        row = _build_quality_report(dataset_id, result)

        # 评估后更新数据状态。
        if hasattr(dataset, 'status'):
            dataset.status = result.get('status_recommendation', 'quality_checked')

        db.session.add(row)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f'质量评估结果保存失败：{str(exc)}', status=400)

    return ok({
        'quality_report_id': getattr(row, 'id', None),
        **result,
    }, '质量评估完成')


@bp.get('/latest/<int:dataset_id>')
@login_required
@permission_required('quality:read')
def latest(dataset_id):
    """
    获取最近一次质量评估结果。
    """
    dataset, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    row = (
        QualityReport.query
        .filter_by(dataset_id=dataset_id)
        .order_by(QualityReport.id.desc())
        .first()
    )

    if not row:
        return ok(None, '暂无质量评估记录')

    return ok(_report_to_dict(row))


@bp.get('/list/<int:dataset_id>')
@login_required
@permission_required('quality:read')
def list_reports(dataset_id):
    """
    获取最近 20 次质量评估记录。
    """
    dataset, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    rows = (
        QualityReport.query
        .filter_by(dataset_id=dataset_id)
        .order_by(QualityReport.id.desc())
        .limit(20)
        .all()
    )

    return ok([_report_to_dict(row) for row in rows])


@bp.post('/batch-evaluate')
@login_required
@permission_required('quality:batch')
def batch_evaluate():
    """科研人员批量质量评价。只处理当前用户有权访问的数据。"""
    from flask import request
    body = request.get_json(force=True, silent=True) or {}
    dataset_ids = body.get('dataset_ids') or []
    if not isinstance(dataset_ids, list) or not dataset_ids:
        return fail('请选择需要批量评价的数据', status=400)

    results = []
    for dataset_id in dataset_ids:
        try:
            dataset_id = int(dataset_id)
            dataset, error = ensure_dataset_access(dataset_id, '数据集')
            if error:
                results.append({'dataset_id': dataset_id, 'success': False, 'message': '无权访问或数据不存在'})
                continue
            result = evaluate_quality(dataset_id)
            row = _build_quality_report(dataset_id, result)
            if hasattr(dataset, 'status'):
                dataset.status = result.get('status_recommendation', 'quality_checked')
            db.session.add(row)
            db.session.flush()
            results.append({'dataset_id': dataset_id, 'success': True, 'quality_report_id': getattr(row, 'id', None), **result})
        except Exception as exc:
            db.session.rollback()
            results.append({'dataset_id': dataset_id, 'success': False, 'message': str(exc)})
    try:
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f'批量质量评价保存失败：{str(exc)}', status=400)
    return ok({'items': results}, '批量质量评价完成')
