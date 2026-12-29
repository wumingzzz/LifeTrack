"""全局搜索 / 命令面板：一个入口找到所有记录，也能直接执行常用动作。"""
from __future__ import annotations

from dataclasses import dataclass

from PyQt5.QtCore import QEvent, QPoint, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFontMetrics
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...services.search_service import SearchHit
from .. import icons, theme
from ..components import make_label, rgba
from ..ime_widgets import CompositionLineEdit
from ...i18n import tr

KIND_ICONS = {
    "time": "clock",
    "expense": "wallet",
    "schedule": "calendar",
    "diary": "book",
    "habit": "check",
}

KIND_COLORS = {
    "time": theme.PRIMARY,
    "expense": theme.WARNING,
    "schedule": "#2FA8A0",
    "diary": theme.PURPLE,
    "habit": theme.SUCCESS,
}

ACTION_ICON_COLOR = theme.PRIMARY


@dataclass
class PaletteItem:
    kind: str            # hit 类型，或 action
    title: str
    subtitle: str
    icon: str
    color: str
    hit: SearchHit | None = None
    action: str = ""


class ElidedLabel(QLabel):
    """按控件宽度省略文本，避免长备注把行撑开。"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setText(text)
        self.setWordWrap(False)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt 接口
        self._full = text or ""
        self._apply()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        metrics = QFontMetrics(self.font())
        available = max(40, self.width() - 4)
        super().setText(metrics.elidedText(self._full, Qt.ElideRight, available))
        self.setToolTip(self._full if metrics.horizontalAdvance(self._full) > available else "")


class PaletteRow(QFrame):
    activated = pyqtSignal(object)

    def __init__(self, item: PaletteItem, parent=None):
        super().__init__(parent)
        self.item = item
        self._selected = False
        self.setObjectName("PaletteRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(52)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(10)

        badge = QLabel()
        badge.setFixedSize(30, 30)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(icons.icon_pixmap(item.icon, item.color, 16))
        badge.setStyleSheet(f"background: {rgba(item.color, 0.11)}; border-radius: 9px;")
        layout.addWidget(badge)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(1)
        title = ElidedLabel(item.title)
        title.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px; font-weight: 600;")
        subtitle = ElidedLabel(item.subtitle)
        subtitle.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        if not item.subtitle:
            subtitle.setVisible(False)
        text_box.addWidget(title)
        text_box.addWidget(subtitle)
        layout.addLayout(text_box, 1)

        self._apply_style()

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._apply_style()

    def _apply_style(self) -> None:
        if self._selected:
            self.setStyleSheet(
                "QFrame#PaletteRow {"
                f" background: {theme.PRIMARY_SOFT};"
                f" border: 1px solid #C7D7F8; border-radius: 10px;"
                "}"
            )
        else:
            self.setStyleSheet(
                "QFrame#PaletteRow { background: transparent; border: 1px solid transparent;"
                " border-radius: 10px; }"
                "QFrame#PaletteRow:hover { background: #F4F7FD; }"
            )

    def enterEvent(self, event):
        parent = self.parent()
        while parent is not None and not isinstance(parent, CommandPalette):
            parent = parent.parent()
        if parent is not None:
            parent.select_row(parent.row_index(self))
        super().enterEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.activated.emit(self.item)
        super().mouseReleaseEvent(event)


class CommandPalette(QDialog):
    """无边框搜索面板：Ctrl+K 打开，Esc 关闭。"""

    chosen = pyqtSignal(object)

    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.services = services
        self.result_item: PaletteItem | None = None
        self._rows: list[PaletteRow] = []
        self._group_starts: list[int] = []
        self._index = -1
        self._build()
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(150)
        self._debounce.timeout.connect(self._run_search)
        self.input.textChanged.connect(lambda _text: self._debounce.start())
        self.input.installEventFilter(self)
        self._build_actions()
        self.select_row(0)

    # ------------------------------------------------------------ 布局
    def _build(self) -> None:
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.resize(680, 540)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        card = QFrame()
        card.setObjectName("PaletteCard")
        card.setStyleSheet(
            "QFrame#PaletteCard {"
            f" background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
            " border-radius: 16px; }"
        )
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(38)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(15, 23, 42, 70))
        card.setGraphicsEffect(shadow)
        outer.addWidget(card)

        body = QVBoxLayout(card)
        body.setContentsMargins(16, 14, 16, 10)
        body.setSpacing(8)

        input_row = QHBoxLayout()
        input_row.setSpacing(9)
        search_icon = QLabel()
        search_icon.setPixmap(icons.icon_pixmap("search", theme.MUTED, 18))
        input_row.addWidget(search_icon)
        self.input = CompositionLineEdit()
        self.input.setPlaceholderText(tr("搜索时间、花销、日程、日记、习惯…"))
        self.input.setStyleSheet(
            f"QLineEdit {{ border: none; background: transparent; color: {theme.TEXT};"
            " font-size: 15px; padding: 6px 0; }"
        )
        self.input.setMinimumHeight(34)
        input_row.addWidget(self.input, 1)
        hint = make_label(tr("Esc 关闭"), "Muted")
        input_row.addWidget(hint)
        body.addLayout(input_row)
        body.addWidget(self._divider())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setMinimumHeight(300)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(content)
        self.list_layout.setContentsMargins(0, 2, 0, 8)
        self.list_layout.setSpacing(2)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(content)
        body.addWidget(self.scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status = make_label("", "Muted")
        footer.addWidget(self.status, 1)
        footer.addWidget(make_label(tr("↑↓ 选择   Tab 切换分组   Enter 打开   Esc 关闭"), "Muted"))
        body.addLayout(footer)

    @staticmethod
    def _divider() -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.BORDER_SOFT};")
        return line

    # ------------------------------------------------------------ 数据
    def _build_actions(self) -> None:
        self._clear_rows()
        self._add_header(tr("快捷操作"))
        actions = [
            (tr("记一笔花销"), tr("金额、分类、备注一次填完"), "wallet", "new:expense|"),
            (tr("记录时间 / 开始计时"), tr("保存时间段，或直接开始计时"), "clock", "new:time|"),
            (tr("新建日程"), tr("安排今天或之后的计划"), "calendar", "new:schedule|"),
            (tr("写今天的日记"), tr("打开当前日期的日记"), "book", "open_diary"),
            (tr("回到今天"), tr("所有页面同步回今天（Ctrl+T）"), "sun", "go_today"),
            (tr("立即备份"), tr("把当前数据库备份到 backups/"), "download", "backup_now"),
            (tr("打开回收站"), tr("恢复或彻底删除记录"), "trash", "open_trash"),
        ]
        for title, subtitle, icon, action in actions:
            self._add_row(
                PaletteItem("action", title, subtitle, icon, ACTION_ICON_COLOR, action=action)
            )
        try:
            templates = self.services.templates.list()[:5]
        except Exception:
            templates = []
        if templates:
            self._add_header(tr("常用活动 · 一键计时"))
            for tpl in templates:
                self._add_row(
                    PaletteItem(
                        "action",
                        tr("开始：{0}", tpl.title),
                        tr("模板「{0}」· 已使用 {1} 次", tpl.name, getattr(tpl, 'usage_count', 0)),
                        "zap",
                        theme.PURPLE,
                        action=f"template:{tpl.id}",
                    )
                )
        self._add_header(tr("跳转"))
        pages = [
            (tr("今日概览"), "home", "dashboard"),
            (tr("时间记录"), "clock", "time"),
            (tr("花销管理"), "wallet", "expense"),
            (tr("日程日历"), "calendar", "calendar"),
            (tr("日记"), "book", "diary"),
            (tr("习惯打卡"), "check", "habit"),
            (tr("数据统计"), "chart", "stats"),
            (tr("设置"), "settings", "settings"),
        ]
        for title, icon, key in pages:
            self._add_row(
                PaletteItem("action", title, tr("打开页面"), icon, ACTION_ICON_COLOR, action=f"page:{key}")
            )
        self._finish_rows()
        self.status.setText(tr("输入关键词开始搜索；↑↓ 选择，Tab 切换分组"))

    def _run_search(self) -> None:
        if self.input.is_composing():
            # 中文输入法组合期间不触发，避免把拼音当成关键词
            self._debounce.start()
            return
        keyword = self.input.text().strip()
        if not keyword:
            self._build_actions()
            self.select_row(0)
            return
        try:
            groups = self.services.search.search(keyword)
        except Exception as exc:
            self._clear_rows()
            self.list_layout.insertWidget(0, make_label(tr("搜索失败：{0}", exc), "ErrorText", wrap=True))
            self.list_layout.addStretch(1)
            self.status.setText(tr("搜索失败"))
            self._index = -1
            return
        self._clear_rows()
        if not groups:
            # 三态之三：搜不到就直接把关键词带进新建表单，不用再点一次「快速记录」
            self._add_header(tr("没有找到「{0}」· 直接新建一条", keyword))
            for title, subtitle, icon, mode in (
                (tr("记一笔花销"), tr("备注将带上这个关键词"), "wallet", "expense"),
                (tr("记录时间"), tr("活动名称将带上这个关键词"), "clock", "time"),
                (tr("新建日程"), tr("标题将带上这个关键词"), "calendar", "schedule"),
                (tr("写一篇日记"), tr("日记标题将带上这个关键词"), "book", "diary"),
            ):
                self._add_row(
                    PaletteItem(
                        "action",
                        f"{title}：{keyword}",
                        subtitle,
                        icon,
                        ACTION_ICON_COLOR,
                        action=f"new:{mode}|{keyword}",
                    )
                )
            self._finish_rows()
            self.status.setText(tr("0 条结果 · 可直接新建"))
            self.select_row(0)
            return
        total = 0
        for group in groups:
            self._add_header(f"{group.label} · {len(group.hits)}")
            for hit in group.hits:
                total += 1
                self._add_row(
                    PaletteItem(
                        hit.kind,
                        hit.title,
                        hit.subtitle,
                        KIND_ICONS.get(hit.kind, "search"),
                        KIND_COLORS.get(hit.kind, theme.PRIMARY),
                        hit=hit,
                    )
                )
        self._finish_rows()
        self.status.setText(tr("{0} 条结果", total))
        self.select_row(0)

    # ------------------------------------------------------------ 行管理
    def _clear_rows(self) -> None:
        self._rows = []
        self._group_starts = []
        self._index = -1
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # 先脱离父级再排队删除：deleteLater 要等事件循环，截图/快速输入时会残留重影
                widget.setParent(None)
                widget.deleteLater()
            del item

    def _add_header(self, text: str) -> None:
        self._group_starts.append(len(self._rows))
        label = make_label(text, "Muted")
        label.setContentsMargins(8, 7, 8, 2)
        self.list_layout.addWidget(label)

    def _add_row(self, item: PaletteItem) -> None:
        row = PaletteRow(item)
        row.activated.connect(self._activate)
        self._rows.append(row)
        self.list_layout.addWidget(row)

    def _finish_rows(self) -> None:
        self.list_layout.addStretch(1)
        self._index = -1

    def row_index(self, row: PaletteRow) -> int:
        try:
            return self._rows.index(row)
        except ValueError:
            return -1

    def select_row(self, index: int) -> None:
        if not self._rows:
            self._index = -1
            return
        index = max(0, min(index, len(self._rows) - 1))
        if self._index >= 0 and self._index < len(self._rows):
            self._rows[self._index].set_selected(False)
        self._index = index
        row = self._rows[index]
        row.set_selected(True)
        self.scroll.ensureWidgetVisible(row, 0, 24)

    def _jump_group(self, direction: int) -> None:
        """Tab / Shift+Tab 在「快捷操作 / 模板 / 分组结果」之间跳转。"""
        starts = self._group_starts
        if not starts or self._index < 0:
            return
        if direction > 0:
            target = next((start for start in starts if start > self._index), starts[0])
        else:
            target = next(
                (start for start in reversed(starts) if start < self._index), starts[-1]
            )
        self.select_row(target)

    def _activate(self, item: PaletteItem) -> None:
        if item.kind == "action":
            self.result_item = item
            self.chosen.emit(item)
            self.accept()
            return
        self.result_item = item
        self.chosen.emit(item)
        self.accept()

    # ------------------------------------------------------------ 键盘
    def eventFilter(self, obj, event):
        if obj is self.input and event.type() == QEvent.KeyPress:
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                step = 1 if key == Qt.Key_Down else -1
                self.select_row(self._index + step)
                return True
            if key == Qt.Key_Tab:
                self._jump_group(-1 if event.modifiers() & Qt.ShiftModifier else 1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                if 0 <= self._index < len(self._rows):
                    self._activate(self._rows[self._index].item)
                return True
            if key == Qt.Key_Escape:
                self.reject()
                return True
            if key == Qt.Key_K and event.modifiers() & Qt.ControlModifier:
                self.reject()
                return True
        return super().eventFilter(obj, event)

    def showEvent(self, event):
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.window().frameGeometry().center()
            self.move(center - QPoint(self.width() // 2, self.height() // 2))
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry()
            if self.height() > available.height() - 60:
                self.resize(self.width(), max(360, available.height() - 60))
            if self.width() > available.width() - 40:
                self.resize(max(480, available.width() - 40), self.height())
        QTimer.singleShot(0, self.input.setFocus)
