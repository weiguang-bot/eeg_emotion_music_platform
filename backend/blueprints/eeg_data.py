import os
import re

import numpy as np
from flask import Blueprint, request, current_app
from sqlalchemy import text

from extensions import db
from database.models import EEGDataset, ExperimentProject, ProjectSubject, ResearchSubject, User
from services.storage_service import save_upload
from services.subject_service import ensure_user_subject
from services.eeg_file_detect_service import detect_eeg_file_type
from services.eeg_visual_service import build_visual_payload
from utils.response import ok, fail
from utils.security import current_user, dataset_scope_query, ensure_dataset_access, is_admin, is_researcher, login_required, permission_required, user_project_ids

# 脑电原始数据模块
# 设计目标：
# 1. 上传的数据统一看作“原始 EEG 数据”；
# 2. 可视化只画原始 EEG 波形；
# 3. 不再在可视化接口里处理 DE/features 这类特征文件；
# 4. 情绪识别、滤波、分段、特征提取等后续处理放到系统内部其他服务模块做；
# 5. 预览接口每次都由后端自动识别原始 EEG，不依赖前端传 raw_key，避免同页面切换多个文件时状态串扰。

bp = Blueprint('eeg_data', __name__, url_prefix='/api/eeg')


DEFAULT_CHANNEL_NAMES = [
    'FP1', 'FPZ', 'FP2', 'AF3', 'AF4', 'F7', 'F5', 'F3', 'F1', 'FZ', 'F2', 'F4', 'F6', 'F8',
    'FT7', 'FC5', 'FC3', 'FC1', 'FCZ', 'FC2', 'FC4', 'FC6', 'FT8',
    'T7', 'C5', 'C3', 'C1', 'CZ', 'C2', 'C4', 'C6', 'T8',
    'TP7', 'CP5', 'CP3', 'CP1', 'CPZ', 'CP2', 'CP4', 'CP6', 'TP8',
    'P7', 'P5', 'P3', 'P1', 'PZ', 'P2', 'P4', 'P6', 'P8',
    'PO7', 'PO5', 'PO3', 'POZ', 'PO4', 'PO6', 'PO8', 'CB1', 'O1', 'OZ', 'O2', 'CB2'
]


def _safe_int(value, default):
    try:
        return int(value)
    except Exception:
        return default


def _json_float(value):
    try:
        value = float(value)
    except Exception:
        return 0.0

    if not np.isfinite(value):
        return 0.0
    return value


def _scalar(value, default=None):
    try:
        arr = np.asarray(value)
        if arr.size == 0:
            return default
        return arr.reshape(-1)[0].item()
    except Exception:
        return default


def _string(value, default=''):
    try:
        arr = np.asarray(value)
        if arr.size == 0:
            return default

        item = arr.reshape(-1)[0]
        if isinstance(item, str):
            return item
        if isinstance(item, bytes):
            return item.decode('utf-8', errors='ignore')
        if isinstance(item, np.ndarray):
            if item.size == 0:
                return default
            return str(item.reshape(-1)[0])
        return str(item)
    except Exception:
        return default


def _is_numeric_array(value):
    return isinstance(value, np.ndarray) and value.size > 0 and np.issubdtype(value.dtype, np.number)


def _is_seed_raw_key(key):
    return bool(re.search(r'_eeg\d+$', key, flags=re.IGNORECASE))


def _get_eeg_struct(mat):
    eeg = mat.get('EEG')
    if eeg is None or not isinstance(eeg, np.ndarray):
        return None
    if not eeg.dtype.names:
        return None

    try:
        return eeg[0, 0]
    except Exception:
        return None


def _extract_eeglab_labels(eeg_struct, channel_count):
    labels = []

    try:
        chanlocs = np.asarray(eeg_struct['chanlocs']).reshape(-1)

        for item in chanlocs:
            label = ''

            if hasattr(item, 'dtype') and item.dtype.names and 'labels' in item.dtype.names:
                label = _string(item['labels'])
            elif isinstance(item, np.void) and item.dtype.names and 'labels' in item.dtype.names:
                label = _string(item['labels'])

            labels.append(label or f'CH{len(labels) + 1}')
    except Exception:
        labels = []

    if not labels:
        labels = DEFAULT_CHANNEL_NAMES[:channel_count]

    while len(labels) < channel_count:
        labels.append(f'CH{len(labels) + 1}')

    return labels[:channel_count]


def _extract_eeglab_times(eeg_struct):
    try:
        times = np.asarray(eeg_struct['times']).reshape(-1)
        if times.size > 0:
            return times.astype(np.float32)
    except Exception:
        return None

    return None


def _mat_numeric_candidates(mat):
    candidates = []

    for key, value in mat.items():
        if key.startswith('__'):
            continue
        if _is_numeric_array(value) and np.asarray(value).ndim >= 2:
            candidates.append((key, np.asarray(value)))

    return candidates


def _load_eeglab_raw(mat):
    eeg_struct = _get_eeg_struct(mat)
    if eeg_struct is None:
        return None
    if 'data' not in eeg_struct.dtype.names:
        return None

    data = eeg_struct['data']
    if not _is_numeric_array(data):
        return None

    arr = np.asarray(data, dtype=np.float32)
    channel_count = arr.shape[0] if arr.ndim >= 2 else 1

    srate = _scalar(eeg_struct['srate'], None) if 'srate' in eeg_struct.dtype.names else None
    times = _extract_eeglab_times(eeg_struct)
    channel_names = _extract_eeglab_labels(eeg_struct, channel_count)

    return {
        'selected_key': 'EEG.data',
        'array': arr,
        'source_type': 'eeglab_raw',
        'srate': float(srate) if srate is not None else None,
        'times': times,
        'channel_names': channel_names
    }


def _load_seed_or_matrix_raw(mat):
    candidates = _mat_numeric_candidates(mat)
    if not candidates:
        return None

    # SEED 原始 .mat 一般是 jl_eeg1、xxx_eeg2 这类变量，优先读它们。
    seed_candidates = [(key, arr) for key, arr in candidates if _is_seed_raw_key(key)]
    if seed_candidates:
        seed_candidates.sort(key=lambda item: item[0])
        key, arr = seed_candidates[0]

        return {
            'selected_key': key,
            'array': arr,
            'source_type': 'seed_raw',
            'srate': None,
            'times': None,
            'channel_names': []
        }

    # 普通原始矩阵：要求至少有一个较长的采样轴，另一个轴像通道数。
    raw_candidates = []
    for key, arr in candidates:
        shape = arr.shape
        if arr.ndim >= 2 and max(shape) >= 100 and any(1 < dim <= 256 for dim in shape):
            raw_candidates.append((key, arr))

    if raw_candidates:
        raw_candidates.sort(key=lambda item: item[1].size, reverse=True)
        key, arr = raw_candidates[0]

        return {
            'selected_key': key,
            'array': arr,
            'source_type': 'raw_matrix',
            'srate': None,
            'times': None,
            'channel_names': []
        }

    return None


def _load_mat_raw(path):
    try:
        import scipy.io as sio
    except Exception as exc:
        raise ValueError('后端缺少 scipy，无法读取 .mat 文件，请先安装 scipy') from exc

    try:
        mat = sio.loadmat(path)
    except NotImplementedError as exc:
        raise ValueError('该 MAT 可能是 v7.3/HDF5 格式，当前接口暂未解析。请另存为 v7 或 v7.2 MAT，或上传 csv/npy 原始矩阵。') from exc

    # 1. EEGLAB: EEG.data
    eeglab = _load_eeglab_raw(mat)
    if eeglab:
        return eeglab

    # 2. SEED: *_eegN 或普通原始矩阵
    raw = _load_seed_or_matrix_raw(mat)
    if raw:
        return raw

    raise ValueError('没有找到原始 EEG 波形。请上传 EEGLAB 的 EEG.data、SEED 的 *_eegN，或通道×采样点格式的原始矩阵。')


def _load_raw_array(path):
    ext = os.path.splitext(path)[1].lower()

    if ext == '.mat':
        return _load_mat_raw(path)

    if ext in ['.csv', '.txt']:
        delimiter = ',' if ext == '.csv' else None
        try:
            arr = np.loadtxt(path, delimiter=delimiter)
        except Exception:
            arr = np.loadtxt(path, delimiter=delimiter, skiprows=1)

        return {
            'selected_key': 'raw_matrix',
            'array': arr,
            'source_type': 'raw_matrix',
            'srate': None,
            'times': None,
            'channel_names': []
        }

    if ext == '.npy':
        return {
            'selected_key': 'raw_matrix',
            'array': np.load(path, allow_pickle=False),
            'source_type': 'raw_matrix',
            'srate': None,
            'times': None,
            'channel_names': []
        }

    if ext == '.npz':
        pack = np.load(path, allow_pickle=False)
        keys = list(pack.keys())

        if not keys:
            raise ValueError('NPZ 文件为空')

        for key in keys:
            arr = pack[key]
            if _is_numeric_array(arr):
                return {
                    'selected_key': key,
                    'array': arr,
                    'source_type': 'raw_matrix',
                    'srate': None,
                    'times': None,
                    'channel_names': []
                }

        raise ValueError('NPZ 文件中没有可视化的数值矩阵')

    raise ValueError(f'暂不支持预览该文件格式：{ext}')


def _raw_to_channel_matrix(arr):
    arr = np.asarray(arr)
    arr = np.squeeze(arr)
    arr = np.nan_to_num(arr.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)

    if arr.ndim == 0:
        raise ValueError('数据维度过低，无法生成原始 EEG 波形')

    if arr.ndim == 1:
        return arr.reshape(1, -1)

    if arr.ndim > 2:
        shape = arr.shape
        sample_axis = int(np.argmax(shape))
        channel_axes = [i for i, dim in enumerate(shape) if 1 < dim <= 256 and i != sample_axis]
        channel_axis = channel_axes[0] if channel_axes else (0 if sample_axis != 0 else 1)

        slicer = [0] * arr.ndim
        slicer[channel_axis] = slice(None)
        slicer[sample_axis] = slice(None)
        arr = arr[tuple(slicer)]

    if arr.ndim != 2:
        raise ValueError(f'无法把数据整理为 通道×采样点，当前维度：{arr.shape}')

    rows, cols = arr.shape

    # 如果是 [samples, channels]，转为 [channels, samples]。
    if rows > cols and cols <= 256:
        arr = arr.T

    return arr


def _default_channel_names(channel_count):
    names = DEFAULT_CHANNEL_NAMES[:channel_count]
    while len(names) < channel_count:
        names.append(f'CH{len(names) + 1}')
    return names


def _downsample_indices(length, max_points):
    if length <= max_points:
        return np.arange(length, dtype=np.int64)

    return np.linspace(0, length - 1, max_points).astype(np.int64)


def _make_preview_payload(dataset, raw_info, max_channels=32, max_points=1200):
    matrix = _raw_to_channel_matrix(raw_info['array'])
    channel_count, sample_count = matrix.shape

    used_channels = min(channel_count, max_channels)
    sample_indices = _downsample_indices(sample_count, max_points)

    times = raw_info.get('times')
    srate = raw_info.get('srate')

    if times is not None and len(times) >= sample_count:
        x_axis = np.asarray(times).reshape(-1)[sample_indices]
        x_label = 'Time (ms)'
    elif srate:
        x_axis = sample_indices.astype(np.float32) / float(srate)
        x_label = 'Time (s)'
    else:
        x_axis = sample_indices.astype(np.float32)
        x_label = 'Sample Index'

    names = raw_info.get('channel_names') or []
    if len(names) < channel_count:
        names = _default_channel_names(channel_count)

    channels = []
    topomap_values = []

    for idx in range(used_channels):
        values = matrix[idx, sample_indices].astype(np.float32)

        mean = _json_float(np.mean(values))
        std = _json_float(np.std(values))
        min_value = _json_float(np.min(values))
        max_value = _json_float(np.max(values))

        channels.append({
            'name': names[idx],
            'values': [_json_float(v) for v in values],
            'mean': mean,
            'std': std,
            'min': min_value,
            'max': max_value
        })

        topomap_values.append(_json_float(np.mean(np.abs(values))))

    return {
        'dataset_id': dataset.id,
        'filename': dataset.filename,
        'selected_key': raw_info.get('selected_key', 'raw_matrix'),
        'source_type': raw_info.get('source_type', 'raw_matrix'),
        'srate': raw_info.get('srate'),
        'original_shape': list(np.asarray(raw_info['array']).shape),
        'matrix_shape': [int(channel_count), int(sample_count)],
        'preview_shape': [int(used_channels), int(len(sample_indices))],
        'channel_count': int(channel_count),
        'sample_count': int(sample_count),
        'x_axis': [_json_float(v) for v in x_axis],
        'x_label': x_label,
        'y_label': 'Amplitude',
        'channels': channels,
        'topomap_values': topomap_values
    }


def _apply_detect_result_to_dataset(dataset, detect_result):
    """
    将自动识别结果写入 EEGDataset。

    这里用了 hasattr 做兼容：
    - 如果你已经按新版 models.py 增加了 display_type/can_preview_wave 等字段，就会写入数据库；
    - 如果你暂时还没改数据库，也不会报错，只是这些字段不会持久化。
    """
    dataset.dataset_type = detect_result.get('dataset_type') or 'unknown'

    field_map = {
        'display_type': detect_result.get('display_type'),
        'can_preview_wave': bool(detect_result.get('can_preview_wave')),
        'can_extract_feature': bool(detect_result.get('can_extract_feature')),
        'can_infer': bool(detect_result.get('can_infer')),
        'can_validate': bool(detect_result.get('can_validate')),
        'detect_message': detect_result.get('message'),
        'detected_keys_json': detect_result.get('detected_keys') or [],
    }

    for field, value in field_map.items():
        if hasattr(dataset, field):
            setattr(dataset, field, value)


def _dataset_detect_payload(dataset):
    """
    返回前端需要的数据类型信息。

    重要性能修复：
        这里绝对不要再打开 .mat 文件重新识别。
        EEG 数据列表、下拉框、情绪识别页面都会调用 /api/eeg/list。
        如果每次 list 都对 50 条数据重新 loadmat，大文件会非常慢，
        前端下拉框就会一直显示“无数据”。

    正确做法：
        1. 上传时识别一次，并把结果写入 eeg_datasets 表；
        2. 列表接口只读数据库字段；
        3. 老数据如果没有新字段，就根据 dataset_type 做快速兜底。
    """
    dataset_type = getattr(dataset, 'dataset_type', None) or 'unknown'

    default_map = {
        'raw_wave': {
            'display_type': '原始波形',
            'can_preview_wave': True,
            'can_extract_feature': True,
            'can_infer': True,
            'can_validate': False,
            'detect_message': '原始 EEG 波形数据：可绘制波形，可做无标签情绪预测；没有真实标签时不显示 ACC/Macro-F1。',
        },
        'seed_extracted_features': {
            'display_type': '科研验证数据',
            'can_preview_wave': False,
            'can_extract_feature': True,
            'can_infer': True,
            'can_validate': True,
            'detect_message': 'SEED ExtractedFeatures 科研验证数据：可自动转换为 DE + labelAll，并计算 ACC/Macro-F1。',
        },
        'seed_de_feature': {
            'display_type': '模型验证数据',
            'can_preview_wave': False,
            'can_extract_feature': True,
            'can_infer': True,
            'can_validate': True,
            'detect_message': '已处理的 SEED DE 验证数据：可直接进行情绪识别并计算 ACC/Macro-F1。',
        },
        'unknown': {
            'display_type': '未知格式',
            'can_preview_wave': False,
            'can_extract_feature': False,
            'can_infer': False,
            'can_validate': False,
            'detect_message': '系统暂未识别该文件格式。',
        }
    }

    fallback = default_map.get(dataset_type, default_map['unknown'])

    return {
        'dataset_type': dataset_type,
        'display_type': getattr(dataset, 'display_type', None) or fallback['display_type'],
        'can_preview_wave': bool(getattr(dataset, 'can_preview_wave', fallback['can_preview_wave'])),
        'can_extract_feature': bool(getattr(dataset, 'can_extract_feature', fallback['can_extract_feature'])),
        'can_infer': bool(getattr(dataset, 'can_infer', fallback['can_infer'])),
        'can_validate': bool(getattr(dataset, 'can_validate', fallback['can_validate'])),
        'detect_message': getattr(dataset, 'detect_message', None) or fallback['detect_message'],
        'detected_keys': getattr(dataset, 'detected_keys_json', None) or [],
    }


@bp.post('/upload')
@login_required
@permission_required('eeg:upload')
def upload_eeg():
    """
    上传 EEG 文件。

    上传后后端自动识别类型：
    - raw_wave：原始波形，可波形可视化；
    - seed_extracted_features：科研验证数据，可转 DE + labelAll；
    - seed_de_feature：模型验证数据，可直接推理和计算 ACC/Macro-F1；
    - unknown：未知格式。
    """
    file = request.files.get('file')
    if not file:
        return fail('请上传 EEG 文件')

    try:
        filename, path = save_upload(file, current_app.config['UPLOAD_FOLDER'])
    except ValueError as e:
        return fail(str(e))

    detect_result = detect_eeg_file_type(path)

    user = current_user()
    project_id = int(request.form.get('project_id')) if str(request.form.get('project_id') or '').isdigit() else None
    subject_id = int(request.form.get('subject_id')) if str(request.form.get('subject_id') or '').isdigit() else None

    if project_id is not None:
        allowed_project_ids = user_project_ids(user)
        if allowed_project_ids is not None and project_id not in allowed_project_ids:
            return fail('不能把数据绑定到无权访问的实验项目', status=403)

    # 普通用户上传时自动绑定自己的个人被试档案。科研人员上传时使用前端选择的项目/被试。
    if getattr(user, 'role', 'user') == 'user':
        subject = ensure_user_subject(user, commit=False)
        subject_id = subject.id if subject else subject_id
        if not request.form.get('subject_code') and subject:
            request_subject_code = subject.subject_code
        else:
            request_subject_code = request.form.get('subject_code', subject.subject_code if subject else 'S001')
    else:
        request_subject_code = request.form.get('subject_code', 'S001')

    # 如果同时传 project_id 和 subject_id，必须保证该被试已经加入该项目，避免“项目A + 被试B”乱绑。
    if project_id and subject_id:
        link = ProjectSubject.query.filter_by(project_id=project_id, subject_id=subject_id).first()
        if not link:
            return fail('该被试不属于所选实验项目，请先在项目中添加被试', status=400)

    dataset = EEGDataset(
        user_id=user.id,
        device_id=request.form.get('device_id') or 1,
        project_id=project_id,
        subject_id=subject_id,
        filename=filename,
        file_path=path,
        dataset_type=detect_result.get('dataset_type') or 'unknown',
        session_name=request.form.get('session_name', 'session-1'),
        subject_code=request_subject_code,
        label_info=request.form.get('label_info', '')
    )

    _apply_detect_result_to_dataset(dataset, detect_result)

    db.session.add(dataset)
    db.session.commit()

    payload = _dataset_detect_payload(dataset)
    return ok({
        'dataset_id': dataset.id,
        'filename': filename,
        'status': dataset.status,
        **payload
    }, '脑电数据上传成功，系统已自动识别数据类型')


@bp.get('/list')
@login_required
@permission_required('eeg:read')
def list_eeg():
    """
    获取最近 50 条 EEG 数据记录。

    返回里包含系统识别类型和能力标记，前端可据此显示：
    - 原始波形
    - 科研验证数据
    - 模型验证数据
    """
    
    user = current_user()
    query = dataset_scope_query(user)
    rows = query.order_by(EEGDataset.id.desc()).limit(100).all()

    result = []
    for r in rows:
        detect_payload = _dataset_detect_payload(r)
        owner = User.query.get(r.user_id) if getattr(r, 'user_id', None) else None
        project = ExperimentProject.query.get(r.project_id) if getattr(r, 'project_id', None) else None
        subject = ResearchSubject.query.get(r.subject_id) if getattr(r, 'subject_id', None) else None
        result.append({
            'id': r.id,
            'filename': r.filename,
            'user_id': r.user_id,
            'owner_name': owner.username if owner else '',
            'project_id': getattr(r, 'project_id', None),
            'project_name': project.name if project else '',
            'subject_id': getattr(r, 'subject_id', None),
            'subject_name': subject.name if subject else '',
            'dataset_type': detect_payload.get('dataset_type'),
            'display_type': detect_payload.get('display_type'),
            'can_preview_wave': detect_payload.get('can_preview_wave'),
            'can_extract_feature': detect_payload.get('can_extract_feature'),
            'can_infer': detect_payload.get('can_infer'),
            'can_validate': detect_payload.get('can_validate'),
            'detect_message': detect_payload.get('detect_message'),
            'session_name': r.session_name,
            'subject_code': r.subject_code,
            'label_info': r.label_info,
            'status': r.status,
            'created_at': r.created_at.isoformat() if r.created_at else ''
        })

    return ok(result)


@bp.post('/redetect/<int:dataset_id>')
@login_required
@permission_required('eeg:update')
def redetect_eeg(dataset_id):
    """
    手动重新识别某条 EEG 数据。

    用途：
        如果你是旧数据迁移过来的，数据库里没有 display_type/can_preview_wave 等字段，
        可以对单条记录重新识别一次。
    注意：
        这个接口会打开文件读取变量名，大文件会慢；
        不要在 /list 里批量调用。
    """
    dataset, error = ensure_dataset_access(dataset_id, 'EEG 数据')
    if error:
        return error

    if not dataset.file_path or not os.path.exists(dataset.file_path):
        return fail('EEG 文件不存在或已被移动', status=404)

    try:
        detect_result = detect_eeg_file_type(dataset.file_path)
        _apply_detect_result_to_dataset(dataset, detect_result)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f'重新识别数据类型失败：{exc}', status=400)

    return ok({
        'dataset_id': dataset.id,
        'filename': dataset.filename,
        **_dataset_detect_payload(dataset)
    }, '数据类型已重新识别')



def _get_json_body():
    """安全读取 JSON 请求体。"""
    return request.get_json(silent=True) or {}


def _delete_file_safely(path):
    """
    安全删除本地文件。

    支持绝对路径和相对 backend 目录的路径。
    文件不存在时不报错。
    """
    if not path:
        return False

    try:
        file_path = str(path)

        if not os.path.isabs(file_path):
            file_path = os.path.join(current_app.root_path, file_path)

        file_path = os.path.abspath(file_path)

        if os.path.exists(file_path) and os.path.isfile(file_path):
            os.remove(file_path)
            return True
    except Exception as exc:
        current_app.logger.warning(f"删除文件失败：{path}，原因：{exc}")

    return False


def _table_exists(table_name):
    """检查数据库表是否存在。"""
    sql = text("""
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_schema = DATABASE()
          AND table_name = :table_name
    """)
    return db.session.execute(sql, {"table_name": table_name}).scalar() > 0


def _column_exists(table_name, column_name):
    """检查某张表是否存在某个字段。"""
    sql = text("""
        SELECT COUNT(*)
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = :table_name
          AND column_name = :column_name
    """)
    return db.session.execute(
        sql,
        {"table_name": table_name, "column_name": column_name}
    ).scalar() > 0


def _tables_with_column(column_name):
    """
    查询当前数据库中所有包含某个字段的表。

    用途：
        删除数据集时，不只删除固定写死的表，
        还自动删除所有带 dataset_id / emotion_result_id / feature_record_id 的关联表。
    """
    sql = text("""
        SELECT table_name
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND column_name = :column_name
    """)
    rows = db.session.execute(sql, {"column_name": column_name}).fetchall()
    return [row[0] for row in rows]


def _safe_delete_sql(sql, params):
    """
    执行删除 SQL，并返回删除行数。
    """
    result = db.session.execute(text(sql), params)
    return int(result.rowcount or 0)


def _collect_feature_files(dataset_id):
    """
    删除数据库记录前，先收集 FeatureRecord 中保存的 feature_path。

    原因：
        feature_records 删除后就查不到 feature_path 了。
        你的特征提取文件一般保存在 backend/feature_cache/*.npz。
    """
    files = []

    if _table_exists("feature_records") and _column_exists("feature_records", "dataset_id") and _column_exists("feature_records", "feature_path"):
        rows = db.session.execute(
            text("SELECT feature_path FROM feature_records WHERE dataset_id = :dataset_id"),
            {"dataset_id": dataset_id}
        ).fetchall()

        for row in rows:
            path = row[0]
            if path:
                files.append(path)

    return files


def _collect_cache_files(dataset_id):
    """
    收集 feature_cache / converted_feature_cache 中与 dataset_id 相关的缓存文件。
    """
    files = []

    for folder in ["feature_cache", "converted_feature_cache"]:
        cache_dir = os.path.join(current_app.root_path, folder)
        if not os.path.exists(cache_dir):
            continue

        for name in os.listdir(cache_dir):
            if name.startswith(f"dataset_{dataset_id}_"):
                files.append(os.path.join(cache_dir, name))

    return files


def _delete_tables_by_emotion_result(dataset_id):
    """
    删除所有通过 emotion_result_id 关联到当前 dataset 的表。

    这一步必须在删除 emotion_results 之前执行。
    典型表：
        intervention_records
        music_recommendations

    你的音乐推荐服务里 MusicRecommendation 同时保存 dataset_id 和 emotion_result_id，
    InterventionRecord 通过 emotion_result_id 关联 EmotionResult。
    """
    deleted = {}

    if not _table_exists("emotion_results") or not _column_exists("emotion_results", "dataset_id"):
        return deleted

    tables = _tables_with_column("emotion_result_id")

    for table in tables:
        # emotion_results 自己不是引用表，不在这里删。
        if table == "emotion_results":
            continue

        # 如果表不存在或字段不存在，跳过。
        if not _table_exists(table) or not _column_exists(table, "emotion_result_id"):
            continue

        sql = f"""
            DELETE t
            FROM `{table}` t
            INNER JOIN emotion_results er
                ON t.emotion_result_id = er.id
            WHERE er.dataset_id = :dataset_id
        """
        try:
            deleted[table] = _safe_delete_sql(sql, {"dataset_id": dataset_id})
        except Exception as exc:
            current_app.logger.warning(f"按 emotion_result_id 删除 {table} 失败：{exc}")
            raise

    return deleted


def _delete_tables_by_feature_record(dataset_id):
    """
    删除所有通过 feature_record_id 关联到当前 dataset 的表。

    这一步必须在删除 feature_records 之前执行。
    目前你的项目里不一定有这类表，但加上更稳。
    """
    deleted = {}

    if not _table_exists("feature_records") or not _column_exists("feature_records", "dataset_id"):
        return deleted

    tables = _tables_with_column("feature_record_id")

    for table in tables:
        if table == "feature_records":
            continue

        if not _table_exists(table) or not _column_exists(table, "feature_record_id"):
            continue

        sql = f"""
            DELETE t
            FROM `{table}` t
            INNER JOIN feature_records fr
                ON t.feature_record_id = fr.id
            WHERE fr.dataset_id = :dataset_id
        """
        try:
            deleted[table] = _safe_delete_sql(sql, {"dataset_id": dataset_id})
        except Exception as exc:
            current_app.logger.warning(f"按 feature_record_id 删除 {table} 失败：{exc}")
            raise

    return deleted


def _delete_tables_by_dataset_id(dataset_id):
    """
    删除所有带 dataset_id 的关联表。

    会自动覆盖：
        quality_reports
        feature_records
        emotion_results
        music_recommendations
        以及以后新增的其他 dataset_id 关联表

    注意：
        eeg_datasets 主表不能在这里删，最后用 db.session.delete(dataset) 删除。
    """
    deleted = {}

    tables = _tables_with_column("dataset_id")

    # 删除顺序里，把最容易被引用的表放后面。
    # music_recommendations 等明细表先删，emotion_results / feature_records 后删。
    priority_last = {"emotion_results": 90, "feature_records": 80, "quality_reports": 50}
    tables = sorted(
        [t for t in tables if t != "eeg_datasets"],
        key=lambda t: priority_last.get(t, 10)
    )

    for table in tables:
        if not _table_exists(table) or not _column_exists(table, "dataset_id"):
            continue

        sql = f"DELETE FROM `{table}` WHERE dataset_id = :dataset_id"
        try:
            deleted[table] = _safe_delete_sql(sql, {"dataset_id": dataset_id})
        except Exception as exc:
            current_app.logger.warning(f"按 dataset_id 删除 {table} 失败：{exc}")
            raise

    return deleted


def _merge_deleted_counts(*dicts):
    """
    合并多个删除统计字典。
    """
    merged = {}
    for d in dicts:
        for key, value in (d or {}).items():
            merged[key] = merged.get(key, 0) + int(value or 0)
    return merged


def _delete_related_rows(dataset_id):
    """
    删除 EEGDataset 的所有数据库关联记录，避免外键约束失败。

    完整顺序：
        1. 删除通过 feature_record_id 关联的表；
        2. 删除通过 emotion_result_id 关联的表；
           包括 intervention_records、music_recommendations 等；
        3. 删除所有带 dataset_id 的表；
           包括 quality_reports、feature_records、emotion_results 等；
        4. 最后删除 eeg_datasets 主表。

    这样比固定写死几个表更稳，后续新增数据表也不容易删失败。
    """
    by_feature = _delete_tables_by_feature_record(dataset_id)
    by_emotion = _delete_tables_by_emotion_result(dataset_id)
    by_dataset = _delete_tables_by_dataset_id(dataset_id)

    return _merge_deleted_counts(by_feature, by_emotion, by_dataset)


"""
# 删除逻辑说明

旧版只固定删除：
    intervention_records -> emotion_results -> quality_reports -> feature_records

新版会额外自动删除：
    1. 所有带 emotion_result_id 的表，例如 music_recommendations；
    2. 所有带 feature_record_id 的表；
    3. 所有带 dataset_id 的表；
    4. FeatureRecord.feature_path 指向的真实 npz 文件；
    5. feature_cache / converted_feature_cache 中 dataset_xxx 开头的缓存；
    6. uploads 中上传的原始 EEG 文件。
"""

@bp.put('/<int:dataset_id>')
@login_required
@permission_required('eeg:update')
def update_eeg_dataset(dataset_id):
    """
    编辑 EEG 数据元信息。

    修正点：
    1. 普通用户可以编辑自己上传数据的基础元信息；
    2. 普通用户不能绑定/解绑实验项目和项目被试，避免把个人数据错误挂到科研项目；
    3. 科研人员/管理员才可以编辑 project_id 和 subject_id；
    4. 如果同时传入 project_id 和 subject_id，必须校验该被试确实属于该项目。
    """
    user = current_user()
    dataset, error = ensure_dataset_access(dataset_id, 'EEG 数据', user=user)
    if error:
        return error

    body = _get_json_body()

    if 'subject_code' in body:
        dataset.subject_code = body.get('subject_code') or dataset.subject_code

    if 'session_name' in body:
        dataset.session_name = body.get('session_name') or dataset.session_name

    if 'label_info' in body:
        dataset.label_info = body.get('label_info') or ''

    if 'device_id' in body and body.get('device_id') not in [None, '']:
        try:
            dataset.device_id = int(body.get('device_id'))
        except Exception:
            return fail('device_id 必须是整数', status=400)

    can_bind_project = is_admin(user) or is_researcher(user)
    project_id = dataset.project_id
    subject_id = dataset.subject_id

    if can_bind_project:
        if 'project_id' in body:
            project_id = int(body.get('project_id')) if str(body.get('project_id') or '').isdigit() else None

        if 'subject_id' in body:
            subject_id = int(body.get('subject_id')) if str(body.get('subject_id') or '').isdigit() else None

        if project_id:
            project = ExperimentProject.query.get(project_id)
            if not project or project.status == 'deleted':
                return fail('实验项目不存在或已归档', status=404)
            if not is_admin(user):
                ids = user_project_ids(user) or []
                if project_id not in ids:
                    return fail('无权绑定该实验项目', status=403)

        if project_id and subject_id:
            link = ProjectSubject.query.filter_by(project_id=project_id, subject_id=subject_id).first()
            if not link:
                return fail('该被试不属于所选实验项目，请先在项目中添加被试', status=400)

        dataset.project_id = project_id
        dataset.subject_id = subject_id

        # 选择被试后，如果前端没有单独填 subject_code，则同步被试编号。
        if subject_id and not body.get('subject_code'):
            subject = ResearchSubject.query.get(subject_id)
            if subject:
                dataset.subject_code = subject.subject_code
    else:
        # 普通用户只改基础元信息，不接收前端传来的 project_id/subject_id，避免误清空或越权绑定项目。
        pass

    db.session.commit()

    return ok({
        'id': dataset.id,
        'filename': dataset.filename,
        'subject_code': dataset.subject_code,
        'session_name': dataset.session_name,
        'label_info': dataset.label_info,
        'device_id': dataset.device_id,
        'project_id': getattr(dataset, 'project_id', None),
        'subject_id': getattr(dataset, 'subject_id', None),
        **_dataset_detect_payload(dataset)
    }, 'EEG 数据信息修改成功')


@bp.delete('/<int:dataset_id>')
@login_required
@permission_required('eeg:delete')
def delete_eeg_dataset(dataset_id):
    """
    删除 EEG 数据及其所有关联数据。

    会删除：
        1. 上传的 EEG 原始文件；
        2. FeatureRecord.feature_path 指向的特征文件；
        3. feature_cache / converted_feature_cache 中该 dataset_id 的缓存文件；
        4. 信号质控结果 quality_reports；
        5. 特征提取记录 feature_records；
        6. 情绪识别结果 emotion_results；
        7. 音乐推荐记录 music_recommendations；
        8. 干预记录 intervention_records；
        9. eeg_datasets 主记录。

    前端调用：
        DELETE /api/eeg/1
        body: {"delete_file": true}
    """
    dataset, error = ensure_dataset_access(dataset_id, 'EEG 数据')
    if error:
        return error

    body = _get_json_body()
    delete_file = bool(body.get('delete_file', True))

    filename = dataset.filename
    upload_file_path = dataset.file_path

    # 先收集文件路径，数据库删除后就查不到 FeatureRecord 了。
    feature_files = _collect_feature_files(dataset_id)
    cache_files = _collect_cache_files(dataset_id)

    files_to_delete = []
    files_to_delete.extend(feature_files)
    files_to_delete.extend(cache_files)

    if delete_file and upload_file_path:
        files_to_delete.append(upload_file_path)

    # 去重，避免同一个 npz 被删两次。
    unique_files = []
    seen = set()
    for file_path in files_to_delete:
        if not file_path:
            continue
        key = os.path.abspath(file_path if os.path.isabs(str(file_path)) else os.path.join(current_app.root_path, str(file_path)))
        if key not in seen:
            unique_files.append(file_path)
            seen.add(key)

    try:
        # 先删除数据库关联记录。
        related_deleted = _delete_related_rows(dataset_id)

        # 最后删除主表记录。
        db.session.delete(dataset)
        db.session.flush()
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f'删除 EEG 数据失败：{str(exc)}', status=400)

    # 数据库提交成功后再删文件，避免数据库回滚但文件已经没了。
    removed_files = []
    failed_files = []

    for file_path in unique_files:
        ok_deleted = _delete_file_safely(file_path)
        if ok_deleted:
            removed_files.append(str(file_path))
        else:
            # 文件本来不存在不一定是错误，但为了调试，返回给前端。
            failed_files.append(str(file_path))

    return ok({
        'dataset_id': dataset_id,
        'filename': filename,
        'related_deleted': related_deleted,
        'removed_files': removed_files,
        'failed_or_missing_files': failed_files,
        'removed_file_count': len(removed_files),
        'delete_file_requested': delete_file
    }, 'EEG 数据、关联结果和缓存文件已删除')


@bp.get('/preview/<int:dataset_id>')
@login_required
@permission_required('eeg:read')
def preview_eeg(dataset_id):
    """
    EEG 数据可视化接口。

    根据 visual_type 返回不同可视化数据：
        visual_type=auto
            raw_wave -> waveform
            feature  -> feature_heatmap

        raw_wave 支持：
            waveform
            psd

        seed_extracted_features / seed_de_feature 支持：
            feature_heatmap
            band_summary
            trial_trend
            label_distribution

    前端仍然沿用 /api/eeg/preview/<dataset_id>，避免大范围改路由。
    """
    dataset, error = ensure_dataset_access(dataset_id, 'EEG 数据')
    if error:
        return error

    try:
        visual_type = request.args.get('visual_type', 'auto')
        max_channels = int(request.args.get('max_channels', 32))
        max_points = int(request.args.get('max_points', 1200))

        payload = build_visual_payload(
            dataset_id=dataset_id,
            visual_type=visual_type,
            max_channels=max_channels,
            max_points=max_points
        )

        return ok(payload)
    except Exception as exc:
        return fail(f'生成 EEG 可视化失败：{str(exc)}', status=400)
