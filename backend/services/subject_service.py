# -*- coding: utf-8 -*-
"""
subject_service.py

被试档案服务。

核心规则：
1. 普通用户不是直接等同于被试，但普通用户会自动拥有一个个人被试档案；
2. 科研人员创建的匿名被试 user_id 为空；
3. EEG 数据记录同时保存上传者 user_id、所属被试 subject_id、可选项目 project_id。
"""
from database.models import ResearchSubject
from extensions import db


def make_self_subject_code(user_id):
    """生成普通用户的个人被试编号，例如 SELF-U000001。"""
    return f'SELF-U{int(user_id):06d}'


def ensure_user_subject(user, commit=True):
    """
    确保普通用户拥有一个个人被试档案。

    参数：
        user: 当前登录用户对象。
        commit: 是否立即提交数据库；上传/注册这种事务里建议传 False。

    返回：
        ResearchSubject 或 None。
    """
    if not user:
        return None

    row = ResearchSubject.query.filter(
        ResearchSubject.user_id == user.id,
        ResearchSubject.status != 'deleted'
    ).first()

    if row:
        return row

    row = ResearchSubject(
        user_id=user.id,
        subject_code=make_self_subject_code(user.id),
        name=getattr(user, 'username', '') or make_self_subject_code(user.id),
        gender=getattr(user, 'gender', None),
        age=getattr(user, 'age', None),
        notes='系统自动生成的个人被试档案',
        status='active',
        created_by=user.id
    )

    db.session.add(row)

    if commit:
        db.session.commit()
    else:
        db.session.flush()

    return row
