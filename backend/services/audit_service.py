"""
services/audit_service.py

系统操作日志服务。
只记录会改变数据或具有管理含义的请求，记录失败时不影响主业务。
"""
from flask import request

from extensions import db
from database.models import OperationLog
from utils.security import get_current_user, normalize_role


MODULE_PREFIX = {
    '/api/auth': '认证模块',
    '/api/eeg': '脑电数据',
    '/api/quality': '质量评价',
    '/api/features': '特征提取',
    '/api/emotion': '情绪识别',
    '/api/music': '音乐模块',
    '/api/reports': '报告模块',
    '/api/research': '科研管理',
    '/api/users': '用户管理',
    '/api/rbac': '权限管理',
    '/api/interventions': '干预记录',
    '/api/audit': '操作日志',
}


def _module_name(path: str) -> str:
    for prefix, name in MODULE_PREFIX.items():
        if path.startswith(prefix):
            return name
    return '系统操作'


def should_log_request(method: str, path: str) -> bool:
    if not path.startswith('/api'):
        return False
    if path.startswith('/api/health'):
        return False
    # GET 只记录管理和审计类入口，避免刷新列表刷爆日志。
    if method.upper() == 'GET':
        return path.startswith('/api/rbac') or path.startswith('/api/audit')
    return method.upper() in {'POST', 'PUT', 'PATCH', 'DELETE'}


def write_operation_log(response=None, detail: str = ''):
    try:
        method = request.method.upper()
        path = request.path
        if not should_log_request(method, path):
            return

        user = get_current_user(required=False)
        log = OperationLog(
            user_id=getattr(user, 'id', None),
            username=getattr(user, 'username', '') if user else '',
            role=normalize_role(getattr(user, 'role', 'user')) if user else '',
            module=_module_name(path),
            action=f'{method} {path}',
            method=method,
            path=path[:255],
            status_code=getattr(response, 'status_code', None),
            ip=(request.headers.get('X-Forwarded-For') or request.remote_addr or '')[:64],
            detail=detail or '',
        )
        db.session.add(log)
        db.session.commit()
    except Exception:
        try:
            db.session.rollback()
        except Exception:
            pass
