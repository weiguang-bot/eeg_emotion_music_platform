"""音乐广场接口层：只返回当前用户可访问的公共歌曲和本人歌曲。"""
from flask import Blueprint, request

from database.models import MusicPlaylist, MusicPlaylistItem, MusicTrack
from services.music_library_service import (
    build_default_playlists,
    can_access_track,
    get_music_categories,
    music_track_scope_query,
    query_tracks,
    track_to_dict,
)
from utils.response import ok, fail
from utils.security import current_user, login_required, permission_required, role_required

bp = Blueprint("music_discovery", __name__, url_prefix="/api/music/discovery")


# 获取音乐目录
@bp.get("/categories")
@login_required
@permission_required('music:discover')
def categories():
    return ok(get_music_categories())

# 获取指定类别下的歌曲列表
@bp.get("/category/<category>")
@login_required
@permission_required('music:discover')
def category_tracks(category: str):
    limit = int(request.args.get("limit", 50))
    tracks = query_tracks(category=category, limit=limit, user=current_user())
    return ok([track_to_dict(x) for x in tracks])


# 按照关键词或类别搜索歌曲
@bp.get("/search")
@login_required
@permission_required('music:discover')
def search_tracks():
    keyword = request.args.get("keyword")
    category = request.args.get("category")
    limit = int(request.args.get("limit", 50))
    tracks = query_tracks(category=category, keyword=keyword, limit=limit, user=current_user())
    return ok([track_to_dict(x) for x in tracks])

# 用户隔离去查询歌曲
@bp.get("/recent")
@login_required
@permission_required('music:discover')
def recent_tracks():
    limit = int(request.args.get("limit", 30))
    tracks = music_track_scope_query(user=current_user(), active_only=True).order_by(MusicTrack.id.desc()).limit(limit).all()
    return ok([track_to_dict(x) for x in tracks])


# 用户隔离去查询热门歌曲
@bp.get("/popular")
@login_required
@permission_required('music:discover')
def popular_tracks():
    limit = int(request.args.get("limit", 30))
    tracks = music_track_scope_query(user=current_user(), active_only=True).order_by(MusicTrack.play_count.desc(), MusicTrack.id.desc()).limit(limit).all()
    return ok([track_to_dict(x) for x in tracks])


@bp.post("/playlists/default")
@role_required('researcher', 'admin')
def create_default_playlists():
    """补齐系统默认歌单。仅科研人员/管理员可触发。"""
    try:
        result = build_default_playlists()
    except Exception as exc:
        return fail(str(exc), status=400)
    return ok(result, "默认歌单已生成")


# 列出所有音乐歌单
@bp.get("/playlists")
@login_required
@permission_required('music:discover')
def playlists():
    rows = MusicPlaylist.query.order_by(MusicPlaylist.id.desc()).all()
    return ok([
        {
            "id": x.id,
            "name": x.name,
            "description": x.description,
            "playlist_type": x.playlist_type,
            "category": x.category,
            "cover_path": x.cover_path,
            "created_at": x.created_at.isoformat() if x.created_at else None,
        }
        for x in rows
    ])

# 获取某个音乐歌单的信息
@bp.get("/playlists/<int:playlist_id>")
@login_required
@permission_required('music:discover')
def playlist_detail(playlist_id: int):
    playlist = MusicPlaylist.query.get(playlist_id)
    if not playlist:
        return fail("歌单不存在", status=404)
    items = MusicPlaylistItem.query.filter_by(playlist_id=playlist_id).order_by(MusicPlaylistItem.sort_order.asc(), MusicPlaylistItem.id.asc()).all()
    tracks = []
    user = current_user()
    for item in items:
        track = MusicTrack.query.get(item.music_id)
        if track and track.status == "active" and can_access_track(track, user, manage=False):
            tracks.append(track_to_dict(track))
    return ok({
        "id": playlist.id,
        "name": playlist.name,
        "description": playlist.description,
        "playlist_type": playlist.playlist_type,
        "category": playlist.category,
        "tracks": tracks,
    })
