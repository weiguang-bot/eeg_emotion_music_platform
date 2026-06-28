from flask import Blueprint, request
from sqlalchemy import or_
from werkzeug.security import generate_password_hash

from extensions import db
from database.models import ExperimentProject, ProjectMember, User
from services.participation_service import cleanup_project_associations
from utils.response import ok, fail
from utils.security import ROLE_LABELS, normalize_role, role_required, user_to_dict, current_user

bp = Blueprint('users', __name__, url_prefix='/api/users')


def _safe_strip(value):
    return value.strip() if isinstance(value, str) else ''


def _user_row(user):
    data = user_to_dict(user)
    data['created_at'] = user.created_at.isoformat() if user.created_at else ''
    return data


def _cleanup_projects_when_role_downgraded(user):
    """
    科研人员/管理员被降为普通用户时，清理其科研项目关系。

    业务规则：
    1. 普通用户不再拥有科研项目管理身份；
    2. 该用户创建/负责的项目软删除；
    3. 该用户作为项目成员的关系删除；
    4. 被删除项目下的项目被试、参与申请、数据授权和 EEG 数据 project_id 绑定同步清理。
    """
    owned_projects = ExperimentProject.query.filter(
        ExperimentProject.owner_id == user.id,
        or_(ExperimentProject.status.is_(None), ExperimentProject.status != 'deleted')
    ).all()
    for project in owned_projects:
        cleanup_project_associations(project.id, mark_project_deleted=True)

    ProjectMember.query.filter_by(user_id=user.id).delete(synchronize_session=False)


@bp.get('')
@role_required('admin')
def list_users():
    """管理员查看用户列表。"""
    users = User.query.order_by(User.id.desc()).limit(200).all()
    return ok({
        'roles': ROLE_LABELS,
        'items': [_user_row(u) for u in users]
    })


@bp.post('')
@role_required('admin')
def create_user():
    """管理员创建普通用户/科研人员/管理员。"""
    data = request.get_json(force=True, silent=True) or {}
    username = _safe_strip(data.get('username'))
    password = _safe_strip(data.get('password')) or '123456'
    role = normalize_role(data.get('role') or 'user')

    if not username:
        return fail('缺少用户名', status=400)
    if len(username) < 3 or len(username) > 30:
        return fail('用户名长度应为 3 到 30 个字符', status=400)
    if len(password) < 6:
        return fail('密码长度不能少于 6 位', status=400)
    if User.query.filter_by(username=username).first():
        return fail('用户名已存在', status=409)

    user = User(
        username=username,
        password_hash=generate_password_hash(password),
        role=role
    )
    db.session.add(user)
    db.session.commit()
    return ok(_user_row(user), '用户创建成功')


@bp.put('/<int:user_id>')
@role_required('admin')
def update_user(user_id):
    """管理员修改用户角色或重置密码。"""
    data = request.get_json(force=True, silent=True) or {}
    user = User.query.get(user_id)
    if not user:
        return fail('用户不存在', status=404)

    old_role = normalize_role(getattr(user, 'role', 'user'))

    if 'role' in data:
        new_role = normalize_role(data.get('role'))
        # 系统至少保留一个管理员，避免误操作把自己降权后无法管理。
        if user.id == current_user().id and new_role != 'admin':
            return fail('不能把当前登录的管理员账号降权', status=400)

        user.role = new_role

        # 如果科研身份被降为普通用户，清理其科研项目和成员关系。
        if old_role in ['researcher', 'admin'] and new_role == 'user':
            _cleanup_projects_when_role_downgraded(user)

    password = _safe_strip(data.get('password'))
    if password:
        if len(password) < 6:
            return fail('密码长度不能少于 6 位', status=400)
        user.password_hash = generate_password_hash(password)

    db.session.commit()
    return ok(_user_row(user), '用户信息已更新')


@bp.delete('/<int:user_id>')
@role_required('admin')
def delete_user(user_id):
    """管理员删除用户。"""
    if user_id == current_user().id:
        return fail('不能删除当前登录账号', status=400)

    user = User.query.get(user_id)
    if not user:
        return fail('用户不存在', status=404)

    # 删除用户前同步清理其负责的科研项目关系，避免脏关联留在项目/被试页面。
    _cleanup_projects_when_role_downgraded(user)

    db.session.delete(user)
    db.session.commit()
    return ok({'id': user_id}, '用户已删除')
