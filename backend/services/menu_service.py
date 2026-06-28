# -*- coding: utf-8 -*-
"""
menu_service.py

数据库动态菜单服务。

设计边界：
1. 数据库菜单只负责控制前端左侧菜单显示；
2. Vue 路由组件仍写在 frontend/src/router/index.js 中，避免动态组件加载把系统搞复杂；
3. 后端接口权限仍由 utils.security.ROLE_PERMISSIONS + permission_required 控制安全；
4. 角色管理页修改的是 sys_role_menus，重新登录后菜单立即按数据库配置显示。
"""
from typing import Iterable, List, Dict, Any

from extensions import db
from database.models import SysRole, SysMenu, SysRoleMenu


ROLE_SEEDS = [
    {
        'role_key': 'user',
        'role_name': '普通用户',
        'description': '面向个体使用者：上传自己的脑电数据，完成数据查看、质控、情绪识别、音乐推荐、干预记录和个人报告。',
    },
    {
        'role_key': 'researcher',
        'role_name': '科研人员',
        'description': '面向科研实验人员：在个人业务基础上管理实验项目、被试、项目数据，并支持批量质量评价、批量情绪识别和科研报告查看。',
    },
    {
        'role_key': 'admin',
        'role_name': '管理员',
        'description': '面向系统维护者：管理用户、角色、菜单、操作日志、曲库和全局元信息，不默认进入普通用户个人业务闭环。',
    },
]


# 菜单种子。parent_key 为空代表一级菜单。
# 这里按用户最新要求重新分组：质量检测从“我的数据”中独立为“数据质控”，情绪识别独立为“情绪分析”。
MENU_SEEDS = [
    {'menu_key': 'home', 'title': '系统首页', 'path': '/home', 'icon': 'el-icon-s-home', 'parent_key': None, 'sort_order': 10},

    {'menu_key': 'group_data', 'title': '我的数据', 'path': '', 'icon': 'el-icon-data-line', 'parent_key': None, 'sort_order': 20},
    {'menu_key': 'data_upload', 'title': '数据上传', 'path': '/data/upload', 'icon': 'el-icon-upload', 'parent_key': 'group_data', 'sort_order': 21},
    {'menu_key': 'my_data', 'title': '我的数据', 'path': '/data/my', 'icon': 'el-icon-folder', 'parent_key': 'group_data', 'sort_order': 22},
    {'menu_key': 'data_list', 'title': '数据列表', 'path': '/data/list', 'icon': 'el-icon-folder-opened', 'parent_key': 'group_data', 'sort_order': 23},
    {'menu_key': 'eeg_visual', 'title': '脑电可视化', 'path': '/data/visual', 'icon': 'el-icon-data-analysis', 'parent_key': 'group_data', 'sort_order': 24},

    {'menu_key': 'group_quality', 'title': '数据质控', 'path': '', 'icon': 'el-icon-finished', 'parent_key': None, 'sort_order': 30},
    {'menu_key': 'quality', 'title': '质量检测', 'path': '/data/quality', 'icon': 'el-icon-finished', 'parent_key': 'group_quality', 'sort_order': 31},
    {'menu_key': 'batch_quality', 'title': '批量质量评价', 'path': '/data/batch-quality', 'icon': 'el-icon-s-operation', 'parent_key': 'group_quality', 'sort_order': 32},

    {'menu_key': 'group_emotion', 'title': '情绪分析', 'path': '', 'icon': 'el-icon-cpu', 'parent_key': None, 'sort_order': 40},
    {'menu_key': 'emotion', 'title': '情绪识别', 'path': '/emotion/infer', 'icon': 'el-icon-cpu', 'parent_key': 'group_emotion', 'sort_order': 41},
    {'menu_key': 'batch_emotion', 'title': '批量情绪识别', 'path': '/emotion/batch', 'icon': 'el-icon-s-operation', 'parent_key': 'group_emotion', 'sort_order': 42},

    {'menu_key': 'group_music', 'title': '音乐干预', 'path': '', 'icon': 'el-icon-headset', 'parent_key': None, 'sort_order': 50},
    {'menu_key': 'music_recommend', 'title': '音乐推荐', 'path': '/music/recommend', 'icon': 'el-icon-headset', 'parent_key': 'group_music', 'sort_order': 51},
    {'menu_key': 'music_discovery', 'title': '音乐库查看', 'path': '/music/discovery', 'icon': 'el-icon-service', 'parent_key': 'group_music', 'sort_order': 52},
    {'menu_key': 'music_upload', 'title': '歌曲上传与分析', 'path': '/music/upload', 'icon': 'el-icon-upload2', 'parent_key': 'group_music', 'sort_order': 53},
    {'menu_key': 'music_manage', 'title': '音乐库管理', 'path': '/admin/music', 'icon': 'el-icon-headset', 'parent_key': 'group_music', 'sort_order': 54},

    {'menu_key': 'group_record', 'title': '个人记录', 'path': '', 'icon': 'el-icon-document', 'parent_key': None, 'sort_order': 60},
    {'menu_key': 'interventions', 'title': '干预记录', 'path': '/interventions', 'icon': 'el-icon-notebook-2', 'parent_key': 'group_record', 'sort_order': 61},
    {'menu_key': 'my_subject', 'title': '我的被试档案', 'path': '/subject/self', 'icon': 'el-icon-user', 'parent_key': 'group_record', 'sort_order': 62},
    {'menu_key': 'my_reports', 'title': '我的报告', 'path': '/report/my', 'icon': 'el-icon-document', 'parent_key': 'group_record', 'sort_order': 63},


    {'menu_key': 'group_participation', 'title': '项目参与', 'path': '', 'icon': 'el-icon-connection', 'parent_key': None, 'sort_order': 65},
    {'menu_key': 'user_projects', 'title': '我的项目', 'path': '/participation/my-projects', 'icon': 'el-icon-s-cooperation', 'parent_key': 'group_participation', 'sort_order': 66},

    {'menu_key': 'group_research', 'title': '科研管理', 'path': '', 'icon': 'el-icon-office-building', 'parent_key': None, 'sort_order': 70},
    {'menu_key': 'research_reports', 'title': '科研报告', 'path': '/research/reports', 'icon': 'el-icon-document-copy', 'parent_key': 'group_research', 'sort_order': 71},
    {'menu_key': 'projects', 'title': '实验项目', 'path': '/research/projects', 'icon': 'el-icon-office-building', 'parent_key': 'group_research', 'sort_order': 72},
    {'menu_key': 'subjects', 'title': '被试管理', 'path': '/research/subjects', 'icon': 'el-icon-user', 'parent_key': 'group_research', 'sort_order': 73},
    {'menu_key': 'research_participation', 'title': '项目参与审核', 'path': '/participation/research-manage', 'icon': 'el-icon-user-solid', 'parent_key': 'group_research', 'sort_order': 74},

    {'menu_key': 'group_admin', 'title': '系统管理', 'path': '', 'icon': 'el-icon-setting', 'parent_key': None, 'sort_order': 80},
    {'menu_key': 'user_manage', 'title': '用户管理', 'path': '/admin/users', 'icon': 'el-icon-user-solid', 'parent_key': 'group_admin', 'sort_order': 81},
    {'menu_key': 'role_manage', 'title': '角色管理', 'path': '/admin/roles', 'icon': 'el-icon-s-check', 'parent_key': 'group_admin', 'sort_order': 82},
    {'menu_key': 'menu_manage', 'title': '菜单管理', 'path': '/admin/menus', 'icon': 'el-icon-menu', 'parent_key': 'group_admin', 'sort_order': 83},
    {'menu_key': 'operation_logs', 'title': '操作日志', 'path': '/admin/logs', 'icon': 'el-icon-document-checked', 'parent_key': 'group_admin', 'sort_order': 84},
]


DEFAULT_ROLE_MENU_KEYS = {
    'user': {
        'home',
        'group_data', 'data_upload', 'my_data', 'data_list', 'eeg_visual',
        'group_quality', 'quality',
        'group_emotion', 'emotion',
        'group_music', 'music_recommend', 'music_discovery',
        'group_record', 'interventions', 'my_subject', 'my_reports',
        'group_participation', 'user_projects',
    },
    'researcher': {
        'home',
        'group_data', 'data_upload', 'my_data', 'data_list', 'eeg_visual',
        'group_quality', 'quality', 'batch_quality',
        'group_emotion', 'emotion', 'batch_emotion',
        'group_music', 'music_recommend', 'music_discovery', 'music_upload',
        'group_record', 'interventions', 'my_subject', 'my_reports',
        'group_research', 'research_reports', 'projects', 'subjects', 'research_participation',
    },
    'admin': {
        'home',
        'group_data', 'data_list',
        'group_music', 'music_manage',
        'group_record', 'interventions',
        'group_research', 'research_reports', 'projects', 'subjects', 'research_participation',
        'group_admin', 'user_manage', 'role_manage', 'menu_manage', 'operation_logs',
    },
}


def _role_label_map() -> Dict[str, str]:
    return {item['role_key']: item['role_name'] for item in ROLE_SEEDS}


def purge_legacy_duplicate_menus() -> None:
    """清理前几版补丁遗留的重复菜单。

    重点处理用户反馈的“多出来一个科研管理”：旧补丁曾写入 research_root、
    participation_review、participation_root、my_projects 等菜单键，和当前 V6 的
    group_research / research_participation / group_participation / user_projects 重复。
    """
    legacy_keys = {
        'research_root',
        'participation_review',
        'participation_root',
        'my_projects',
    }

    legacy_rows = SysMenu.query.filter(SysMenu.menu_key.in_(list(legacy_keys))).all()
    legacy_ids = [row.id for row in legacy_rows]

    # 如果库里存在标题为“科研管理”的重复目录，只保留当前规范键 group_research。
    duplicate_research_roots = SysMenu.query.filter(
        SysMenu.title == '科研管理',
        SysMenu.menu_key != 'group_research'
    ).all()
    for row in duplicate_research_roots:
        if row.id not in legacy_ids:
            legacy_ids.append(row.id)

    if not legacy_ids:
        return

    SysRoleMenu.query.filter(SysRoleMenu.menu_id.in_(legacy_ids)).delete(synchronize_session=False)
    SysMenu.query.filter(SysMenu.id.in_(legacy_ids)).delete(synchronize_session=False)
    db.session.flush()



def initialize_dynamic_menus(commit: bool = True, reset_role_menus: bool = False, reset_menu_status: bool = False) -> None:
    """
    初始化默认角色、菜单和角色菜单关系。

    参数：
        commit: 是否提交事务。
        reset_role_menus: 是否强制重建默认角色-菜单关系。
            - False：保留管理员在页面上的人工配置；
            - True：清空 sys_role_menus 后按 DEFAULT_ROLE_MENU_KEYS 重建。
        reset_menu_status: 是否把种子菜单恢复为 active/visible=True。
            - False：保留管理员停用菜单的状态；
            - True：迁移时恢复默认启用状态，避免旧数据库里菜单被误停用后看不到。

    说明：
        普通接口调用时不要重置角色菜单；
        migrate_dynamic_menus.py 会使用 reset_role_menus=True，确保旧库中的错误菜单关系被刷新。
    """
    purge_legacy_duplicate_menus()

    for seed in ROLE_SEEDS:
        role = SysRole.query.filter_by(role_key=seed['role_key']).first()
        if not role:
            role = SysRole(**seed)
            db.session.add(role)
        else:
            role.role_name = seed['role_name']
            role.description = seed['description']
            role.status = role.status or 'active'

    db.session.flush()

    by_key = {}
    for seed in MENU_SEEDS:
        menu = SysMenu.query.filter_by(menu_key=seed['menu_key']).first()
        if not menu:
            menu = SysMenu(
                menu_key=seed['menu_key'],
                title=seed['title'],
                path=seed.get('path') or '',
                icon=seed.get('icon') or '',
                sort_order=seed.get('sort_order') or 0,
                visible=True,
                status='active',
            )
            db.session.add(menu)
            db.session.flush()
        else:
            # 保留管理员后续修改的可见性和状态，只同步基础路由/标题，避免旧种子名称不一致。
            menu.title = seed['title']
            menu.path = seed.get('path') or ''
            menu.icon = seed.get('icon') or ''
            menu.sort_order = seed.get('sort_order') or 0
            if reset_menu_status:
                menu.visible = True
                menu.status = 'active'
            else:
                menu.status = menu.status or 'active'
        by_key[seed['menu_key']] = menu

    db.session.flush()

    for seed in MENU_SEEDS:
        parent_key = seed.get('parent_key')
        menu = by_key.get(seed['menu_key'])
        if menu:
            menu.parent_id = by_key[parent_key].id if parent_key and parent_key in by_key else None

    db.session.flush()

    # 默认不覆盖页面上的人工调整；迁移脚本可通过 reset_role_menus=True 强制刷新默认矩阵。
    if reset_role_menus:
        SysRoleMenu.query.delete()
        db.session.flush()

    for role_key, menu_keys in DEFAULT_ROLE_MENU_KEYS.items():
        existed = SysRoleMenu.query.filter_by(role_key=role_key).first()
        if existed:
            continue

        for menu_key in menu_keys:
            menu = by_key.get(menu_key)
            if menu:
                db.session.add(SysRoleMenu(role_key=role_key, menu_id=menu.id))

    if commit:
        db.session.commit()


def menu_to_dict(menu: SysMenu, roles: Iterable[str] = None, children: List[dict] = None) -> dict:
    role_keys = list(roles or [])
    label_map = _role_label_map()
    return {
        'id': menu.id,
        'menu_key': menu.menu_key,
        'key': menu.menu_key,  # 兼容旧前端字段
        'title': menu.title,
        'path': menu.path or '',
        'icon': menu.icon or '',
        'parent_id': menu.parent_id,
        'sort_order': menu.sort_order or 0,
        'visible': bool(menu.visible),
        'status': menu.status or 'active',
        'description': menu.description or '',
        'roles': role_keys,
        'role_labels': [label_map.get(item, item) for item in role_keys],
        'children': children or [],
    }


def _roles_for_menu_ids(menu_ids: Iterable[int]) -> Dict[int, List[str]]:
    ids = list(menu_ids or [])
    if not ids:
        return {}
    rows = SysRoleMenu.query.filter(SysRoleMenu.menu_id.in_(ids)).all()
    result: Dict[int, List[str]] = {mid: [] for mid in ids}
    for row in rows:
        result.setdefault(row.menu_id, []).append(row.role_key)
    for mid in result:
        result[mid] = sorted(set(result[mid]))
    return result


def build_menu_tree(rows: List[SysMenu], include_roles: bool = True, prune_empty: bool = False) -> List[dict]:
    """
    把菜单列表组装成树形结构。

    参数：
        rows: SysMenu 列表。
        include_roles: 是否返回每个菜单的可访问角色，菜单管理页需要 True。
        prune_empty: 是否清理空目录，当前登录用户左侧菜单需要 True。

    说明：
        - 菜单管理页需要看到全部菜单，所以不能清理空目录；
        - 普通用户/科研人员/管理员的左侧菜单只显示有权限菜单，空目录必须清理。
    """
    rows = sorted(rows, key=lambda item: (item.sort_order or 0, item.id or 0))
    roles_map = _roles_for_menu_ids([item.id for item in rows]) if include_roles else {}
    node_map: Dict[int, dict] = {}
    roots: List[dict] = []

    for row in rows:
        node_map[row.id] = menu_to_dict(row, roles=roles_map.get(row.id, []), children=[])

    for row in rows:
        node = node_map[row.id]
        if row.parent_id and row.parent_id in node_map:
            node_map[row.parent_id]['children'].append(node)
        else:
            roots.append(node)

    def sort_and_clean(nodes: List[dict]) -> List[dict]:
        cleaned = []
        for node in sorted(nodes, key=lambda item: (item.get('sort_order') or 0, item.get('id') or 0)):
            node['children'] = sort_and_clean(node.get('children') or [])

            if not prune_empty:
                cleaned.append(node)
                continue

            has_path = bool(node.get('path'))
            has_children = bool(node.get('children'))
            if has_path or has_children:
                cleaned.append(node)

        return cleaned

    return sort_and_clean(roots)


def flatten_tree(nodes: List[dict]) -> List[dict]:
    result = []
    for node in nodes:
        copy = dict(node)
        children = copy.pop('children', [])
        result.append(copy)
        result.extend(flatten_tree(children))
    return result


def all_menus_tree(include_disabled: bool = True) -> List[dict]:
    q = SysMenu.query
    if not include_disabled:
        q = q.filter(SysMenu.status == 'active', SysMenu.visible == True)  # noqa: E712
    rows = q.order_by(SysMenu.sort_order.asc(), SysMenu.id.asc()).all()
    return build_menu_tree(rows, include_roles=True, prune_empty=False)


def all_menus_flat(include_disabled: bool = True) -> List[dict]:
    return flatten_tree(all_menus_tree(include_disabled=include_disabled))


def role_menu_ids(role_key: str) -> List[int]:
    return [row.menu_id for row in SysRoleMenu.query.filter_by(role_key=role_key).all()]


def role_menu_keys(role_key: str) -> List[str]:
    ids = role_menu_ids(role_key)
    if not ids:
        return []
    rows = SysMenu.query.filter(SysMenu.id.in_(ids)).all()
    return sorted([row.menu_key for row in rows])


def menus_for_role(role_key: str) -> List[dict]:
    """
    登录用户左侧菜单树。

    这里只返回当前角色真正可见的菜单：
    1. 当前角色在 sys_role_menus 中拥有的菜单；
    2. 菜单本身 status=active 且 visible=True；
    3. 如果子菜单可见，会自动补齐父级目录；
    4. 空目录会被清理，避免普通用户/科研人员看到无权限入口。
    """
    role_key = (role_key or 'user').strip().lower()
    ids = role_menu_ids(role_key)
    if not ids:
        return []

    rows = SysMenu.query.filter(
        SysMenu.id.in_(ids),
        SysMenu.status == 'active',
        SysMenu.visible == True  # noqa: E712
    ).order_by(SysMenu.sort_order.asc(), SysMenu.id.asc()).all()

    menu_map = {row.id: row for row in rows}
    parent_ids = {row.parent_id for row in rows if row.parent_id}

    # 子菜单有权限但父目录未勾选时，自动补齐父目录。
    # 注意：父目录只作为容器显示，不代表额外接口权限。
    while parent_ids:
        missing_parent_ids = [pid for pid in parent_ids if pid not in menu_map]
        if not missing_parent_ids:
            break

        parents = SysMenu.query.filter(
            SysMenu.id.in_(missing_parent_ids),
            SysMenu.status == 'active',
            SysMenu.visible == True  # noqa: E712
        ).all()

        parent_ids = set()
        for parent in parents:
            menu_map[parent.id] = parent
            if parent.parent_id:
                parent_ids.add(parent.parent_id)

    rows = list(menu_map.values())
    return build_menu_tree(rows, include_roles=False, prune_empty=True)


def roles_with_menu_summary() -> List[dict]:
    tree = all_menus_tree(include_disabled=True)
    flat = flatten_tree(tree)
    role_rows = SysRole.query.order_by(SysRole.id.asc()).all()
    result = []
    for role in role_rows:
        checked_ids = role_menu_ids(role.role_key)
        checked_set = set(checked_ids)
        checked_menus = [item for item in flat if item['id'] in checked_set]
        result.append({
            'role': role.role_key,
            'role_key': role.role_key,
            'label': role.role_name,
            'role_name': role.role_name,
            'description': role.description or '',
            'status': role.status or 'active',
            'checked_menu_ids': checked_ids,
            'checked_menu_keys': [item['menu_key'] for item in checked_menus],
            'menus': checked_menus,
            'menu_tree': tree,
        })
    return result


def update_role_menu_ids(role_key: str, menu_ids: Iterable[int]) -> None:
    menu_ids = sorted({int(item) for item in (menu_ids or []) if str(item).isdigit()})
    SysRoleMenu.query.filter_by(role_key=role_key).delete()
    valid_ids = [row.id for row in SysMenu.query.filter(SysMenu.id.in_(menu_ids)).all()] if menu_ids else []
    for menu_id in valid_ids:
        db.session.add(SysRoleMenu(role_key=role_key, menu_id=menu_id))
    db.session.commit()


def update_menu_roles(menu_id: int, roles: Iterable[str]) -> None:
    roles = sorted({str(item).strip() for item in (roles or []) if str(item).strip()})
    valid_roles = {item.role_key for item in SysRole.query.filter(SysRole.role_key.in_(roles)).all()} if roles else set()
    SysRoleMenu.query.filter_by(menu_id=int(menu_id)).delete()
    for role_key in valid_roles:
        db.session.add(SysRoleMenu(role_key=role_key, menu_id=int(menu_id)))
    db.session.commit()


def create_or_update_menu(data: Dict[str, Any], menu_id: int = None) -> SysMenu:
    menu = SysMenu.query.get(menu_id) if menu_id else None
    if not menu:
        menu_key = (data.get('menu_key') or '').strip()
        if not menu_key:
            raise ValueError('菜单标识不能为空')
        if SysMenu.query.filter_by(menu_key=menu_key).first():
            raise ValueError('菜单标识已存在')
        menu = SysMenu(menu_key=menu_key)
        db.session.add(menu)

    for field in ['title', 'path', 'icon', 'description']:
        if field in data:
            setattr(menu, field, (data.get(field) or '').strip())

    if 'parent_id' in data:
        value = data.get('parent_id')
        menu.parent_id = int(value) if str(value or '').isdigit() else None
    if 'sort_order' in data:
        value = data.get('sort_order')
        menu.sort_order = int(value) if str(value or '').strip().isdigit() else 0
    if 'visible' in data:
        menu.visible = bool(data.get('visible'))
    if 'status' in data:
        menu.status = data.get('status') or 'active'

    if not menu.title:
        raise ValueError('菜单名称不能为空')

    db.session.flush()
    if 'roles' in data:
        update_menu_roles(menu.id, data.get('roles') or [])
    else:
        db.session.commit()
    return menu
