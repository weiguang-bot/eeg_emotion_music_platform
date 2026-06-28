# -*- coding: utf-8 -*-
"""
participation.py

项目参与模块：连接普通用户和科研人员。
- 普通用户：申请/接受项目、授权数据、查看反馈；
- 科研人员：邀请用户、审核申请、查看授权数据、回传反馈；
- 管理员：可查看元信息，但不默认代替用户授权数据。
"""
from flask import Blueprint, request

from extensions import db
from database.models import ProjectDatasetAuthorization, ProjectParticipation, User
from services.participation_service import (
    accept_invitation,
    approve_participation,
    authorization_to_dict,
    authorize_datasets,
    create_apply,
    create_feedback,
    feedback_to_dict,
    get_participation_for_user,
    invite_user,
    list_authorizable_datasets,
    list_available_projects_for_user,
    list_project_authorizations,
    list_project_feedbacks,
    list_project_participants,
    list_user_feedbacks,
    list_user_participations,
    participation_to_dict,
    reject_participation,
    revoke_authorization,
    withdraw_participation,
)
from utils.response import ok, fail
from utils.security import current_user, login_required, permission_required

bp = Blueprint('participation', __name__, url_prefix='/api/participation')


def _json():
    return request.get_json(force=True, silent=True) or {}


def _handle_error(exc):
    if isinstance(exc, PermissionError):
        return fail(str(exc), status=403)
    if isinstance(exc, ValueError):
        return fail(str(exc), status=400)
    return fail(f'操作失败：{exc}', status=500)




@bp.get('/users/options')
@login_required
@permission_required('participation:manage')
def user_options():
    """科研人员邀请项目参与者时使用：只返回普通用户选项。"""
    rows = User.query.filter_by(role='user').order_by(User.id.desc()).limit(300).all()
    return ok([
        {
            'id': row.id,
            'username': row.username,
            'role': row.role,
            'created_at': row.created_at.isoformat() if row.created_at else ''
        }
        for row in rows
    ])

@bp.get('/available-projects')
@login_required
@permission_required('participation:read')
def available_projects():
    """普通用户查看可申请/可参与的科研项目。"""
    user = current_user()
    return ok(list_available_projects_for_user(user))


@bp.get('/my-projects')
@login_required
@permission_required('participation:read')
def my_projects():
    """普通用户查看自己的项目参与记录。"""
    user = current_user()
    return ok(list_user_participations(user))


@bp.post('/projects/<int:project_id>/apply')
@login_required
@permission_required('participation:apply')
def apply_project(project_id):
    """普通用户申请加入项目。"""
    user = current_user()
    try:
        row = create_apply(project_id, user, _json())
        db.session.commit()
        return ok(participation_to_dict(row), '项目申请已提交，等待科研人员审核')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.post('/<int:participation_id>/accept')
@login_required
@permission_required('participation:apply')
def accept_project_invite(participation_id):
    """普通用户接受项目邀请。"""
    user = current_user()
    row = ProjectParticipation.query.get(participation_id)
    if not row:
        return fail('项目参与记录不存在', status=404)
    try:
        accept_invitation(row, user)
        db.session.commit()
        return ok(participation_to_dict(row), '已接受项目邀请')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.post('/<int:participation_id>/withdraw')
@login_required
@permission_required('participation:apply')
def withdraw_project(participation_id):
    """普通用户退出项目并撤回授权。"""
    user = current_user()
    row = ProjectParticipation.query.get(participation_id)
    if not row:
        return fail('项目参与记录不存在', status=404)
    try:
        withdraw_participation(row, user)
        db.session.commit()
        return ok(participation_to_dict(row), '已退出项目并撤回授权')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.get('/<int:participation_id>/datasets')
@login_required
@permission_required('participation:authorize')
def participation_datasets(participation_id):
    """普通用户查看某个项目参与记录下可授权的数据。"""
    user = current_user()
    row = get_participation_for_user(participation_id, user)
    if not row:
        return fail('项目参与记录不存在或无权访问', status=404)
    try:
        return ok(list_authorizable_datasets(row, user))
    except Exception as exc:
        return _handle_error(exc)


@bp.post('/<int:participation_id>/datasets/authorize')
@login_required
@permission_required('participation:authorize')
def authorize_participation_datasets(participation_id):
    """普通用户授权指定 EEG 数据给项目。"""
    user = current_user()
    row = get_participation_for_user(participation_id, user)
    if not row:
        return fail('项目参与记录不存在或无权访问', status=404)
    data = _json()
    try:
        rows = authorize_datasets(row, user, data.get('dataset_ids') or [], data.get('auth_scope') or 'all')
        db.session.commit()
        return ok([authorization_to_dict(item) for item in rows], '数据授权已保存')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.post('/authorizations/<int:auth_id>/revoke')
@login_required
@permission_required('participation:authorize')
def revoke_dataset_authorization(auth_id):
    """普通用户撤回某条数据授权。"""
    user = current_user()
    auth = ProjectDatasetAuthorization.query.get(auth_id)
    if not auth:
        return fail('授权记录不存在', status=404)
    try:
        revoke_authorization(auth, user)
        db.session.commit()
        return ok(authorization_to_dict(auth), '数据授权已撤回')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.get('/my-feedbacks')
@login_required
@permission_required('feedback:read')
def my_feedbacks():
    """普通用户查看科研人员给自己的项目反馈。"""
    user = current_user()
    return ok(list_user_feedbacks(user))


@bp.post('/projects/<int:project_id>/invite')
@login_required
@permission_required('participation:manage')
def invite_participant(project_id):
    """科研人员邀请普通用户加入项目。"""
    user = current_user()
    data = _json()
    user_id = data.get('user_id')
    if not user_id:
        return fail('请选择被邀请用户', status=400)
    try:
        row = invite_user(project_id, user_id, user, data)
        db.session.commit()
        return ok(participation_to_dict(row), '项目邀请已发送')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.get('/projects/<int:project_id>/participants')
@login_required
@permission_required('participation:manage')
def project_participants(project_id):
    """科研人员查看项目参与者。"""
    user = current_user()
    try:
        return ok(list_project_participants(project_id, user, request.args.get('status')))
    except Exception as exc:
        return _handle_error(exc)


@bp.post('/<int:participation_id>/approve')
@login_required
def approve_project_participant(participation_id):
    """科研人员审核通过项目申请。"""
    user = current_user()
    row = ProjectParticipation.query.get(participation_id)
    if not row:
        return fail('项目参与记录不存在', status=404)
    try:
        approve_participation(row, user, (_json()).get('review_comment') or '')
        db.session.commit()
        return ok(participation_to_dict(row), '操作成功：已通过')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.post('/<int:participation_id>/reject')
@login_required
def reject_project_participant(participation_id):
    """科研人员拒绝项目申请。"""
    user = current_user()
    row = ProjectParticipation.query.get(participation_id)
    if not row:
        return fail('项目参与记录不存在', status=404)
    try:
        reject_participation(row, user, (_json()).get('review_comment') or '')
        db.session.commit()
        return ok(participation_to_dict(row), '操作成功：已拒绝')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)


@bp.get('/projects/<int:project_id>/authorized-datasets')
@login_required
@permission_required('participation:manage')
def project_authorized_datasets(project_id):
    """科研人员查看项目授权数据。"""
    user = current_user()
    try:
        return ok(list_project_authorizations(project_id, user))
    except Exception as exc:
        return _handle_error(exc)


@bp.get('/projects/<int:project_id>/feedbacks')
@login_required
@permission_required('feedback:write')
def project_feedbacks(project_id):
    """科研人员查看项目反馈记录。"""
    user = current_user()
    try:
        return ok(list_project_feedbacks(project_id, user))
    except Exception as exc:
        return _handle_error(exc)


@bp.post('/<int:participation_id>/feedbacks')
@login_required
@permission_required('feedback:write')
def create_project_feedback(participation_id):
    """科研人员向某个项目参与者写反馈。"""
    user = current_user()
    row = ProjectParticipation.query.get(participation_id)
    if not row:
        return fail('项目参与记录不存在', status=404)
    try:
        feedback = create_feedback(row, user, _json())
        db.session.commit()
        return ok(feedback_to_dict(feedback), '项目反馈已发送')
    except Exception as exc:
        db.session.rollback()
        return _handle_error(exc)
