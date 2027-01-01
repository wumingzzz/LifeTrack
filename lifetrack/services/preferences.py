"""用户偏好：上次使用的分类、提醒开关、托盘行为等。

集中在一处，避免界面各处硬编码默认值；所有值都存在 settings 表里，
因此重启后仍然有效，也方便未来同步。
"""
from __future__ import annotations

from ..repo.settings import SettingsRepo

DEFAULT_REMINDER_LEAD = 10
MAX_REMINDER_LEAD = 24 * 60

# 关闭窗口时的三种行为
CLOSE_ASK = "ask"      # 每次询问
CLOSE_QUIT = "quit"    # 直接退出
CLOSE_TRAY = "tray"    # 最小化到托盘
CLOSE_BEHAVIORS = (CLOSE_ASK, CLOSE_QUIT, CLOSE_TRAY)

# 字体渲染：auto 跟随屏幕缩放，gray 强制灰度抗锯齿，system 沿用系统 ClearType
FONT_RENDER_AUTO = "auto"
FONT_RENDER_GRAY = "gray"
FONT_RENDER_SYSTEM = "system"
FONT_RENDER_CHOICES = (FONT_RENDER_AUTO, FONT_RENDER_GRAY, FONT_RENDER_SYSTEM)

# 界面语言：zh 简体中文，en English
LANG_ZH = "zh"
LANG_EN = "en"
LANG_CHOICES = (LANG_ZH, LANG_EN)

# 界面配色主题：classic 经典深蓝（原配色），light 清爽浅色
THEME_CLASSIC = "classic"
THEME_LIGHT = "light"
THEME_CHOICES = (THEME_CLASSIC, THEME_LIGHT)
THEME_DEFAULT = THEME_CLASSIC


class PreferencesService:
    def __init__(self, repo: SettingsRepo) -> None:
        self.repo = repo

    # ------------------------------------------------------------ 分类记忆
    def last_category(self, kind: str) -> int | None:
        raw = self.repo.get(f"last_{kind}_category", "")
        try:
            return int(raw) if raw else None
        except ValueError:
            return None

    def remember_category(self, kind: str, category_id: int | None) -> None:
        if category_id is None:
            self.repo.delete(f"last_{kind}_category")
        else:
            self.repo.set(f"last_{kind}_category", int(category_id))

    # ------------------------------------------------------------ 提醒
    @property
    def reminders_enabled(self) -> bool:
        return self.repo.get_bool("reminders_enabled", True)

    @reminders_enabled.setter
    def reminders_enabled(self, value: bool) -> None:
        self.repo.set("reminders_enabled", bool(value))

    @property
    def reminder_lead_minutes(self) -> int:
        value = self.repo.get_int("reminder_lead_minutes", DEFAULT_REMINDER_LEAD)
        return max(0, min(MAX_REMINDER_LEAD, value))

    @reminder_lead_minutes.setter
    def reminder_lead_minutes(self, value: int) -> None:
        self.repo.set("reminder_lead_minutes", max(0, min(MAX_REMINDER_LEAD, int(value))))

    # ------------------------------------------------------------ 托盘
    @property
    def minimize_to_tray(self) -> bool:
        return self.repo.get_bool("minimize_to_tray", True)

    @minimize_to_tray.setter
    def minimize_to_tray(self, value: bool) -> None:
        self.repo.set("minimize_to_tray", bool(value))

    @property
    def close_behavior(self) -> str:
        """关闭窗口时的行为：ask（每次询问）/ quit（直接退出）/ tray（驻留托盘）。"""
        raw = self.repo.get("close_behavior", "")
        if raw in CLOSE_BEHAVIORS:
            return raw
        # 老版本只有 minimize_to_tray（默认 True）。用户主动关闭托盘 → 等价「直接退出」；
        # 否则升级后首次询问，让用户明确选一次，避免「窗口消失、入口也不见」。
        return CLOSE_QUIT if not self.minimize_to_tray else CLOSE_ASK

    @close_behavior.setter
    def close_behavior(self, value: str) -> None:
        if value not in CLOSE_BEHAVIORS:
            value = CLOSE_ASK
        self.repo.set("close_behavior", value)

    @property
    def tray_hint_shown(self) -> bool:
        return self.repo.get_bool("tray_hint_shown", False)

    @tray_hint_shown.setter
    def tray_hint_shown(self, value: bool) -> None:
        self.repo.set("tray_hint_shown", bool(value))

    # ------------------------------------------------------------ 回收站
    @property
    def trash_retention_days(self) -> int:
        return max(1, self.repo.get_int("trash_retention_days", 30))

    # ------------------------------------------------------------ 交互
    @property
    def sync_page_dates(self) -> bool:
        """切换页面时是否让目标页跟随全局日期锚点。"""
        return self.repo.get_bool("sync_page_dates", True)

    @sync_page_dates.setter
    def sync_page_dates(self, value: bool) -> None:
        self.repo.set("sync_page_dates", bool(value))

    # ------------------------------------------------------------ 外观
    @property
    def font_render(self) -> str:
        """字体渲染方式：auto（高分屏用灰度抗锯齿）/ gray / system。"""
        raw = self.repo.get("font_render", "")
        return raw if raw in FONT_RENDER_CHOICES else FONT_RENDER_AUTO

    @font_render.setter
    def font_render(self, value: str) -> None:
        if value not in FONT_RENDER_CHOICES:
            value = FONT_RENDER_AUTO
        self.repo.set("font_render", value)

    @property
    def ui_theme(self) -> str:
        """界面配色主题：classic（经典深蓝）/ light（清爽浅色）。"""
        raw = self.repo.get("ui_theme", "")
        return raw if raw in THEME_CHOICES else THEME_DEFAULT

    @ui_theme.setter
    def ui_theme(self, value: str) -> None:
        if value not in THEME_CHOICES:
            value = THEME_DEFAULT
        self.repo.set("ui_theme", value)

    @property
    def language(self) -> str:
        """界面语言：zh 简体中文（默认）/ en English；重启后生效。"""
        raw = self.repo.get("ui_language", LANG_ZH)
        return raw if raw in LANG_CHOICES else LANG_ZH

    @language.setter
    def language(self, value: str) -> None:
        if value not in LANG_CHOICES:
            value = LANG_ZH
        self.repo.set("ui_language", value)

    # ------------------------------------------------------------ 窗口状态
    @property
    def window_geometry(self) -> str:
        """Base64 编码的 QMainWindow.saveGeometry()；空串表示没有保存过。"""
        return self.repo.get("window_geometry", "")

    @window_geometry.setter
    def window_geometry(self, value: str) -> None:
        self.repo.set("window_geometry", value or "")

    @property
    def window_maximized(self) -> bool:
        return self.repo.get_bool("window_maximized", False)

    @window_maximized.setter
    def window_maximized(self, value: bool) -> None:
        self.repo.set("window_maximized", bool(value))

    @property
    def last_page(self) -> str:
        return self.repo.get("last_page", "")

    @last_page.setter
    def last_page(self, value: str) -> None:
        self.repo.set("last_page", value or "")
