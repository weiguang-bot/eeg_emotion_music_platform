"""
dashboard.py

仪表盘接口层。

接口：
    GET /api/dashboard/summary
"""

from flask import Blueprint

from services.dashboard_service import build_dashboard_summary
from utils.response import ok
from utils.security import current_user, login_required, permission_required


bp = Blueprint('dashboard', __name__, url_prefix='/api/dashboard')


@bp.get('/summary')
@login_required
@permission_required('dashboard:read')
def summary():
    """
    首页系统概览接口。

    返回：
        - 统计卡片数据
        - 上传趋势
        - 数据类型分布
        - 数据处理状态分布
        - 信号质量评分分布
        - 情绪识别类别分布
        - Valence-Arousal 情绪空间散点
        - 音乐资源类别分布
    """
    return ok(build_dashboard_summary(current_user()))
