from datetime import datetime
from extensions import db


# 用户表
class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), default='user')
    age = db.Column(db.Integer)
    gender = db.Column(db.String(16))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 设备表
# 设备表
class Device(db.Model):
    __tablename__ = 'devices'

    id = db.Column(db.Integer, primary_key=True)          # 设备唯一标识ID（主键，自增）
    name = db.Column(db.String(128), nullable=False)      # 设备名称（如“NeuroScan 64导”）
    vendor = db.Column(db.String(128))                    # 设备厂商（如“NeuroScan”、“Brain Products”）
    channel_count = db.Column(db.Integer, default=62)     # 设备通道数（默认62导）
    sample_rate = db.Column(db.Integer, default=200)      # 采样率（Hz，默认200Hz）
    status = db.Column(db.String(32), default='online')   # 设备状态：online（在线）/ offline（离线）/ maintenance（维护）
    created_at = db.Column(db.DateTime, default=datetime.utcnow)  # 记录创建时间（UTC时间）




class EEGDataset(db.Model):
    __tablename__ = 'eeg_datasets'

    id = db.Column(db.Integer, primary_key=True)

    # 基础关联信息
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)       # 哪个用户上传的？
    device_id = db.Column(db.Integer, db.ForeignKey('devices.id'))   # 使用哪个设备采集/关联
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), index=True)  # 科研项目归属，科研人员可按项目共享数据
    subject_id = db.Column(db.Integer, db.ForeignKey('research_subjects.id'), index=True)    # 被试归属，便于科研项目管理

    # 文件基础信息
    filename = db.Column(db.String(255), nullable=False)             # 原始文件名
    file_path = db.Column(db.String(512), nullable=False)            # 文件保存路径

    # 关键新增/规范字段：系统自动识别的数据类型
    # 可选值：
    #   raw_wave                原始 EEG 波形文件，例如 EEG.data/csv/npy 原始矩阵
    #   seed_extracted_features SEED ExtractedFeatures 文件，含 de_LDS1~de_LDS15
    #   seed_de_feature         已经整理好的 DE + labelAll 文件
    #   unknown                 未知格式
    dataset_type = db.Column(db.String(64), default='unknown', index=True)

    # 给前端展示的中文类型名，不让用户看到 DE/de_LDS 这些内部概念
    # 例如：原始波形 / 科研验证数据 / 模型验证数据 / 未知格式
    display_type = db.Column(db.String(64), default='未知格式')

    # 能力标记：前端可以据此决定按钮是否可用
    can_preview_wave = db.Column(db.Boolean, default=False)      # 是否可画原始波形
    can_extract_feature = db.Column(db.Boolean, default=False)   # 是否可提取模型输入特征？
    can_infer = db.Column(db.Boolean, default=False)             # 是否可情绪识别？
    can_validate = db.Column(db.Boolean, default=False)          # 是否可计算 ACC/Macro-F1

    # 识别说明和识别详情
    detect_message = db.Column(db.Text)                          # 系统识别说明
    detected_keys_json = db.Column(db.JSON)                      # .mat/.npz 中识别到的变量名等信息？

    # 业务元信息
    session_name = db.Column(db.String(64))                      # 实验 session，例如 session-1
    subject_code = db.Column(db.String(64))                      # 被试编号
    label_info = db.Column(db.String(255))                       # 用户填写的数据说明？

    # 流程状态：
    # uploaded / featured / inferred / quality_checked 等
    status = db.Column(db.String(32), default='uploaded')

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# 脑电质量报告表
class QualityReport(db.Model):
    __tablename__ = 'quality_reports'

    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'), nullable=False)

    score = db.Column(db.Float, nullable=False)       # 0-100 综合质量分
    level = db.Column(db.String(32), nullable=False)  # 优秀/良好/可用/较差/不可用
    is_usable = db.Column(db.Boolean, default=True)   # 是否建议进入后续分析

    abnormal_channels = db.Column(db.Text)            # 逗号分隔，如 CH1,CH5
    artifact_summary = db.Column(db.Text)             # 异常概述
    suggestion = db.Column(db.Text)                   # 处理建议

    # 详细指标：
    # nan_ratio、inf_ratio、flat_channel_ratio、line_noise_ratio、
    # drift_ratio、high_freq_noise_ratio、channel_correlation 等
    metrics_json = db.Column(db.JSON)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 特征记录表
class FeatureRecord(db.Model):
    __tablename__ = 'feature_records'

    id = db.Column(db.Integer, primary_key=True)               # 特征记录唯一标识（主键，自增）
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'), nullable=False)  # 关联的EEG数据集ID（外键）
    feature_type = db.Column(db.String(64), default='DE+PSD')  # 特征类型（如DE+PSD、PSD、DE等）
    shape_info = db.Column(db.String(128))                     # 特征数组的形状信息（如"(62, 5)"）
    feature_path = db.Column(db.String(512))                   # 特征数据文件的存储路径（如Numpy数组文件）
    summary_json = db.Column(db.JSON)                          # 特征汇总信息的JSON结构（如均值、方差、范围等）
    created_at = db.Column(db.DateTime, default=datetime.utcnow)  # 记录创建时间（UTC时间）


# 情绪识别结果表
class EmotionResult(db.Model):
    __tablename__ = 'emotion_results'

    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'), nullable=False)
    emotion_label = db.Column(db.String(64), nullable=False)
    valence = db.Column(db.Float)
    arousal = db.Column(db.Float)
    risk_level = db.Column(db.String(32), default='low')
    confidence = db.Column(db.Float, default=0.0)
    model_version = db.Column(db.String(64), default='TCM-v1')
    explanation = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 音乐曲库表
class MusicTrack(db.Model):
    """
    系统歌曲库主表。

    设计原则：
    1. 兼容旧版字段 mood_tag / tempo / energy / url；
    2. 新增本地音频文件路径、用户分类、自动分类、最终分类；
    3. 推荐模块主要根据 final_category 和调节分数进行匹配。
    """
    __tablename__ = 'music_tracks'

    id = db.Column(db.Integer, primary_key=True)  # 主键ID，自增

    # 角色权限与数据隔离字段：
    # user_id 为空且 visibility='public' 的歌曲视为系统公共曲库；
    # 用户上传的歌曲写入当前用户 id，默认 private，只允许本人和管理员访问。
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    visibility = db.Column(db.String(32), default='private', index=True)

    # 基础歌曲信息
    title = db.Column(db.String(128), nullable=False)  # 歌曲名称，必填
    artist = db.Column(db.String(128))  # 歌手/艺术家名称
    album = db.Column(db.String(128))  # 所属专辑名称
    description = db.Column(db.Text)  # 歌曲描述/简介

    # 文件信息：本地上传歌曲优先使用 file_path；外部链接/旧版示例可使用 url。
    original_filename = db.Column(db.String(255))  # 用户上传时的原始文件名
    filename = db.Column(db.String(255))  # 系统存储的文件名（可能重命名）
    file_path = db.Column(db.String(512))  # 本地音频文件的存储路径
    file_ext = db.Column(db.String(32))  # 文件扩展名，如 .mp3
    file_size = db.Column(db.Integer)  # 文件大小（字节）
    mime_type = db.Column(db.String(128))  # 文件的MIME类型，如 audio/mpeg
    url = db.Column(db.String(512))  # 外部链接或旧版歌曲的URL地址
    cover_path = db.Column(db.String(512))  # 封面图片的本地路径

    # 分类信息。
    # user_category：用户上传时手动指定；auto_category：系统根据音频特征推断；final_category：最终用于推荐。
    user_category = db.Column(db.String(64))  # 用户手动指定的分类
    auto_category = db.Column(db.String(64))  # 系统自动识别的分类（基于音频特征）
    final_category = db.Column(db.String(64), default='稳定专注型')  # 最终用于推荐分类（综合决定）

    # 兼容旧版推荐逻辑的字段。
    mood_tag = db.Column(db.String(64), nullable=False, default='focus')  # 情绪标签，默认 focus
    therapy_tags = db.Column(db.String(255))  # 治疗/疗愈标签，逗号分隔，如 relax,soothe,focus

    # 简化音频属性，便于列表展示和排序。
    duration = db.Column(db.Float)  # 歌曲时长（秒）
    tempo = db.Column(db.Integer)  # 节拍速度（BPM，每分钟节拍数）
    energy = db.Column(db.Float, default=0.5)  # 能量感，0-1，越高越激昂
    loudness = db.Column(db.Float)  # 响度（LUFS或相对值）

    # 调节分数：0-1，越高表示越适合该类调节目标。
    relax_score = db.Column(db.Float, default=0.5)  # 放松调节得分
    soothe_score = db.Column(db.Float, default=0.5)  # 安抚调节得分
    positive_score = db.Column(db.Float, default=0.5)  # 积极情绪调节得分
    focus_score = db.Column(db.Float, default=0.5)  # 专注调节得分
    sleep_score = db.Column(db.Float, default=0.5)  # 助眠调节得分
    stress_relief_score = db.Column(db.Float, default=0.5)  # 压力缓解调节得分

    # 运营/状态字段。
    quality_score = db.Column(db.Float, default=0.8)  # 音频质量评分，0-1
    play_count = db.Column(db.Integer, default=0)  # 播放次数
    favorite_count = db.Column(db.Integer, default=0)  # 收藏次数
    status = db.Column(db.String(32), default='active')  # 歌曲状态：active（启用）/inactive（禁用）
    created_at = db.Column(db.DateTime, default=datetime.utcnow)  # 记录创建时间
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)  # 最后更新时间


class MusicFeature(db.Model):
    """歌曲音频特征表，保存自动分析得到的低层音频特征和完整 JSON。"""
    __tablename__ = 'music_features'

    id = db.Column(db.Integer, primary_key=True)
    music_id = db.Column(db.Integer, db.ForeignKey('music_tracks.id'), nullable=False)
    duration = db.Column(db.Float)
    tempo = db.Column(db.Float)
    energy = db.Column(db.Float)
    loudness = db.Column(db.Float)
    rms = db.Column(db.Float)
    zero_crossing_rate = db.Column(db.Float)
    spectral_centroid = db.Column(db.Float)
    spectral_bandwidth = db.Column(db.Float)
    rolloff = db.Column(db.Float)
    feature_json = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class MusicPlaylist(db.Model):
    """音乐歌单表，用于自主浏览和情绪调节歌单。"""
    __tablename__ = 'music_playlists'

    id = db.Column(db.Integer, primary_key=True)  # 主键ID，自增
    name = db.Column(db.String(128), nullable=False)  # 歌单名称，必填
    description = db.Column(db.Text)  # 歌单描述/简介
    playlist_type = db.Column(db.String(64), default='therapy')  # 歌单类型，默认 therapy（疗愈歌单），如 therapy/relax/focus 等
    category = db.Column(db.String(64))  # 歌单分类，如 稳定专注型/放松舒缓型 等
    cover_path = db.Column(db.String(512))  # 歌单封面图片的存储路径
    created_at = db.Column(db.DateTime, default=datetime.utcnow)  # 歌单创建时间


class MusicPlaylistItem(db.Model):
    """歌单与歌曲的多对多关系表。"""
    __tablename__ = 'music_playlist_items'

    id = db.Column(db.Integer, primary_key=True)
    playlist_id = db.Column(db.Integer, db.ForeignKey('music_playlists.id'), nullable=False)
    music_id = db.Column(db.Integer, db.ForeignKey('music_tracks.id'), nullable=False)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class MusicRecommendation(db.Model):
    """每次 EEG 情绪识别后的音乐推荐明细记录。"""
    __tablename__ = 'music_recommendations'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'))
    emotion_result_id = db.Column(db.Integer, db.ForeignKey('emotion_results.id'))
    music_id = db.Column(db.Integer, db.ForeignKey('music_tracks.id'), nullable=False)
    recommend_score = db.Column(db.Float, default=0.0)
    recommend_reason = db.Column(db.Text)
    strategy = db.Column(db.String(128))
    rank_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class MusicFeedback(db.Model):
    """用户对推荐歌曲的反馈，用于后续个性化优化。"""
    __tablename__ = 'music_feedbacks'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    recommendation_id = db.Column(db.Integer, db.ForeignKey('music_recommendations.id'))
    music_id = db.Column(db.Integer, db.ForeignKey('music_tracks.id'))
    user_rating = db.Column(db.Integer)  # 1-5
    liked = db.Column(db.Boolean)
    played_duration = db.Column(db.Float)
    feedback_text = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 干预记录表
class InterventionRecord(db.Model):
    __tablename__ = 'intervention_records'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    emotion_result_id = db.Column(db.Integer, db.ForeignKey('emotion_results.id'))
    track_ids = db.Column(db.String(255))
    plan_name = db.Column(db.String(128))
    duration_minutes = db.Column(db.Integer, default=15)
    before_score = db.Column(db.Float)
    after_score = db.Column(db.Float)
    feedback = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 报告综合表
class Report(db.Model):
    __tablename__ = 'reports'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'))
    report_type = db.Column(db.String(64), default='single_assessment')
    title = db.Column(db.String(255))
    file_path = db.Column(db.String(512))
    content_json = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)




# 科研实验项目表
class ExperimentProject(db.Model):
    """
    科研人员使用的实验项目表。

    普通用户不进入该模块；科研人员只能管理自己创建/参与的项目；管理员可查看全部元信息。
    """
    __tablename__ = 'experiment_projects'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    code = db.Column(db.String(64), unique=True, index=True)
    description = db.Column(db.Text)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    status = db.Column(db.String(32), default='active')  # active / archived
    start_date = db.Column(db.String(32))
    end_date = db.Column(db.String(32))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# 项目成员表
class ProjectMember(db.Model):
    """实验项目成员表，用于“科研人员看自己项目下的数据”。"""
    __tablename__ = 'project_members'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    member_role = db.Column(db.String(32), default='member')  # owner / member
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 项目-被试关联表
class ProjectSubject(db.Model):
    """
    项目-被试多对多关联表。

    设计目的：
    1. 一个实验项目可以包含多个被试；
    2. 一个被试也可以参加多个实验项目；
    3. project_subject_code 用于保存项目内部编号，不污染全局被试编号。
    """
    __tablename__ = 'project_subjects'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('research_subjects.id'), nullable=False, index=True)

    project_subject_code = db.Column(db.String(64))
    group_name = db.Column(db.String(64))
    enrollment_status = db.Column(db.String(32), default='enrolled')  # enrolled / completed / dropped
    notes = db.Column(db.Text)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('project_id', 'subject_id', name='uq_project_subject'),
    )


# 项目参与表：普通用户/被试与科研项目之间的申请、邀请、审核、退出关系。
class ProjectParticipation(db.Model):
    """
    项目参与关系表。

    业务含义：
    1. 普通用户可以申请加入科研项目；
    2. 科研人员可以邀请普通用户加入项目；
    3. 科研人员审核通过后，系统自动把该用户对应的被试档案加入项目；
    4. 普通用户可以退出项目或撤回参与。
    """
    __tablename__ = 'project_participations'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('research_subjects.id'), index=True)

    # pending / approved / rejected / withdrawn
    status = db.Column(db.String(32), default='pending', index=True)

    # apply / invite
    source = db.Column(db.String(32), default='apply', index=True)

    # pending / agreed / revoked
    consent_status = db.Column(db.String(32), default='pending', index=True)

    # project_only / selected_history / future_project
    data_scope = db.Column(db.String(64), default='project_only')

    apply_reason = db.Column(db.Text)
    review_comment = db.Column(db.Text)

    invited_by = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)

    joined_at = db.Column(db.DateTime)
    withdrawn_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('project_id', 'user_id', name='uq_project_participation_user'),
    )


# 项目数据授权表：普通用户把自己的某条 EEG 数据授权给某个项目使用。
class ProjectDatasetAuthorization(db.Model):
    """
    项目数据授权表。

    业务含义：
    1. 普通用户可以选择历史 EEG 数据授权给已参与项目；
    2. 科研人员只能在项目视角查看已授权数据；
    3. 普通用户可撤回授权。
    """
    __tablename__ = 'project_dataset_authorizations'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), nullable=False, index=True)
    participation_id = db.Column(db.Integer, db.ForeignKey('project_participations.id'), index=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('research_subjects.id'), index=True)

    # authorized / revoked
    auth_status = db.Column(db.String(32), default='authorized', index=True)

    # all / quality / emotion / intervention / report
    auth_scope = db.Column(db.String(64), default='all')

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    revoked_at = db.Column(db.DateTime)

    __table_args__ = (
        db.UniqueConstraint('project_id', 'dataset_id', name='uq_project_dataset_authorization'),
    )


# 项目反馈表：科研人员向普通用户回传数据质量、情绪识别、音乐干预或项目总结反馈。
class ProjectFeedback(db.Model):
    __tablename__ = 'project_feedbacks'

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), nullable=False, index=True)
    participation_id = db.Column(db.Integer, db.ForeignKey('project_participations.id'), index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('research_subjects.id'), index=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('eeg_datasets.id'), index=True)

    # quality / emotion / intervention / summary
    feedback_type = db.Column(db.String(64), default='summary')
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, nullable=False)

    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read_at = db.Column(db.DateTime)


# 被试管理表
class ResearchSubject(db.Model):
    """
    被试档案表。

    设计说明：
    1. 普通用户可以自动绑定一个个人被试档案，user_id 指向 users.id；
    2. 科研人员可以创建匿名被试，此时 user_id 为空；
    3. 被试不再强制属于某一个项目；
    4. project_id 暂时保留，用于兼容旧版本，新的项目-被试关系由 project_subjects 表维护。
    """
    __tablename__ = 'research_subjects'

    id = db.Column(db.Integer, primary_key=True)

    # 绑定系统用户：普通用户对应自己的被试档案；科研匿名被试为空。
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)

    # 旧版兼容字段：不要直接删除，避免旧接口/旧数据迁移时出问题。
    project_id = db.Column(db.Integer, db.ForeignKey('experiment_projects.id'), index=True)

    subject_code = db.Column(db.String(64), nullable=False, index=True)
    name = db.Column(db.String(64))
    gender = db.Column(db.String(16))
    age = db.Column(db.Integer)
    notes = db.Column(db.Text)
    status = db.Column(db.String(32), default='active', index=True)

    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# 操作日志表
class OperationLog(db.Model):
    """系统操作日志，主要供管理员审计用户、数据、音乐、报告等关键操作。"""
    __tablename__ = 'operation_logs'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True)
    username = db.Column(db.String(64))
    role = db.Column(db.String(32))
    module = db.Column(db.String(64))
    action = db.Column(db.String(64))
    method = db.Column(db.String(16))
    path = db.Column(db.String(255))
    status_code = db.Column(db.Integer)
    ip = db.Column(db.String(64))
    detail = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 系统角色表：用于数据库动态菜单权限管理。
class SysRole(db.Model):
    """
    系统角色定义表。

    说明：
    1. role_key 与 users.role 保持一致，例如 user/researcher/admin；
    2. 接口权限仍由后端 ROLE_PERMISSIONS 固定控制；
    3. 本表主要用于角色说明和菜单权限动态配置。
    """
    __tablename__ = 'sys_roles'

    id = db.Column(db.Integer, primary_key=True)
    role_key = db.Column(db.String(32), unique=True, nullable=False, index=True)
    role_name = db.Column(db.String(64), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(32), default='active', index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# 系统菜单表：用于左侧菜单动态渲染。
class SysMenu(db.Model):
    """
    系统菜单定义表。

    说明：
    1. 数据库存储菜单分组、菜单名称、路由 path、图标、排序；
    2. Vue 路由组件仍保留在前端 router/index.js 中，数据库只控制菜单显示；
    3. parent_id 为空的是一级菜单或首页；有 parent_id 的是二级菜单。
    """
    __tablename__ = 'sys_menus'

    id = db.Column(db.Integer, primary_key=True)
    menu_key = db.Column(db.String(64), unique=True, nullable=False, index=True)
    title = db.Column(db.String(64), nullable=False)
    path = db.Column(db.String(255))
    icon = db.Column(db.String(64))
    parent_id = db.Column(db.Integer, db.ForeignKey('sys_menus.id'), index=True)
    sort_order = db.Column(db.Integer, default=0, index=True)
    visible = db.Column(db.Boolean, default=True, index=True)
    status = db.Column(db.String(32), default='active', index=True)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# 角色-菜单关联表：一个角色可以访问多个菜单，一个菜单也可以被多个角色访问。
class SysRoleMenu(db.Model):
    __tablename__ = 'sys_role_menus'

    id = db.Column(db.Integer, primary_key=True)
    role_key = db.Column(db.String(32), nullable=False, index=True)
    menu_id = db.Column(db.Integer, db.ForeignKey('sys_menus.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('role_key', 'menu_id', name='uq_sys_role_menu'),
    )


# 知识库文档表
class KnowledgeDocument(db.Model):
    __tablename__ = 'knowledge_documents'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    doc_type = db.Column(db.String(64), default='guide')
    content = db.Column(db.Text, nullable=False)
    tags = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
