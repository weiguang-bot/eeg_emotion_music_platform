from pathlib import Path
from werkzeug.utils import secure_filename
from datetime import datetime

'''
Web 后端（如 Flask）接收用户上传的 EEG 数据、矩阵文件等，先校验类型，再安全保存到服务器本地。
'''


ALLOWED_EXT = {'.csv', '.txt', '.npy', '.npz', '.mat', '.edf'}

def save_upload(file_storage, upload_folder):
    # 获得一个安全的文件名
    raw_name = secure_filename(file_storage.filename or 'eeg_file')
    # 提取拓展名并转为小写。 Path的作用就是将字符串转为路径对象
    suffix = Path(raw_name).suffix.lower()
    if suffix not in ALLOWED_EXT:
        raise ValueError(f'暂不支持的文件类型：{suffix}')
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{raw_name}"
    target = Path(upload_folder) / filename
    file_storage.save(target)
    return filename, str(target)
