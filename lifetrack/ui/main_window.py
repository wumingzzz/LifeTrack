"""主窗口：侧边导航 + 页面栈 + 全局轻提示。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PyQt5.QtCore import QByteArray, QSize, Qt
from PyQt5.QtGui import QIcon, QCursor, QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QShortcut,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import config
from ..services import Services
from ..services.preferences import CLOSE_QUIT, CLOSE_TRAY
from ..utils import human_date, pd, today
from . import icons, theme
from .components import CloseBehaviorDialog, ConfirmDialog, Dot, Toast, UndoBar, make_label
from .context import AppContext
from .dialogs.command_palette import CommandPalette
from .dialogs.quick_add import QuickAddDialog
from .tray import ReminderBanner, TrayController
from .window_state import decode_geometry, encode_geometry
from .window_theme import apply_dark_titlebar
from ..i18n import tr

NAV_ITEMS = [
    ("dashboard", "今日概览", "home", "日常"),
    ("time", "时间记录", "clock", "日常"),
    ("expense", "花销管理", "wallet", "日常"),
    ("calendar", "日程日历", "calendar", "日常"),
    ("diary", "日记", "book", "日常"),
    ("memory", "记忆点", "star", "日常"),
    ("habit", "习惯打卡", "check", "日常"),
    ("stats", "数据统计", "chart", "回顾"),
    ("settings", "设置", "settings", "系统"),
]


class LazyPages:
    """按需构造页面：启动只建首屏，其余页面首次访问时才创建并入栈。

    兼容原 dict 用法：``pages[key]`` / ``.get()`` 会创建缺失页面；
    ``.loaded()`` 只返回已经建好的页面，供刷新广播使用，不会触发构造。
    """

    def __init__(self, window, stack: QStackedWidget, factories: dict):
        self._window = window
        self._stack = stack
        self._factories = factories
        self._built: dict[str, QWidget] = {}

    def __getitem__(self, key: str):
        page = self._built.get(key)
        if page is None:
            factory = self._factories.get(key)
            if factory is None:
                raise KeyError(key)
            page = factory()
            self._built[key] = page
            self._stack.addWidget(page)
        return page

    def get(self, key: str, default=None):
        if key in self._factories:
            return self[key]
        return default

    def loaded(self, key: str):
        return self._built.get(key)

    def loaded_pages(self) -> list:
        return list(self._built.values())

    def __contains__(self, key) -> bool:
        return key in self._factories

    def __len__(self) -> int:
        return len(self._factories)

    def __iter__(self):
        return iter(self._factories)

    def keys(self):
        return list(self._factories)

    def values(self):
        return [self[key] for key in self._factories]

    def items(self):
        return [(key, self[key]) for key in self._factories]


class NavButton(QPushButton):
    def __init__(self, text: str, icon_name: str, parent=None):
        super().__init__(text, parent)
        self._icon_name = icon_name
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedHeight(40)
        self.setIconSize(QSize(18, 18))
        self.toggled.connect(self._sync_icon)
        self._sync_icon(False)

    def _sync_icon(self, checked: bool) -> None:
        color = theme.NAV_CHECKED_TEXT if checked else theme.SIDEBAR_TEXT
        self.setIcon(icons.make_icon(self._icon_name, color, 18))


class MainWindow(QMainWindow):
    def __init__(self, services: Services, parent=None):
        super().__init__(parent)
        self.services = services
        self.context = AppContext(services, self)
        self.context.main = self
        self.pages: dict[str, QWidget] = {}
        self.nav_buttons: dict[str, NavButton] = {}
        self.current_key = ""
        self._force_quit = False
        self._last_trash_id: int | None = None
        self._restored_geometry = False
        self._start_maximized = False
        self._history: list[str] = []
        self._history_index = -1
        try:
            self.context.sync_dates = self.services.preferences.sync_page_dates
        except Exception:
            pass

        self.setWindowTitle(f"{config.APP_NAME} · {config.APP_NAME_CN}")
        self.setWindowIcon(QIcon(icons.make_logo(64)))
        self.resize(1360, 880)
        self.setMinimumSize(1080, 700)
        self._build()
        self._connect()
        self._install_shortcuts()
        self.tray = TrayController(self)
        self._restore_window_state()
        self.navigate(self._initial_page())
        if self.tray.available:
            self.tray.start()

    # ------------------------------------------------------------ 布局
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_sidebar())

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.banner = ReminderBanner()
        self.banner.viewRequested.connect(self._on_reminder_view)
        banner_host = QWidget()
        banner_layout = QHBoxLayout(banner_host)
        banner_layout.setContentsMargins(28, 12, 28, 0)
        banner_layout.setSpacing(0)
        banner_layout.addWidget(self.banner)
        content_layout.addWidget(banner_host)
        self.stack = QStackedWidget()
        self.stack.setObjectName("PageBody")
        content_layout.addWidget(self.stack)
        layout.addWidget(content, 1)

        factories = {key: (lambda k=key: self._create_page(k)) for key in self.PAGE_CLASSES}
        self.pages = LazyPages(self, self.stack, factories)

        self.toast = Toast(self)
        self.undo_bar = UndoBar(self)
        self.undo_bar.undoRequested.connect(self.undo_last_delete)

    # ------------------------------------------------------------ 页面工厂（延迟导入 + 延迟构造）
    PAGE_CLASSES = {
        "dashboard": "DashboardPage",
        "time": "TimePage",
        "expense": "ExpensePage",
        "calendar": "CalendarPage",
        "diary": "DiaryPage",
        "memory": "MemoryPage",
        "habit": "HabitPage",
        "stats": "StatsPage",
        "settings": "SettingsPage",
    }

    def _create_page(self, key: str):
        # 延迟导入：页面模块首次访问才加载。保留静态 import 语句，打包工具才能收录这些模块。
        from .pages import (
            calendar_page,
            dashboard,
            diary_page,
            expense_page,
            habit_page,
            memory_page,
            settings_page,
            stats_page,
            time_page,
        )

        modules = {
            "dashboard": dashboard,
            "time": time_page,
            "expense": expense_page,
            "calendar": calendar_page,
            "diary": diary_page,
            "memory": memory_page,
            "habit": habit_page,
            "stats": stats_page,
            "settings": settings_page,
        }
        return getattr(modules[key], self.PAGE_CLASSES[key])(self.services, self.context)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(212)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 24, 16, 18)
        layout.setSpacing(3)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(icons.make_logo(40))
        logo.setFixedSize(40, 40)
        brand.addWidget(logo)
        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        text_box.addWidget(make_label(config.APP_NAME, "SidebarBrand"))
        text_box.addWidget(make_label(tr("生活轨迹 · 个人管理"), "SidebarTagline"))
        brand.addLayout(text_box, 1)
        layout.addLayout(brand)
        layout.addSpacing(16)

        search_btn = QPushButton()
        search_btn.setObjectName("SidebarSearch")
        search_btn.setFixedHeight(36)
        search_btn.setCursor(QCursor(Qt.PointingHandCursor))
        search_btn.setToolTip(tr("全局搜索（Ctrl+K）"))
        search_layout = QHBoxLayout(search_btn)
        search_layout.setContentsMargins(9, 0, 8, 0)
        search_layout.setSpacing(7)
        search_icon = QLabel()
        search_icon.setPixmap(icons.icon_pixmap("search", theme.SIDEBAR_TEXT, 14))
        search_icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        search_layout.addWidget(search_icon)
        search_text = QLabel(tr("搜索记录"))
        search_text.setStyleSheet(f"color: {theme.SIDEBAR_TEXT}; font-size: 13px; background: transparent;")
        search_text.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        search_layout.addWidget(search_text)
        search_layout.addStretch(1)
        search_hint = QLabel("Ctrl K")
        search_hint.setStyleSheet(f"color: {theme.SIDEBAR_MUTED}; font-size: 11px; background: transparent;")
        search_hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        search_layout.addWidget(search_hint)
        search_btn.clicked.connect(self.open_search)
        layout.addWidget(search_btn)
        layout.addSpacing(12)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        section = None
        for key, text, icon_name, group in NAV_ITEMS:
            if group != section:
                layout.addSpacing(16)
                layout.addWidget(make_label(tr(group).upper(), "SidebarSection"))
                layout.addSpacing(2)
                section = group
            elif key == "dashboard":
                layout.addWidget(make_label(tr("日常"), "SidebarSection"))
                layout.addSpacing(2)
            button = NavButton(tr(text), icon_name)
            button.clicked.connect(lambda _checked=False, k=key: self.navigate(k))
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            layout.addWidget(button)

        layout.addStretch(1)

        footer = QFrame()
        footer.setStyleSheet(
            f"QFrame {{ background: {theme.FOOTER_BG}; border: 1px solid {theme.FOOTER_BORDER};"
            " border-radius: 12px; }"
        )
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(12, 10, 12, 10)
        footer_layout.setSpacing(4)
        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        status_row.addWidget(Dot("#3FB984", 7))
        status_row.addWidget(make_label(tr("本地存储 · 离线可用"), "SidebarTagline"))
        status_row.addStretch(1)
        footer_layout.addLayout(status_row)
        self.sidebar_date = make_label(human_date(self.context.current_date), "SidebarTagline")
        self.sidebar_date.setToolTip(tr("当前正在查看的日期 · Ctrl+T 回到今天"))
        footer_layout.addWidget(self.sidebar_date)
        layout.addWidget(footer)
        return sidebar

    # ------------------------------------------------------------ 信号
    def _connect(self) -> None:
        self.context.dataChanged.connect(self._on_data_changed)
        self.context.toastRequested.connect(self.show_toast)
        self.context.deleted.connect(self._on_deleted)
        self.context.dateChanged.connect(
            lambda day: self.sidebar_date.setText(human_date(day))
        )

    def _install_shortcuts(self) -> None:
        for index, (key, *_rest) in enumerate(NAV_ITEMS, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda k=key: self.navigate(k))

        quick = QShortcut(QKeySequence("Ctrl+Shift+A"), self)
        quick.activated.connect(self.quick_add)
        search = QShortcut(QKeySequence("Ctrl+K"), self)
        search.activated.connect(self.open_search)
        undo = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        undo.activated.connect(self.undo_last_delete)
        trash = QShortcut(QKeySequence("Ctrl+Shift+Backspace"), self)
        trash.activated.connect(self.open_trash)
        today_shortcut = QShortcut(QKeySequence("Ctrl+T"), self)
        today_shortcut.activated.connect(self.go_today)
        back = QShortcut(QKeySequence("Alt+Left"), self)
        back.activated.connect(self.navigate_back)
        forward = QShortcut(QKeySequence("Alt+Right"), self)
        forward.activated.connect(self.navigate_forward)

    def _on_deleted(self, message: str, trash_id: int) -> None:
        self._last_trash_id = trash_id
        self.undo_bar.show_message(tr("{0} · 已移入回收站", message))

    def undo_last_delete(self) -> None:
        if not self._last_trash_id:
            self.show_toast(tr("没有可撤销的删除"), "info")
            return
        try:
            self.services.trash.restore(self._last_trash_id)
        except ValueError as exc:
            self.show_toast(str(exc), "error")
            return
        self._last_trash_id = None
        self.undo_bar.hide()
        self.context.notify(tr("已撤销删除"))

    def quick_add(self, mode: str = "expense", keyword: str = "") -> None:
        dialog = QuickAddDialog(
            self.services,
            self,
            initial_date=self.context.current_date,
            mode=mode,
            keyword=keyword,
        )
        if not dialog.exec_():
            return
        messages = {
            "expense": tr("已记录一笔花销"),
            "time": tr("已保存时间记录"),
            "schedule": tr("日程已创建"),
            "timer": tr("计时开始，可在时间页查看"),
        }
        self.context.notify(messages.get(dialog.saved_kind, tr("已保存")))

    def open_trash(self) -> None:
        from .dialogs.trash_dialog import TrashDialog

        dialog = TrashDialog(self.services, self)
        dialog.exec_()
        if dialog.restored:
            self.context.notify()

    # ------------------------------------------------------------ 全局搜索
    def open_search(self) -> None:
        dialog = CommandPalette(self.services, self)
        dialog.exec_()
        item = dialog.result_item
        if item is None:
            return
        if item.hit is not None:
            self._jump_to_hit(item.hit)
        elif item.action:
            self._run_palette_action(item.action)

    def _run_palette_action(self, action: str) -> None:
        if action.startswith("page:"):
            self.navigate(action.split(":", 1)[1])
        elif action.startswith("new:"):
            mode, _, keyword = action[4:].partition("|")
            if mode == "diary":
                self._quick_diary(keyword)
            else:
                self.quick_add(mode, keyword=keyword)
        elif action.startswith("template:"):
            self._start_template(action.split(":", 1)[1])
        elif action == "go_today":
            self.go_today()
        elif action == "open_diary":
            self.go_to("diary", self.context.current_date)
        elif action == "backup_now":
            self._backup_now()
        elif action == "open_trash":
            self.open_trash()
        else:
            # 兼容旧版命令面板的动作名
            legacy = {
                "quick_expense": "expense",
                "quick_timer": "time",
                "quick_schedule": "schedule",
            }
            if action in legacy:
                self.quick_add(legacy[action])

    def _start_template(self, raw_id: str) -> None:
        """命令面板里用常用活动模板一键开始计时。"""
        try:
            template_id = int(raw_id)
        except ValueError:
            return
        template = next(
            (item for item in self.services.templates.list() if item.id == template_id), None
        )
        if template is None:
            self.context.toast(tr("这个模板已被删除"), "error")
            return
        try:
            self.services.templates.start(template, self.services.time)
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        self.context.notify(tr("已开始计时 · {0}", template.name))
        self.go_to("time", self.context.current_date)

    def _backup_now(self) -> None:
        try:
            path = self.services.backup.backup_now()
        except Exception as exc:
            self.context.toast(tr("备份失败：{0}", exc), "error")
            return
        self.context.toast(tr("已备份：{0}", path.name), "success")

    def _quick_diary(self, keyword: str = "") -> None:
        self.go_to("diary", self.context.current_date)
        page = self.pages.get("diary")
        if keyword and page is not None and hasattr(page, "prefill_title"):
            page.prefill_title(keyword)

    def _jump_to_hit(self, hit) -> None:
        day = pd(hit.day) if hit.day else today()
        self.context.set_date(day)
        if hit.kind == "time":
            self.go_to("time", day)
        elif hit.kind == "expense":
            self.go_to("expense", day, keyword=hit.keyword or "")
        elif hit.kind == "schedule":
            page = self.pages["calendar"]
            occurrence = next(
                (
                    item
                    for item in self.services.schedule.day_occurrences(day)
                    if item.schedule.id == hit.ref_id
                ),
                None,
            )
            if occurrence is not None:
                page.open_occurrence(occurrence)
            else:
                page.set_date(day, focus=True)
            self.navigate("calendar")
        elif hit.kind == "diary":
            self.go_to("diary", day)
        elif hit.kind == "habit":
            self.go_to("habit", day)

    def show_reminder(self, reminder) -> None:
        self.banner.show_reminder(reminder)

    def _on_reminder_view(self, reminder) -> None:
        self.open_occurrence(reminder.occurrence)

    def open_occurrence(self, occurrence) -> None:
        page = self.pages["calendar"]
        page.open_occurrence(occurrence)
        self.navigate("calendar")

    def _on_data_changed(self, refresh_current: bool = True) -> None:
        current = self.stack.currentWidget()
        dashboard = self.pages.loaded("dashboard")
        if refresh_current and current is not None and hasattr(current, "refresh"):
            self._safe_refresh(current)
        # 概览页只在真正打开时刷新：日记/记忆点每 900ms 自动保存一次，
        # 没必要每次都把概览的时间、花销、日程、习惯全部重算一遍。
        for page in self.pages.loaded_pages():
            if page is current:
                continue
            if hasattr(page, "mark_dirty"):
                page.mark_dirty()

    def _safe_refresh(self, page) -> None:
        try:
            page.refresh()
            if hasattr(page, "after_refresh"):
                page.after_refresh()
        except Exception as exc:  # 数据库损坏/磁盘异常时保持窗口存活，提示用户去恢复备份
            self.context.toast(tr("刷新页面失败：{0}", exc), "error")

    def show_toast(self, message: str, kind: str = "success") -> None:
        self.toast.show_message(message, kind)

    # ------------------------------------------------------------ 窗口状态
    def _initial_page(self) -> str:
        last = self.services.preferences.last_page
        return last if last in self.pages else "dashboard"

    def _restore_window_state(self) -> None:
        raw = decode_geometry(self.services.preferences.window_geometry)
        if raw:
            try:
                restored = self.restoreGeometry(QByteArray(raw))
            except Exception:
                restored = False
            if restored:
                frame = self.frameGeometry()
                visible = any(
                    screen.availableGeometry().intersects(frame)
                    for screen in QApplication.screens()
                )
                if visible:
                    self._restored_geometry = True
                    self._start_maximized = self.services.preferences.window_maximized
                else:
                    self._center_default()
        if not self._restored_geometry:
            self._start_maximized = False

    def _center_default(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        width = min(1380, max(1080, available.width() - 80))
        height = min(900, max(700, available.height() - 100))
        self.resize(width, height)
        self.move(
            available.x() + max(0, (available.width() - width) // 2),
            available.y() + max(0, (available.height() - height) // 2),
        )

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not getattr(self, "_titlebar_applied", False):
            self._titlebar_applied = True
            apply_dark_titlebar(self, theme.SIDEBAR_BG, "#E8ECF4")

    def present(self) -> None:
        """显示窗口：有保存的几何就恢复，否则按屏幕大小居中。"""
        if not self._restored_geometry:
            self._center_default()
        if self._start_maximized:
            self.showMaximized()
        else:
            self.show()

    def _save_window_state(self) -> None:
        try:
            self.services.preferences.window_geometry = encode_geometry(
                bytes(self.saveGeometry())
            )
            self.services.preferences.window_maximized = self.isMaximized()
        except Exception:
            pass

    def activate_from_second_instance(self) -> None:
        """第二个实例启动时把已有窗口唤到前台，而不是再开一个。"""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------ 导航
    DATE_PAGES = frozenset({"dashboard", "time", "expense", "calendar", "diary", "memory", "habit"})

    def navigate(self, key: str, record: bool = True) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        if self.context.sync_dates and key in self.DATE_PAGES:
            self._apply_day(page, key, self.context.current_date)
        self.stack.setCurrentWidget(page)
        button = self.nav_buttons.get(key)
        if button and not button.isChecked():
            button.setChecked(True)
        changed = key != self.current_key
        self.current_key = key
        if record and changed:
            self._history = self._history[: self._history_index + 1]
            self._history.append(key)
            self._history_index = len(self._history) - 1
        try:
            self.services.preferences.last_page = key
        except Exception:
            pass
        try:
            if hasattr(page, "on_show"):
                page.on_show()
            elif hasattr(page, "refresh"):
                page.refresh()
        except Exception as exc:
            self.context.toast(tr("打开页面失败：{0}", exc), "error")

    def navigate_back(self) -> None:
        if self._history_index > 0:
            self._history_index -= 1
            self.navigate(self._history[self._history_index], record=False)

    def navigate_forward(self) -> None:
        if self._history_index + 1 < len(self._history):
            self._history_index += 1
            self.navigate(self._history[self._history_index], record=False)

    def _apply_day(
        self,
        page,
        key: str,
        day,
        keyword: str | None = None,
        focus: bool = False,
    ) -> None:
        """把「正在查看的日期」应用到目标页；刷新统一交给 navigate/on_show。"""
        if key == "expense":
            if keyword is not None:
                page.focus_keyword(day, keyword)
            elif (page.year, page.month) != (day.year, day.month):
                page.year, page.month = day.year, day.month
                page.month_nav.set_month(day.year, day.month)
            return
        if key == "calendar":
            page.set_date(day, focus=focus)
            return
        if key not in self.DATE_PAGES:
            return
        if getattr(page, "current_date", None) == day:
            return
        if key == "diary":
            try:
                page.flush()
            except Exception:
                pass
        page.set_date(day)

    def go_to(self, key: str, day=None, keyword: str = "") -> None:
        """带日期/关键词的跨页跳转：先设全局日期锚点，再打开目标页。"""
        page = self.pages.get(key)
        if page is None:
            return
        if day is not None:
            self.context.set_date(day)
            self._apply_day(
                page,
                key,
                day,
                keyword=keyword if key == "expense" else None,
                focus=True,
            )
        self.navigate(key)

    def open_stats(self, mode: str | None = None) -> None:
        page = self.pages.get("stats")
        if page is not None and mode:
            page.open_mode(mode)
        self.navigate("stats")

    def go_today(self) -> None:
        """一键回到今天：全局日期锚点 + 当前页同步 + 轻提示。"""
        day = today()
        self.context.set_date(day)
        page = self.pages.get(self.current_key)
        if page is not None:
            self._apply_day(
                page,
                self.current_key,
                day,
                keyword="" if self.current_key == "expense" else None,
                focus=True,
            )
            self._safe_refresh(page)
        self.context.toast(tr("已回到今天 · {0}", human_date(day)), "info")

    # 兼容既有调用（页面、托盘、日历）
    def open_dashboard(self, day) -> None:
        self.go_to("dashboard", day)

    def open_diary(self, day) -> None:
        self.go_to("diary", day)

    # ------------------------------------------------------------ 生命周期
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast._reposition()
        if hasattr(self, "undo_bar") and self.undo_bar.isVisible():
            self.undo_bar._reposition()

    def quit_app(self) -> None:
        """真正退出：托盘菜单、快捷键与关闭确认都走这里。"""
        self._force_quit = True
        self.close()

    def restart_app(self) -> None:
        """保存数据并关闭当前实例后，由独立后台进程延时拉起新实例（用于切换语言等）。

        先 shutdown 落盘、暂停计时并关闭数据库，再启动延时 2 秒的重启器，避免：
        1. 单实例锁尚未释放时新进程启动（try_acquire 的 removeServer 会误踢旧实例）；
        2. 用户取消退出（如日记保存失败）时新旧进程同时存活。
        """
        if not self.shutdown(save_state=True):
            return
        if os.environ.get("LIFETRACK_NO_RESTART") == "1":
            return
        script_args = [
            a for a in sys.argv[1:]
            if a not in ("--minimized", "--smoke-test")
        ]
        if getattr(sys, "frozen", False):
            file_path = str(Path(sys.executable).resolve())
            extra_args: list[str] = []
        else:
            file_path = str(Path(sys.executable).resolve())
            extra_args = [str(Path(__file__).resolve().parents[2] / "run.py")]
        all_args = extra_args + script_args
        # 用 PowerShell 单引号字面量转义路径中的单引号，避免命令行引号问题
        ps_args = ",".join("'" + a.replace("'", "''") + "'" for a in all_args)
        ps_cmd = (
            "Start-Sleep -Seconds 2; "
            f"Start-Process -FilePath '{file_path}'" + (f" -ArgumentList {ps_args}" if all_args else "")
        )
        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NO_WINDOW", 0
            )
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            creationflags=creationflags,
            close_fds=True,
        )
        self._force_quit = True
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def shutdown(self, save_state: bool = True) -> bool:
        """保存日记、暂停计时、关闭数据库。返回是否可以退出。"""
        if save_state:
            self._save_window_state()
        diary = self.pages.loaded("diary")
        try:
            saved = diary.flush() if diary is not None else True
        except Exception:
            saved = False
        if not saved:
            if not ConfirmDialog.ask(
                self,
                tr("日记尚未保存"),
                tr("当前日记保存失败，直接退出会丢失未保存的内容。仍要退出吗？"),
                tr("仍然退出"),
            ):
                return False
        try:
            # 正常退出时暂停计时，避免把关闭期间的时间计入活动时长
            self.services.time.pause_timer()
        except Exception:
            pass
        try:
            self.tray.stop()
        except Exception:
            pass
        try:
            self.services.close()
        except Exception:
            pass
        # 即使启动时因托盘设置了 quitOnLastWindowClosed=False，真正退出也要结束进程
        app = QApplication.instance()
        if app is not None:
            app.quit()
        return True

    def closeEvent(self, event):
        if self._force_quit:
            self._finish_quit(event)
            return
        behavior = self.services.preferences.close_behavior
        tray_ok = self._tray_usable()

        if behavior == CLOSE_QUIT:
            self._finish_quit(event)
            return
        if behavior == CLOSE_TRAY:
            if tray_ok:
                self._hide_to_tray()
                event.ignore()
            else:
                # 之前选了「驻留托盘」但托盘现在不可用，直接退出以免窗口凭空消失
                self._finish_quit(event)
            return

        # 每次询问
        choice, remember = CloseBehaviorDialog.ask(self, tray_ok)
        if choice == "cancel":
            event.ignore()
            return
        if remember:
            self.services.preferences.close_behavior = choice
        if choice == CLOSE_TRAY:
            self._hide_to_tray()
            event.ignore()
        else:
            self._finish_quit(event)

    def _tray_usable(self) -> bool:
        tray = getattr(self, "tray", None)
        return tray is not None and tray.available

    def _hide_to_tray(self) -> None:
        self.hide()
        if not self.services.preferences.tray_hint_shown:
            self.services.preferences.tray_hint_shown = True
            self.tray.tray.showMessage(
                tr("LifeTrack 仍在后台运行"),
                tr("窗口已最小化到系统托盘，日程提醒会继续工作。要完全退出，请右键托盘图标选择「退出 LifeTrack」。"),
                QSystemTrayIcon.Information,
                8000,
            )

    def _finish_quit(self, event) -> bool:
        """执行真正退出；日记保存失败时返回 False（由调用方忽略本次关闭）。"""
        if not self.shutdown():
            event.ignore()
            return False
        super().closeEvent(event)
        return True
