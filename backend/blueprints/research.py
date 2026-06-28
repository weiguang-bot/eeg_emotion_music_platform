"""
research.py

科研人员/管理员模块：实验项目、项目被试、被试档案、科研报告。

本版调整重点：
1. User 是登录身份，ResearchSubject 是实验身份，ExperimentProject 是科研任务；
2. 普通用户可自动拥有一个个人被试档案；
3. 被试不再强制属于某一个项目；
4. 项目和被试使用 project_subjects 多对多关联表；
5. 旧字段 research_subjects.project_id 保留兼容，不再作为唯一关系来源。
"""
from flask import Blueprint, request
from sqlalchemy import and_, or_, text

from extensions import db
from database.models import (
    EEGDataset,
    EmotionResult,
    ExperimentProject,
    InterventionRecord,
    MusicTrack,
    ProjectDatasetAuthorization,
    ProjectMember,
    ProjectParticipation,
    ProjectSubject,
    QualityReport,
    ResearchSubject,
    Report,
    User,
)
from services.subject_service import ensure_user_subject
from services.participation_service import cleanup_project_associations
from utils.response import ok, fail
from utils.security import (
    current_user,
    dataset_scope_query,
    is_admin,
    is_researcher,
    login_required,
    permission_required,
    user_project_ids,
)

bp = Blueprint('research', __name__, url_prefix='/api/research')


def _safe_strip(value):
    return value.strip() if isinstance(value, str) else ''


def _safe_int(value):
    return int(value) if str(value or '').strip().isdigit() else None


def _cleanup_invalid_project_relations(commit=False):
    """
    清理已经删除/归档/不存在项目留下的脏关联。

    解决：
    1. 项目删除后，被试管理“参与项目”列仍显示旧项目；
    2. 项目被删除后，项目成员、项目被试、数据授权和 EEG project_id 没有同步更新；
    3. 角色降级或历史数据造成的孤儿项目关系。

    该函数不删除 EEG 原始数据、不删除用户、不删除被试档案。
    """
    try:
        # 项目-被试关系：项目不存在或已删除/归档，直接删除关联。
        db.session.execute(text("""
            DELETE ps
            FROM project_subjects ps
            LEFT JOIN experiment_projects p ON ps.project_id = p.id
            WHERE p.id IS NULL OR p.status IN ('deleted', 'archived')
        """))

        # 项目成员关系：项目不存在或已删除/归档，直接删除关联。
        db.session.execute(text("""
            DELETE pm
            FROM project_members pm
            LEFT JOIN experiment_projects p ON pm.project_id = p.id
            WHERE p.id IS NULL OR p.status IN ('deleted', 'archived')
        """))

        # 被试表旧 project_id 字段：项目无效时置空。
        db.session.execute(text("""
            UPDATE research_subjects rs
            LEFT JOIN experiment_projects p ON rs.project_id = p.id
            SET rs.project_id = NULL
            WHERE rs.project_id IS NOT NULL
              AND (p.id IS NULL OR p.status IN ('deleted', 'archived'))
        """))

        # EEG 数据只解除项目绑定，不删除数据。
        db.session.execute(text("""
            UPDATE eeg_datasets d
            LEFT JOIN experiment_projects p ON d.project_id = p.id
            SET d.project_id = NULL
            WHERE d.project_id IS NOT NULL
              AND (p.id IS NULL OR p.status IN ('deleted', 'archived'))
        """))

        # 项目参与记录撤回。
        db.session.execute(text("""
            UPDATE project_participations pp
            LEFT JOIN experiment_projects p ON pp.project_id = p.id
            SET pp.status = 'withdrawn',
                pp.consent_status = 'revoked',
                pp.withdrawn_at = COALESCE(pp.withdrawn_at, NOW())
            WHERE p.id IS NULL OR p.status IN ('deleted', 'archived')
        """))

        # 数据授权记录撤回。
        db.session.execute(text("""
            UPDATE project_dataset_authorizations a
            LEFT JOIN experiment_projects p ON a.project_id = p.id
            SET a.auth_status = 'revoked',
                a.revoked_at = COALESCE(a.revoked_at, NOW())
            WHERE p.id IS NULL OR p.status IN ('deleted', 'archived')
        """))

        # 项目反馈记录：项目无效后不再保留为有效项目记录。
        db.session.execute(text("""
            DELETE pf
            FROM project_feedbacks pf
            LEFT JOIN experiment_projects p ON pf.project_id = p.id
            WHERE p.id IS NULL OR p.status IN ('deleted', 'archived')
        """))

        if commit:
            db.session.commit()
    except Exception as exc:
        db.session.rollback()
        print('[PROJECT CLEANUP] invalid project relation cleanup skipped:', exc)


def _project_query(user=None):
    user = user or current_user()
    q = ExperimentProject.query
    if is_admin(user):
        return q
    ids = user_project_ids(user) or []
    if not ids:
        return q.filter(False)
    return q.filter(ExperimentProject.id.in_(ids))


def _project_to_dict(row):
    owner = User.query.get(row.owner_id) if row.owner_id else None
    member_count = ProjectMember.query.filter_by(project_id=row.id).count()
    subject_count = ProjectSubject.query.filter_by(project_id=row.id).count()
    dataset_count = EEGDataset.query.filter_by(project_id=row.id).count()
    return {
        'id': row.id,
        'name': row.name,
        'code': row.code,
        'description': row.description,
        'owner_id': row.owner_id,
        'owner_name': owner.username if owner else '',
        'status': row.status,
        'start_date': row.start_date,
        'end_date': row.end_date,
        'member_count': member_count,
        'subject_count': subject_count,
        'dataset_count': dataset_count,
        'created_at': row.created_at.isoformat() if row.created_at else '',
    }


def _project_subject_link_to_dict(link):
    project = ExperimentProject.query.get(link.project_id) if link and link.project_id else None
    if not project or project.status in ['deleted', 'archived']:
        return None
    return {
        'id': link.id,
        'project_id': link.project_id,
        'project_name': project.name if project else '',
        'project_code': project.code if project else '',
        'project_subject_code': link.project_subject_code,
        'group_name': link.group_name,
        'enrollment_status': link.enrollment_status,
        'notes': link.notes,
        'created_at': link.created_at.isoformat() if link.created_at else '',
    }


def _subject_to_dict(row):
    """被试档案返回给前端的统一结构。"""
    creator = User.query.get(row.created_by) if row.created_by else None
    bind_user = User.query.get(row.user_id) if row.user_id else None

    links = ProjectSubject.query.filter_by(subject_id=row.id).all()
    projects = [item for item in [_project_subject_link_to_dict(link) for link in links] if item]

    # 兼容旧前端字段：project_id/project_name 取第一个关联项目；没有关联时用旧 project_id。
    primary_project_id = None
    primary_project_name = ''
    if projects:
        primary_project_id = projects[0].get('project_id')
        primary_project_name = projects[0].get('project_name') or ''
    elif getattr(row, 'project_id', None):
        project = ExperimentProject.query.get(row.project_id)
        if project and project.status not in ['deleted', 'archived']:
            primary_project_id = row.project_id
            primary_project_name = project.name if project else ''

    return {
        'id': row.id,
        'user_id': row.user_id,
        'bind_username': bind_user.username if bind_user else '',
        'project_id': primary_project_id,
        'project_name': primary_project_name,
        'subject_code': row.subject_code,
        'name': row.name,
        'gender': row.gender,
        'age': row.age,
        'notes': row.notes,
        'status': getattr(row, 'status', None) or 'active',
        'created_by': row.created_by,
        'created_by_name': creator.username if creator else '',
        'projects': projects,
        'project_names': '，'.join([p.get('project_name') for p in projects if p.get('project_name')]),
        'created_at': row.created_at.isoformat() if row.created_at else '',
    }


def _can_manage_project(project_id, user=None):
    if not project_id:
        return False
    user = user or current_user()
    if is_admin(user):
        return True
    ids = user_project_ids(user) or []
    return int(project_id) in ids


def _can_access_subject(subject, user=None):
    """判断当前用户是否能访问某个被试档案。"""
    user = user or current_user()
    if not subject:
        return False
    if is_admin(user):
        return True
    if subject.user_id == user.id:
        return True
    if subject.created_by == user.id:
        return True

    ids = user_project_ids(user) or []
    if ids:
        linked = ProjectSubject.query.filter(
            ProjectSubject.subject_id == subject.id,
            ProjectSubject.project_id.in_(ids)
        ).first()
        return linked is not None
    return False


def _subject_scope_query(user=None):
    """被试档案统一数据隔离。"""
    user = user or current_user()
    q = ResearchSubject.query.filter(ResearchSubject.status != 'deleted')

    if is_admin(user):
        return q

    ids = user_project_ids(user) or []
    conditions = [
        ResearchSubject.user_id == user.id,
        ResearchSubject.created_by == user.id,
    ]
    if ids:
        linked_subject_ids = db.session.query(ProjectSubject.subject_id).filter(
            ProjectSubject.project_id.in_(ids)
        )
        conditions.append(ResearchSubject.id.in_(linked_subject_ids))

    return q.filter(or_(*conditions))


@bp.get('/projects/options')
@login_required
@permission_required('project:read')
def project_options():
    _cleanup_invalid_project_relations(commit=True)
    rows = _project_query().filter(ExperimentProject.status.notin_(['deleted', 'archived'])).order_by(ExperimentProject.id.desc()).all()
    return ok([{'id': r.id, 'name': r.name, 'code': r.code} for r in rows])


@bp.get('/projects')
@login_required
@permission_required('project:read')
def list_projects():
    _cleanup_invalid_project_relations(commit=True)
    keyword = _safe_strip(request.args.get('keyword'))
    q = _project_query().filter(ExperimentProject.status.notin_(['deleted', 'archived']))
    if keyword:
        like = f'%{keyword}%'
        q = q.filter(or_(
            ExperimentProject.name.like(like),
            ExperimentProject.code.like(like),
            ExperimentProject.description.like(like)
        ))
    rows = q.order_by(ExperimentProject.id.desc()).limit(200).all()
    return ok([_project_to_dict(r) for r in rows])


@bp.post('/projects')
@login_required
@permission_required('project:manage')
def create_project():
    user = current_user()
    data = request.get_json(force=True, silent=True) or {}
    name = _safe_strip(data.get('name'))
    code = _safe_strip(data.get('code'))
    if not name:
        return fail('项目名称不能为空', status=400)
    if not code:
        code = f'PRJ-{user.id}-{ExperimentProject.query.count() + 1}'
    if ExperimentProject.query.filter_by(code=code).first():
        return fail('项目编号已存在', status=409)
    row = ExperimentProject(
        name=name,
        code=code,
        description=_safe_strip(data.get('description')),
        owner_id=user.id,
        status=data.get('status') or 'active',
        start_date=_safe_strip(data.get('start_date')),
        end_date=_safe_strip(data.get('end_date')),
    )
    db.session.add(row)
    db.session.flush()
    db.session.add(ProjectMember(project_id=row.id, user_id=user.id, member_role='owner'))
    db.session.commit()
    return ok(_project_to_dict(row), '实验项目创建成功')


@bp.put('/projects/<int:project_id>')
@login_required
@permission_required('project:manage')
def update_project(project_id):
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)
    row = ExperimentProject.query.get(project_id)
    if not row:
        return fail('项目不存在', status=404)
    data = request.get_json(force=True, silent=True) or {}
    for field in ['name', 'code', 'description', 'status', 'start_date', 'end_date']:
        if field in data:
            setattr(row, field, _safe_strip(data.get(field)) if field != 'status' else (data.get(field) or 'active'))
    db.session.commit()
    return ok(_project_to_dict(row), '实验项目信息已更新')


@bp.delete('/projects/<int:project_id>')
@login_required
@permission_required('project:manage')
def delete_project(project_id):
    """归档实验项目，并同步清理项目成员、项目被试和数据授权关系。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)
    row = ExperimentProject.query.get(project_id)
    if not row:
        return fail('项目不存在', status=404)

    cleanup_project_associations(project_id, mark_project_deleted=True)
    db.session.commit()
    return ok({'id': project_id}, '实验项目已归档，相关项目关联已同步清理')


@bp.get('/subjects/self')
@login_required
def my_subject_profile():
    """当前用户的个人被试档案。普通用户页面使用。"""
    user = current_user()
    subject = ensure_user_subject(user)
    return ok(_subject_to_dict(subject))


@bp.get('/subjects')
@login_required
@permission_required('subject:read')
def list_subjects():
    """
    被试档案列表。
    普通用户：自己的个人被试档案；
    科研人员：自己创建的被试 + 自己项目下的被试；
    管理员：全部被试元信息。
    """
    _cleanup_invalid_project_relations(commit=True)
    keyword = _safe_strip(request.args.get('keyword'))
    project_id = _safe_int(request.args.get('project_id'))
    q = _subject_scope_query()

    if project_id:
        if not _can_manage_project(project_id):
            return fail('项目不存在或无权访问', status=404)
        q = q.join(ProjectSubject, ProjectSubject.subject_id == ResearchSubject.id).filter(
            ProjectSubject.project_id == project_id
        )

    if keyword:
        like = f'%{keyword}%'
        q = q.filter(or_(
            ResearchSubject.subject_code.like(like),
            ResearchSubject.name.like(like),
            ResearchSubject.notes.like(like)
        ))

    rows = q.order_by(ResearchSubject.id.desc()).limit(300).all()
    return ok([_subject_to_dict(r) for r in rows])


@bp.post('/subjects')
@login_required
@permission_required('subject:manage')
def create_subject():
    """
    创建被试档案。

    project_id 可选：
    - 不传：只创建独立被试档案；
    - 传入：创建被试档案后，同时加入 project_subjects。
    """
    user = current_user()
    data = request.get_json(force=True, silent=True) or {}
    project_id = _safe_int(data.get('project_id'))
    subject_code = _safe_strip(data.get('subject_code'))

    if not subject_code:
        subject_code = f'SUB-{ResearchSubject.query.count() + 1:04d}'

    existed = ResearchSubject.query.filter(
        ResearchSubject.subject_code == subject_code,
        ResearchSubject.status != 'deleted'
    ).first()
    if existed:
        return fail('被试编号已存在', status=409)

    if project_id and not _can_manage_project(project_id, user):
        return fail('项目不存在或无权访问', status=404)

    row = ResearchSubject(
        project_id=project_id,  # 兼容字段：新关系仍以 ProjectSubject 为准。
        subject_code=subject_code,
        name=_safe_strip(data.get('name')),
        gender=_safe_strip(data.get('gender')),
        age=int(data.get('age')) if str(data.get('age') or '').strip().isdigit() else None,
        notes=_safe_strip(data.get('notes')),
        status='active',
        created_by=user.id,
    )
    db.session.add(row)
    db.session.flush()

    if project_id:
        link = ProjectSubject(
            project_id=project_id,
            subject_id=row.id,
            project_subject_code=_safe_strip(data.get('project_subject_code')) or subject_code,
            group_name=_safe_strip(data.get('group_name')),
            enrollment_status=data.get('enrollment_status') or 'enrolled',
            notes=_safe_strip(data.get('project_notes'))
        )
        db.session.add(link)

    db.session.commit()
    return ok(_subject_to_dict(row), '被试创建成功')


@bp.put('/subjects/<int:subject_id>')
@login_required
@permission_required('subject:manage')
def update_subject(subject_id):
    row = ResearchSubject.query.get(subject_id)
    if not row or not _can_access_subject(row):
        return fail('被试不存在或无权访问', status=404)

    data = request.get_json(force=True, silent=True) or {}
    for field in ['subject_code', 'name', 'gender', 'notes', 'status']:
        if field in data:
            setattr(row, field, _safe_strip(data.get(field)))
    if 'age' in data:
        row.age = int(data.get('age')) if str(data.get('age') or '').strip().isdigit() else None

    db.session.commit()
    return ok(_subject_to_dict(row), '被试信息已更新')


@bp.delete('/subjects/<int:subject_id>')
@login_required
@permission_required('subject:manage')
def delete_subject(subject_id):
    row = ResearchSubject.query.get(subject_id)
    if not row or not _can_access_subject(row):
        return fail('被试不存在或无权访问', status=404)

    row.status = 'deleted'
    ProjectSubject.query.filter_by(subject_id=row.id).delete()
    db.session.commit()
    return ok({'id': subject_id}, '被试已删除')


@bp.get('/projects/<int:project_id>/subjects')
@login_required
@permission_required('subject:read')
def list_project_subjects(project_id):
    """查询某个项目下的被试。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    rows = ResearchSubject.query.join(
        ProjectSubject,
        ProjectSubject.subject_id == ResearchSubject.id
    ).filter(
        ProjectSubject.project_id == project_id,
        ResearchSubject.status != 'deleted'
    ).order_by(ResearchSubject.id.desc()).all()
    return ok([_subject_to_dict(r) for r in rows])


@bp.post('/projects/<int:project_id>/subjects')
@login_required
@permission_required('subject:manage')
def add_subject_to_project(project_id):
    """把已有被试加入项目。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    data = request.get_json(force=True, silent=True) or {}
    subject_id = _safe_int(data.get('subject_id'))
    if not subject_id:
        return fail('请选择被试', status=400)

    subject = ResearchSubject.query.get(subject_id)
    if not subject or subject.status == 'deleted':
        return fail('被试不存在', status=404)
    if not _can_access_subject(subject):
        return fail('无权访问该被试', status=403)

    existed = ProjectSubject.query.filter_by(project_id=project_id, subject_id=subject_id).first()
    if existed:
        return fail('该被试已经在项目中', status=409)

    link = ProjectSubject(
        project_id=project_id,
        subject_id=subject_id,
        project_subject_code=_safe_strip(data.get('project_subject_code')) or subject.subject_code,
        group_name=_safe_strip(data.get('group_name')),
        enrollment_status=data.get('enrollment_status') or 'enrolled',
        notes=_safe_strip(data.get('notes'))
    )
    db.session.add(link)

    if not subject.project_id:
        subject.project_id = project_id

    db.session.commit()
    return ok(_subject_to_dict(subject), '被试已加入项目')


@bp.delete('/projects/<int:project_id>/subjects/<int:subject_id>')
@login_required
@permission_required('subject:manage')
def remove_subject_from_project(project_id, subject_id):
    """从项目中移除被试，不删除被试档案。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    link = ProjectSubject.query.filter_by(project_id=project_id, subject_id=subject_id).first()
    if not link:
        return fail('项目被试关系不存在', status=404)

    db.session.delete(link)
    db.session.commit()
    return ok({'project_id': project_id, 'subject_id': subject_id}, '已从项目移除被试')


@bp.get('/reports')
@login_required
@permission_required('report:research')
def research_reports():
    user = current_user()
    q = Report.query.outerjoin(EEGDataset, Report.dataset_id == EEGDataset.id)
    if not is_admin(user):
        ids = user_project_ids(user) or []
        cond = Report.user_id == user.id
        if ids:
            cond = or_(cond, EEGDataset.project_id.in_(ids))
        q = q.filter(cond)
    rows = q.order_by(Report.id.desc()).limit(200).all()
    data = []
    for r in rows:
        ds = EEGDataset.query.get(r.dataset_id) if r.dataset_id else None
        data.append({
            'id': r.id,
            'user_id': r.user_id,
            'dataset_id': r.dataset_id,
            'dataset_filename': ds.filename if ds else '',
            'project_id': ds.project_id if ds else None,
            'subject_code': ds.subject_code if ds else '',
            'report_type': r.report_type,
            'title': r.title,
            'file_path': r.file_path,
            'download_url': f'/api/reports/download/{r.id}',
            'created_at': r.created_at.isoformat() if r.created_at else '',
        })
    return ok(data)


@bp.get('/datasets')
@login_required
@permission_required('eeg:read')
def research_datasets():
    rows = dataset_scope_query().order_by(EEGDataset.id.desc()).limit(300).all()
    data = []
    for r in rows:
        project = ExperimentProject.query.get(r.project_id) if r.project_id else None
        subject = ResearchSubject.query.get(r.subject_id) if r.subject_id else None
        data.append({
            'id': r.id,
            'filename': r.filename,
            'project_id': r.project_id,
            'project_name': project.name if project else '',
            'subject_id': r.subject_id,
            'subject_name': subject.name if subject else '',
            'subject_code': r.subject_code,
            'session_name': r.session_name,
            'status': r.status,
            'created_at': r.created_at.isoformat() if r.created_at else '',
        })
    return ok(data)


# =============================================================================
# 项目详情中心：把“项目-被试-数据-质控-情绪识别-干预-报告”串成科研闭环
# =============================================================================

def _dt(value):
    """统一时间格式，避免前端处理 datetime 对象。"""
    return value.isoformat() if value else ''


def _project_subject_refs(project_id):
    """
    获取项目下被试的 subject_id 和 subject_code。

    说明：
    旧数据可能只保存了 subject_code，没有保存 subject_id。
    所以项目详情中心同时支持：
    1. 按 subject_id 关联；
    2. 按 subject_code 兜底关联。
    """
    rows = (
        ResearchSubject.query
        .join(ProjectSubject, ProjectSubject.subject_id == ResearchSubject.id)
        .filter(
            ProjectSubject.project_id == int(project_id),
            ResearchSubject.status != 'deleted'
        )
        .all()
    )
    subject_ids = [row.id for row in rows if row.id]
    subject_codes = [row.subject_code for row in rows if row.subject_code]
    return subject_ids, subject_codes


def _project_dataset_query(project_id):
    """
    项目数据查询。

    本版修正点：
    1. 普通用户个人 EEG 数据必须显式授权到该项目后，科研人员/管理员才能在项目详情中心看到；
    2. 不再因为“被试加入项目”就自动暴露该被试名下全部历史数据；
    3. 科研人员/管理员自己上传并明确绑定 project_id 的项目数据，仍属于项目业务数据，可直接显示；
    4. 这样项目详情中心的数据来源更清晰：项目自有数据 + 用户授权数据。
    """
    project_id = int(project_id)

    # 普通用户显式授权给该项目的具体 EEG 数据。
    auth_dataset_ids = [
        row[0]
        for row in ProjectDatasetAuthorization.query.with_entities(ProjectDatasetAuthorization.dataset_id).filter_by(
            project_id=project_id,
            auth_status='authorized'
        ).all()
    ]

    # 科研人员/管理员上传并绑定到该项目的数据，视为项目自有数据。
    staff_user_ids = [
        row[0]
        for row in User.query.with_entities(User.id).filter(User.role.in_(['researcher', 'admin'])).all()
    ]

    conditions = []
    if staff_user_ids:
        conditions.append(and_(
            EEGDataset.project_id == project_id,
            EEGDataset.user_id.in_(staff_user_ids)
        ))

    if auth_dataset_ids:
        conditions.append(EEGDataset.id.in_(auth_dataset_ids))

    if not conditions:
        return EEGDataset.query.filter(False)

    return EEGDataset.query.filter(or_(*conditions))


def _project_dataset_ids(project_id):
    rows = _project_dataset_query(project_id).with_entities(EEGDataset.id).all()
    # 去重，避免同一条数据同时满足 project_id 和 subject_id 条件。
    return sorted({r[0] for r in rows})


def _latest_quality(dataset_id):
    return (
        QualityReport.query
        .filter_by(dataset_id=dataset_id)
        .order_by(QualityReport.id.desc())
        .first()
    )


def _latest_emotion(dataset_id):
    return (
        EmotionResult.query
        .filter_by(dataset_id=dataset_id)
        .order_by(EmotionResult.id.desc())
        .first()
    )


def _quality_to_dict(row, dataset=None):
    if not row:
        return None
    dataset = dataset or EEGDataset.query.get(row.dataset_id) if getattr(row, 'dataset_id', None) else None
    subject = ResearchSubject.query.get(dataset.subject_id) if dataset and dataset.subject_id else None
    return {
        'id': row.id,
        'dataset_id': row.dataset_id,
        'dataset_filename': dataset.filename if dataset else '',
        'subject_id': dataset.subject_id if dataset else None,
        'subject_code': dataset.subject_code if dataset else '',
        'subject_name': subject.name if subject else '',
        'score': getattr(row, 'score', None),
        'level': getattr(row, 'level', ''),
        'is_usable': getattr(row, 'is_usable', None),
        'abnormal_channels': getattr(row, 'abnormal_channels', ''),
        'artifact_summary': getattr(row, 'artifact_summary', ''),
        'suggestion': getattr(row, 'suggestion', ''),
        'metrics_json': getattr(row, 'metrics_json', None),
        'created_at': _dt(getattr(row, 'created_at', None)),
    }


def _emotion_to_dict(row, dataset=None):
    if not row:
        return None
    dataset = dataset or EEGDataset.query.get(row.dataset_id) if getattr(row, 'dataset_id', None) else None
    subject = ResearchSubject.query.get(dataset.subject_id) if dataset and dataset.subject_id else None
    return {
        'id': row.id,
        'dataset_id': row.dataset_id,
        'dataset_filename': dataset.filename if dataset else '',
        'subject_id': dataset.subject_id if dataset else None,
        'subject_code': dataset.subject_code if dataset else '',
        'subject_name': subject.name if subject else '',
        'emotion_label': row.emotion_label,
        'valence': row.valence,
        'arousal': row.arousal,
        'risk_level': row.risk_level,
        'confidence': row.confidence,
        'model_version': row.model_version,
        'explanation': row.explanation,
        'created_at': _dt(row.created_at),
    }


def _dataset_project_to_dict(row):
    subject = ResearchSubject.query.get(row.subject_id) if row.subject_id else None
    if not subject and row.subject_code:
        subject = ResearchSubject.query.filter(
            ResearchSubject.subject_code == row.subject_code,
            ResearchSubject.status != 'deleted'
        ).first()
    owner = User.query.get(row.user_id) if row.user_id else None
    q = _latest_quality(row.id)
    e = _latest_emotion(row.id)
    return {
        'id': row.id,
        'filename': row.filename,
        'user_id': row.user_id,
        'owner_name': owner.username if owner else '',
        'project_id': row.project_id,
        'subject_id': row.subject_id,
        'subject_code': row.subject_code,
        'subject_name': subject.name if subject else '',
        'session_name': row.session_name,
        'dataset_type': row.dataset_type,
        'display_type': row.display_type,
        'status': row.status,
        'label_info': row.label_info,
        'quality_score': getattr(q, 'score', None) if q else None,
        'quality_level': getattr(q, 'level', '') if q else '',
        'emotion_label': getattr(e, 'emotion_label', '') if e else '',
        'emotion_confidence': getattr(e, 'confidence', None) if e else None,
        'created_at': _dt(row.created_at),
    }


def _intervention_to_project_dict(row):
    er = EmotionResult.query.get(row.emotion_result_id) if row.emotion_result_id else None
    ds = EEGDataset.query.get(er.dataset_id) if er and er.dataset_id else None
    subject = ResearchSubject.query.get(ds.subject_id) if ds and ds.subject_id else None
    user = User.query.get(row.user_id) if row.user_id else None

    track_ids = []
    if row.track_ids:
        for item in str(row.track_ids).split(','):
            if str(item).strip().isdigit():
                track_ids.append(int(item))
    tracks = MusicTrack.query.filter(MusicTrack.id.in_(track_ids)).all() if track_ids else []

    return {
        'id': row.id,
        'user_id': row.user_id,
        'username': user.username if user else '',
        'emotion_result_id': row.emotion_result_id,
        'dataset_id': ds.id if ds else None,
        'dataset_filename': ds.filename if ds else '',
        'subject_id': ds.subject_id if ds else None,
        'subject_code': ds.subject_code if ds else '',
        'subject_name': subject.name if subject else '',
        'emotion_label': er.emotion_label if er else '',
        'confidence': er.confidence if er else None,
        'track_ids': row.track_ids,
        'track_names': '，'.join([item.title for item in tracks]),
        'plan_name': row.plan_name,
        'duration_minutes': row.duration_minutes,
        'before_score': row.before_score,
        'after_score': row.after_score,
        'feedback': row.feedback,
        'created_at': _dt(row.created_at),
    }


def _report_to_project_dict(row):
    ds = EEGDataset.query.get(row.dataset_id) if row.dataset_id else None
    subject = ResearchSubject.query.get(ds.subject_id) if ds and ds.subject_id else None
    user = User.query.get(row.user_id) if row.user_id else None
    return {
        'id': row.id,
        'user_id': row.user_id,
        'username': user.username if user else '',
        'dataset_id': row.dataset_id,
        'dataset_filename': ds.filename if ds else '',
        'subject_id': ds.subject_id if ds else None,
        'subject_code': ds.subject_code if ds else '',
        'subject_name': subject.name if subject else '',
        'report_type': row.report_type,
        'title': row.title,
        'file_path': row.file_path,
        'download_url': f'/api/reports/download/{row.id}',
        'created_at': _dt(row.created_at),
    }


@bp.get('/projects/<int:project_id>/overview')
@login_required
@permission_required('project:read')
def project_overview(project_id):
    """项目概览：用于前端项目详情页顶部统计。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    project = ExperimentProject.query.get(project_id)
    if not project or project.status in ['deleted', 'archived']:
        return fail('项目不存在', status=404)

    dataset_ids = _project_dataset_ids(project_id)
    dataset_count = len(dataset_ids)
    subject_count = ProjectSubject.query.filter_by(project_id=project_id).count()
    quality_count = QualityReport.query.filter(QualityReport.dataset_id.in_(dataset_ids)).count() if dataset_ids else 0
    emotion_count = EmotionResult.query.filter(EmotionResult.dataset_id.in_(dataset_ids)).count() if dataset_ids else 0
    report_count = Report.query.filter(Report.dataset_id.in_(dataset_ids)).count() if dataset_ids else 0
    intervention_count = 0
    if dataset_ids:
        intervention_count = (
            InterventionRecord.query
            .join(EmotionResult, InterventionRecord.emotion_result_id == EmotionResult.id)
            .filter(EmotionResult.dataset_id.in_(dataset_ids))
            .count()
        )

    latest_dataset = (
        _project_dataset_query(project_id)
        .order_by(EEGDataset.created_at.desc())
        .first()
    )
    latest_emotion = (
        EmotionResult.query
        .filter(EmotionResult.dataset_id.in_(dataset_ids))
        .order_by(EmotionResult.created_at.desc())
        .first()
    ) if dataset_ids else None

    # 情绪分布，便于项目概览展示整体趋势。
    emotion_rows = EmotionResult.query.filter(EmotionResult.dataset_id.in_(dataset_ids)).all() if dataset_ids else []
    emotion_distribution = {}
    for item in emotion_rows:
        key = item.emotion_label or '未知'
        emotion_distribution[key] = emotion_distribution.get(key, 0) + 1

    return ok({
        'project': _project_to_dict(project),
        'subject_count': subject_count,
        'dataset_count': dataset_count,
        'quality_count': quality_count,
        'emotion_count': emotion_count,
        'intervention_count': intervention_count,
        'report_count': report_count,
        'latest_dataset_time': _dt(latest_dataset.created_at) if latest_dataset else '',
        'latest_emotion_time': _dt(latest_emotion.created_at) if latest_emotion else '',
        'emotion_distribution': emotion_distribution,
    })


@bp.get('/projects/<int:project_id>/datasets')
@login_required
@permission_required('eeg:read')
def project_datasets(project_id):
    """项目下 EEG 数据列表。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    subject_id = _safe_int(request.args.get('subject_id'))
    q = _project_dataset_query(project_id)
    if subject_id:
        q = q.filter(EEGDataset.subject_id == subject_id)
    rows = q.order_by(EEGDataset.id.desc()).limit(500).all()
    return ok([_dataset_project_to_dict(row) for row in rows])


@bp.get('/projects/<int:project_id>/subjects/<int:subject_id>/datasets')
@login_required
@permission_required('eeg:read')
def project_subject_datasets(project_id, subject_id):
    """项目内某个被试的 EEG 数据列表。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    link = ProjectSubject.query.filter_by(project_id=project_id, subject_id=subject_id).first()
    if not link:
        return fail('该被试不属于当前项目', status=404)

    rows = (
        _project_dataset_query(project_id)
        .filter(EEGDataset.subject_id == subject_id)
        .order_by(EEGDataset.id.desc())
        .limit(300)
        .all()
    )
    return ok([_dataset_project_to_dict(row) for row in rows])


@bp.get('/projects/<int:project_id>/quality')
@login_required
@permission_required('quality:read')
def project_quality_records(project_id):
    """项目下全部质量评价记录。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    dataset_ids = _project_dataset_ids(project_id)
    if not dataset_ids:
        return ok([])

    rows = (
        QualityReport.query
        .filter(QualityReport.dataset_id.in_(dataset_ids))
        .order_by(QualityReport.id.desc())
        .limit(500)
        .all()
    )
    return ok([_quality_to_dict(row) for row in rows])


@bp.get('/projects/<int:project_id>/emotions')
@login_required
@permission_required('emotion:read')
def project_emotion_records(project_id):
    """项目下全部情绪识别结果。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    dataset_ids = _project_dataset_ids(project_id)
    if not dataset_ids:
        return ok([])

    rows = (
        EmotionResult.query
        .filter(EmotionResult.dataset_id.in_(dataset_ids))
        .order_by(EmotionResult.id.desc())
        .limit(500)
        .all()
    )
    return ok([_emotion_to_dict(row) for row in rows])


@bp.get('/projects/<int:project_id>/interventions')
@login_required
@permission_required('intervention:read')
def project_intervention_records(project_id):
    """项目下全部音乐干预记录。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    dataset_ids = _project_dataset_ids(project_id)
    if not dataset_ids:
        return ok([])

    rows = (
        InterventionRecord.query
        .join(EmotionResult, InterventionRecord.emotion_result_id == EmotionResult.id)
        .filter(EmotionResult.dataset_id.in_(dataset_ids))
        .order_by(InterventionRecord.id.desc())
        .limit(500)
        .all()
    )
    return ok([_intervention_to_project_dict(row) for row in rows])


@bp.get('/projects/<int:project_id>/reports')
@login_required
@permission_required('report:research')
def project_reports(project_id):
    """项目下全部报告。"""
    if not _can_manage_project(project_id):
        return fail('项目不存在或无权访问', status=404)

    dataset_ids = _project_dataset_ids(project_id)
    if not dataset_ids:
        return ok([])

    rows = (
        Report.query
        .filter(Report.dataset_id.in_(dataset_ids))
        .order_by(Report.id.desc())
        .limit(500)
        .all()
    )
    return ok([_report_to_project_dict(row) for row in rows])
