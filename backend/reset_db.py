# -*- coding: utf-8 -*-
"""
reset_db.py

V6.0 开发环境数据库重置脚本。

用途：
    1. 彻底清空当前数据库所有模型表；
    2. 重新创建最新 models.py 中定义的数据表；
    3. 初始化三类账号、演示项目、普通用户被试档案、项目参与申请/邀请；
    4. 强制重建动态菜单，避免旧库里残留两个“科研管理”等脏菜单；
    5. 初始化公共示例音乐和知识库文档。

重要说明：
    - 会清空数据库业务数据；
    - 不会自动删除 uploads、reports、music_uploads 目录中的实际文件；
    - 适合开发/演示环境，不要用于正式生产数据。

默认账号：
    管理员：admin / admin
    科研人员：researcher / researcher
    普通用户：user / user123
    普通用户2：user2 / user123

运行方式：
    cd backend
    python reset_db.py

跳过确认直接重置：
    python reset_db.py --yes

可选：同时清理缓存文件：
    python reset_db.py --yes --clean-files
"""

import argparse
import shutil
from pathlib import Path

from sqlalchemy import text
from werkzeug.security import generate_password_hash

from app import create_app
from extensions import db

# 必须导入 models，确保所有模型注册到 db.metadata。
from database import models  # noqa: F401

from database.models import (
    Device,
    ExperimentProject,
    KnowledgeDocument,
    MusicTrack,
    ProjectMember,
    ProjectParticipation,
    ProjectSubject,
    ResearchSubject,
    User,
)


def backend_dir() -> Path:
    return Path(__file__).resolve().parent


def confirm_reset(yes: bool) -> None:
    if yes:
        return

    print("=" * 80)
    print("危险操作：即将清空当前数据库中的所有业务表，并重新创建。")
    print("这会删除用户、项目、被试、EEG 数据记录、质控记录、情绪识别结果、菜单配置等数据库记录。")
    print("不会自动删除 uploads/reports/music_uploads 文件夹中的实际文件。")
    print("=" * 80)
    answer = input("确认重置请输入 YES：").strip()
    if answer != "YES":
        raise SystemExit("[CANCEL] 已取消数据库重置。")


def clear_file_dir(path: Path, patterns=None) -> int:
    """清理指定目录中的测试文件。默认只清理目录内容，不删除目录本身。"""
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        return 0

    removed = 0
    patterns = patterns or ["*"]
    for pattern in patterns:
        for item in path.glob(pattern):
            try:
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()
                removed += 1
            except Exception as exc:
                print(f"[WARN] 清理文件失败：{item}，原因：{exc}")
    return removed


def clean_runtime_files(clean_files: bool) -> None:
    """清理缓存。默认不动用户上传文件；加 --clean-files 才清理测试文件。"""
    cache_dir = backend_dir() / "feature_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_count = clear_file_dir(cache_dir, ["*.npz", "*.npy", "*.json"])
    print(f"[CLEAN] feature_cache 已清理 {cache_count} 个缓存文件。")

    if not clean_files:
        print("[SKIP] 未传入 --clean-files，uploads/reports/music_uploads 不清理。")
        return

    for folder in ["uploads", "reports", "music_uploads"]:
        folder_path = backend_dir() / folder
        count = clear_file_dir(folder_path)
        print(f"[CLEAN] {folder} 已清理 {count} 项。")


def reset_tables(app) -> None:
    """关闭外键检查后删除并重建所有模型表。"""
    with app.app_context():
        with db.engine.begin() as conn:
            print("[DB] 关闭 MySQL 外键检查...")
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))

            try:
                print("[DB] 删除旧数据表...")
                db.metadata.drop_all(bind=conn)

                print("[DB] 创建新数据表...")
                db.metadata.create_all(bind=conn)
            finally:
                print("[DB] 恢复 MySQL 外键检查...")
                conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


def seed_users() -> dict:
    """初始化四个演示账号。"""
    admin = User(
        username="admin",
        password_hash=generate_password_hash("admin"),
        role="admin",
    )
    researcher = User(
        username="researcher",
        password_hash=generate_password_hash("researcher"),
        role="researcher",
    )
    user = User(
        username="user",
        password_hash=generate_password_hash("user123"),
        role="user",
    )
    user2 = User(
        username="user2",
        password_hash=generate_password_hash("user123"),
        role="user",
    )

    db.session.add_all([admin, researcher, user, user2])
    db.session.flush()

    print("[SEED] 已创建账号：admin / researcher / user / user2")
    return {
        "admin": admin,
        "researcher": researcher,
        "user": user,
        "user2": user2,
    }


def seed_device() -> Device:
    """初始化演示 EEG 设备。"""
    device = Device(
        name="Demo-EEG-62CH",
        vendor="LocalDevice",
        channel_count=62,
        sample_rate=200,
        status="online",
    )
    db.session.add(device)
    db.session.flush()
    print("[SEED] 已创建演示 EEG 设备。")
    return device


def seed_subjects_and_project(users: dict) -> dict:
    """
    初始化科研项目、科研被试、普通用户个人被试档案、项目参与申请/邀请。

    关键设计：
        1. researcher 创建一个 active 项目；
        2. researcher 写入 project_members，保证项目审核权限稳定；
        3. user 创建 pending apply 记录，用于测试“科研人员通过/拒绝申请”；
        4. user2 创建 pending invite 记录，用于测试“普通用户接受邀请”；
        5. 只保留一个 group_research 动态菜单，不再额外创建 research_root。
    """
    researcher = users["researcher"]
    user = users["user"]
    user2 = users["user2"]

    project = ExperimentProject(
        name="脑电音乐干预演示项目",
        code="EEG-MUSIC-DEMO",
        description="用于演示普通用户项目申请、科研人员审核、数据授权和项目详情查看。",
        owner_id=researcher.id,
        status="active",
    )
    db.session.add(project)
    db.session.flush()

    db.session.add(ProjectMember(
        project_id=project.id,
        user_id=researcher.id,
        member_role="owner",
    ))

    research_subject = ResearchSubject(
        project_id=project.id,
        subject_code="S001",
        name="demo-subject",
        gender="未填",
        status="active",
        created_by=researcher.id,
        notes="科研项目演示被试。",
    )

    user_subject = ResearchSubject(
        user_id=user.id,
        subject_code=f"SELF-U{user.id:06d}",
        name=user.username,
        gender="未填",
        notes="系统初始化生成的普通用户个人被试档案。",
        status="active",
        created_by=user.id,
    )

    user2_subject = ResearchSubject(
        user_id=user2.id,
        subject_code=f"SELF-U{user2.id:06d}",
        name=user2.username,
        gender="未填",
        notes="系统初始化生成的普通用户2个人被试档案。",
        status="active",
        created_by=user2.id,
    )

    db.session.add_all([research_subject, user_subject, user2_subject])
    db.session.flush()

    db.session.add(ProjectSubject(
        project_id=project.id,
        subject_id=research_subject.id,
        project_subject_code="P-DEMO-S001",
        group_name="演示组",
        enrollment_status="enrolled",
        notes="科研人员创建的演示项目被试。",
    ))

    # 普通用户主动申请。科研人员/管理员在“项目参与审核”中可以点“通过/拒绝”测试。
    apply_row = ProjectParticipation(
        project_id=project.id,
        user_id=user.id,
        subject_id=user_subject.id,
        status="pending",
        source="apply",
        consent_status="agreed",
        data_scope="selected_history",
        apply_reason="演示数据：普通用户 user 主动申请加入项目。",
    )

    # 科研人员邀请。注意：邀请记录不是科研人员再点通过/拒绝，而是 user2 登录后在“我的项目”中接受。
    invite_row = ProjectParticipation(
        project_id=project.id,
        user_id=user2.id,
        subject_id=user2_subject.id,
        status="pending",
        source="invite",
        consent_status="pending",
        data_scope="project_only",
        apply_reason="演示数据：科研人员 researcher 邀请 user2 加入项目。",
        invited_by=researcher.id,
    )

    db.session.add_all([apply_row, invite_row])
    db.session.flush()

    print("[SEED] 已创建演示项目、项目负责人、被试档案、待审核申请和待确认邀请。")
    return {
        "project": project,
        "research_subject": research_subject,
        "user_subject": user_subject,
        "user2_subject": user2_subject,
        "apply_row": apply_row,
        "invite_row": invite_row,
    }


def seed_music_and_docs(users: dict) -> None:
    """初始化公共音乐和知识库文档。"""
    admin = users["admin"]

    tracks = [
        MusicTrack(
            user_id=admin.id,
            visibility="public",
            title="Calm Breathing",
            artist="System Library",
            final_category="舒缓放松型",
            mood_tag="relax",
            therapy_tags="relax,soothe",
            tempo=62,
            energy=0.25,
            relax_score=0.86,
            soothe_score=0.78,
            focus_score=0.58,
            sleep_score=0.72,
            positive_score=0.25,
            stress_relief_score=0.88,
            url="https://example.com/calm-breathing.mp3",
            status="active",
        ),
        MusicTrack(
            user_id=admin.id,
            visibility="public",
            title="Warm Activation",
            artist="System Library",
            final_category="轻度激励型",
            mood_tag="positive",
            therapy_tags="positive,activate",
            tempo=92,
            energy=0.55,
            relax_score=0.34,
            soothe_score=0.46,
            focus_score=0.58,
            sleep_score=0.20,
            positive_score=0.82,
            stress_relief_score=0.38,
            url="https://example.com/warm-activation.mp3",
            status="active",
        ),
        MusicTrack(
            user_id=admin.id,
            visibility="public",
            title="Deep Relaxation",
            artist="System Library",
            final_category="睡眠助眠型",
            mood_tag="sleep",
            therapy_tags="sleep,relax",
            tempo=52,
            energy=0.18,
            relax_score=0.88,
            soothe_score=0.72,
            focus_score=0.42,
            sleep_score=0.93,
            positive_score=0.18,
            stress_relief_score=0.90,
            url="https://example.com/deep-relaxation.mp3",
            status="active",
        ),
        MusicTrack(
            user_id=admin.id,
            visibility="public",
            title="Focus Flow",
            artist="System Library",
            final_category="稳定专注型",
            mood_tag="focus",
            therapy_tags="focus,relax",
            tempo=78,
            energy=0.40,
            relax_score=0.62,
            soothe_score=0.58,
            focus_score=0.86,
            sleep_score=0.45,
            positive_score=0.48,
            stress_relief_score=0.60,
            url="https://example.com/focus-flow.mp3",
            status="active",
        ),
    ]

    docs = [
        KnowledgeDocument(
            title="Alpha 频段解释",
            doc_type="eeg_knowledge",
            tags="alpha,relax",
            content="Alpha 频段通常与放松、闭眼静息和注意状态变化相关，解释时应结合采集场景、质量评分和历史趋势。",
        ),
        KnowledgeDocument(
            title="音乐干预原则",
            doc_type="music_rule",
            tags="music,intervention",
            content="音乐干预方案应根据情绪唤醒度、效价、用户偏好和干预反馈进行调整，避免高刺激音乐造成不适。",
        ),
        KnowledgeDocument(
            title="脑电质量评分说明",
            doc_type="quality_rule",
            tags="quality,eeg",
            content="系统根据缺失值、异常幅值、平直信号、疑似伪迹和频带能量分布计算质量评分。",
        ),
    ]

    db.session.add_all(tracks)
    db.session.add_all(docs)
    db.session.flush()
    print("[SEED] 已创建公共示例音乐和知识库文档。")


def seed_dynamic_menus() -> None:
    """
    强制重建数据库动态菜单。

    这一步专门解决：
        - 旧库残留多出来的“科研管理”；
        - sys_role_menus 旧关系导致菜单显示不对；
        - 菜单被停用后角色菜单异常。
    """
    from services.menu_service import initialize_dynamic_menus

    initialize_dynamic_menus(
        commit=False,
        reset_role_menus=True,
        reset_menu_status=True,
    )
    db.session.flush()
    print("[SEED] 已强制重建动态菜单和角色菜单关系。")


def seed_base_data(app) -> None:
    with app.app_context():
        users = seed_users()
        seed_device()
        seed_subjects_and_project(users)
        seed_music_and_docs(users)
        seed_dynamic_menus()

        db.session.commit()
        print("[DONE] 初始数据已提交。")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reset EEG Emotion Music Platform V6.0 database.")
    parser.add_argument("--yes", action="store_true", help="跳过确认，直接重置数据库")
    parser.add_argument("--clean-files", action="store_true", help="同时清理 uploads/reports/music_uploads 中的测试文件")
    args = parser.parse_args()

    confirm_reset(args.yes)

    app = create_app()

    print("=" * 80)
    print("开始重置 V6.0 数据库")
    print("=" * 80)

    reset_tables(app)
    seed_base_data(app)
    clean_runtime_files(clean_files=args.clean_files)

    print("=" * 80)
    print("数据库重置完成")
    print("默认管理员：admin / admin")
    print("默认科研人员：researcher / researcher")
    print("默认普通用户：user / user123")
    print("默认普通用户2：user2 / user123")
    print("")
    print("测试项目参与审核：")
    print("1. 登录 researcher / researcher")
    print("2. 进入 科研管理 -> 项目参与审核")
    print("3. 选择 脑电音乐干预演示项目")
    print("4. user 这一行是普通用户申请，可点击通过/拒绝")
    print("5. user2 这一行是科研人员邀请，应由 user2 登录后在“我的项目”中接受")
    print("=" * 80)


if __name__ == "__main__":
    main()
