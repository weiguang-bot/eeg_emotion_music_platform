from flask import Blueprint, request
from extensions import db
from database.models import Device
from utils.response import ok
from utils.security import login_required, permission_required

'''
设备接口
'''

bp = Blueprint('devices', __name__, url_prefix='/api/devices')

# 返回设备列表，没用到
@bp.get('')
@login_required
@permission_required('device:read')
def list_devices():
    # 把所有的设备都找出来
    devices = Device.query.order_by(Device.id.desc()).all()
    return ok([{'id': d.id, 'name': d.name, 'vendor': d.vendor, 'channel_count': d.channel_count, 'sample_rate': d.sample_rate, 'status': d.status} for d in devices])


# 创建设备记录，添加到设备表里
@bp.post('')
@login_required
@permission_required('device:write')
def create_device():
    data = request.get_json(force=True, silent=True) or {}
    d = Device(name=data.get('name', 'EEG Device'), vendor=data.get('vendor', 'Local'), channel_count=data.get('channel_count', 62), sample_rate=data.get('sample_rate', 200))
    db.session.add(d)
    db.session.commit()
    return ok({'id': d.id}, '设备登记成功')
