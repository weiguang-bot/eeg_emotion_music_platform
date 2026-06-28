"""操作日志查询接口。"""
from flask import Blueprint, request

from database.models import OperationLog
from utils.response import ok
from utils.security import login_required, permission_required

bp = Blueprint('audit', __name__, url_prefix='/api/audit')


def _log_to_dict(row):
    return {
        'id': row.id,
        'user_id': row.user_id,
        'username': row.username,
        'role': row.role,
        'module': row.module,
        'action': row.action,
        'method': row.method,
        'path': row.path,
        'status_code': row.status_code,
        'ip': row.ip,
        'detail': row.detail,
        'created_at': row.created_at.isoformat() if row.created_at else '',
    }


@bp.get('/logs')
@login_required
@permission_required('log:read')
def logs():
    keyword = (request.args.get('keyword') or '').strip()
    module = (request.args.get('module') or '').strip()
    limit = min(max(int(request.args.get('limit', 100)), 1), 500)

    q = OperationLog.query
    if keyword:
        like = f'%{keyword}%'
        q = q.filter((OperationLog.username.like(like)) | (OperationLog.path.like(like)) | (OperationLog.action.like(like)))
    if module:
        q = q.filter(OperationLog.module == module)
    rows = q.order_by(OperationLog.id.desc()).limit(limit).all()
    return ok([_log_to_dict(row) for row in rows])
