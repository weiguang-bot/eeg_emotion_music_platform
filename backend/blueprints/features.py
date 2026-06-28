"""
features.py

特征提取接口层。

前端只需要传 dataset_id，后端自动识别上传文件类型：
    - 原始 EEG 波形：生成 estimated-DE，用于无标签情绪预测；
    - SEED ExtractedFeatures：自动转 DE + labelAll；
    - SEED DE 文件：直接读取 DE + labelAll。

最终都会缓存成模型输入：
    features: [N, 1, 62, 5]
"""

from flask import Blueprint, request

from extensions import db
from database.models import EEGDataset, FeatureRecord
from services.feature_service import extract_feature_summary
from utils.response import ok, fail
from utils.security import ensure_dataset_access, login_required, permission_required


bp = Blueprint('features', __name__, url_prefix='/api/features')


def _get_json():
    return request.get_json(silent=True) or {}


@bp.post('/extract/<int:dataset_id>')
@login_required
@permission_required('feature:extract')
def extract(dataset_id):
    """
    自动提取 LA-CTMixer 模型输入特征。

    推荐调用：
        POST /api/features/extract/1

    可选 JSON：
        {
            "session": 1,
            "force_reextract": true,
            "max_windows": 2048
        }

    说明：
        普通用户不需要知道 DE/de_LDS。
        系统会自动识别并走对应处理流程。
    """
    dataset, error = ensure_dataset_access(dataset_id, '数据集')
    if error:
        return error

    body = _get_json()

    try:
        summary = extract_feature_summary(
            dataset_id=dataset_id,
            data_key=body.get('data_key'),
            session=body.get('session'),
            srate=body.get('srate'),
            window_sec=body.get('window_sec', 1.0),
            step_sec=body.get('step_sec', 1.0),
            max_windows=body.get('max_windows', 2048),
            force_reextract=bool(body.get('force_reextract', True)),
        )
    except Exception as exc:
        db.session.rollback()
        return fail(f'特征提取失败：{str(exc)}', status=400)

    record = FeatureRecord(
        dataset_id=dataset_id,
        feature_type=summary['feature_type'],
        shape_info=summary['shape_info'],
        feature_path=summary.get('feature_path'),
        summary_json=summary,
    )

    dataset.status = 'featured'
    # 如果 EEGDataset 有 dataset_type 字段，把自动识别结果写回去，方便列表显示。
    detected = summary.get('detected_file') or {}
    if hasattr(dataset, 'dataset_type') and detected.get('dataset_type'):
        dataset.dataset_type = detected.get('dataset_type')

    db.session.add(record)
    db.session.commit()

    return ok({
        'feature_record_id': record.id,
        **summary,
    })
