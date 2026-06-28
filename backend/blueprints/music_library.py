"""
music_library.py

音乐库接口层。
角色规则：
- 普通用户：只能浏览公共曲库和自己的歌曲，不能上传/管理歌曲；
- 科研人员：可上传和管理自己上传的歌曲；
- 管理员：可查看和管理全部歌曲。
"""
from flask import Blueprint, request, send_file

from extensions import db
from database.models import MusicTrack
from services.music_library_service import (
    analyze_existing_track,
    can_access_track,
    create_music_track,
    get_music_categories,
    music_track_scope_query,
    query_tracks,
    track_to_dict,
    update_music_track,
)
from utils.response import ok, fail
from utils.security import current_user, login_required, permission_required

bp = Blueprint("music_library", __name__, url_prefix="/api/music/library")


@bp.get("/categories")
@login_required
@permission_required('music:discover')
def categories():
    return ok(get_music_categories())

# 上传歌曲
@bp.post("/upload")
@login_required
@permission_required('music:upload')
def upload_music():
    """上传歌曲并自动分析，歌曲归属当前登录用户。"""
    file = request.files.get("file")
    try:
        track = create_music_track(file, request.form, user=current_user())
    except Exception as exc:
        db.session.rollback()
        return fail(str(exc), status=400)
    return ok(track_to_dict(track), "歌曲上传并分析完成")


# 在隔离用户后，搜索歌曲
@bp.get("/tracks")
@login_required
@permission_required('music:discover')
def tracks():
    category = request.args.get("category")
    keyword = request.args.get("keyword")
    limit = int(request.args.get("limit", 50))
    rows = query_tracks(category=category, keyword=keyword, limit=limit, user=current_user())
    return ok([track_to_dict(x) for x in rows])


# 获取隔离用户的第一首歌曲
@bp.get("/tracks/latest")
@login_required
@permission_required('music:discover')
def latest_track():
    track = music_track_scope_query(user=current_user(), active_only=True).order_by(MusicTrack.id.desc()).first()
    if not track:
        return ok(None, "暂无歌曲")
    return ok(track_to_dict(track))

# 歌曲详情
@bp.get("/tracks/<int:music_id>")
@login_required
@permission_required('music:discover')
def get_track(music_id: int):
    """歌曲详情。"""
    track = MusicTrack.query.get(music_id)
    if not track or not can_access_track(track, current_user(), manage=False):
        return fail("歌曲不存在或无权访问", status=404)
    return ok(track_to_dict(track))

# 修改歌曲
@bp.put("/tracks/<int:music_id>")
@login_required
@permission_required('music:manage_own')
def update_track(music_id: int):
    track = MusicTrack.query.get(music_id)
    if not track or not can_access_track(track, current_user(), manage=True):
        return fail("歌曲不存在或无权修改", status=404)
    payload = request.get_json(force=True, silent=True) or {}
    try:
        track = update_music_track(music_id, payload)
    except Exception as exc:
        db.session.rollback()
        return fail(str(exc), status=400)
    return ok(track_to_dict(track), "歌曲信息已更新")


# 删除歌曲
@bp.delete("/tracks/<int:music_id>")
@login_required
@permission_required('music:manage_own')
def delete_track(music_id: int):
    track = MusicTrack.query.get(music_id)
    if not track or not can_access_track(track, current_user(), manage=True):
        return fail("歌曲不存在或无权删除", status=404)
    track.status = "inactive"
    db.session.commit()
    return ok({"id": music_id}, "歌曲已下架")

# 分析歌曲
@bp.post("/tracks/<int:music_id>/analyze")
@login_required
@permission_required('music:manage_own')
def analyze_track(music_id: int):
    track = MusicTrack.query.get(music_id)
    if not track or not can_access_track(track, current_user(), manage=True):
        return fail("歌曲不存在或无权分析", status=404)
    payload = request.get_json(force=True, silent=True) or {}
    try:
        track = analyze_existing_track(music_id, user_category=payload.get("user_category"))
    except Exception as exc:
        db.session.rollback()
        return fail(str(exc), status=400)
    return ok(track_to_dict(track), "歌曲重新分析完成")

# 下载歌曲
@bp.get("/file/<int:music_id>")
@login_required
@permission_required('music:discover')
def music_file(music_id: int):
    """本地音频文件播放/下载。"""
    track = MusicTrack.query.get(music_id)
    if not track or not can_access_track(track, current_user(), manage=False):
        return fail("歌曲不存在或无权访问", status=404)
    if not track.file_path:
        return fail("该歌曲没有本地文件", status=404)
    return send_file(track.file_path, mimetype=track.mime_type or "audio/mpeg", as_attachment=False)
