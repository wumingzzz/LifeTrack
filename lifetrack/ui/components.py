"""通用界面组件：卡片、页头、日期选择、空状态、表单弹窗、提示条。"""
from __future__ import annotations

from ..i18n import cat_label, tr

from datetime import date, timedelta

from PyQt5.QtCore import (
    QDate,
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt5.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme


# ------------------------------------------------------------------ 小工具
def rgba(hex_color: str, alpha: float) -> str:
    color = QColor(hex_color)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha:.2f})"


class KeyboardFocus(QObject):
    """Qt 没有 :focus-visible：只在键盘导航时给焦点控件打标记。

    QSS 用 ``[kbFocus="true"]:focus`` 画焦点环；鼠标点击后立即清除标记，
    避免点完按钮留一圈蓝框。这里只维护标记，不改控件行为。
    """

    NAV_KEYS = {
        Qt.Key_Tab,
        Qt.Key_Backtab,
        Qt.Key_Up,
        Qt.Key_Down,
        Qt.Key_Left,
        Qt.Key_Right,
        Qt.Key_Home,
        Qt.Key_End,
    }

    def __init__(self, app):
        super().__init__(app)
        self._keyboard = False
        self._current = None
        app.installEventFilter(self)
        app.focusChanged.connect(self._on_focus_changed)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.KeyPress and event.key() in self.NAV_KEYS:
            self._keyboard = True
        elif kind in (QEvent.MouseButtonPress, QEvent.Wheel):
            self._keyboard = False
            self._mark(self._current, False)
        return False

    def _on_focus_changed(self, old, new):
        self._mark(old, False)
        self._current = new
        self._mark(new, self._keyboard)

    @staticmethod
    def _mark(widget, visible: bool) -> None:
        if widget is None:
            return
        value = "true" if visible else "false"
        if widget.property("kbFocus") == value:
            return
        widget.setProperty("kbFocus", value)
        # 动态属性变化要重新抛光，属性选择器才会重新匹配
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()


def make_label(
    text: str = "",
    obj: str | None = None,
    *,
    size: int | None = None,
    weight: int | None = None,
    color: str | None = None,
    wrap: bool = False,
) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    if obj:
        label.setObjectName(obj)
    if wrap:
        label.setWordWrap(True)
    styles = []
    if size:
        styles.append(f"font-size: {size}px;")
    if weight:
        styles.append(f"font-weight: {weight};")
    if color:
        styles.append(f"color: {color};")
    if styles:
        label.setStyleSheet(" ".join(styles))
    return label


def make_button(
    text: str,
    kind: str = "Secondary",
    icon_name: str | None = None,
    icon_color: str | None = None,
    parent=None,
) -> QPushButton:
    button = QPushButton(text, parent)
    button.setObjectName(kind)
    button.setCursor(QCursor(Qt.PointingHandCursor))
    if icon_name:
        color = icon_color or ("#FFFFFF" if kind == "Primary" else theme.TEXT_SECONDARY)
        button.setIcon(icons.make_icon(icon_name, color, 18))
        button.setIconSize(QSize(18, 18))
    return button


def make_icon_button(icon_name: str, tooltip: str = "", color: str | None = None, size: int = 18) -> QPushButton:
    button = QPushButton()
    button.setObjectName("IconButton")
    button.setCursor(QCursor(Qt.PointingHandCursor))
    button.setIcon(icons.make_icon(icon_name, color or theme.MUTED, size))
    button.setIconSize(QSize(size, size))
    button.setFixedSize(size + 14, size + 14)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def divider(vertical: bool = False) -> QFrame:
    line = QFrame()
    line.setObjectName("VerticalDivider" if vertical else "Divider")
    if vertical:
        line.setFixedWidth(1)
    else:
        line.setFixedHeight(1)
    return line


def fill_category_combo(combo, categories, empty_text: str | None = None) -> None:
    from PyQt5.QtGui import QIcon

    combo.clear()
    if empty_text:
        combo.addItem(empty_text, None)
    for category in categories:
        combo.addItem(QIcon(icons.dot_pixmap(category.color, 12)), cat_label(category.name), category.id)


def category_icon(color: str):
    from PyQt5.QtGui import QIcon

    return QIcon(icons.dot_pixmap(color, 12))


def select_combo_data(combo, value) -> None:
    index = combo.findData(value)
    combo.setCurrentIndex(index if index >= 0 else 0)


# ------------------------------------------------------------------ 卡片
def _apply_shadow(widget: QWidget, radius: int = 28, y_offset: int = 6, alpha: int = 20) -> None:
    """给卡片加一层柔和阴影，让白卡从浅灰背景里「浮」起来，摆脱扁平感。"""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(radius)
    effect.setOffset(0, y_offset)
    effect.setColor(QColor(15, 34, 62, alpha))
    widget.setGraphicsEffect(effect)


class Card(QFrame):
    def __init__(self, parent=None, padding: tuple[int, int, int, int] = (18, 16, 18, 16), spacing: int = 10):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*padding)
        self.body.setSpacing(spacing)
        _apply_shadow(self)


class SoftCard(QFrame):
    def __init__(self, parent=None, padding: tuple[int, int, int, int] = (12, 10, 12, 10), spacing: int = 5):
        super().__init__(parent)
        self.setObjectName("SoftCard")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*padding)
        self.body.setSpacing(spacing)


class ClickableCard(Card):
    clicked = pyqtSignal()

    def __init__(self, parent=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        # 卡片是 QFrame，默认不进 Tab 链；可点就得能用键盘激活
        self.setFocusPolicy(Qt.TabFocus)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class StatCard(Card):
    """可下钻的指标卡：点击后跳到对应模块的明细页。"""

    clicked = pyqtSignal()

    def __init__(
        self,
        title: str,
        icon_name: str = "chart",
        accent: str = theme.PRIMARY,
        parent=None,
        clickable: bool = False,
    ):
        super().__init__(parent, padding=(16, 14, 16, 14), spacing=6)
        self.accent = accent
        self._clickable = clickable
        if clickable:
            self.setCursor(QCursor(Qt.PointingHandCursor))
            self.setToolTip(tr("点击查看对应模块的明细"))
            self.setFocusPolicy(Qt.TabFocus)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = make_label(title, "Secondary", weight=600)
        top.addWidget(self.title_label)
        top.addStretch(1)

        self.badge = QLabel()
        self.badge.setFixedSize(32, 32)
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setPixmap(icons.icon_pixmap(icon_name, accent, 17))
        self.badge.setStyleSheet(f"background: {rgba(accent, 0.12)}; border-radius: 10px;")
        top.addWidget(self.badge)
        self.body.addLayout(top)

        self.value_label = make_label("—", "StatValue")
        self.body.addWidget(self.value_label)
        self.body.addSpacing(2)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self.sub_label = make_label("", "Muted")
        self.delta_label = make_label("", size=12, weight=600)
        bottom.addWidget(self.sub_label)
        bottom.addStretch(1)
        bottom.addWidget(self.delta_label)
        self.body.addLayout(bottom)

    def set_value(self, text: str) -> None:
        self.value_label.setText(text)

    def set_sub(self, text: str) -> None:
        self.sub_label.setText(text)

    def set_delta(self, text: str, tone: str = "muted") -> None:
        colors = {
            "up": theme.SUCCESS_TEXT,
            "down": theme.DANGER_TEXT,
            "muted": theme.MUTED,
            "primary": theme.PRIMARY_700,
        }
        self.delta_label.setStyleSheet(f"color: {colors.get(tone, theme.MUTED)}; font-size: 12px; font-weight: 600;")
        self.delta_label.setText(text)

    def mouseReleaseEvent(self, event):
        if self._clickable and event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if self._clickable and event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        self.title_label = make_label(title, "H2")
        text_box.addWidget(self.title_label)
        self.subtitle_label = None
        if subtitle:
            self.subtitle_label = make_label(subtitle, "Muted")
            text_box.addWidget(self.subtitle_label)
        layout.addLayout(text_box)
        layout.addStretch(1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(6)
        layout.addLayout(self.actions)


class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None):
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        self.title_label = make_label(title, "H1")
        self.subtitle_label = make_label(subtitle, "Muted")
        text_box.addWidget(self.title_label)
        text_box.addWidget(self.subtitle_label)
        outer.addLayout(text_box)
        outer.addStretch(1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        outer.addLayout(self.actions)


class EmptyState(QWidget):
    """空状态：一句事实 + 一句引导 + 一个就地可点的主行动按钮。"""

    def __init__(
        self,
        title: str,
        hint: str = "",
        icon_name: str = "book",
        parent=None,
        action_text: str = "",
        on_action=None,
    ):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 26, 20, 26)
        layout.setSpacing(8)
        badge = QLabel()
        badge.setFixedSize(52, 52)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(icons.icon_pixmap(icon_name, theme.MUTED, 24))
        badge.setStyleSheet("background: #F1F5FC; border-radius: 18px;")
        layout.addWidget(badge, 0, Qt.AlignHCenter)
        self.title_label = make_label(title, "H3")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)
        self.hint_label = make_label(hint, "Muted", wrap=True)
        self.hint_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.hint_label)
        self.action_btn = None
        if action_text and on_action is not None:
            self.action_btn = make_button(action_text, "Primary", "plus", "#FFFFFF")
            self.action_btn.clicked.connect(on_action)
            layout.addWidget(self.action_btn, 0, Qt.AlignHCenter)
        layout.addStretch(1)


class Pill(QLabel):
    def __init__(self, text: str, color: str = theme.PRIMARY, bg: str | None = None, parent=None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.PlainText)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(
            f"background: {bg or rgba(color, 0.12)}; color: {color}; border-radius: 8px;"
            "padding: 2px 8px; font-size: 11px; font-weight: 600;"
        )
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class Dot(QWidget):
    def __init__(self, color: str, size: int = 8, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        if QColor(color) != self._color:
            self._color = QColor(color)
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(0, 0, self.width(), self.height())


class ComboBox(QComboBox):
    """带自绘下拉箭头的下拉框：Fusion 样式下默认箭头几乎不可见。"""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(theme.MUTED), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        center_x = self.width() - 15
        center_y = self.height() / 2 - 1
        path = QPainterPath()
        path.moveTo(center_x - 4, center_y)
        path.lineTo(center_x, center_y + 4)
        path.lineTo(center_x + 4, center_y)
        painter.drawPath(path)


class DateEdit(QPushButton):
    """轻量日期选择器：外观与输入框一致，点击弹出日历。

    原生 QDateEdit 首次构造会连带初始化日历/本地化数据，实测一次性阻塞 ~500ms
    （启动时第一个 DateNav 就踩中）；这里改为按钮 + 首次点击才创建 QCalendarWidget，
    启动零成本，交互与接口（date/setDate/dateChanged/setDisplayFormat）保持兼容。
    """

    dateChanged = pyqtSignal(QDate)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DateField")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.TabFocus)
        self.setMinimumHeight(34)
        self._date = QDate.currentDate()
        self._format = "yyyy 年 M 月 d 日"
        self._popup = None
        self._calendar = None
        self.clicked.connect(self._open_popup)
        self._sync_text()

    # —— 兼容 QDateEdit 的常用接口 ——
    def setCalendarPopup(self, enabled: bool) -> None:
        self._popup_enabled = bool(enabled)

    def setAlignment(self, *_args) -> None:
        """文本始终居中（保留 QDateEdit 调用兼容）。"""

    def setDisplayFormat(self, fmt: str) -> None:
        self._format = fmt
        self._sync_text()

    def setDate(self, value: QDate) -> None:
        value = QDate(value)
        if value == self._date:
            return
        self._date = value
        self._sync_text()
        self.dateChanged.emit(QDate(value))

    def date(self) -> QDate:
        return QDate(self._date)

    def _sync_text(self) -> None:
        self.setText(self._date.toString(self._format))

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        icons.paint_icon(
            painter,
            QRectF(self.width() - 27, (self.height() - 14) / 2, 14, 14),
            "calendar",
            theme.MUTED,
            1.8,
        )

    def _open_popup(self) -> None:
        if self._calendar is None:
            from PyQt5.QtWidgets import QCalendarWidget

            self._popup = QFrame(self, Qt.Popup)
            self._popup.setObjectName("CalendarPopup")
            popup_layout = QVBoxLayout(self._popup)
            popup_layout.setContentsMargins(8, 8, 8, 8)
            popup_layout.setSpacing(0)
            self._calendar = QCalendarWidget(self._popup)
            self._calendar.setGridVisible(False)
            self._calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
            self._calendar.setFirstDayOfWeek(Qt.Monday)
            self._calendar.clicked.connect(self._on_picked)
            popup_layout.addWidget(self._calendar)
        self._calendar.setSelectedDate(self._date)
        self._calendar.setCurrentPage(self._date.year(), self._date.month())
        self._popup.adjustSize()
        self._popup.move(self.mapToGlobal(QPoint(0, self.height() + 4)))
        self._popup.show()

    def _on_picked(self, picked: QDate) -> None:
        self.setDate(picked)
        if self._popup is not None:
            self._popup.hide()


class CheckBox(QCheckBox):
    """自绘复选框：默认 Fusion 样式在浅色主题里看不出勾选状态，这里统一画出来。"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setCursor(QCursor(Qt.PointingHandCursor))

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        return QSize(metrics.width(self.text()) + 34, 26)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = 18
        box = QRectF(1, (self.height() - side) / 2, side, side)
        checked = self.isChecked()
        painter.setPen(QColor(theme.PRIMARY if checked else "#D5DDEB"))
        painter.setBrush(QColor(theme.PRIMARY if checked else "#FFFFFF"))
        painter.drawRoundedRect(box, 5, 5)
        if checked:
            painter.setPen(
                QPen(QColor("#FFFFFF"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            )
            path = QPainterPath()
            path.moveTo(box.left() + 4.2, box.center().y())
            path.lineTo(box.left() + 7.4, box.bottom() - 5.2)
            path.lineTo(box.right() - 4.0, box.top() + 5.4)
            painter.drawPath(path)
        painter.setPen(QColor(theme.TEXT_SECONDARY))
        painter.setFont(self.font())
        painter.drawText(
            QRectF(28, 0, max(0, self.width() - 28), self.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            self.text(),
        )


class ChipPicker(QWidget):


    changed = pyqtSignal(object)

    def __init__(self, columns: int = 4, parent=None):
        super().__init__(parent)
        self._columns = columns
        self._buttons: list[QPushButton] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setHorizontalSpacing(6)
        self._layout.setVerticalSpacing(6)
        self._group.buttonClicked.connect(self._on_clicked)

    def _on_clicked(self, button) -> None:
        self.changed.emit(button.property("value"))

    def set_items(self, items: list[tuple[int | None, str, str]], value=None) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
                item.widget().deleteLater()
        self._buttons = []
        for button in self._group.buttons():
            self._group.removeButton(button)
        for index, (item_id, label, color) in enumerate(items):
            button = QPushButton(label)
            button.setObjectName("Chip")
            button.setCheckable(True)
            button.setCursor(QCursor(Qt.PointingHandCursor))
            button.setProperty("value", item_id)
            if color:
                button.setIcon(icons.make_icon("circle", color, 12))
                button.setIconSize(QSize(10, 10))
            self._group.addButton(button)
            self._layout.addWidget(button, index // self._columns, index % self._columns)
            self._buttons.append(button)
            if item_id == value:
                button.setChecked(True)
        if value is None and self._buttons:
            self._buttons[0].setChecked(True)

    def value(self):
        button = self._group.checkedButton()
        return button.property("value") if button is not None else None

    def set_value(self, value) -> None:
        for button in self._buttons:
            if button.property("value") == value:
                button.setChecked(True)
                return



class ProgressLine(QWidget):
    """轻量进度条，支持超过 100% 时显示警示色。"""

    def __init__(self, parent=None, height: int = 8):
        super().__init__(parent)
        self._percent = 0.0
        self._color = theme.PRIMARY
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_value(self, percent: float, color: str | None = None) -> None:
        self._percent = max(0.0, min(100.0, percent))
        self._color = color or theme.PRIMARY
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        radius = self.height() / 2
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#EDF1F8"))
        painter.drawRoundedRect(self.rect(), radius, radius)
        if self._percent <= 0:
            return
        width = max(self.height(), int(self.width() * self._percent / 100))
        painter.setBrush(QColor(self._color))
        painter.drawRoundedRect(0, 0, width, self.height(), radius, radius)


# ------------------------------------------------------------------ 日期导航
class DateNav(QWidget):
    changed = pyqtSignal(object)  # datetime.date

    def __init__(self, initial: date | None = None, parent=None, show_today: bool = True):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.prev_btn = make_icon_button("chevron-left", tr("前一天"))
        self.next_btn = make_icon_button("chevron-right", tr("后一天"))
        self.date_edit = DateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(tr("yyyy 年 M 月 d 日"))
        # 文本实测 171px + 左右内边距 20 + 下拉区 26 + 边框，236 才不会把「日」压在图标下
        self.date_edit.setFixedWidth(236)
        self.date_edit.setMinimumWidth(236)
        self.date_edit.setAlignment(Qt.AlignCenter)
        self.weekday_label = make_label("", "Muted")
        self.weekday_label.setFixedWidth(32)
        self.weekday_label.setAlignment(Qt.AlignCenter)

        layout.addWidget(self.prev_btn)
        layout.addWidget(self.date_edit)
        layout.addWidget(self.weekday_label)
        layout.addWidget(self.next_btn)
        if show_today:
            self.today_btn = make_button(tr("今天"), "Ghost")
            self.today_btn.setFixedHeight(32)
            layout.addWidget(self.today_btn)
            self.today_btn.clicked.connect(lambda: self.set_date(date.today(), emit=True))
        else:
            self.today_btn = None

        self.prev_btn.clicked.connect(lambda: self._shift(-1))
        self.next_btn.clicked.connect(lambda: self._shift(1))
        self.date_edit.dateChanged.connect(self._on_edit)
        self.set_date(initial or date.today(), emit=False)

    def _on_edit(self, qdate: QDate) -> None:
        self._update_weekday(qdate.toPyDate())
        self.changed.emit(qdate.toPyDate())

    def _shift(self, days: int) -> None:
        self.set_date(self.date() + timedelta(days=days), emit=True)

    def _update_weekday(self, value: date) -> None:
        names = [tr("周一"), tr("周二"), tr("周三"), tr("周四"), tr("周五"), tr("周六"), tr("周日")]
        self.weekday_label.setText(names[value.weekday()])

    def set_date(self, value: date, emit: bool = False) -> None:
        self.date_edit.blockSignals(True)
        self.date_edit.setDate(QDate(value.year, value.month, value.day))
        self.date_edit.blockSignals(False)
        self._update_weekday(value)
        if emit:
            self.changed.emit(value)

    def date(self) -> date:
        return self.date_edit.date().toPyDate()


# ------------------------------------------------------------------ 弹窗
class ConfirmDialog(QDialog):
    def __init__(
        self,
        title: str,
        message: str,
        confirm_text: str = tr("确认删除"),
        cancel_text: str = tr("取消"),
        danger: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 20)
        outer.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        badge = QLabel()
        badge.setFixedSize(42, 42)
        badge.setAlignment(Qt.AlignCenter)
        accent = theme.DANGER if danger else theme.PRIMARY
        badge.setPixmap(icons.icon_pixmap("trash" if danger else "check", accent, 20))
        badge.setStyleSheet(f"background: {rgba(accent, 0.12)}; border-radius: 12px;")
        head.addWidget(badge, 0, Qt.AlignTop)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        text_box.addWidget(make_label(title, "H2"))
        text_box.addWidget(make_label(message, "Secondary", wrap=True))
        head.addLayout(text_box, 1)
        outer.addLayout(head)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = make_button(cancel_text, "Secondary")
        confirm = make_button(confirm_text, "Danger" if danger else "Primary")
        cancel.clicked.connect(self.reject)
        confirm.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(confirm)
        outer.addLayout(buttons)

    @staticmethod
    def ask(parent, title: str, message: str, confirm_text: str = tr("确认删除"), danger: bool = True) -> bool:
        dialog = ConfirmDialog(title, message, confirm_text, danger=danger, parent=parent)
        return dialog.exec_() == QDialog.Accepted


class CloseBehaviorDialog(QDialog):
    """关闭窗口时询问：直接退出 / 驻留托盘，可勾选「记住选择」。"""

    def __init__(self, tray_available: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("关闭 LifeTrack"))
        self.setModal(True)
        self.setMinimumWidth(460)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 20)
        outer.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(12)
        badge = QLabel()
        badge.setFixedSize(42, 42)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(icons.icon_pixmap("stop", theme.PRIMARY, 20))
        badge.setStyleSheet(f"background: {rgba(theme.PRIMARY, 0.12)}; border-radius: 12px;")
        head.addWidget(badge, 0, Qt.AlignTop)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        text_box.addWidget(make_label(tr("要退出还是驻留后台？"), "H2"))
        text_box.addWidget(
            make_label(
                tr("直接退出会停止日程提醒；驻留后台则提醒继续工作，之后可从系统托盘重新打开。"),
                "Secondary",
                wrap=True,
            )
        )
        head.addLayout(text_box, 1)
        outer.addLayout(head)

        self.remember_check = CheckBox(tr("记住我的选择，以后不再询问"))
        outer.addWidget(self.remember_check)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = make_button(tr("取消"), "Ghost")
        self.tray_btn = make_button(tr("最小化到托盘"), "Secondary")
        quit_btn = make_button(tr("直接退出"), "Primary")
        cancel.clicked.connect(self.reject)
        self.tray_btn.clicked.connect(self._choose_tray)
        quit_btn.clicked.connect(self._choose_quit)
        self.tray_btn.setEnabled(tray_available)
        if not tray_available:
            self.tray_btn.setToolTip(tr("当前系统托盘不可用"))
        buttons.addWidget(cancel)
        buttons.addWidget(self.tray_btn)
        buttons.addWidget(quit_btn)
        outer.addLayout(buttons)

        self._result = "cancel"

    def _choose_tray(self) -> None:
        self._result = "tray"
        self.accept()

    def _choose_quit(self) -> None:
        self._result = "quit"
        self.accept()

    @staticmethod
    def ask(parent, tray_available: bool) -> tuple[str, bool]:
        """返回 (选择, 是否记住)。选择为 quit / tray / cancel。"""
        dialog = CloseBehaviorDialog(tray_available, parent)
        if dialog.exec_() != QDialog.Accepted:
            return "cancel", False
        return dialog._result, dialog.remember_check.isChecked()


class FormDialog(QDialog):
    """带统一头部 / 校验提示 / 底部按钮的表单弹窗。"""

    def __init__(self, title: str, subtitle: str = "", parent=None, width: int = 520):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 20)
        outer.setSpacing(14)

        outer.addWidget(make_label(title, "H1"))
        if subtitle:
            outer.addWidget(make_label(subtitle, "Muted", wrap=True))

        self.card = Card(padding=(18, 16, 18, 16), spacing=12)
        self.form = QVBoxLayout()
        self.form.setSpacing(12)
        self.card.body.addLayout(self.form)
        outer.addWidget(self.card)

        self.error_label = make_label("", "ErrorText", wrap=True)
        self.error_label.setVisible(False)
        outer.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.extra_actions = QHBoxLayout()
        buttons.addLayout(self.extra_actions)
        buttons.addStretch(1)
        self.cancel_btn = make_button(tr("取消"), "Secondary")
        self.save_btn = make_button(tr("保存"), "Primary")
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn.clicked.connect(self._on_save)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.save_btn)
        outer.addLayout(buttons)

    def add_field(self, label_text: str, widget: QWidget, hint: str = "") -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(make_label(label_text, "Secondary", weight=500))
        layout.addWidget(widget)
        if hint:
            layout.addWidget(make_label(hint, "Muted", wrap=True))
        self.form.addWidget(box)
        return box

    def add_row(self, *widgets: QWidget) -> None:
        row = QHBoxLayout()
        row.setSpacing(12)
        for widget in widgets:
            row.addWidget(widget, 1)
        self.form.addLayout(row)

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(bool(message))

    def _on_save(self) -> None:
        self.show_error("")
        try:
            self.perform_save()
        except ValueError as exc:
            self.show_error(str(exc))
        except Exception as exc:  # 防止未处理异常直接崩溃
            self.show_error(tr("保存失败：{0}", exc))
        else:
            self.accept()

    def perform_save(self) -> None:  # pragma: no cover - 由子类实现
        raise NotImplementedError


class ColorButton(QPushButton):
    """颜色选择按钮：点击打开系统取色器，显示色点与十六进制值。"""

    def __init__(self, color: str = theme.PRIMARY, parent=None):
        super().__init__(parent)
        self.setObjectName("Secondary")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedHeight(36)
        self._color = color
        self._refresh()
        self.clicked.connect(self._choose)

    def _refresh(self) -> None:
        from PyQt5.QtGui import QIcon

        self.setIcon(QIcon(icons.dot_pixmap(self._color, 16)))
        self.setIconSize(QSize(14, 14))
        self.setText(self._color.upper())
        self.setStyleSheet(
            f"QPushButton {{ background: #FFFFFF; border: 1px solid #DEE4F0; border-radius: 10px;"
            f" padding: 6px 12px; color: {theme.TEXT_SECONDARY}; text-align: left; }}"
            f"QPushButton:hover {{ border-color: {theme.PRIMARY}; }}"
        )

    def _choose(self) -> None:
        from PyQt5.QtWidgets import QColorDialog

        color = QColorDialog.getColor(QColor(self._color), self, tr("选择颜色"))
        if color.isValid():
            self.set_color(color.name())

    def set_color(self, color: str) -> None:
        self._color = color
        self._refresh()

    def color(self) -> str:
        return self._color


class UndoBar(QFrame):
    """删除后的撤销条：停留在底部左侧，12 秒内可撤销。"""

    undoRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("UndoBar")
        self.setStyleSheet(
            "QFrame#UndoBar { background: #1E293B; border-radius: 12px; }"
            "QFrame#UndoBar QLabel { color: #FFFFFF; font-size: 13px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(10)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(18, 18)
        self.icon_label.setPixmap(icons.icon_pixmap("trash", "#9CB8FF", 16))
        layout.addWidget(self.icon_label)
        self.text_label = QLabel("")
        self.text_label.setTextFormat(Qt.PlainText)
        layout.addWidget(self.text_label)
        self.undo_btn = QPushButton(tr("撤销"))
        self.undo_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.undo_btn.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,0.14); color: #FFFFFF; border: none;"
            " border-radius: 8px; padding: 4px 12px; font-size: 12px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(255,255,255,0.24); }"
        )
        self.undo_btn.clicked.connect(self._on_undo)
        layout.addWidget(self.undo_btn)
        close_btn = QPushButton("×")
        close_btn.setCursor(QCursor(Qt.PointingHandCursor))
        close_btn.setFixedSize(20, 20)
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #94A3B8; border: none; font-size: 15px; }"
            "QPushButton:hover { color: #FFFFFF; }"
        )
        close_btn.clicked.connect(self.hide)
        layout.addWidget(close_btn)
        self.setVisible(False)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration: int = 12000) -> None:
        self.text_label.setText(text)
        self.adjustSize()
        self._reposition()
        self.setVisible(True)
        self.raise_()
        self._timer.start(duration)

    def _on_undo(self) -> None:
        self.hide()
        self._timer.stop()
        self.undoRequested.emit()

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        self.move(28, max(28, parent.height() - self.height() - 28))


class Toast(QFrame):
    """右下角轻提示，自动消失，不打断操作。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setStyleSheet(
            "QFrame#Toast { background: #1E293B; border-radius: 12px; }"
            "QLabel { color: #FFFFFF; font-size: 13px; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(8)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(18, 18)
        self.text_label = QLabel("")
        self.text_label.setTextFormat(Qt.PlainText)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.text_label)
        self.setVisible(False)
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def show_message(self, text: str, kind: str = "success", duration: int = 2600) -> None:
        color = {"success": "#7BE3B4", "error": "#FF9F9F", "info": "#9CB8FF"}.get(kind, "#FFFFFF")
        icon_name = {"success": "check", "error": "x", "info": "sun"}.get(kind, "check")
        self.icon_label.setPixmap(icons.icon_pixmap(icon_name, color, 18))
        self.text_label.setText(text)
        self.adjustSize()
        self._reposition()
        self.setVisible(True)
        self.raise_()
        self._opacity.setOpacity(1.0)
        self._timer.start(duration)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        margin = 28
        self.move(
            max(margin, parent.width() - self.width() - margin),
            max(margin, parent.height() - self.height() - margin),
        )

    def _fade_out(self) -> None:
        self._animation = QPropertyAnimation(self._opacity, b"opacity", self)
        self._animation.setDuration(220)
        self._animation.setStartValue(1.0)
        self._animation.setEndValue(0.0)
        self._animation.setEasingCurve(QEasingCurve.InOutQuad)
        self._animation.finished.connect(lambda: self.setVisible(False))
        self._animation.start()


def clear_layout(layout) -> None:
    """递归清空布局中的控件，用于列表重建。"""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
            continue
        child = item.layout()
        if child is not None:
            clear_layout(child)
