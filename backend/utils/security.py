"""
utils/security.py

轻量级认证、三角色权限矩阵、菜单权限和数据归属校验工具。

本文件是 RBAC 的后端唯一权威配置：
- 普通用户：个人业务闭环，只看自己的数据和记录；
- 科研人员：个人业务 + 科研项目/被试 + 批量处理，只看自己上传和自己项目下的数据；
- 管理员：系统治理入口，只看全局元信息和管理入口，不默认进入个人业务闭环。
"""
from functools import wraps
from typing import Optional

from flask import current_app, g, request
from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy import or_


ROLE_LABELS = {
    "user": "普通用户",
    "researcher": "科研人员",
    "admin": "管理员",
}

ROLE_DESCRIPTIONS = {
    "user": "面向个体使用者：上传自己的脑电数据，完成质控、可视化、情绪识别、音乐推荐和个人报告。",
    "researcher": "面向科研实验人员：在个人业务基础上管理实验项目、被试和项目数据，并支持批量质控/批量情绪识别。",
    "admin": "面向系统维护者：管理用户、角色、菜单、操作日志、曲库和全局元信息，不默认进入普通用户个人业务闭环。",
}

# 菜单权限已经升级为数据库动态配置。
# 说明：
# 1. 前端左侧菜单来自 sys_menus + sys_role_menus；
# 2. 后端接口权限仍由下面 ROLE_PERMISSIONS 固定兜底；
# 3. 保留菜单与接口权限分层，避免只靠前端隐藏菜单造成越权风险。
# 后端接口权限矩阵。这里包含菜单对应权限和接口细粒度权限。
ROLE_PERMISSIONS = {
    "user": {
        "home:view", "dashboard:read",
        "eeg:my", "eeg:list", "eeg:read", "eeg:upload", "eeg:update", "eeg:delete", "eeg:visual",
        "quality:read", "quality:evaluate",
        "feature:extract",
        "emotion:read", "emotion:infer",
        "music:discover", "music:recommend",
        "intervention:read", "intervention:own",
        "report:my", "report:read", "report:generate",
        "subject:self",
        "agent:chat",
        "participation:read", "participation:apply", "participation:authorize", "feedback:read",
    },
    "researcher": {
        "home:view", "dashboard:read",
        "eeg:my", "eeg:list", "eeg:read", "eeg:upload", "eeg:update", "eeg:delete", "eeg:visual", "eeg:project_read",
        "quality:read", "quality:evaluate", "quality:batch",
        "feature:extract",
        "emotion:read", "emotion:infer", "emotion:batch",
        "music:discover", "music:recommend", "music:upload", "music:manage_own",
        "intervention:read", "intervention:own",
        "report:my", "report:read", "report:generate", "report:research",
        "subject:self",
        "project:read", "project:manage", "subject:read", "subject:manage",
        "agent:chat",
        "participation:read", "participation:manage", "participation:review", "feedback:write",
    },
    "admin": {
        "home:view", "dashboard:read",
        "eeg:list", "eeg:read", "eeg:update", "eeg:delete", "eeg:visual", "eeg:metadata_all",
        "quality:read",
        "music:discover", "music:manage_all", "music:upload", "music:manage_own",
        "intervention:read", "intervention:all",
        "report:read", "report:research", "report:all",
        "emotion:read",
        "project:read", "project:manage", "subject:read", "subject:manage",
        "user:manage", "role:manage", "menu:manage", "log:read", "system:admin",
        "device:read", "device:write",
        "participation:read", "participation:manage", "participation:review", "feedback:read", "feedback:write",
    },
}

AUTH_SALT = "eeg-emotion-music-auth-v2"


def normalize_role(role: Optional[str]) -> str:
    """统一角色值。兼容数据库中可能遗留的中文角色名。"""
    raw = str(role or "user").strip()
    lowered = raw.lower()
    aliases = {
        "普通用户": "user",
        "用户": "user",
        "个人用户": "user",
        "user": "user",
        "researcher": "researcher",
        "research": "researcher",
        "科研人员": "researcher",
        "研究人员": "researcher",
        "管理员": "admin",
        "系统管理员": "admin",
        "admin": "admin",
    }
    return aliases.get(raw, aliases.get(lowered, "user"))


def role_label(role: Optional[str]) -> str:
    return ROLE_LABELS.get(normalize_role(role), "普通用户")


def permissions_for_role(role: Optional[str]):
    return set(ROLE_PERMISSIONS.get(normalize_role(role), ROLE_PERMISSIONS["user"]))


def menus_for_role(role: Optional[str]):
    """
    返回当前角色可访问的菜单树。

    菜单从数据库读取；如果动态菜单表尚未初始化，则自动初始化默认菜单。
    """
    role = normalize_role(role)
    try:
        from services.menu_service import initialize_dynamic_menus, menus_for_role as db_menus_for_role
        initialize_dynamic_menus(commit=True)
        return db_menus_for_role(role)
    except Exception as exc:
        # 登录阶段菜单失败不应导致整个系统不可登录。
        # 前端会显示空菜单；后端接口权限仍然正常生效。
        print('[MENU] 动态菜单读取失败：', exc)
        return []


def role_matrix():
    """管理员角色管理页使用：返回角色说明、接口权限和当前数据库菜单。"""
    try:
        from services.menu_service import initialize_dynamic_menus, roles_with_menu_summary
        initialize_dynamic_menus(commit=True)
        rows = roles_with_menu_summary()
        for row in rows:
            role = normalize_role(row.get('role_key') or row.get('role'))
            row['permissions'] = sorted(ROLE_PERMISSIONS.get(role, set()))
        return rows
    except Exception as exc:
        print('[MENU] 角色矩阵读取失败：', exc)
        return [
            {
                'role': role,
                'role_key': role,
                'label': ROLE_LABELS[role],
                'role_name': ROLE_LABELS[role],
                'description': ROLE_DESCRIPTIONS[role],
                'permissions': sorted(ROLE_PERMISSIONS[role]),
                'checked_menu_ids': [],
                'checked_menu_keys': [],
                'menus': [],
                'menu_tree': [],
            }
            for role in ['user', 'researcher', 'admin']
        ]


def _serializer() -> URLSafeSerializer:
    secret_key = current_app.config.get("SECRET_KEY") or "dev-secret-key"
    return URLSafeSerializer(secret_key=secret_key, salt=AUTH_SALT)


def generate_access_token(user) -> str:
    payload = {
        "id": int(user.id),
        "username": user.username,
        "role": normalize_role(getattr(user, "role", "user")),
    }
    return _serializer().dumps(payload)


def _extract_token_from_header() -> str:
    auth = request.headers.get("Authorization", "").strip()
    if auth:
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return auth
    return (request.args.get("token") or "").strip()


def decode_access_token(token: str) -> Optional[dict]:
    if not token:
        return None
    try:
        payload = _serializer().loads(token)
    except BadSignature:
        return None
    except Exception:
        return None
    if not isinstance(payload, dict) or not payload.get("id"):
        return None
    return payload


def get_current_user(required: bool = False):
    cached = getattr(g, "current_user", None)
    if cached is not None:
        return cached

    payload = decode_access_token(_extract_token_from_header())
    if not payload:
        return None

    from database.models import User

    user = User.query.get(payload.get("id"))
    if not user:
        return None
    user.role = normalize_role(getattr(user, "role", "user"))
    g.current_user = user
    return user


def current_user():
    return get_current_user(required=True)


def _extract_menu_keys(menus):
    keys = []
    for item in menus or []:
        key = item.get('menu_key') or item.get('key')
        if key:
            keys.append(key)
        keys.extend(_extract_menu_keys(item.get('children') or []))
    return sorted(set(keys))


def user_to_dict(user, include_permissions: bool = True, include_menus: bool = True) -> dict:
    role = normalize_role(getattr(user, "role", "user"))
    data = {
        "id": user.id,
        "username": user.username,
        "role": role,
        "role_label": role_label(role),
    }
    if include_permissions:
        data["permissions"] = sorted(permissions_for_role(role))
    if include_menus:
        menus = menus_for_role(role)
        data["menus"] = menus
        data["menu_keys"] = _extract_menu_keys(menus)
    return data


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        from utils.response import fail
        user = get_current_user(required=True)
        if not user:
            return fail("请先登录", status=401)
        return fn(*args, **kwargs)
    return wrapper


def role_required(*roles: str):
    allowed = {normalize_role(role) for role in roles}
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            from utils.response import fail
            user = get_current_user(required=True)
            if not user:
                return fail("请先登录", status=401)
            if normalize_role(getattr(user, "role", "user")) not in allowed:
                return fail("当前角色无权访问该功能", status=403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def permission_required(*permissions: str):
    required_permissions = set(permissions)
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            from utils.response import fail
            user = get_current_user(required=True)
            if not user:
                return fail("请先登录", status=401)
            owned = permissions_for_role(getattr(user, "role", "user"))
            if not required_permissions.issubset(owned):
                return fail("当前角色无权执行该操作", status=403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def is_admin(user=None) -> bool:
    user = user or get_current_user(required=False)
    return bool(user and normalize_role(getattr(user, "role", "user")) == "admin")


def is_researcher(user=None) -> bool:
    user = user or get_current_user(required=False)
    return bool(user and normalize_role(getattr(user, "role", "user")) == "researcher")


def is_researcher_or_admin(user=None) -> bool:
    user = user or get_current_user(required=False)
    return bool(user and normalize_role(getattr(user, "role", "user")) in {"researcher", "admin"})


def user_project_ids(user=None):
    """科研人员可访问的项目 ID：自己创建的项目 + 自己作为成员参与的项目。"""
    user = user or get_current_user(required=False)
    if not user:
        return []
    if is_admin(user):
        return None
    try:
        from database.models import ExperimentProject, ProjectMember
        owner_ids = [x[0] for x in ExperimentProject.query.with_entities(ExperimentProject.id).filter(ExperimentProject.owner_id == user.id).all()]
        member_ids = [x[0] for x in ProjectMember.query.with_entities(ProjectMember.project_id).filter(ProjectMember.user_id == user.id).all()]
        return sorted(set(owner_ids + member_ids))
    except Exception:
        return []


def dataset_scope_query(user=None):
    """
    EEGDataset 统一数据隔离规则：
    - 管理员：全部元信息；
    - 科研人员：自己上传的数据 + 自己项目下的数据；
    - 普通用户：只看自己上传的数据。
    """
    from database.models import EEGDataset
    user = user or get_current_user(required=False)
    query = EEGDataset.query
    if not user:
        return query.filter(False)
    if is_admin(user):
        return query
    if is_researcher(user):
        project_ids = user_project_ids(user) or []
        cond = EEGDataset.user_id == user.id
        if project_ids:
            cond = or_(cond, EEGDataset.project_id.in_(project_ids))
        return query.filter(cond)
    return query.filter(EEGDataset.user_id == user.id)


def scoped_query(model, owner_field: str = "user_id", user=None):
    user = user or get_current_user(required=False)
    query = model.query
    if not user:
        return query.filter(False)
    if is_admin(user):
        return query
    return query.filter(getattr(model, owner_field) == user.id)


def get_owned_dataset(dataset_id: int, user=None):
    user = user or get_current_user(required=True)
    if not user:
        return None
    return dataset_scope_query(user).filter_by(id=dataset_id).first()


def ensure_dataset_access(dataset_id: int, action_name: str = "数据集", user=None):
    from utils.response import fail
    dataset = get_owned_dataset(dataset_id, user=user)
    if not dataset:
        return None, fail(f"{action_name}不存在或无权访问", status=404)
    return dataset, None


def filter_dataset_ids_for_user(query, dataset_model, dataset_id_column, user=None):
    user = user or get_current_user(required=False)
    if not user:
        return query.filter(False)
    if is_admin(user):
        return query
    if is_researcher(user):
        project_ids = user_project_ids(user) or []
        cond = dataset_model.user_id == user.id
        if project_ids:
            cond = or_(cond, dataset_model.project_id.in_(project_ids))
        return query.filter(cond)
    return query.filter(dataset_model.user_id == user.id)
