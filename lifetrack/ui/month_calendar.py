"""月历组件：只标记真正有内容的日子。

日记页与记忆点页共用同一套排布与标记规则，避免两个页面各自发明一套日历：
- 周一开始，固定 6 行（高度稳定，切换月份不跳动）；
- 非本月的日期淡显，不参与标记；
- 有内容的日子在数字下方点一个小圆点，未标记的日期保持普通文字，不加灰底、
  不写「未记录」——空白本身就是信息，不需要再强调一次；
- 选中日实心圆、今天空心描边，两者可叠加。
"""
from __future__ import annotations

from ..i18n import tr, weekday_short

import calendar
from datetime import date, timedelta

from PyQt5.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from . import theme

HEADER_H = 22
CELL_H = 26
ROWS = 6


def month_weeks(year: int, month: int) -> list[list[date]]:
    """返回 6×7 的日期网格，周一开始，前后用相邻月份补齐。"""
    first = date(year, month, 1)
    offset = first.weekday()
    start = first - timedelta(days=offset)
    return [
        [start + timedelta(days=row * 7 + col) for col in range(7)]
        for row in range(ROWS)
    ]


class MonthCalendar(QWidget):
    """紧凑月历；marks 传日期字符串集合，selected 传 date。"""

    clicked = pyqtSignal(object)  # date

    def __init__(self, parent=None, cell_height: int = CELL_H):
        super().__init__(parent)
        self._year = date.today().year
        self._month = date.today().month
        self._selected: date | None = None
        self._marks: set[str] = set()
        self._cell_h = cell_height
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._hover: date | None = None

    # ------------------------------------------------------------ 状态
    def set_month(self, year: int, month: int) -> None:
        self._year, self._month = int(year), int(month)
        self.update()

    def month(self) -> tuple[int, int]:
        return self._year, self._month

    def set_selected(self, day: date | None) -> None:
        self._selected = day
        self.update()

    def set_marks(self, marks) -> None:
        """marks 可以是 date 集合或 'YYYY-MM-DD' 字符串集合。"""
        normalized = set()
        for item in marks or ():
            normalized.add(item if isinstance(item, str) else item.isoformat())
        self._marks = normalized
        self.update()

    def marks(self) -> set[str]:
        return set(self._marks)

    def sizeHint(self) -> QSize:
        return QSize(280, HEADER_H + ROWS * self._cell_h + 4)

    def minimumSizeHint(self) -> QSize:
        return QSize(210, HEADER_H + ROWS * self._cell_h + 4)

    # ------------------------------------------------------------ 几何
    def _cell_rect(self, row: int, col: int) -> QRectF:
        width = self.width() / 7
        return QRectF(col * width, HEADER_H + row * self._cell_h, width, self._cell_h)

    def _date_at(self, x: float, y: float) -> date | None:
        if y < HEADER_H:
            return None
        row = int((y - HEADER_H) // self._cell_h)
        col = int(x // (self.width() / 7))
        if not (0 <= row < ROWS and 0 <= col < 7):
            return None
        return month_weeks(self._year, self._month)[row][col]

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        base = QFont(self.font())
        base.setPixelSize(11)
        painter.setFont(base)
        painter.setPen(QColor(theme.MUTED))
        width = self.width() / 7
        for col, label in enumerate([weekday_short(i) for i in range(7)]):
            painter.drawText(
                QRectF(col * width, 0, width, HEADER_H), Qt.AlignCenter, label
            )

        weeks = month_weeks(self._year, self._month)
        today = date.today()
        for row, week in enumerate(weeks):
            for col, day in enumerate(week):
                rect = self._cell_rect(row, col)
                in_month = day.month == self._month
                selected = self._selected == day
                marked = in_month and day.isoformat() in self._marks

                center = rect.center()
                radius = min(rect.width(), rect.height()) / 2 - 3
                if selected:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(theme.PRIMARY))
                    painter.drawEllipse(center, radius, radius)
                elif day == today:
                    painter.setPen(QPen(QColor(theme.PRIMARY), 1.2))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawEllipse(center, radius, radius)

                number = QFont(base)
                number.setPixelSize(12)
                number.setWeight(QFont.DemiBold if marked or selected else QFont.Normal)
                painter.setFont(number)
                if selected:
                    color = "#FFFFFF"
                elif not in_month:
                    color = "#B9C2D2"
                elif marked:
                    color = theme.TEXT
                else:
                    color = theme.TEXT_SECONDARY
                painter.setPen(QColor(color))
                painter.drawText(rect, Qt.AlignCenter, str(day.day))

                if marked and not selected:
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(theme.PRIMARY))
                    dot = 3.0
                    painter.drawEllipse(
                        QRectF(center.x() - dot / 2, rect.bottom() - 6.5, dot, dot)
                    )

        painter.setFont(base)
        if self.hasFocus() and self.property("kbFocus"):
            painter.setPen(QPen(QColor(theme.PRIMARY_700), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(
                QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 8, 8
            )
        painter.end()

    # ------------------------------------------------------------ 交互
    def mouseMoveEvent(self, event) -> None:
        day = self._date_at(event.x(), event.y())
        if day != self._hover:
            self._hover = day
            self.setCursor(Qt.PointingHandCursor if day else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            day = self._date_at(event.x(), event.y())
            if day is not None:
                self.setFocus(Qt.MouseFocusReason)
                self._selected = day
                self.update()
                self.clicked.emit(day)
                return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        current = self._selected or date(self._year, self._month, 1)
        step = {
            Qt.Key_Left: -1,
            Qt.Key_Right: 1,
            Qt.Key_Up: -7,
            Qt.Key_Down: 7,
        }.get(event.key())
        if step is not None:
            # 先记住新位置再发信号：连续按方向键才能一天一天走，而不是原地打转
            target = current + timedelta(days=step)
            self._selected = target
            self.update()
            self.clicked.emit(target)
            return
        if event.key() == Qt.Key_Home:
            target = date(self._year, self._month, 1)
            self._selected = target
            self.update()
            self.clicked.emit(target)
            return
        if event.key() == Qt.Key_End:
            target = date(
                self._year, self._month, calendar.monthrange(self._year, self._month)[1]
            )
            self._selected = target
            self.update()
            self.clicked.emit(target)
            return
        super().keyPressEvent(event)
