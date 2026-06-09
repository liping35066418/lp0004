import json
import os
import sys
import logging
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = BASE_DIR / 'logs'
LOGS_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.FileHandler(LOGS_DIR / f'app_{datetime.now().strftime("%Y%m%d")}.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger('VoiceApp')


def load_json(path: str, default=None):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        if default is not None:
            return default
        return {}
    except Exception as e:
        logger.error(f'加载文件失败 {path}: {e}')
        return default if default is not None else {}


def save_json(path: str, data) -> bool:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        logger.error(f'保存文件失败 {path}: {e}')
        return False


def get_config() -> dict:
    return load_json(str(BASE_DIR / 'config.json'), {})


def ensure_dirs():
    config = get_config()
    for key in ['data_dir', 'logs_dir', 'audio_dir']:
        path = config.get('storage', {}).get(key)
        if path:
            full_path = BASE_DIR / path
            full_path.mkdir(parents=True, exist_ok=True)
    records_file = config.get('storage', {}).get('records_file')
    if records_file:
        records_path = BASE_DIR / records_file
        if not records_path.exists():
            save_json(str(records_path), {'records': []})
