"""轻量级界面国际化：以中文原文为 key，英文模式下查表翻译，中文模式原样返回。

设计原则：
1. 只翻译「界面展示文案」，绝不触碰数据库中存储的值、SQL 参数、比较键与文件路径；
2. 默认语言为简体中文（`zh`），此时 `tr()` 为恒等映射（仅对显式传入位置参数的
   f-string 模板做 `format`），保证原有测试、自动化脚本与用户行为零变化；
3. 英文模式下未收录的词条自动回落为中文原文，不会因缺词条导致功能异常。

切换语言通过「设置 → 外观 → 语言」保存到 `settings.ui_language`，重启后生效。
"""
from __future__ import annotations

LANG_ZH = "zh"
LANG_EN = "en"
LANGS = (LANG_ZH, LANG_EN)

_LANG = LANG_ZH

# 内置默认分类在英文界面下的显示名（数据库仍存中文原名，确保导入/统计/查询一致）
CATEGORY_EN: dict[str, str] = {
    "学习": "Study",
    "科研": "Research",
    "工作": "Work",
    "运动": "Exercise",
    "休息": "Rest",
    "娱乐": "Leisure",
    "生活": "Daily Life",
    "餐饮": "Dining",
    "交通": "Transport",
    "购物": "Shopping",
    "生活用品": "Household",
    "其他": "Other",
}

_WEEKDAY_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_WEEKDAY_SHORT_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# 延迟导入英文词典，避免未生成/空词典时报错
try:
    from .i18n_en import EN as _EN
except ImportError:  # pragma: no cover - 仅容忍文件缺失，语法错误必须暴露
    _EN: dict[str, str] = {}


def set_language(code: str | None) -> None:
    """设置当前进程界面语言（`zh` 或 `en`），非法值回退为 `zh`。"""
    global _LANG
    _LANG = code if code in LANGS else LANG_ZH


def get_language() -> str:
    """返回当前生效的界面语言代码。"""
    return _LANG


def is_english() -> bool:
    """当前是否为英文界面。"""
    return _LANG == LANG_EN


def tr(text: str, *args: object) -> str:
    """翻译展示文案；仅在显式传入位置参数（f-string 模板）时做 `.format`。

    普通调用不传 `args`，因此含 `{}` 的普通文本不会被意外 format。
    """
    if not text:
        return text
    out = _EN.get(text, text) if _LANG == LANG_EN else text
    if args:
        try:
            out = out.format(*args)
        except Exception:
            # 翻译模板占位不匹配时宁可保留未格式化文本，也不影响功能执行
            return text.format(*args) if _LANG != LANG_EN else text
    return out


def tr_pair(zh: str, en: str) -> str:
    """显式双语短标签：用于「日」（Day / 周日）等中文相同但语境不同的冲突场景。"""
    return en if _LANG == LANG_EN else zh


def cat_label(name: str | None) -> str:
    """内置分类名的展示映射；用户自定义/改名分类原样返回。"""
    if not name:
        return name or ""
    if _LANG == LANG_EN:
        return CATEGORY_EN.get(name, name)
    return name


def weekday_name(index: int) -> str:
    """0=周一 … 6=周日 的完整星期展示文案。"""
    if 0 <= index < 7:
        return _WEEKDAY_EN[index] if _LANG == LANG_EN else _weekday_zh(index)
    return ""


def weekday_short(index: int) -> str:
    """0=周一 … 6=周日 的短星期展示文案。"""
    if 0 <= index < 7:
        return _WEEKDAY_SHORT_EN[index] if _LANG == LANG_EN else _weekday_short_zh(index)
    return ""


def _weekday_zh(index: int) -> str:
    from . import config

    return config.WEEKDAY_NAMES[index]


def _weekday_short_zh(index: int) -> str:
    from . import config

    return config.WEEKDAY_SHORT[index]
