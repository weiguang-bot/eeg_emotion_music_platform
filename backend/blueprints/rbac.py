"""
rbac.py

动态菜单与角色菜单权限管理接口。

本模块只管理“前端菜单权限”：
- 角色管理：通过树形菜单勾选某个角色可访问的菜单；
- 菜单管理：维护菜单名称、路由、图标、排序和可访问角色；
- 当前登录用户：按角色动态返回可访问菜单树。

接口权限仍由 utils.security.ROLE_PERMISSIONS + permission_required 固定兜底。
"""
from flask import Blueprint, request

from extensions import db
from database.models import SysMenu
from services.menu_service import (
    all_menus_flat,
    all_menus_tree,
    create_or_update_menu,
    initialize_dynamic_menus,
    menu_to_dict,
    menus_for_role,
    role_menu_ids,
    roles_with_menu_summary,
    update_menu_roles,
    update_role_menu_ids,
)
from utils.response import ok, fail
from utils.security import (
    ROLE_LABELS,
    ROLE_PERMISSIONS,
    current_user,
    login_required,
    normalize_role,
    permission_required,
    role_label,
)

bp = Blueprint('rbac', __name__, url_prefix='/api/rbac')


def _request_json():
    return request.get_json(force=True, silent=True) or {}


@bp.get('/roles')
@login_required
@permission_required('role:manage')
def roles():
    """管理员查看角色说明、菜单树和当前勾选的菜单。"""
    initialize_dynamic_menus(commit=True)
    rows = roles_with_menu_summary()
    for row in rows:
        role = normalize_role(row.get('role_key') or row.get('role'))
        row['permissions'] = sorted(ROLE_PERMISSIONS.get(role, set()))
    return ok(rows)


@bp.get('/roles/<role_key>')
@login_required
@permission_required('role:manage')
def role_detail(role_key):
    """查看单个角色的菜单配置。"""
    initialize_dynamic_menus(commit=True)
    role_key = normalize_role(role_key)
    rows = roles_with_menu_summary()
    for row in rows:
        if normalize_role(row.get('role_key') or row.get('role')) == role_key:
            row['permissions'] = sorted(ROLE_PERMISSIONS.get(role_key, set()))
            return ok(row)
    return fail('角色不存在', status=404)


@bp.put('/roles/<role_key>/menus')
@login_required
@permission_required('role:manage')
def update_role_menus(role_key):
    """更新某个角色可访问的菜单。"""
    initialize_dynamic_menus(commit=True)
    role_key = normalize_role(role_key)
    data = _request_json()
    menu_ids = data.get('menu_ids') or data.get('checked_menu_ids') or []
    update_role_menu_ids(role_key, menu_ids)
    return ok({
        'role_key': role_key,
        'role_label': role_label(role_key),
        'checked_menu_ids': role_menu_ids(role_key),
        'menus': menus_for_role(role_key),
    }, '角色菜单权限已更新')


@bp.get('/menus')
@login_required
@permission_required('menu:manage')
def menus():
    """管理员查看全部菜单树。"""
    initialize_dynamic_menus(commit=True)
    tree = all_menus_tree(include_disabled=True)
    return ok({
        'tree': tree,
        'items': all_menus_flat(include_disabled=True),
        'roles': [{'role': key, 'label': label} for key, label in ROLE_LABELS.items()],
    })


@bp.post('/menus')
@login_required
@permission_required('menu:manage')
def create_menu():
    """新增菜单。"""
    initialize_dynamic_menus(commit=True)
    try:
        row = create_or_update_menu(_request_json())
        db.session.commit()
        return ok(menu_to_dict(row), '菜单创建成功')
    except ValueError as exc:
        db.session.rollback()
        return fail(str(exc), status=400)
    except Exception as exc:
        db.session.rollback()
        return fail(f'菜单创建失败：{exc}', status=500)


@bp.put('/menus/<int:menu_id>')
@login_required
@permission_required('menu:manage')
def update_menu(menu_id):
    """编辑菜单基础信息和可访问角色。"""
    initialize_dynamic_menus(commit=True)
    try:
        row = create_or_update_menu(_request_json(), menu_id=menu_id)
        db.session.commit()
        return ok(menu_to_dict(row), '菜单已更新')
    except ValueError as exc:
        db.session.rollback()
        return fail(str(exc), status=400)
    except Exception as exc:
        db.session.rollback()
        return fail(f'菜单更新失败：{exc}', status=500)


@bp.delete('/menus/<int:menu_id>')
@login_required
@permission_required('menu:manage')
def delete_menu(menu_id):
    """停用菜单。已有业务路由不删除，只把菜单隐藏/停用，后续可重新启用。"""
    initialize_dynamic_menus(commit=True)
    row = SysMenu.query.get(menu_id)
    if not row:
        return fail('菜单不存在', status=404)
    row.status = 'disabled'
    row.visible = False
    db.session.commit()
    return ok({'id': menu_id}, '菜单已停用')


@bp.put('/menus/<int:menu_id>/roles')
@login_required
@permission_required('menu:manage')
def update_menu_role_scope(menu_id):
    """给某个菜单设置可访问角色。"""
    initialize_dynamic_menus(commit=True)
    row = SysMenu.query.get(menu_id)
    if not row:
        return fail('菜单不存在', status=404)
    data = _request_json()
    update_menu_roles(menu_id, data.get('roles') or [])
    return ok(menu_to_dict(row), '菜单可访问角色已更新')


@bp.get('/my-menus')
@login_required
def my_menus():
    """
    当前登录用户左侧菜单。

    该接口只返回当前角色拥有、启用且可见的菜单；
    菜单管理页查看全部菜单请使用 /api/rbac/menus。
    """
    initialize_dynamic_menus(commit=True)
    role = normalize_role(getattr(current_user(), 'role', 'user'))
    return ok({
        'role': role,
        'role_label': role_label(role),
        'menus': menus_for_role(role),
    })


@bp.get('/matrix')
@login_required
@permission_required('role:manage')
def matrix():
    """兼容旧版接口：返回角色、接口权限和动态菜单树。"""
    initialize_dynamic_menus(commit=True)
    return ok({
        'roles': ROLE_LABELS,
        'role_permissions': {k: sorted(v) for k, v in ROLE_PERMISSIONS.items()},
        'menus': all_menus_tree(include_disabled=True),
        'role_matrix': roles_with_menu_summary(),
    })
