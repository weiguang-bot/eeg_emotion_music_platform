"""
reports.py

报告中心接口层。

修复点：
1. 兼容 QualityReport 字段不一致的问题：有的版本只有 summary_json，没有 suggestion / metrics_json。
2. 新增 GET /api/reports/list，解决前端刷新报告列表 404。
3. 生成报告时自动兜底 REPORT_FOLDER，避免配置缺失。
4. 返回前端统一字段，便于 ReportCenter.vue 展示。
"""

import os
from pathlib import Path

from flask import Blueprint, current_app, send_file

from extensions import db
from database.models import EEGDataset, QualityReport, EmotionResult, Report
from services.report_service import generate_report_file
from utils.response import ok, fail
from utils.security import current_user, ensure_dataset_access, is_admin, login_required, permission_required


bp = Blueprint('reports', __name__, url_prefix='/api/reports')


def _safe_get(obj, name, default=None):
    """安全读取对象字段，字段不存在时不报错。"""
    return getattr(obj, name, default) if obj is not None else default


def _report_folder():
    """
    获取报告保存目录。

    优先使用 config.py 里的 REPORT_FOLDER；
    如果没有配置，则默认使用 backend/reports。
    """
    folder = current_app.config.get('REPORT_FOLDER')
    if not folder:
        folder = os.path.join(current_app.root_path, 'reports')

    Path(folder).mkdir(parents=True, exist_ok=True)
    return folder


def _quality_to_dict(quality):
    """
    把 QualityReport 转成报告 payload。

    你的项目历史版本里 QualityReport 字段可能不完全一致：
        - 有的版本有 summary_json
        - 有的版本有 metrics_json
        - 有的版本有 suggestion
    所以这里全部做兼容。
    """
    if not quality:
        return None

    summary_json = _safe_get(quality, 'summary_json', None)
    metrics_json = _safe_get(quality, 'metrics_json', None)

    suggestion = _safe_get(quality, 'suggestion', None)
    if not suggestion and isinstance(summary_json, dict):
        suggestions = summary_json.get('suggestions')
        if isinstance(suggestions, list):
            suggestion = '；'.join([str(item) for item in suggestions])
        else:
            suggestion = summary_json.get('summary') or summary_json.get('conclusion')

    metrics = metrics_json
    if metrics is None and isinstance(summary_json, dict):
        metrics = summary_json.get('metrics') or summary_json.get('checks') or summary_json

    created_at = _safe_get(quality, 'created_at')

    return {
        'id': _safe_get(quality, 'id'),
        'score': _safe_get(quality, 'score'),
        'level': _safe_get(quality, 'level'),
        'suggestion': suggestion or '暂无质控建议',
        'metrics': metrics,
        'summary': summary_json,
        'created_at': created_at.isoformat() if created_at else ''
    }


def _emotion_to_dict(emotion):
    """把 EmotionResult 转成报告 payload。"""
    if not emotion:
        return None

    created_at = _safe_get(emotion, 'created_at')

    return {
        'id': _safe_get(emotion, 'id'),
        'label': _safe_get(emotion, 'emotion_label'),
        'confidence': _safe_get(emotion, 'confidence'),
        'risk_level': _safe_get(emotion, 'risk_level'),
        'valence': _safe_get(emotion, 'valence'),
        'arousal': _safe_get(emotion, 'arousal'),
        'model_version': _safe_get(emotion, 'model_version'),
        'explanation': _safe_get(emotion, 'explanation'),
        'created_at': created_at.isoformat() if created_at else ''
    }


def _report_to_dict(row):
    """把 Report 记录转成前端列表数据。"""
    if not row:
        return None

    created_at = _safe_get(row, 'created_at')

    return {
        'id': row.id,
        'dataset_id': _safe_get(row, 'dataset_id'),
        'title': _safe_get(row, 'title') or f'EEG 情绪评估报告 #{row.id}',
        'file_path': _safe_get(row, 'file_path'),
        'content_json': _safe_get(row, 'content_json'),
        'created_at': created_at.isoformat() if created_at else '',
        'download_url': f'/api/reports/download/{row.id}'
    }


def _can_access_report(row):
    """报告归属校验：管理员可访问全部，其他用户只能访问自己的报告/数据集报告。"""
    user = current_user()
    if is_admin(user):
        return True
    if getattr(row, 'user_id', None) == user.id:
        return True
    if getattr(row, 'dataset_id', None):
        dataset = EEGDataset.query.get(row.dataset_id)
        return bool(dataset and getattr(dataset, 'user_id', None) == user.id)
    return False


@bp.post('/generate/<int:dataset_id>')
@login_required
@permission_required('report:generate')
def generate(dataset_id):
    """
    生成 EEG 情绪音乐干预报告。

    前端调用：
        POST /api/reports/generate/<dataset_id>
    """
    dataset, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    quality = (
        QualityReport.query
        .filter_by(dataset_id=dataset_id)
        .order_by(QualityReport.id.desc())
        .first()
    )

    emotion = (
        EmotionResult.query
        .filter_by(dataset_id=dataset_id)
        .order_by(EmotionResult.id.desc())
        .first()
    )

    payload = {
        'dataset': {
            'id': dataset.id,
            'filename': dataset.filename,
            'subject_code': dataset.subject_code,
            'session_name': dataset.session_name,
            'dataset_type': _safe_get(dataset, 'dataset_type'),
            'display_type': _safe_get(dataset, 'display_type'),
            'status': _safe_get(dataset, 'status'),
        },
        'quality': _quality_to_dict(quality),
        'emotion': _emotion_to_dict(emotion),
        'conclusion': '本报告用于情绪状态辅助评估和音乐干预参考，不作为医学诊断。'
    }

    try:
        folder = _report_folder()
        path = generate_report_file(folder, dataset_id, payload)

        row = Report(
            user_id=current_user().id,
            dataset_id=dataset_id,
            title=f'EEG 情绪评估报告 #{dataset_id}',
            file_path=path,
            content_json=payload
        )

        db.session.add(row)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f'报告生成失败：{str(exc)}', status=400)

    return ok({
        'report_id': row.id,
        'file_path': path,
        'download_url': f'/api/reports/download/{row.id}',
        'content': payload
    }, '报告生成成功')


@bp.get('/list')
@login_required
@permission_required('report:read')
def list_reports():
    """
    获取报告列表。

    前端调用：
        GET /api/reports/list
    """
    user = current_user()
    query = Report.query
    if not is_admin(user):
        # 优先按 Report.user_id 过滤；兼容旧报告记录时，再通过 EEGDataset.user_id 兜底。
        query = query.outerjoin(EEGDataset, Report.dataset_id == EEGDataset.id).filter(
            (Report.user_id == user.id) | (EEGDataset.user_id == user.id)
        )

    rows = (
        query
        .order_by(Report.id.desc())
        .limit(100)
        .all()
    )

    return ok([_report_to_dict(row) for row in rows])


@bp.get('/detail/<int:report_id>')
@login_required
@permission_required('report:read')
def report_detail(report_id):
    """获取报告详情。"""
    row = Report.query.get(report_id)
    if not row:
        return fail('报告不存在', status=404)
    if not _can_access_report(row):
        return fail('报告不存在或无权访问', status=404)

    return ok(_report_to_dict(row))


@bp.get('/download/<int:report_id>')
@login_required
@permission_required('report:read')
def download_report(report_id):
    """下载报告文件。"""
    row = Report.query.get(report_id)
    if not row:
        return fail('报告不存在', status=404)
    if not _can_access_report(row):
        return fail('报告不存在或无权访问', status=404)

    file_path = row.file_path
    if not file_path:
        return fail('报告文件路径为空', status=404)

    if not os.path.isabs(file_path):
        file_path = os.path.join(current_app.root_path, file_path)

    if not os.path.exists(file_path):
        return fail('报告文件不存在，可能已被移动或删除', status=404)

    return send_file(file_path, as_attachment=True)
