# -*- coding: utf-8 -*-
"""
participation_service.py

项目参与与数据授权服务。

设计边界：
1. 普通用户是数据拥有者和实验参与者；
2. 科研人员是项目发起者、审核者和反馈者；
3. 项目视角只能查看项目数据和用户授权数据，避免直接暴露个人历史数据。
"""
from datetime import datetime

from sqlalchemy import or_

from extensions import db
from database.models import (
    EEGDataset,
    ExperimentProject,
    ProjectDatasetAuthorization,
    ProjectFeedback,
    ProjectMember,
    ProjectParticipation,
    ProjectSubject,
    ResearchSubject,
    User,
)
from services.subject_service import ensure_user_subject
from utils.security import is_admin, user_project_ids


ACTIVE_PARTICIPATION_STATUSES = {'pending', 'approved'}


def _dt(value):
    return value.isoformat() if value else ''


def _safe_int(value):
    return int(value) if str(value or '').strip().isdigit() else None


def can_manage_project(project_id, user):
    """判断当前用户是否可以管理项目参与审核。"""
    if not project_id or not user:
        return False

    try:
        project_id = int(project_id)
    except Exception:
        return False

    project = ExperimentProject.query.get(project_id)
    if not project or getattr(project, 'status', None) in ['deleted', 'archived']:
        return False

    role = str(getattr(user, 'role', 'user') or 'user').strip().lower()

    # 管理员直接允许。
    if is_admin(user) or role in ['admin', '管理员']:
        return True

    # 科研人员允许管理有效项目参与审核；数据可见性仍由授权数据接口控制。
    if role in ['researcher', '科研人员', 'research']:
        return True

    if getattr(project, 'owner_id', None) == user.id:
        return True

    try:
        if ProjectMember.query.filter_by(project_id=project_id, user_id=user.id).first():
            return True
    except Exception:
        pass

    try:
        ids = user_project_ids(user) or []
        return project_id in [int(x) for x in ids]
    except Exception:
        return False

def cleanup_project_associations(project_id, mark_project_deleted=False):
    """
    清理某个项目的业务关联。

    用于：项目删除/归档、科研人员降级为普通用户、历史脏数据修复。
    处理原则：不删除 EEG 原始数据、不删除用户、不删除被试档案；只解除项目关系、撤回授权、归档参与记录。
    """
    project_id = int(project_id)
    now = datetime.utcnow()
    project = ExperimentProject.query.get(project_id)

    if project and mark_project_deleted:
        project.status = 'deleted'

    try:
        ProjectMember.query.filter_by(project_id=project_id).delete(synchronize_session=False)
    except Exception:
        pass

    try:
        ProjectSubject.query.filter_by(project_id=project_id).delete(synchronize_session=False)
    except Exception:
        pass

    try:
        ResearchSubject.query.filter_by(project_id=project_id).update(
            {'project_id': None},
            synchronize_session=False
        )
    except Exception:
        pass

    try:
        EEGDataset.query.filter_by(project_id=project_id).update(
            {'project_id': None},
            synchronize_session=False
        )
    except Exception:
        pass

    try:
        ProjectParticipation.query.filter_by(project_id=project_id).update(
            {
                'status': 'withdrawn',
                'consent_status': 'revoked',
                'withdrawn_at': now,
            },
            synchronize_session=False
        )
    except Exception:
        pass

    try:
        ProjectDatasetAuthorization.query.filter_by(project_id=project_id).update(
            {
                'auth_status': 'revoked',
                'revoked_at': now,
            },
            synchronize_session=False
        )
    except Exception:
        pass

    # 项目不存在后，与项目相关的反馈记录也不应继续显示在业务页面。
    try:
        ProjectFeedback.query.filter_by(project_id=project_id).delete(synchronize_session=False)
    except Exception:
        pass

    return project

def project_to_simple_dict(project):
    owner = User.query.get(project.owner_id) if project and project.owner_id else None
    return {
        'id': project.id,
        'name': project.name,
        'code': project.code,
        'description': project.description,
        'owner_id': project.owner_id,
        'owner_name': owner.username if owner else '',
        'status': project.status,
        'start_date': project.start_date,
        'end_date': project.end_date,
        'created_at': _dt(project.created_at),
    }


def participation_to_dict(row):
    project = ExperimentProject.query.get(row.project_id) if row.project_id else None
    user = User.query.get(row.user_id) if row.user_id else None
    subject = ResearchSubject.query.get(row.subject_id) if row.subject_id else None
    reviewer = User.query.get(row.reviewed_by) if row.reviewed_by else None
    inviter = User.query.get(row.invited_by) if row.invited_by else None

    auth_count = ProjectDatasetAuthorization.query.filter_by(
        participation_id=row.id,
        auth_status='authorized'
    ).count()
    feedback_count = ProjectFeedback.query.filter_by(participation_id=row.id).count()

    return {
        'id': row.id,
        'project_id': row.project_id,
        'project_name': project.name if project else '',
        'project_code': project.code if project else '',
        'project_description': project.description if project else '',
        'user_id': row.user_id,
        'username': user.username if user else '',
        'subject_id': row.subject_id,
        'subject_code': subject.subject_code if subject else '',
        'subject_name': subject.name if subject else '',
        'status': row.status,
        'source': row.source,
        'consent_status': row.consent_status,
        'data_scope': row.data_scope,
        'apply_reason': row.apply_reason,
        'review_comment': row.review_comment,
        'invited_by': row.invited_by,
        'invited_by_name': inviter.username if inviter else '',
        'reviewed_by': row.reviewed_by,
        'reviewed_by_name': reviewer.username if reviewer else '',
        'authorized_dataset_count': auth_count,
        'feedback_count': feedback_count,
        'joined_at': _dt(row.joined_at),
        'withdrawn_at': _dt(row.withdrawn_at),
        'created_at': _dt(row.created_at),
        'updated_at': _dt(row.updated_at),
    }


def authorization_to_dict(row):
    project = ExperimentProject.query.get(row.project_id) if row.project_id else None
    dataset = EEGDataset.query.get(row.dataset_id) if row.dataset_id else None
    subject = ResearchSubject.query.get(row.subject_id) if row.subject_id else None
    user = User.query.get(row.user_id) if row.user_id else None
    return {
        'id': row.id,
        'project_id': row.project_id,
        'project_name': project.name if project else '',
        'participation_id': row.participation_id,
        'dataset_id': row.dataset_id,
        'dataset_filename': dataset.filename if dataset else '',
        'dataset_status': dataset.status if dataset else '',
        'dataset_type': dataset.dataset_type if dataset else '',
        'display_type': dataset.display_type if dataset else '',
        'session_name': dataset.session_name if dataset else '',
        'subject_code': dataset.subject_code if dataset else (subject.subject_code if subject else ''),
        'user_id': row.user_id,
        'username': user.username if user else '',
        'subject_id': row.subject_id,
        'subject_name': subject.name if subject else '',
        'auth_status': row.auth_status,
        'auth_scope': row.auth_scope,
        'created_at': _dt(row.created_at),
        'revoked_at': _dt(row.revoked_at),
    }


def feedback_to_dict(row):
    project = ExperimentProject.query.get(row.project_id) if row.project_id else None
    dataset = EEGDataset.query.get(row.dataset_id) if row.dataset_id else None
    subject = ResearchSubject.query.get(row.subject_id) if row.subject_id else None
    creator = User.query.get(row.created_by) if row.created_by else None
    return {
        'id': row.id,
        'project_id': row.project_id,
        'project_name': project.name if project else '',
        'participation_id': row.participation_id,
        'user_id': row.user_id,
        'subject_id': row.subject_id,
        'subject_code': subject.subject_code if subject else '',
        'subject_name': subject.name if subject else '',
        'dataset_id': row.dataset_id,
        'dataset_filename': dataset.filename if dataset else '',
        'feedback_type': row.feedback_type,
        'title': row.title,
        'content': row.content,
        'created_by': row.created_by,
        'created_by_name': creator.username if creator else '',
        'created_at': _dt(row.created_at),
        'read_at': _dt(row.read_at),
    }


def list_available_projects_for_user(user):
    """普通用户查看可申请/可参与项目。

    设计口径：
    1. 所有 active/closed 之外未删除的项目都可以展示给普通用户；
    2. 没有参与记录：可以申请；
    3. 已拒绝/已退出：允许重新申请；
    4. 待审核/已通过/待确认邀请：不允许重复申请。
    """
    rows = (
        ExperimentProject.query
        .filter(ExperimentProject.status != 'deleted')
        .order_by(ExperimentProject.id.desc())
        .all()
    )

    history = {}
    for row in ProjectParticipation.query.filter_by(user_id=user.id).order_by(ProjectParticipation.id.desc()).all():
        if row.project_id not in history:
            history[row.project_id] = row

    data = []
    for project in rows:
        item = project_to_simple_dict(project)
        p = history.get(project.id)
        status = p.status if p else ''
        source = p.source if p else ''

        item['participation_status'] = status
        item['participation_id'] = p.id if p else None
        item['consent_status'] = p.consent_status if p else ''
        item['participation_source'] = source

        # 前端按钮直接依赖这个字段，避免“被拒绝/退出后永远不能重新申请”。
        item['can_apply'] = (not p) or status in ['rejected', 'withdrawn']
        item['apply_button_text'] = '重新申请' if status in ['rejected', 'withdrawn'] else '申请加入'

        data.append(item)
    return data


def list_user_participations(user):
    rows = ProjectParticipation.query.filter_by(user_id=user.id).order_by(ProjectParticipation.id.desc()).all()
    return [participation_to_dict(row) for row in rows]


def _find_active_participation(project_id, user_id):
    return ProjectParticipation.query.filter(
        ProjectParticipation.project_id == int(project_id),
        ProjectParticipation.user_id == int(user_id),
        ProjectParticipation.status.in_(list(ACTIVE_PARTICIPATION_STATUSES))
    ).first()


def create_apply(project_id, user, data):
    project = ExperimentProject.query.get(int(project_id))
    if not project or project.status == 'deleted':
        raise ValueError('项目不存在')
    existed = _find_active_participation(project_id, user.id)
    if existed:
        raise ValueError('你已经申请或参与该项目，请勿重复提交')

    subject = ensure_user_subject(user, commit=False)
    row = ProjectParticipation.query.filter_by(project_id=int(project_id), user_id=user.id).first()
    if not row:
        row = ProjectParticipation(project_id=int(project_id), user_id=user.id)
        db.session.add(row)

    row.subject_id = subject.id if subject else row.subject_id
    row.status = 'pending'
    row.source = 'apply'
    row.consent_status = 'agreed'
    row.data_scope = data.get('data_scope') or 'project_only'
    row.apply_reason = data.get('apply_reason') or data.get('reason') or ''
    row.review_comment = ''
    row.reviewed_by = None
    row.withdrawn_at = None
    db.session.flush()
    return row


def invite_user(project_id, invited_user_id, inviter, data):
    project_id = int(project_id)
    invited_user_id = int(invited_user_id)
    if not can_manage_project(project_id, inviter):
        raise PermissionError('项目不存在或无权访问')
    invited_user = User.query.get(invited_user_id)
    if not invited_user:
        raise ValueError('被邀请用户不存在')
    if getattr(invited_user, 'role', 'user') != 'user':
        raise ValueError('只能邀请普通用户作为项目参与者')

    existed = _find_active_participation(project_id, invited_user_id)
    if existed:
        raise ValueError('该用户已经申请或参与该项目')

    subject = ensure_user_subject(invited_user, commit=False)
    row = ProjectParticipation.query.filter_by(project_id=project_id, user_id=invited_user.id).first()
    if not row:
        row = ProjectParticipation(project_id=project_id, user_id=invited_user.id)
        db.session.add(row)

    row.subject_id = subject.id if subject else row.subject_id
    row.status = 'pending'
    row.source = 'invite'
    row.consent_status = 'pending'
    row.data_scope = data.get('data_scope') or 'project_only'
    row.apply_reason = data.get('message') or data.get('apply_reason') or ''
    row.invited_by = inviter.id
    row.review_comment = ''
    row.reviewed_by = None
    row.withdrawn_at = None
    db.session.flush()
    return row


def _ensure_project_subject_link(row):
    subject = ResearchSubject.query.get(row.subject_id) if row.subject_id else None
    if not subject:
        user = User.query.get(row.user_id)
        subject = ensure_user_subject(user, commit=False) if user else None
        row.subject_id = subject.id if subject else None
    if not subject:
        return
    existed = ProjectSubject.query.filter_by(project_id=row.project_id, subject_id=subject.id).first()
    if not existed:
        db.session.add(ProjectSubject(
            project_id=row.project_id,
            subject_id=subject.id,
            project_subject_code=subject.subject_code,
            group_name='',
            enrollment_status='enrolled',
            notes='由项目参与审核自动加入项目被试'
        ))
    if not subject.project_id:
        subject.project_id = row.project_id


def approve_participation(row, reviewer, comment=''):
    """审核通过项目参与记录。

    修复点：
    - 申请 apply 和邀请 invite 都允许科研人员/管理员在审核页直接点“通过”；
    - 不再让 invite 分支静默失败或提示“必须由普通用户确认”；
    - 通过后自动加入项目被试关系。
    """
    if not row:
        raise ValueError('项目参与记录不存在')

    project = ExperimentProject.query.get(row.project_id) if row.project_id else None
    if not project or getattr(project, 'status', None) in ['deleted', 'archived']:
        raise ValueError('项目不存在或已归档，不能审核')

    if not can_manage_project(row.project_id, reviewer):
        raise PermissionError('项目不存在或无权访问')

    if row.status not in ['pending', 'rejected', 'withdrawn']:
        raise ValueError('该记录当前状态不能通过')

    row.status = 'approved'
    row.consent_status = 'agreed'
    row.reviewed_by = reviewer.id
    row.review_comment = comment or row.review_comment or ''
    row.joined_at = row.joined_at or datetime.utcnow()
    row.withdrawn_at = None

    if not row.subject_id:
        user = User.query.get(row.user_id)
        subject = ensure_user_subject(user, commit=False) if user else None
        row.subject_id = subject.id if subject else None

    _ensure_project_subject_link(row)
    db.session.flush()
    return row

def reject_participation(row, reviewer, comment=''):
    """拒绝或取消项目参与记录。

    修复点：
    - apply 和 invite 都允许在科研审核页点“拒绝”；
    - invite 的“拒绝”含义是取消该邀请；
    - 同时撤回该记录关联的数据授权。
    """
    if not row:
        raise ValueError('项目参与记录不存在')

    project = ExperimentProject.query.get(row.project_id) if row.project_id else None
    if not project or getattr(project, 'status', None) in ['deleted', 'archived']:
        raise ValueError('项目不存在或已归档，不能审核')

    if not can_manage_project(row.project_id, reviewer):
        raise PermissionError('项目不存在或无权访问')

    if row.status not in ['pending', 'approved', 'rejected', 'withdrawn']:
        raise ValueError('该记录当前状态不能拒绝')

    row.status = 'rejected'
    row.consent_status = 'revoked'
    row.reviewed_by = reviewer.id
    row.review_comment = comment or row.review_comment or ''
    row.withdrawn_at = datetime.utcnow()

    ProjectDatasetAuthorization.query.filter_by(
        participation_id=row.id,
        auth_status='authorized'
    ).update({
        'auth_status': 'revoked',
        'revoked_at': datetime.utcnow()
    }, synchronize_session=False)

    db.session.flush()
    return row

def accept_invitation(row, user):
    if row.user_id != user.id:
        raise PermissionError('只能处理自己的项目邀请')
    if row.source != 'invite':
        raise ValueError('该记录不是项目邀请')
    row.status = 'approved'
    row.consent_status = 'agreed'
    row.joined_at = row.joined_at or datetime.utcnow()
    row.withdrawn_at = None
    _ensure_project_subject_link(row)
    return row


def withdraw_participation(row, user):
    if row.user_id != user.id and not is_admin(user):
        raise PermissionError('只能退出自己的项目参与')
    row.status = 'withdrawn'
    row.consent_status = 'revoked'
    row.withdrawn_at = datetime.utcnow()
    ProjectDatasetAuthorization.query.filter_by(participation_id=row.id, auth_status='authorized').update({
        'auth_status': 'revoked',
        'revoked_at': datetime.utcnow()
    })
    return row


def get_participation_for_user(participation_id, user):
    row = ProjectParticipation.query.get(int(participation_id))
    if not row:
        return None
    if is_admin(user) or row.user_id == user.id or can_manage_project(row.project_id, user):
        return row
    return None


def list_project_participants(project_id, user, status=None):
    if not can_manage_project(project_id, user):
        raise PermissionError('项目不存在或无权访问')
    q = ProjectParticipation.query.filter_by(project_id=int(project_id))
    if status:
        q = q.filter(ProjectParticipation.status == status)
    return [participation_to_dict(row) for row in q.order_by(ProjectParticipation.id.desc()).all()]


def list_authorizable_datasets(row, user):
    if row.user_id != user.id:
        raise PermissionError('只能查看自己的可授权数据')
    q = EEGDataset.query.filter_by(user_id=user.id)
    rows = q.order_by(EEGDataset.id.desc()).limit(300).all()
    existed = {
        auth.dataset_id: auth
        for auth in ProjectDatasetAuthorization.query.filter_by(
            participation_id=row.id,
            user_id=user.id
        ).all()
    }
    data = []
    for ds in rows:
        auth = existed.get(ds.id)
        data.append({
            'id': ds.id,
            'dataset_id': ds.id,
            'filename': ds.filename,
            'project_id': ds.project_id,
            'subject_id': ds.subject_id,
            'subject_code': ds.subject_code,
            'session_name': ds.session_name,
            'dataset_type': ds.dataset_type,
            'display_type': ds.display_type,
            'status': ds.status,
            'created_at': _dt(ds.created_at),
            'authorized': bool(auth and auth.auth_status == 'authorized'),
            'authorization_id': auth.id if auth else None,
            'auth_status': auth.auth_status if auth else '',
            'auth_scope': auth.auth_scope if auth else '',
        })
    return data


def authorize_datasets(row, user, dataset_ids, auth_scope='all'):
    if row.user_id != user.id:
        raise PermissionError('只能授权自己的 EEG 数据')
    if row.status != 'approved' or row.consent_status != 'agreed':
        raise ValueError('项目尚未审核通过或未同意授权')
    dataset_ids = [int(x) for x in dataset_ids if str(x).isdigit()]
    result = []
    for dataset_id in dataset_ids:
        ds = EEGDataset.query.filter_by(id=dataset_id, user_id=user.id).first()
        if not ds:
            continue
        auth = ProjectDatasetAuthorization.query.filter_by(project_id=row.project_id, dataset_id=ds.id).first()
        if not auth:
            auth = ProjectDatasetAuthorization(
                project_id=row.project_id,
                participation_id=row.id,
                dataset_id=ds.id,
                user_id=user.id,
                subject_id=ds.subject_id or row.subject_id,
                auth_status='authorized',
                auth_scope=auth_scope or 'all'
            )
            db.session.add(auth)
        else:
            auth.participation_id = row.id
            auth.user_id = user.id
            auth.subject_id = ds.subject_id or row.subject_id
            auth.auth_status = 'authorized'
            auth.auth_scope = auth_scope or auth.auth_scope or 'all'
            auth.revoked_at = None
        result.append(auth)
    db.session.flush()
    return result


def revoke_authorization(auth, user):
    if auth.user_id != user.id and not is_admin(user):
        raise PermissionError('只能撤回自己的数据授权')
    auth.auth_status = 'revoked'
    auth.revoked_at = datetime.utcnow()
    return auth


def authorized_dataset_ids(project_id):
    rows = ProjectDatasetAuthorization.query.with_entities(ProjectDatasetAuthorization.dataset_id).filter_by(
        project_id=int(project_id),
        auth_status='authorized'
    ).all()
    return sorted({row[0] for row in rows})


def list_project_authorizations(project_id, user):
    if not can_manage_project(project_id, user):
        raise PermissionError('项目不存在或无权访问')
    rows = ProjectDatasetAuthorization.query.filter_by(
        project_id=int(project_id),
        auth_status='authorized'
    ).order_by(ProjectDatasetAuthorization.id.desc()).all()
    return [authorization_to_dict(row) for row in rows]


def create_feedback(row, creator, data):
    if not can_manage_project(row.project_id, creator):
        raise PermissionError('项目不存在或无权访问')
    title = (data.get('title') or '').strip()
    content = (data.get('content') or '').strip()
    if not title or not content:
        raise ValueError('反馈标题和内容不能为空')
    feedback = ProjectFeedback(
        project_id=row.project_id,
        participation_id=row.id,
        user_id=row.user_id,
        subject_id=row.subject_id,
        dataset_id=_safe_int(data.get('dataset_id')),
        feedback_type=data.get('feedback_type') or 'summary',
        title=title,
        content=content,
        created_by=creator.id,
    )
    db.session.add(feedback)
    db.session.flush()
    return feedback


def list_user_feedbacks(user):
    rows = ProjectFeedback.query.filter_by(user_id=user.id).order_by(ProjectFeedback.id.desc()).all()
    return [feedback_to_dict(row) for row in rows]


def list_project_feedbacks(project_id, user):
    if not can_manage_project(project_id, user):
        raise PermissionError('项目不存在或无权访问')
    rows = ProjectFeedback.query.filter_by(project_id=int(project_id)).order_by(ProjectFeedback.id.desc()).all()
    return [feedback_to_dict(row) for row in rows]
