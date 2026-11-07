"""页面间共享的上下文：数据变更通知、页面跳转、轻提示。"""
from __future__ import annotations

from datetime import date

from PyQt5.QtCore import QObject, pyqtSignal

from ..services import Services


class AppContext(QObject):
    dataChanged = pyqtSignal()
    toastRequested = pyqtSignal(str, str)
    deleted = pyqtSignal(str, int)  # (提示文案, 回收站条目 id)

    def __init__(self, services: Services, parent=None):
        super().__init__(parent)
        self.services = services
        self.main = None  # MainWindow 在创建后注入

    def notify(self, message: str | None = None, kind: str = "success") -> None:
        """数据已写入：通知界面刷新，并可附带一条提示。"""
        self.dataChanged.emit()
        if message:
            self.toastRequested.emit(message, kind)

    def notify_deleted(self, message: str, trash_id: int | None) -> None:
        """删除成功：刷新界面并显示可撤销提示。"""
        self.dataChanged.emit()
        self.toastRequested.emit(message, "info")
        if trash_id:
            self.deleted.emit(message, int(trash_id))

    def toast(self, message: str, kind: str = "success") -> None:
        self.toastRequested.emit(message, kind)

    def navigate(self, key: str) -> None:
        if self.main:
            self.main.navigate(key)

    def open_dashboard(self, day: date) -> None:
        if self.main:
            self.main.open_dashboard(day)

    def open_diary(self, day: date) -> None:
        if self.main:
            self.main.open_diary(day)
