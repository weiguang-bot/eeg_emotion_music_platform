from pathlib import Path
from datetime import datetime
import json

'''
报告服务
'''

def generate_report_file(report_folder, dataset_id, payload):
    Path(report_folder).mkdir(parents=True, exist_ok=True)
    filename = f'report_dataset_{dataset_id}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    path = Path(report_folder) / filename
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return str(path)
