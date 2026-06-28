from flask import Blueprint, request
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db
from database.models import User
from services.subject_service import ensure_user_subject
from utils.response import ok, fail
from utils.security import (
    ROLE_LABELS,
    generate_access_token,
    login_required,
    normalize_role,
    current_user,
    user_to_dict,
)

# 认证模块：
# 1. 登录接口：校验用户名和密码，返回签名 token 与用户信息；
# 2. 注册接口：普通注册用户默认 role=user；
# 3. me 接口：前端刷新时可重新读取当前用户角色与权限；
# 4. 退出接口：当前系统采用前端清理 token 的方式退出，后端返回成功即可。

bp = Blueprint('auth', __name__, url_prefix='/api/auth')


def _safe_strip(value):
    # 安全去除字符串两端空格。
    return value.strip() if isinstance(value, str) else ''


def _auth_payload(user):
    # 统一返回登录态信息。
    user.role = normalize_role(getattr(user, 'role', 'user'))
    return {
        'token': generate_access_token(user),
        'user': user_to_dict(user),
        'roles': ROLE_LABELS,
    }


@bp.post('/login')
def login():
    """用户登录接口。"""
    data = request.get_json(force=True, silent=True) or {}

    username = _safe_strip(data.get('username', ''))
    password = _safe_strip(data.get('password', ''))

    if not username or not password:
        return fail('用户名和密码不能为空', status=400)

    user = User.query.filter_by(username=username).first()

    # 用户不存在，或者密码哈希校验失败，都返回统一错误，避免暴露账号是否存在。
    if not user or not check_password_hash(user.password_hash, password):
        return fail('用户名或密码错误', status=401)

    return ok(_auth_payload(user))


@bp.post('/register')
def register():
    """
    用户注册接口。

    普通前台注册一律创建普通用户。科研人员和管理员账号不允许自助注册，
    必须由管理员在用户管理接口中创建或调整角色。
    """
    data = request.get_json(force=True, silent=True) or {}

    username = _safe_strip(data.get('username', ''))
    password = _safe_strip(data.get('password', ''))
    confirm_password = _safe_strip(data.get('confirmPassword', ''))

    if not username:
        return fail('用户名不能为空', status=400)

    if not password:
        return fail('密码不能为空', status=400)

    if len(username) < 3 or len(username) > 30:
        return fail('用户名长度应为 3 到 30 个字符', status=400)

    if len(password) < 6:
        return fail('密码长度不能少于 6 位', status=400)

    if confirm_password and password != confirm_password:
        return fail('两次输入的密码不一致', status=400)

    existed_user = User.query.filter_by(username=username).first()
    if existed_user:
        return fail('用户名已存在，请更换用户名', status=409)

    user = User(
        username=username,
        password_hash=generate_password_hash(password),
        role='user'
    )

    db.session.add(user)

    try:
        # 先 flush 拿到 user.id，再自动创建普通用户个人被试档案。
        db.session.flush()

        if user.role == 'user':
            ensure_user_subject(user, commit=False)

        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        print('[REGISTER ERROR]', exc)
        return fail('注册失败，请稍后重试', status=500)

    return ok(_auth_payload(user))


@bp.get('/me')
@login_required
def me():
    """返回当前登录用户、角色和权限。"""
    return ok(user_to_dict(current_user()))


@bp.post('/logout')
def logout():
    """用户退出登录接口。"""
    return ok({
        'message': '退出登录成功'
    })
