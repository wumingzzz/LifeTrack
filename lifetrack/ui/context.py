"""页面间共享的上下文：数据变更通知、页面跳转、全局日期、轻提示。"""
from __future__ import annotations

from datetime import date, datetime

from PyQt5.QtCore import QObject, pyqtSignal

from ..services import Services
from ..utils import today


class AppContext(QObject):
    dataChanged = pyqtSignal(bool)  # 参数：是否顺带刷新当前页
    toastRequested = pyqtSignal(str, str)
    deleted = pyqtSignal(str, int)  # (提示文案, 回收站条目 id)
    dateChanged = pyqtSignal(object)  # 全局「正在查看的日期」

    def __init__(self, services: Services, parent=None):
        super().__init__(parent)
        self.services = services
        self.main = None  # MainWindow 在创建后注入
        # 所有页面共享一个日期锚点：从任意页面跳转、或点 DateNav 改日期，
        # 其它页面在下次显示时自动跟随（可在设置里关闭）。
        self.current_date: date = today()
        self.sync_dates: bool = True

    def notify(
        self, message: str | None = None, kind: str = "success", refresh_current: bool = True
    ) -> None:
        """数据已写入：通知界面刷新，并可附带一条提示。

        ``refresh_current=False`` 给「保存后自己已经刷新过」的编辑页用，避免
        同一次自动保存把列表和日历重建两遍。
        """
        self.dataChanged.emit(refresh_current)
        if message:
            self.toastRequested.emit(message, kind)

    def notify_deleted(
        self, message: str, trash_id: int | None, refresh_current: bool = True
    ) -> None:
        """删除成功：刷新界面并显示可撤销提示。"""
        self.dataChanged.emit(refresh_current)
        self.toastRequested.emit(message, "info")
        if trash_id:
            self.deleted.emit(message, int(trash_id))

    def toast(self, message: str, kind: str = "success") -> None:
        self.toastRequested.emit(message, kind)

    def set_date(self, day: date) -> None:
        """统一设置全局日期锚点；重复设置同一天不触发信号。"""
        if not isinstance(day, date) or isinstance(day, datetime):
            return
        if day == self.current_date:
            return
        self.current_date = day
        self.dateChanged.emit(day)

    def navigate(self, key: str) -> None:
        if self.main:
            self.main.navigate(key)

    def open_dashboard(self, day: date) -> None:
        if self.main:
            self.main.go_to("dashboard", day)

    def open_time(self, day: date) -> None:
        if self.main:
            self.main.go_to("time", day)

    def open_expense(self, day: date, keyword: str = "") -> None:
        if self.main:
            self.main.go_to("expense", day, keyword=keyword)

    def open_calendar(self, day: date) -> None:
        if self.main:
            self.main.go_to("calendar", day)

    def open_diary(self, day: date) -> None:
        if self.main:
            self.main.go_to("diary", day)

    def open_memory(self, day: date) -> None:
        if self.main:
            self.main.go_to("memory", day)

    def open_habit(self, day: date) -> None:
        if self.main:
            self.main.go_to("habit", day)

    def open_stats(self, mode: str | None = None) -> None:
        """打开统计页；mode 为空时保持页面上一次选的周期。"""
        if self.main:
            self.main.open_stats(mode)

    def go_today(self) -> None:
        if self.main:
            self.main.go_today()
