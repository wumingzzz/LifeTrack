"""应用级配置：版本、数据目录、数据库路径。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "LifeTrack"
APP_NAME_CN = "生活轨迹"
APP_VERSION = "1.4.10"
APP_TAGLINE = "个人生活管理与分析系统"


def _legacy_data_dir() -> Path:
    """旧版默认目录，仅用于一次性数据迁移。"""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


def _default_data_dir() -> Path:
    override = os.environ.get("LIFETRACK_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    # 便携模式：数据放在程序目录，避开安全软件对用户配置目录的写入拦截。
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "data"


LEGACY_DATA_DIR = _legacy_data_dir()
DATA_DIR = _default_data_dir()
DB_PATH = DATA_DIR / "lifetrack.db"
BACKUP_DIR = DATA_DIR / "backups"
EXPORT_DIR = DATA_DIR / "exports"
# 记忆点的照片/视频：与数据库同目录，整个 data 目录拷走即可完整迁移
MEDIA_DIR = DATA_DIR / "media"

WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
WEEKDAY_SHORT = ["一", "二", "三", "四", "五", "六", "日"]

MOODS = [
    ("great", "很棒", "😄", "#F5A623"),
    ("happy", "开心", "🙂", "#56C596"),
    ("calm", "平静", "😌", "#5B8DEF"),
    ("tired", "疲惫", "😪", "#9B8AFB"),
    ("sad", "低落", "😔", "#7C8799"),
    ("angry", "烦躁", "😤", "#F2716B"),
]
MOOD_MAP = {key: (label, emoji, color) for key, label, emoji, color in MOODS}
