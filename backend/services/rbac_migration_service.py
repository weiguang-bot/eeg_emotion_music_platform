"""
services/rbac_migration_service.py

RBAC 权限矩阵版本的轻量数据库结构补齐服务。

为什么需要这个文件：
1. db.create_all() 只能创建不存在的新表，不能给已有旧表自动补字段；
2. 你的旧库里已经有 eeg_datasets 等表，所以新增 project_id / subject_id 字段如果不迁移，
   SQLAlchemy 查询 EEGDataset 时就会报 Unknown column；
3. 这里在后端启动时做一次“只新增、不删除、不改旧字段”的补齐，避免每次换版本都手动执行 SQL。
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from extensions import db


# 只做兼容性新增，不删除、不重命名、不清空数据。
TABLE_COLUMNS = {
    'users': [
        ('role', "VARCHAR(32) DEFAULT 'user'"),
    ],
    'eeg_datasets': [
        ('project_id', 'INT NULL'),
        ('subject_id', 'INT NULL'),
    ],
    'music_tracks': [
        ('user_id', 'INT NULL'),
        ('visibility', "VARCHAR(32) DEFAULT 'private'"),
    ],
    'music_recommendations': [
        ('user_id', 'INT NULL'),
    ],
    'music_feedbacks': [
        ('user_id', 'INT NULL'),
    ],
    'reports': [
        ('user_id', 'INT NULL'),
    ],
    'experiment_projects': [
        ('name', 'VARCHAR(128) NULL'),
        ('code', 'VARCHAR(64) NULL'),
        ('description', 'TEXT NULL'),
        ('owner_id', 'INT NULL'),
        ('status', "VARCHAR(32) DEFAULT 'active'"),
        ('start_date', 'VARCHAR(32) NULL'),
        ('end_date', 'VARCHAR(32) NULL'),
        ('created_at', 'DATETIME NULL'),
        ('updated_at', 'DATETIME NULL'),
    ],
    'project_members': [
        ('project_id', 'INT NULL'),
        ('user_id', 'INT NULL'),
        ('member_role', "VARCHAR(32) DEFAULT 'member'"),
        ('created_at', 'DATETIME NULL'),
    ],
    'research_subjects': [
        ('user_id', 'INT NULL'),
        ('project_id', 'INT NULL'),
        ('subject_code', 'VARCHAR(64) NULL'),
        ('name', 'VARCHAR(64) NULL'),
        ('gender', 'VARCHAR(16) NULL'),
        ('age', 'INT NULL'),
        ('notes', 'TEXT NULL'),
        ('created_by', 'INT NULL'),
        ('created_at', 'DATETIME NULL'),
        ('updated_at', 'DATETIME NULL'),
        ('status', "VARCHAR(32) DEFAULT 'active'"),
    ],
    'project_subjects': [
        ('project_id', 'INT NULL'),
        ('subject_id', 'INT NULL'),
        ('project_subject_code', 'VARCHAR(64) NULL'),
        ('group_name', 'VARCHAR(64) NULL'),
        ('enrollment_status', "VARCHAR(32) DEFAULT 'enrolled'"),
        ('notes', 'TEXT NULL'),
        ('created_at', 'DATETIME NULL'),
        ('updated_at', 'DATETIME NULL'),
    ],
    'sys_roles': [
        ('role_key', 'VARCHAR(32) NULL'),
        ('role_name', 'VARCHAR(64) NULL'),
        ('description', 'TEXT NULL'),
        ('status', "VARCHAR(32) DEFAULT 'active'"),
        ('created_at', 'DATETIME NULL'),
        ('updated_at', 'DATETIME NULL'),
    ],
    'sys_menus': [
        ('menu_key', 'VARCHAR(64) NULL'),
        ('title', 'VARCHAR(64) NULL'),
        ('path', 'VARCHAR(255) NULL'),
        ('icon', 'VARCHAR(64) NULL'),
        ('parent_id', 'INT NULL'),
        ('sort_order', 'INT DEFAULT 0'),
        ('visible', 'TINYINT(1) DEFAULT 1'),
        ('status', "VARCHAR(32) DEFAULT 'active'"),
        ('description', 'TEXT NULL'),
        ('created_at', 'DATETIME NULL'),
        ('updated_at', 'DATETIME NULL'),
    ],
    'sys_role_menus': [
        ('role_key', 'VARCHAR(32) NULL'),
        ('menu_id', 'INT NULL'),
        ('created_at', 'DATETIME NULL'),
    ],
    'project_participations': [
        ('project_id', 'INT NULL'),
        ('user_id', 'INT NULL'),
        ('subject_id', 'INT NULL'),
        ('status', "VARCHAR(32) DEFAULT 'pending'"),
        ('source', "VARCHAR(32) DEFAULT 'apply'"),
        ('consent_status', "VARCHAR(32) DEFAULT 'pending'"),
        ('data_scope', "VARCHAR(64) DEFAULT 'project_only'"),
        ('apply_reason', 'TEXT NULL'),
        ('review_comment', 'TEXT NULL'),
        ('invited_by', 'INT NULL'),
        ('reviewed_by', 'INT NULL'),
        ('joined_at', 'DATETIME NULL'),
        ('withdrawn_at', 'DATETIME NULL'),
        ('created_at', 'DATETIME NULL'),
        ('updated_at', 'DATETIME NULL'),
    ],
    'project_dataset_authorizations': [
        ('project_id', 'INT NULL'),
        ('participation_id', 'INT NULL'),
        ('dataset_id', 'INT NULL'),
        ('user_id', 'INT NULL'),
        ('subject_id', 'INT NULL'),
        ('auth_status', "VARCHAR(32) DEFAULT 'authorized'"),
        ('auth_scope', "VARCHAR(64) DEFAULT 'all'"),
        ('created_at', 'DATETIME NULL'),
        ('revoked_at', 'DATETIME NULL'),
    ],
    'project_feedbacks': [
        ('project_id', 'INT NULL'),
        ('participation_id', 'INT NULL'),
        ('user_id', 'INT NULL'),
        ('subject_id', 'INT NULL'),
        ('dataset_id', 'INT NULL'),
        ('feedback_type', "VARCHAR(64) DEFAULT 'summary'"),
        ('title', 'VARCHAR(255) NULL'),
        ('content', 'TEXT NULL'),
        ('created_by', 'INT NULL'),
        ('created_at', 'DATETIME NULL'),
        ('read_at', 'DATETIME NULL'),
    ],
    'operation_logs': [
        ('user_id', 'INT NULL'),
        ('username', 'VARCHAR(64) NULL'),
        ('role', 'VARCHAR(32) NULL'),
        ('module', 'VARCHAR(64) NULL'),
        ('action', 'VARCHAR(64) NULL'),
        ('method', 'VARCHAR(16) NULL'),
        ('path', 'VARCHAR(255) NULL'),
        ('status_code', 'INT NULL'),
        ('ip', 'VARCHAR(64) NULL'),
        ('detail', 'TEXT NULL'),
        ('created_at', 'DATETIME NULL'),
    ],
}


INDEX_DEFINITIONS = [
    ('idx_eeg_datasets_project_id', 'eeg_datasets', 'project_id'),
    ('idx_eeg_datasets_subject_id', 'eeg_datasets', 'subject_id'),
    ('idx_music_tracks_user_id', 'music_tracks', 'user_id'),
    ('idx_music_tracks_visibility', 'music_tracks', 'visibility'),
    ('idx_reports_user_id', 'reports', 'user_id'),
    ('idx_experiment_projects_owner_id', 'experiment_projects', 'owner_id'),
    ('idx_project_members_project_id', 'project_members', 'project_id'),
    ('idx_project_members_user_id', 'project_members', 'user_id'),
    ('idx_research_subjects_user_id', 'research_subjects', 'user_id'),
    ('idx_research_subjects_project_id', 'research_subjects', 'project_id'),
    ('idx_research_subjects_status', 'research_subjects', 'status'),
    ('idx_research_subjects_created_by', 'research_subjects', 'created_by'),
    ('idx_project_subjects_project_id', 'project_subjects', 'project_id'),
    ('idx_project_subjects_subject_id', 'project_subjects', 'subject_id'),
    ('idx_sys_roles_role_key', 'sys_roles', 'role_key'),
    ('idx_sys_menus_menu_key', 'sys_menus', 'menu_key'),
    ('idx_sys_menus_parent_id', 'sys_menus', 'parent_id'),
    ('idx_sys_menus_sort_order', 'sys_menus', 'sort_order'),
    ('idx_sys_role_menus_role_key', 'sys_role_menus', 'role_key'),
    ('idx_sys_role_menus_menu_id', 'sys_role_menus', 'menu_id'),
    ('idx_project_participations_project_id', 'project_participations', 'project_id'),
    ('idx_project_participations_user_id', 'project_participations', 'user_id'),
    ('idx_project_participations_subject_id', 'project_participations', 'subject_id'),
    ('idx_project_participations_status', 'project_participations', 'status'),
    ('idx_project_dataset_auth_project_id', 'project_dataset_authorizations', 'project_id'),
    ('idx_project_dataset_auth_dataset_id', 'project_dataset_authorizations', 'dataset_id'),
    ('idx_project_dataset_auth_user_id', 'project_dataset_authorizations', 'user_id'),
    ('idx_project_feedbacks_project_id', 'project_feedbacks', 'project_id'),
    ('idx_project_feedbacks_user_id', 'project_feedbacks', 'user_id'),
    ('idx_operation_logs_user_id', 'operation_logs', 'user_id'),
]


def _table_exists(conn, table_name):
    sql = text("""
        SELECT COUNT(*)
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = :table_name
    """)
    count = conn.execute(sql, {'table_name': table_name}).scalar()
    return int(count or 0) > 0


def _column_exists(conn, table_name, column_name):
    sql = text("""
        SELECT COUNT(*)
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = :table_name
          AND COLUMN_NAME = :column_name
    """)
    count = conn.execute(sql, {
        'table_name': table_name,
        'column_name': column_name
    }).scalar()
    return int(count or 0) > 0


def _index_exists(conn, table_name, index_name):
    sql = text("""
        SELECT COUNT(*)
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = :table_name
          AND INDEX_NAME = :index_name
    """)
    count = conn.execute(sql, {
        'table_name': table_name,
        'index_name': index_name
    }).scalar()
    return int(count or 0) > 0


def _add_missing_columns(conn):
    for table_name, columns in TABLE_COLUMNS.items():
        if not _table_exists(conn, table_name):
            continue

        for column_name, column_ddl in columns:
            if _column_exists(conn, table_name, column_name):
                continue
            conn.execute(text(f'ALTER TABLE `{table_name}` ADD COLUMN `{column_name}` {column_ddl}'))


def _add_missing_indexes(conn):
    for index_name, table_name, column_name in INDEX_DEFINITIONS:
        if not _table_exists(conn, table_name):
            continue
        if not _column_exists(conn, table_name, column_name):
            continue
        if _index_exists(conn, table_name, index_name):
            continue
        conn.execute(text(f'CREATE INDEX `{index_name}` ON `{table_name}` (`{column_name}`)'))



def _backfill_subject_project_data(conn):
    """
    项目-被试关系升级后的轻量数据回填。

    这里仍然只做新增/补齐，不删除任何旧数据：
    1. research_subjects.status 为空时补 active；
    2. 旧版 research_subjects.project_id 写入 project_subjects；
    3. 普通用户自动生成个人被试档案；
    4. 普通用户已有 EEG 数据绑定到个人被试档案。
    """
    if _table_exists(conn, 'research_subjects') and _column_exists(conn, 'research_subjects', 'status'):
        conn.execute(text("""
            UPDATE research_subjects
            SET status = 'active'
            WHERE status IS NULL OR status = ''
        """))

    if _table_exists(conn, 'project_subjects') and _table_exists(conn, 'research_subjects'):
        conn.execute(text("""
            INSERT IGNORE INTO project_subjects
                (project_id, subject_id, project_subject_code, group_name, enrollment_status, notes, created_at, updated_at)
            SELECT
                project_id,
                id,
                subject_code,
                NULL,
                'enrolled',
                '由旧版 research_subjects.project_id 自动迁移',
                COALESCE(created_at, NOW()),
                COALESCE(updated_at, NOW())
            FROM research_subjects
            WHERE project_id IS NOT NULL
        """))

    if _table_exists(conn, 'users') and _table_exists(conn, 'research_subjects'):
        if _column_exists(conn, 'users', 'role') and _column_exists(conn, 'research_subjects', 'user_id'):
            conn.execute(text("""
                INSERT INTO research_subjects
                    (user_id, subject_code, name, gender, age, notes, created_by, created_at, updated_at, status)
                SELECT
                    u.id,
                    CONCAT('SELF-U', LPAD(u.id, 6, '0')),
                    u.username,
                    NULL,
                    NULL,
                    '系统自动生成的个人被试档案',
                    u.id,
                    NOW(),
                    NOW(),
                    'active'
                FROM users u
                LEFT JOIN research_subjects rs
                    ON rs.user_id = u.id
                   AND (rs.status IS NULL OR rs.status <> 'deleted')
                WHERE u.role = 'user'
                  AND rs.id IS NULL
            """))

    if _table_exists(conn, 'eeg_datasets') and _table_exists(conn, 'research_subjects') and _table_exists(conn, 'users'):
        if _column_exists(conn, 'eeg_datasets', 'subject_id') and _column_exists(conn, 'research_subjects', 'user_id'):
            conn.execute(text("""
                UPDATE eeg_datasets d
                JOIN users u
                  ON d.user_id = u.id
                JOIN research_subjects rs
                  ON rs.user_id = u.id
                 AND (rs.status IS NULL OR rs.status <> 'deleted')
                SET
                    d.subject_id = rs.id,
                    d.subject_code = CASE
                        WHEN d.subject_code IS NULL OR d.subject_code = ''
                        THEN rs.subject_code
                        ELSE d.subject_code
                    END
                WHERE u.role = 'user'
                  AND d.subject_id IS NULL
            """))

def ensure_rbac_schema(app=None):
    """
    补齐 RBAC 版本需要的表和字段。

    注意：
    - 只新增缺失结构；
    - 不删除旧表；
    - 不清空旧数据；
    - 失败时只打印错误，不阻断 Flask 启动，方便你继续看其他接口日志。
    """
    try:
        # 导入模型后 create_all 才能识别新增的科研项目、被试、操作日志等表。
        from database import models  # noqa: F401

        db.create_all()
        with db.engine.begin() as conn:
            _add_missing_columns(conn)
            _add_missing_indexes(conn)
            _backfill_subject_project_data(conn)

        # 初始化数据库动态菜单。这里放在 create_all 和结构补齐之后执行。
        from services.menu_service import initialize_dynamic_menus
        initialize_dynamic_menus(commit=True)
    except SQLAlchemyError as exc:
        print('[RBAC-MIGRATE] 数据库结构补齐失败：', exc)
    except Exception as exc:
        print('[RBAC-MIGRATE] 数据库结构补齐失败：', exc)
