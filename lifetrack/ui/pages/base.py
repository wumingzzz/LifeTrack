"""页面基类：统一滚动区域、懒刷新机制。"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QScrollArea, QVBoxLayout, QWidget
from ...i18n import tr


class BasePage(QWidget):
    def __init__(self, services, context, parent=None):
        super().__init__(parent)
        self.services = services
        self.context = context
        # 与编辑页的「正文未保存」区分开：这里只表示页面数据可能过期
        self._needs_refresh = True
        self.setObjectName("PageBody")
        self._build()

    def _build(self) -> None:  # pragma: no cover - 子类实现
        raise NotImplementedError

    def refresh(self) -> None:  # pragma: no cover - 子类实现
        pass

    def on_show(self) -> None:
        if not self._needs_refresh:
            return
        try:
            self.refresh()
        except Exception as exc:  # 数据损坏/磁盘异常时保持窗口存活，下次进入再试
            if self.context is not None:
                self.context.toast(tr("刷新页面失败：{0}", exc), "error")
            return
        self.after_refresh()

    def mark_dirty(self) -> None:
        self._needs_refresh = True

    def after_refresh(self) -> None:
        self._needs_refresh = False


class ScrollPage(BasePage):
    def __init__(self, services, context, parent=None, margins=(20, 16, 20, 18), spacing: int = 12):
        self._margins = margins
        self._spacing = spacing
        super().__init__(services, context, parent)

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("PageBody")
        self.content = QVBoxLayout(self.container)
        self.content.setContentsMargins(*self._margins)
        self.content.setSpacing(self._spacing)
        self.scroll.setWidget(self.container)
        outer.addWidget(self.scroll)
        self.build_content()

    def build_content(self) -> None:  # pragma: no cover - 子类实现
        raise NotImplementedError
