"""主窗口：侧边导航 + 页面栈 + 全局轻提示。"""
from __future__ import annotations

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
from ..services.preferences import CLOSE_ASK, CLOSE_QUIT, CLOSE_TRAY
from ..utils import human_date, pd, today
from . import icons, theme
from .components import CloseBehaviorDialog, ConfirmDialog, Dot, Toast, UndoBar, make_label
from .context import AppContext
from .dialogs.command_palette import CommandPalette
from .dialogs.quick_add import QuickAddDialog
from .pages.calendar_page import CalendarPage
from .pages.dashboard import DashboardPage
from .pages.diary_page import DiaryPage
from .pages.expense_page import ExpensePage
from .pages.habit_page import HabitPage
from .pages.settings_page import SettingsPage
from .pages.stats_page import StatsPage
from .pages.time_page import TimePage
from .tray import ReminderBanner, TrayController
from .window_state import decode_geometry, encode_geometry
from .window_theme import apply_dark_titlebar

NAV_ITEMS = [
    ("dashboard", "今日概览", "home", "日常"),
    ("time", "时间记录", "clock", "日常"),
    ("expense", "花销管理", "wallet", "日常"),
    ("calendar", "日程日历", "calendar", "日常"),
    ("diary", "日记", "book", "日常"),
    ("habit", "习惯打卡", "check", "日常"),
    ("stats", "数据统计", "chart", "回顾"),
    ("settings", "设置", "settings", "系统"),
]


class NavButton(QPushButton):
    def __init__(self, text: str, icon_name: str, parent=None):
        super().__init__(text, parent)
        self._icon_name = icon_name
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedHeight(38)
        self.setIconSize(QSize(18, 18))
        self.toggled.connect(self._sync_icon)
        self._sync_icon(False)

    def _sync_icon(self, checked: bool) -> None:
        color = "#FFFFFF" if checked else theme.SIDEBAR_TEXT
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

        self.pages = {
            "dashboard": DashboardPage(self.services, self.context),
            "time": TimePage(self.services, self.context),
            "expense": ExpensePage(self.services, self.context),
            "calendar": CalendarPage(self.services, self.context),
            "diary": DiaryPage(self.services, self.context),
            "habit": HabitPage(self.services, self.context),
            "stats": StatsPage(self.services, self.context),
            "settings": SettingsPage(self.services, self.context),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        self.toast = Toast(self)
        self.undo_bar = UndoBar(self)
        self.undo_bar.undoRequested.connect(self.undo_last_delete)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 22, 14, 18)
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
        text_box.addWidget(make_label("生活轨迹 · 个人管理", "SidebarTagline"))
        brand.addLayout(text_box, 1)
        layout.addLayout(brand)
        layout.addSpacing(16)

        search_btn = QPushButton()
        search_btn.setObjectName("SidebarSearch")
        search_btn.setFixedHeight(34)
        search_btn.setCursor(QCursor(Qt.PointingHandCursor))
        search_btn.setToolTip("全局搜索（Ctrl+K）")
        search_layout = QHBoxLayout(search_btn)
        search_layout.setContentsMargins(9, 0, 8, 0)
        search_layout.setSpacing(7)
        search_icon = QLabel()
        search_icon.setPixmap(icons.icon_pixmap("search", theme.SIDEBAR_TEXT, 14))
        search_icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        search_layout.addWidget(search_icon)
        search_text = QLabel("搜索记录")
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
        section = "日常"
        for key, text, icon_name, group in NAV_ITEMS:
            if group != section:
                layout.addSpacing(14)
                layout.addWidget(make_label(group.upper(), "SidebarSection"))
                layout.addSpacing(2)
                section = group
            elif key == "dashboard":
                layout.addWidget(make_label("日常", "SidebarSection"))
                layout.addSpacing(2)
            button = NavButton(text, icon_name)
            button.clicked.connect(lambda _checked=False, k=key: self.navigate(k))
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            layout.addWidget(button)

        layout.addStretch(1)

        footer = QFrame()
        footer.setStyleSheet("QFrame { background: #1B2740; border-radius: 12px; }")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(12, 10, 12, 10)
        footer_layout.setSpacing(5)
        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        status_row.addWidget(Dot("#3FB984", 7))
        status_row.addWidget(make_label("本地存储 · 离线可用", "SidebarTagline"))
        status_row.addStretch(1)
        footer_layout.addLayout(status_row)
        footer_layout.addWidget(make_label(human_date(today()), "SidebarTagline"))
        layout.addWidget(footer)
        return sidebar

    # ------------------------------------------------------------ 信号
    def _connect(self) -> None:
        self.context.dataChanged.connect(self._on_data_changed)
        self.context.toastRequested.connect(self.show_toast)
        self.context.deleted.connect(self._on_deleted)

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

    def _on_deleted(self, message: str, trash_id: int) -> None:
        self._last_trash_id = trash_id
        self.undo_bar.show_message(f"{message} · 已移入回收站")

    def undo_last_delete(self) -> None:
        if not self._last_trash_id:
            self.show_toast("没有可撤销的删除", "info")
            return
        try:
            self.services.trash.restore(self._last_trash_id)
        except ValueError as exc:
            self.show_toast(str(exc), "error")
            return
        self._last_trash_id = None
        self.undo_bar.hide()
        self.context.notify("已撤销删除")

    def quick_add(self, mode: str = "expense") -> None:
        page = self.pages.get(self.current_key)
        initial = getattr(page, "current_date", None) or today()
        dialog = QuickAddDialog(self.services, self, initial_date=initial, mode=mode)
        if not dialog.exec_():
            return
        messages = {
            "expense": "已记录一笔花销",
            "time": "已保存时间记录",
            "schedule": "日程已创建",
            "timer": "计时开始，可在时间页查看",
        }
        self.context.notify(messages.get(dialog.saved_kind, "已保存"))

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
        elif action == "quick_expense":
            self.quick_add("expense")
        elif action == "quick_timer":
            self.quick_add("timer")
        elif action == "quick_schedule":
            self.quick_add("schedule")
        elif action == "open_trash":
            self.open_trash()

    def _jump_to_hit(self, hit) -> None:
        day = pd(hit.day) if hit.day else today()
        if hit.kind == "time":
            self.pages["time"].set_date(day)
            self.navigate("time")
        elif hit.kind == "expense":
            self.pages["expense"].focus_keyword(day, hit.keyword)
            self.navigate("expense")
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
                page.focus_date(day)
            self.navigate("calendar")
        elif hit.kind == "diary":
            self.open_diary(day)
        elif hit.kind == "habit":
            self.navigate("habit")

    def show_reminder(self, reminder) -> None:
        self.banner.show_reminder(reminder)

    def _on_reminder_view(self, reminder) -> None:
        self.open_occurrence(reminder.occurrence)

    def open_occurrence(self, occurrence) -> None:
        page = self.pages["calendar"]
        page.open_occurrence(occurrence)
        self.navigate("calendar")

    def _on_data_changed(self) -> None:
        current = self.stack.currentWidget()
        dashboard = self.pages.get("dashboard")
        if current is not None and hasattr(current, "refresh"):
            self._safe_refresh(current)
        if dashboard is not None and dashboard is not current:
            self._safe_refresh(dashboard)
        for page in self.pages.values():
            if page is not current and page is not dashboard:
                if hasattr(page, "mark_dirty"):
                    page.mark_dirty()

    def _safe_refresh(self, page) -> None:
        try:
            page.refresh()
        except Exception as exc:  # 数据库损坏/磁盘异常时保持窗口存活，提示用户去恢复备份
            self.context.toast(f"刷新页面失败：{exc}", "error")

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
    def navigate(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        button = self.nav_buttons.get(key)
        if button and not button.isChecked():
            button.setChecked(True)
        self.current_key = key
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
            self.context.toast(f"打开页面失败：{exc}", "error")

    def open_dashboard(self, day) -> None:
        page = self.pages["dashboard"]
        page.set_date(day)
        self.navigate("dashboard")

    def open_diary(self, day) -> None:
        page = self.pages["diary"]
        page.flush()
        page.set_date(day)
        self.navigate("diary")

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

    def shutdown(self, save_state: bool = True) -> bool:
        """保存日记、暂停计时、关闭数据库。返回是否可以退出。"""
        if save_state:
            self._save_window_state()
        diary = self.pages.get("diary")
        try:
            saved = diary.flush() if diary is not None else True
        except Exception:
            saved = False
        if not saved:
            if not ConfirmDialog.ask(
                self,
                "日记尚未保存",
                "当前日记保存失败，直接退出会丢失未保存的内容。仍要退出吗？",
                "仍然退出",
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
                "LifeTrack 仍在后台运行",
                "窗口已最小化到系统托盘，日程提醒会继续工作。"
                "要完全退出，请右键托盘图标选择「退出 LifeTrack」。",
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
