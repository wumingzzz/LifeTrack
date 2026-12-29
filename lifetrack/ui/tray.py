"""系统托盘与日程提醒。

职责：
- 托盘图标与菜单（打开 / 快速记录 / 今日概览 / 退出）；
- 每 20 秒检查一次到期提醒，通过 Windows 系统通知（托盘气泡）弹出；
- 同时在主窗口顶部显示一条提醒横幅，作为托盘不可用时的兜底。

边界：提醒依赖 LifeTrack 进程运行。完全退出程序或关机后不会提醒，
因此界面上不会出现「退出后仍能提醒」这类不实描述。
"""
from __future__ import annotations

import os
from datetime import datetime

from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QAction,
    QFrame,
    QHBoxLayout,
    QMenu,
    QSystemTrayIcon,
)

from .. import config
from ..services.reminder_service import Reminder
from . import icons
from .components import make_button, make_icon_button, make_label
from ..i18n import tr

CHECK_INTERVAL_MS = 20_000


class ReminderBanner(QFrame):
    """主窗口内的提醒条：不遮挡操作，可一键跳到对应日程。"""

    viewRequested = pyqtSignal(object)
    dismissed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ReminderBanner")
        self.setStyleSheet(
            "QFrame#ReminderBanner { background: #FFF8EC; border: 1px solid #F3D9AE;"
            " border-radius: 12px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 10, 9)
        layout.setSpacing(10)
        badge = make_label("", size=16)
        badge.setPixmap(icons.icon_pixmap("bell", "#C98A2E", 18))
        layout.addWidget(badge)
        self.title_label = make_label("", "Secondary", weight=600)
        layout.addWidget(self.title_label)
        self.detail_label = make_label("", "Muted")
        layout.addWidget(self.detail_label)
        layout.addStretch(1)
        self.view_btn = make_button(tr("查看"), "Ghost")
        self.view_btn.clicked.connect(self._on_view)
        layout.addWidget(self.view_btn)
        close_btn = make_icon_button("x", tr("关闭提醒"))
        close_btn.clicked.connect(self._on_close)
        layout.addWidget(close_btn)
        self._reminder: Reminder | None = None
        self.setVisible(False)

    def show_reminder(self, reminder: Reminder) -> None:
        self._reminder = reminder
        start = reminder.start_at.strftime("%H:%M")
        self.title_label.setText(tr("日程提醒 · {0}", reminder.schedule.title))
        self.detail_label.setText(tr("{0} 开始（还有 {1} 分钟）", start, max(0, reminder.minutes_until_start)))
        self.setVisible(True)

    def _on_view(self) -> None:
        if self._reminder is not None:
            self.viewRequested.emit(self._reminder)
        self.setVisible(False)

    def _on_close(self) -> None:
        self.setVisible(False)
        self.dismissed.emit()


class TrayController(QObject):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window
        self.services = window.services
        self._last_reminder: Reminder | None = None
        self.available = (
            QSystemTrayIcon.isSystemTrayAvailable()
            and os.environ.get("LIFETRACK_NO_TRAY") != "1"
        )

        self.tray = QSystemTrayIcon(QIcon(icons.make_logo(64)), self)
        self.tray.setToolTip(f"{config.APP_NAME} · {config.APP_NAME_CN}")
        self.menu = QMenu()
        open_action = QAction(tr("打开主窗口"), self.menu)
        open_action.triggered.connect(self.show_window)
        quick_action = QAction(tr("快速记录…"), self.menu)
        quick_action.triggered.connect(self._quick_add)
        dashboard_action = QAction(tr("今日概览"), self.menu)
        dashboard_action.triggered.connect(self._open_dashboard)
        self.reminder_action = QAction("", self.menu)
        self.reminder_action.setEnabled(False)
        quit_action = QAction(tr("退出 LifeTrack"), self.menu)
        quit_action.triggered.connect(self.window.quit_app)
        self.menu.addAction(open_action)
        self.menu.addAction(quick_action)
        self.menu.addAction(dashboard_action)
        self.menu.addSeparator()
        self.menu.addAction(self.reminder_action)
        self.menu.addSeparator()
        self.menu.addAction(quit_action)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.messageClicked.connect(self._on_message_clicked)

        self.timer = QTimer(self)
        self.timer.setInterval(CHECK_INTERVAL_MS)
        self.timer.timeout.connect(self.check_reminders)

    # ------------------------------------------------------------ 生命周期
    def start(self) -> None:
        if not self.available:
            return
        self.tray.show()
        self.timer.start()
        QTimer.singleShot(1500, self.check_reminders)

    def stop(self) -> None:
        self.timer.stop()
        self.tray.hide()

    def refresh_status(self) -> None:
        if not self.services.preferences.reminders_enabled:
            self.reminder_action.setText(tr("提醒已关闭（可在设置中开启）"))
        else:
            lead = self.services.preferences.reminder_lead_minutes
            self.reminder_action.setText(tr("提醒：提前 {0} 分钟 · 程序运行中有效", lead))

    # ------------------------------------------------------------ 菜单
    def show_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def _open_dashboard(self) -> None:
        self.show_window()
        self.window.open_dashboard(datetime.now().date())

    def _quick_add(self) -> None:
        self.show_window()
        self.window.quick_add()

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.window.isVisible() and not self.window.isMinimized():
                self.window.hide()
            else:
                self.show_window()

    # ------------------------------------------------------------ 提醒
    def check_reminders(self, now: datetime | None = None) -> None:
        self.refresh_status()
        try:
            due = self.services.reminders.due(now)
        except Exception as exc:  # 数据库异常不应让托盘失效
            self.window.context.toast(tr("提醒检查失败：{0}", exc), "error")
            return
        for reminder in due:
            self._notify(reminder)

    def _notify(self, reminder: Reminder) -> None:
        self._last_reminder = reminder
        start = reminder.start_at.strftime("%H:%M")
        title = tr("日程提醒 · {0}", reminder.schedule.title)
        body = tr("{0} 开始", start)
        if reminder.lead_minutes:
            body += tr("，还有 {0} 分钟", max(0, reminder.minutes_until_start))
        if reminder.schedule.note:
            body += f"\n{reminder.schedule.note[:60]}"
        if self.available and self.tray.isVisible():
            self.tray.showMessage(title, body, QSystemTrayIcon.Information, 15000)
        self.window.show_reminder(reminder)
        self.services.reminders.mark_fired(reminder)

    def _on_message_clicked(self) -> None:
        reminder = self._last_reminder
        if reminder is None:
            return
        self.show_window()
        self.window.open_occurrence(reminder.occurrence)
