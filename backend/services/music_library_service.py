"""
music_library_service.py

歌曲库管理服务：负责上传保存、音频分析、歌曲入库、列表展示和播放地址生成。
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from sqlalchemy import or_

from flask import current_app
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from extensions import db
from database.models import MusicFeature, MusicPlaylist, MusicPlaylistItem, MusicTrack
from services.audio_feature_service import CATEGORY_META, build_music_analysis

ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"}


def _music_upload_root() -> Path:
    root = Path(current_app.config.get("MUSIC_UPLOAD_FOLDER", Path(current_app.root_path) / "music_uploads"))
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_text(value, default="") -> str:
    value = value if value is not None else default
    return str(value).strip()


def get_music_categories() -> List[Dict]:
    """返回系统支持的调节型音乐分类。"""
    return [
        {"name": name, "tag": meta["tag"], "description": meta["desc"]}
        for name, meta in CATEGORY_META.items()
    ]


def save_uploaded_music(file: FileStorage) -> Dict:
    """保存上传的音频文件，返回文件信息。"""
    if not file or not file.filename:
        raise ValueError("请先选择音乐文件")

    original_filename = file.filename
    suffix = Path(original_filename).suffix.lower()
    if suffix not in ALLOWED_AUDIO_EXTENSIONS:
        raise ValueError(f"不支持的音乐格式：{suffix}，请上传 mp3/wav/flac/m4a/ogg/aac")

    safe_name = secure_filename(original_filename) or f"music{suffix}"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"{timestamp}_{safe_name}"
    save_path = _music_upload_root() / filename
    file.save(save_path)

    return {
        "original_filename": original_filename,
        "filename": filename,
        "file_path": str(save_path),
        "file_ext": suffix,
        "file_size": save_path.stat().st_size,
        "mime_type": file.mimetype,
    }


# 上传并分析歌曲
def create_music_track(file: FileStorage, form: Dict, user=None) -> MusicTrack:
    """上传歌曲并写入数据库。"""
    file_info = save_uploaded_music(file)

    title = _safe_text(form.get("title")) or Path(file_info["original_filename"]).stem
    artist = _safe_text(form.get("artist"), "未知艺术家") or "未知艺术家"
    album = _safe_text(form.get("album"))
    description = _safe_text(form.get("description"))
    user_category = _safe_text(form.get("user_category")) or None

    analysis = build_music_analysis(file_info["file_path"], user_category=user_category)
    features = analysis["features"]
    scores = analysis["scores"]

    # 普通用户/科研人员上传的歌曲默认私有，防止用户之间互相看到。
    # 管理员如果需要放入公共曲库，可显式传 visibility=public。
    requested_visibility = (_safe_text(form.get('visibility')) or 'private').lower()
    role = (getattr(user, 'role', 'user') or 'user').lower() if user else 'user'
    visibility = requested_visibility if role == 'admin' and requested_visibility in {'public', 'private'} else 'private'

    track = MusicTrack(
        user_id=getattr(user, 'id', None),
        visibility=visibility,
        title=title,
        artist=artist,
        album=album,
        description=description,
        original_filename=file_info["original_filename"],
        filename=file_info["filename"],
        file_path=file_info["file_path"],
        file_ext=file_info["file_ext"],
        file_size=file_info["file_size"],
        mime_type=file_info["mime_type"],
        user_category=user_category,
        auto_category=analysis["auto_category"],
        final_category=analysis["final_category"],
        mood_tag=analysis["mood_tag"],
        therapy_tags=",".join(analysis["therapy_tags"]),
        duration=float(features.get("duration") or 0.0),
        tempo=int(round(float(features.get("tempo") or 0.0))) if features.get("tempo") is not None else None,
        energy=float(features.get("energy") or 0.5),
        loudness=float(features.get("loudness") or 0.0),
        relax_score=scores["relax_score"],
        soothe_score=scores["soothe_score"],
        positive_score=scores["positive_score"],
        focus_score=scores["focus_score"],
        sleep_score=scores["sleep_score"],
        stress_relief_score=scores["stress_relief_score"],
        quality_score=0.8,
        status="active",
    )
    db.session.add(track)
    db.session.flush()

    feature_row = MusicFeature(
        music_id=track.id,
        duration=float(features.get("duration") or 0.0),
        tempo=float(features.get("tempo") or 0.0),
        energy=float(features.get("energy") or 0.5),
        loudness=float(features.get("loudness") or 0.0),
        rms=float(features.get("rms") or 0.0),
        zero_crossing_rate=float(features.get("zero_crossing_rate") or 0.0),
        spectral_centroid=float(features.get("spectral_centroid") or 0.0),
        spectral_bandwidth=float(features.get("spectral_bandwidth") or 0.0),
        rolloff=float(features.get("rolloff") or 0.0),
        feature_json={
            "features": features,
            "scores": scores,
            "analysis": {
                "auto_category": analysis["auto_category"],
                "final_category": analysis["final_category"],
                "mood_tag": analysis["mood_tag"],
                "therapy_tags": analysis["therapy_tags"],
                "category_description": analysis["category_description"],
                "analysis_backend": analysis.get("analysis_backend"),
                "analysis_quality": analysis.get("analysis_quality"),
                "analysis_warning": analysis.get("analysis_warning"),
                "score_valid": analysis.get("score_valid"),
                "score_source": analysis.get("score_source"),
            },
        },
    )
    db.session.add(feature_row)
    db.session.commit()
    return track


def update_music_track(track_id: int, payload: Dict) -> MusicTrack:
    """修改歌曲基础信息或最终分类。"""
    track = MusicTrack.query.get(track_id)
    if not track:
        raise ValueError("歌曲不存在")

    for key in ["title", "artist", "album", "description", "status"]:
        if key in payload:
            # 动态设置 track 对象的该属性为新值。
            setattr(track, key, _safe_text(payload.get(key)))

    if "final_category" in payload:
        final_category = _safe_text(payload.get("final_category"))
        if final_category not in CATEGORY_META:
            raise ValueError("未知歌曲分类")
        track.final_category = final_category
        track.mood_tag = CATEGORY_META[final_category]["tag"]
        tags = set((track.therapy_tags or "").split(",")) - {""}
        tags.add(track.mood_tag)
        track.therapy_tags = ",".join(sorted(tags))

    db.session.commit()
    return track


def analyze_existing_track(track_id: int, user_category: Optional[str] = None) -> MusicTrack:
    """重新分析已上传歌曲。"""
    track = MusicTrack.query.get(track_id)
    if not track:
        raise ValueError("歌曲不存在")
    if not track.file_path or not Path(track.file_path).exists():
        raise ValueError("歌曲文件不存在，无法重新分析")

    analysis = build_music_analysis(track.file_path, user_category=user_category or track.user_category)
    features = analysis["features"]
    scores = analysis["scores"]

    track.user_category = user_category or track.user_category
    track.auto_category = analysis["auto_category"]
    track.final_category = analysis["final_category"]
    track.mood_tag = analysis["mood_tag"]
    track.therapy_tags = ",".join(analysis["therapy_tags"])
    track.duration = float(features.get("duration") or 0.0)
    track.tempo = int(round(float(features.get("tempo") or 0.0))) if features.get("tempo") is not None else None
    track.energy = float(features.get("energy") or 0.5)
    track.loudness = float(features.get("loudness") or 0.0)
    track.relax_score = scores["relax_score"]
    track.soothe_score = scores["soothe_score"]
    track.positive_score = scores["positive_score"]
    track.focus_score = scores["focus_score"]
    track.sleep_score = scores["sleep_score"]
    track.stress_relief_score = scores["stress_relief_score"]

    MusicFeature.query.filter_by(music_id=track.id).delete()
    db.session.add(MusicFeature(
        music_id=track.id,
        duration=track.duration,
        tempo=float(track.tempo or 0),
        energy=track.energy,
        loudness=track.loudness,
        rms=float(features.get("rms") or 0.0),
        zero_crossing_rate=float(features.get("zero_crossing_rate") or 0.0),
        spectral_centroid=float(features.get("spectral_centroid") or 0.0),
        spectral_bandwidth=float(features.get("spectral_bandwidth") or 0.0),
        rolloff=float(features.get("rolloff") or 0.0),
        feature_json={"features": features, "scores": scores, "analysis": analysis},
    ))
    db.session.commit()
    return track


def track_to_dict(track: MusicTrack, include_file_url: bool = True) -> Dict:
    """歌曲对象转前端 JSON。"""
    latest_feature = MusicFeature.query.filter_by(music_id=track.id).order_by(MusicFeature.id.desc()).first()
    feature_json = latest_feature.feature_json if latest_feature and latest_feature.feature_json else {}
    analysis_meta = feature_json.get("analysis", {}) if isinstance(feature_json, dict) else {}
    raw_features = feature_json.get("features", {}) if isinstance(feature_json, dict) else {}

    data = {
        "id": track.id,
        "user_id": getattr(track, "user_id", None),
        "visibility": getattr(track, "visibility", "private"),
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "description": track.description,
        "original_filename": track.original_filename,
        "final_category": track.final_category,
        "user_category": track.user_category,
        "auto_category": track.auto_category,
        "mood_tag": track.mood_tag,
        "therapy_tags": [x for x in (track.therapy_tags or "").split(",") if x],
        "duration": round(float(track.duration or 0.0), 2),
        "tempo": track.tempo,
        "energy": round(float(track.energy or 0.0), 4),
        "loudness": round(float(track.loudness or 0.0), 3),
        "relax_score": round(float(track.relax_score or 0.0), 4),
        "soothe_score": round(float(track.soothe_score or 0.0), 4),
        "positive_score": round(float(track.positive_score or 0.0), 4),
        "focus_score": round(float(track.focus_score or 0.0), 4),
        "sleep_score": round(float(track.sleep_score or 0.0), 4),
        "stress_relief_score": round(float(track.stress_relief_score or 0.0), 4),
        "quality_score": round(float(track.quality_score or 0.0), 4),
        "analysis_backend": analysis_meta.get("analysis_backend") or raw_features.get("backend") or "unknown",
        "analysis_quality": analysis_meta.get("analysis_quality") or raw_features.get("analysis_quality") or "unknown",
        "analysis_warning": analysis_meta.get("analysis_warning") or raw_features.get("analysis_warning") or "",
        "score_valid": bool(analysis_meta.get("score_valid", True)),
        "score_source": analysis_meta.get("score_source") or "audio_features",
        "category_description": analysis_meta.get("category_description") or "",
        "audio_features": {
            "duration": round(float(raw_features.get("duration") or track.duration or 0.0), 2),
            "tempo": round(float(raw_features.get("tempo") or track.tempo or 0.0), 2),
            "energy": round(float(raw_features.get("energy") or track.energy or 0.0), 4),
            "loudness": round(float(raw_features.get("loudness") or track.loudness or 0.0), 3),
            "rms": round(float(raw_features.get("rms") or 0.0), 5),
            "zero_crossing_rate": round(float(raw_features.get("zero_crossing_rate") or 0.0), 5),
            "spectral_centroid": round(float(raw_features.get("spectral_centroid") or 0.0), 2),
            "spectral_bandwidth": round(float(raw_features.get("spectral_bandwidth") or 0.0), 2),
            "rolloff": round(float(raw_features.get("rolloff") or 0.0), 2),
        },
        "play_count": track.play_count or 0,
        "status": track.status,
        "created_at": track.created_at.isoformat() if track.created_at else None,
    }
    if include_file_url:
        data["play_url"] = f"/api/music/library/file/{track.id}" if track.file_path else track.url
        data["url"] = track.url
    return data


# 根据分类或关键字或两者都有的情况下去歌曲主表去查询歌单
def music_track_scope_query(user=None, active_only: bool = True):
    """按当前用户隔离歌曲查询：公共曲库 + 本人上传；管理员可查全部。"""
    q = MusicTrack.query
    if active_only:
        q = q.filter(MusicTrack.status == "active")

    role = (getattr(user, "role", "user") or "user").lower() if user else "anonymous"
    if role == "admin":
        return q
    if user is not None:
        return q.filter(or_(MusicTrack.visibility == "public", MusicTrack.user_id == user.id))
    return q.filter(MusicTrack.visibility == "public")


def can_access_track(track: MusicTrack, user=None, manage: bool = False) -> bool:
    """歌曲访问校验。manage=True 表示修改/删除/重新分析。"""
    if not track:
        return False
    role = (getattr(user, "role", "user") or "user").lower() if user else "anonymous"
    if role == "admin":
        return True
    if manage:
        return bool(user and getattr(track, "user_id", None) == user.id)
    return bool(getattr(track, "visibility", "private") == "public" or (user and getattr(track, "user_id", None) == user.id))


def query_tracks(category: Optional[str] = None, keyword: Optional[str] = None, limit: int = 50, user=None) -> List[MusicTrack]:
    """歌曲列表查询。"""
    q = music_track_scope_query(user=user, active_only=True)
    if category:
        q = q.filter(MusicTrack.final_category == category)
    if keyword:
        like = f"%{keyword}%"
        q = q.filter((MusicTrack.title.like(like)) | (MusicTrack.artist.like(like)) | (MusicTrack.description.like(like)))
    return q.order_by(MusicTrack.id.desc()).limit(limit).all()


# 将6个分类的前30首歌曲默认生成歌单
def build_default_playlists() -> Dict:
    """根据现有歌曲分类自动生成/补齐系统默认歌单。"""
    created = []
    for category, meta in CATEGORY_META.items():
        name = f"{category}歌单"
        playlist = MusicPlaylist.query.filter_by(name=name).first()
        if not playlist:
            playlist = MusicPlaylist(name=name, description=meta["desc"], playlist_type="therapy", category=category)
            db.session.add(playlist)
            db.session.flush()
            created.append(name)

        tracks = MusicTrack.query.filter_by(final_category=category, status="active", visibility="public").limit(30).all()
        existing_ids = {x.music_id for x in MusicPlaylistItem.query.filter_by(playlist_id=playlist.id).all()}
        for idx, track in enumerate(tracks):
            if track.id not in existing_ids:
                db.session.add(MusicPlaylistItem(playlist_id=playlist.id, music_id=track.id, sort_order=idx))
    db.session.commit()
    return {"created": created}
