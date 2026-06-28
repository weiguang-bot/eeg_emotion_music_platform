# -*- coding: utf-8 -*-
"""
migrate_project_role_cleanup.py

V6.0 兼容版项目关系清理脚本。

你现在报错的原因：
    V6.0 的 backend/app.py 使用 create_app() 工厂函数，
    不能再写 from app import app。

运行方式：
    cd backend
    python migrate_project_role_cleanup.py

这个脚本会清理：
    1. deleted / archived / 不存在项目的脏关联；
    2. 科研人员降级为普通用户后仍遗留的项目；
    3. 普通用户残留在 project_members 里的成员关系；
    4. EEG 数据中无效 project_id；
    5. 旧补丁误生成的重复科研管理菜单。

安全说明：
    不删除 EEG 原始文件；
    不删除 eeg_datasets 数据记录；
    不删除用户账号；
    不删除被试档案。
"""

import importlib
from datetime import datetime

from sqlalchemy import text

# ---------------------------------------------------------------------
# 兼容 app.py 两种写法：
# 旧版：app = Flask(__name__)
# 新版：def create_app(): return app
# ---------------------------------------------------------------------
_app_module = importlib.import_module("app")
if hasattr(_app_module, "app"):
    app = _app_module.app
elif hasattr(_app_module, "create_app"):
    app = _app_module.create_app()
else:
    raise RuntimeError("app.py 中既没有全局 app，也没有 create_app()，请检查 backend/app.py")

from extensions import db


def scalar(sql, **params):
    return db.session.execute(text(sql), params).scalar()


def exec_sql(sql, **params):
    db.session.execute(text(sql), params)


def fetchall(sql, **params):
    return db.session.execute(text(sql), params).fetchall()


def table_exists(table_name):
    return scalar("""
        SELECT COUNT(*)
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = :table_name
    """, table_name=table_name) > 0


def column_exists(table_name, column_name):
    return scalar("""
        SELECT COUNT(*)
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = :table_name
          AND COLUMN_NAME = :column_name
    """, table_name=table_name, column_name=column_name) > 0


def cleanup_project(project_id, mark_deleted=False):
    """清理某个项目的所有运行时关联。"""
    now = datetime.utcnow()

    if mark_deleted and table_exists("experiment_projects"):
        exec_sql("""
            UPDATE experiment_projects
            SET status='deleted'
            WHERE id=:project_id
        """, project_id=project_id)

    if table_exists("project_members"):
        exec_sql("DELETE FROM project_members WHERE project_id=:project_id", project_id=project_id)

    if table_exists("project_subjects"):
        exec_sql("DELETE FROM project_subjects WHERE project_id=:project_id", project_id=project_id)

    if table_exists("research_subjects") and column_exists("research_subjects", "project_id"):
        exec_sql("""
            UPDATE research_subjects
            SET project_id=NULL
            WHERE project_id=:project_id
        """, project_id=project_id)

    if table_exists("eeg_datasets") and column_exists("eeg_datasets", "project_id"):
        exec_sql("""
            UPDATE eeg_datasets
            SET project_id=NULL
            WHERE project_id=:project_id
        """, project_id=project_id)

    if table_exists("project_participations"):
        exec_sql("""
            UPDATE project_participations
            SET status='withdrawn',
                consent_status='revoked',
                withdrawn_at=:now
            WHERE project_id=:project_id
              AND status <> 'withdrawn'
        """, project_id=project_id, now=now)

    if table_exists("project_dataset_authorizations"):
        exec_sql("""
            UPDATE project_dataset_authorizations
            SET auth_status='revoked',
                revoked_at=:now
            WHERE project_id=:project_id
              AND auth_status <> 'revoked'
        """, project_id=project_id, now=now)

    if table_exists("project_feedbacks"):
        exec_sql("""
            DELETE FROM project_feedbacks
            WHERE project_id=:project_id
        """, project_id=project_id)


def cleanup_deleted_or_archived_projects():
    if not table_exists("experiment_projects"):
        return

    project_ids = [r[0] for r in fetchall("""
        SELECT id
        FROM experiment_projects
        WHERE status IN ('deleted', 'archived')
    """)]

    for project_id in project_ids:
        print(f"[CLEAN] 清理 deleted/archived 项目关联：project_id={project_id}")
        cleanup_project(project_id, mark_deleted=False)


def cleanup_user_owned_projects():
    """普通用户不应继续拥有科研项目。"""
    if not table_exists("users") or not table_exists("experiment_projects"):
        return

    if not column_exists("experiment_projects", "owner_id"):
        return

    project_ids = [r[0] for r in fetchall("""
        SELECT p.id
        FROM experiment_projects p
        JOIN users u ON p.owner_id = u.id
        WHERE u.role = 'user'
          AND (p.status IS NULL OR p.status NOT IN ('deleted', 'archived'))
    """)]

    for project_id in project_ids:
        print(f"[CLEAN] 普通用户遗留项目置为 deleted 并清理：project_id={project_id}")
        cleanup_project(project_id, mark_deleted=True)


def cleanup_normal_user_project_members():
    """普通用户不应残留在 project_members 中。"""
    if not table_exists("project_members") or not table_exists("users"):
        return

    print("[CLEAN] 删除普通用户在 project_members 中的残留记录")
    exec_sql("""
        DELETE pm
        FROM project_members pm
        JOIN users u ON pm.user_id = u.id
        WHERE u.role = 'user'
    """)


def cleanup_orphan_relations():
    """清理项目不存在或项目已删除导致的孤儿关系。"""
    if table_exists("project_subjects") and table_exists("experiment_projects"):
        print("[CLEAN] 清理无效 project_subjects")
        exec_sql("""
            DELETE ps
            FROM project_subjects ps
            LEFT JOIN experiment_projects p ON ps.project_id = p.id
            WHERE p.id IS NULL
               OR p.status IN ('deleted', 'archived')
        """)

    if table_exists("project_members") and table_exists("experiment_projects"):
        print("[CLEAN] 清理无效 project_members")
        exec_sql("""
            DELETE pm
            FROM project_members pm
            LEFT JOIN experiment_projects p ON pm.project_id = p.id
            WHERE p.id IS NULL
               OR p.status IN ('deleted', 'archived')
        """)

    if table_exists("project_participations") and table_exists("experiment_projects"):
        now = datetime.utcnow()
        print("[CLEAN] 撤回无效 project_participations")
        exec_sql("""
            UPDATE project_participations pp
            LEFT JOIN experiment_projects p ON pp.project_id = p.id
            SET pp.status='withdrawn',
                pp.consent_status='revoked',
                pp.withdrawn_at=:now
            WHERE p.id IS NULL
               OR p.status IN ('deleted', 'archived')
        """, now=now)

    if table_exists("project_dataset_authorizations") and table_exists("experiment_projects"):
        now = datetime.utcnow()
        print("[CLEAN] 撤回无效 project_dataset_authorizations")
        exec_sql("""
            UPDATE project_dataset_authorizations a
            LEFT JOIN experiment_projects p ON a.project_id = p.id
            SET a.auth_status='revoked',
                a.revoked_at=:now
            WHERE p.id IS NULL
               OR p.status IN ('deleted', 'archived')
        """, now=now)

    if table_exists("eeg_datasets") and table_exists("experiment_projects") and column_exists("eeg_datasets", "project_id"):
        print("[CLEAN] 解除 EEG 数据无效 project_id")
        exec_sql("""
            UPDATE eeg_datasets d
            LEFT JOIN experiment_projects p ON d.project_id = p.id
            SET d.project_id=NULL
            WHERE d.project_id IS NOT NULL
              AND (p.id IS NULL OR p.status IN ('deleted', 'archived'))
        """)


def cleanup_duplicate_research_menus():
    """
    清理旧补丁误生成的重复“科研管理”。

    当前 V6.0 规范菜单键应使用：
        group_research
        research_participation

    旧补丁可能误生成：
        research_root
        participation_review
        participation_root
        my_projects
    """
    if not table_exists("sys_menus"):
        return

    print("[CLEAN] 清理旧版重复科研管理菜单")

    old_keys = [
        "research_root",
        "participation_review",
        "participation_root",
        "my_projects",
    ]

    if table_exists("sys_role_menus"):
        exec_sql("""
            DELETE rm
            FROM sys_role_menus rm
            JOIN sys_menus m ON rm.menu_id = m.id
            WHERE m.menu_key IN :keys
        """, keys=tuple(old_keys))

    exec_sql("""
        DELETE FROM sys_menus
        WHERE menu_key IN :keys
    """, keys=tuple(old_keys))

    # 如果标题同名“科研管理”仍有多个，只保留 group_research。
    if column_exists("sys_menus", "title") and column_exists("sys_menus", "menu_key"):
        if table_exists("sys_role_menus"):
            exec_sql("""
                DELETE rm
                FROM sys_role_menus rm
                JOIN sys_menus m ON rm.menu_id = m.id
                WHERE m.title='科研管理'
                  AND m.menu_key <> 'group_research'
            """)
        exec_sql("""
            DELETE FROM sys_menus
            WHERE title='科研管理'
              AND menu_key <> 'group_research'
        """)


def try_run_new_v6_migration():
    """
    如果项目里存在 migrate_v6_project_fix.py，则一并调用。
    这样可以保证参与表、菜单修复逻辑也被执行。
    """
    try:
        module = importlib.import_module("migrate_v6_project_fix")
        if hasattr(module, "migrate"):
            print("[RUN] 调用 migrate_v6_project_fix.migrate()")
            module.migrate()
            return True
    except Exception as exc:
        print(f"[WARN] 调用 migrate_v6_project_fix 失败，继续执行本脚本内置清理：{exc}")
    return False


def migrate():
    print("=" * 80)
    print("migrate_project_role_cleanup.py V6.0 兼容版开始执行")
    print("=" * 80)

    # 先尝试执行最新总迁移；失败也不影响下面的内置清理。
    try_run_new_v6_migration()

    cleanup_deleted_or_archived_projects()
    cleanup_user_owned_projects()
    cleanup_normal_user_project_members()
    cleanup_orphan_relations()
    cleanup_duplicate_research_menus()

    db.session.commit()

    print("=" * 80)
    print("[DONE] migrate_project_role_cleanup.py 执行完成")
    print("=" * 80)


if __name__ == "__main__":
    with app.app_context():
        migrate()
