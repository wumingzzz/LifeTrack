"""时间页的 24 小时拖选条（只负责「选出时间段」这一件事）。

交互参照 Toggl Track 日历视图（"click an empty slot or drag across a range to
add a time log"）与 Google Calendar 日视图：在空白处按下并拖动直接框出时间段，
选区两端可拉伸、中间可整体平移，吸附 15 分钟。纯展示用的「计划 vs 实际」
时间轴仍是 charts.TimelineBar，两者职责分开，不混在一根条上。
"""
from __future__ import annotations

import html

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import theme
from .charts import _font
from ..i18n import tr

MINUTES_PER_DAY = 1440


def clock_text(minute: int) -> str:
    """把「当日第 N 分钟」写成 HH:MM，1440 显示为 24:00。"""
    minute = max(0, min(MINUTES_PER_DAY, int(minute)))
    if minute == MINUTES_PER_DAY:
        return "24:00"
    return f"{minute // 60:02d}:{minute % 60:02d}"


class TimeRangeBar(QWidget):
    """可拖选起止时间的 24 小时条。

    ``rangeChanged`` 在任何区间变化后触发（含程序设置）；``userChanged`` 只在
    鼠标/键盘操作时触发，页面据此区分「用户自己拖过」与「代码带入的默认值」。
    """

    STEP = 15
    MIN_SPAN = 15
    HANDLE_TOLERANCE = 7

    rangeChanged = pyqtSignal(int, int)
    userChanged = pyqtSignal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._start = 9 * 60
        self._end = 10 * 60
        self._busy: list[tuple[int, int, str, str]] = []
        self._now: int | None = None
        self._conflict = False
        self._drag: str | None = None
        self._anchor = 0
        self._press_start = 0
        self._press_end = 0

        self.setObjectName("TimeRangeBar")
        self.setAccessibleName(tr("时间范围拖动条"))
        self.setToolTip(
            tr("在空白处拖动创建时间段；拖两端拉伸，拖中间平移。\n左右方向键平移选区，Shift + 方向键调整结束时间，Home / End 移到当天首尾。")
        )
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    # ------------------------------------------------------------ 对外接口
    def range(self) -> tuple[int, int]:
        return self._start, self._end

    def set_range(self, start: int, end: int, user: bool = False) -> None:
        """设置区间。只有鼠标/键盘调用才吸附，程序带入日程时间要保持原样。"""
        start = max(0, min(MINUTES_PER_DAY - self.MIN_SPAN, int(start)))
        end = max(start + self.MIN_SPAN, min(MINUTES_PER_DAY, int(end)))
        if (start, end) == (self._start, self._end):
            return
        self._start, self._end = start, end
        self.rangeChanged.emit(start, end)
        if user:
            self.userChanged.emit(start, end)
        self.update()

    def set_busy(self, segments: list[tuple[int, int, str, str]]) -> None:
        """当天已有记录，画成浅色底纹，方便避开重叠。"""
        self._busy = list(segments)
        self.update()

    def set_now(self, minute: int | None) -> None:
        """仅当天画当前时刻红线；其他日期传 None。"""
        self._now = minute
        self.update()

    def set_conflict(self, value: bool) -> None:
        if self._conflict == value:
            return
        self._conflict = value
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(420, 84)

    # ------------------------------------------------------------ 几何
    def _track_rect(self) -> QRectF:
        return QRectF(10, 26, max(1.0, self.width() - 20), 28)

    def _x_of(self, minute: int) -> float:
        bar = self._track_rect()
        return bar.left() + bar.width() * minute / MINUTES_PER_DAY

    def _minute_at(self, x: float, snap: bool = True) -> int:
        bar = self._track_rect()
        raw = (x - bar.left()) / bar.width() * MINUTES_PER_DAY
        raw = max(0.0, min(float(MINUTES_PER_DAY), raw))
        if snap:
            raw = round(raw / self.STEP) * self.STEP
        return int(max(0, min(MINUTES_PER_DAY, raw)))

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        bar = self._track_rect()

        if self.hasFocus() and self.property("kbFocus") == "true":
            painter.setPen(QPen(QColor(theme.PRIMARY_700), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(2, 2, self.width() - 4, self.height() - 4), 8, 8)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#EEF2F9"))
        painter.drawRoundedRect(bar, 6, 6)

        # 已有记录：分类色低透明度铺底，选区再叠在上层
        for start, end, color, _title in self._busy:
            x1 = self._x_of(max(0, start))
            x2 = self._x_of(min(MINUTES_PER_DAY, end))
            if x2 <= x1:
                continue
            fill = QColor(color)
            fill.setAlpha(70)
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(x1, bar.top(), x2 - x1, bar.height()), 3, 3)

        painter.setPen(QPen(QColor(theme.BORDER), 1, Qt.DotLine))
        for hour in range(0, 25, 3):
            x = self._x_of(hour * 60)
            painter.drawLine(QPointF(x, bar.top() + 3), QPointF(x, bar.bottom() - 3))

        x1, x2 = self._x_of(self._start), self._x_of(self._end)
        edge = QColor(theme.DANGER if self._conflict else theme.PRIMARY_700)
        fill = QColor(theme.DANGER if self._conflict else theme.PRIMARY)
        fill.setAlpha(45 if self._conflict else 58)
        painter.setBrush(fill)
        painter.setPen(QPen(edge, 1.8))
        painter.drawRoundedRect(QRectF(x1, bar.top(), max(2.0, x2 - x1), bar.height()), 4, 4)

        for x in (x1, x2):
            handle = QRectF(x - 3, bar.top() + 5, 6, bar.height() - 10)
            painter.setBrush(QColor(theme.SURFACE))
            painter.setPen(QPen(edge, 1.4))
            painter.drawRoundedRect(handle, 2, 2)

        if self._now is not None:
            x = self._x_of(max(0, min(MINUTES_PER_DAY, self._now)))
            painter.setPen(QPen(QColor(theme.DANGER), 1.6))
            painter.drawLine(QPointF(x, bar.top() - 3), QPointF(x, bar.bottom() + 3))

        # 选区上方的时间标签：拖动时不用低头看别处
        label = f"{clock_text(self._start)} – {clock_text(self._end)}"
        painter.setFont(_font(11, 600))
        width = QFontMetrics(painter.font()).width(label) + 14
        left = max(bar.left(), min((x1 + x2) / 2 - width / 2, bar.right() - width))
        painter.setPen(QColor(theme.DANGER_TEXT if self._conflict else theme.PRIMARY_700))
        painter.drawText(QRectF(left, 3, width, 19), Qt.AlignCenter, label)

        painter.setFont(_font(11))
        painter.setPen(QColor(theme.MUTED))
        for hour in range(0, 25, 3):
            x = self._x_of(hour * 60)
            if hour == 0:
                rect, align = QRectF(bar.left(), bar.bottom() + 8, 44, 14), Qt.AlignLeft | Qt.AlignTop
            elif hour == 24:
                rect, align = QRectF(bar.right() - 44, bar.bottom() + 8, 44, 14), Qt.AlignRight | Qt.AlignTop
            else:
                rect, align = QRectF(x - 24, bar.bottom() + 8, 48, 14), Qt.AlignHCenter | Qt.AlignTop
            painter.drawText(rect, align, f"{hour:02d}:00")

        painter.end()

    # ------------------------------------------------------------ 鼠标
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        bar = self._track_rect()
        hit = QRectF(bar.left() - 4, bar.top() - 8, bar.width() + 8, bar.height() + 16)
        if not hit.contains(QPointF(event.pos())):
            return
        self.setFocus(Qt.MouseFocusReason)
        x = event.pos().x()
        xs, xe = self._x_of(self._start), self._x_of(self._end)
        minute = self._minute_at(x)
        self._anchor = minute
        self._press_start, self._press_end = self._start, self._end
        if abs(x - xs) <= self.HANDLE_TOLERANCE:
            self._drag = "start"
        elif abs(x - xe) <= self.HANDLE_TOLERANCE:
            self._drag = "end"
        elif xs < x < xe:
            self._drag = "move"
        else:
            self._drag = "new"
            # 单击空槽给一个 1 小时默认段（Toggl / Google Calendar 的做法），
            # 继续按住拖动则改成从按下点开始的框选。
            self.set_range(minute, minute + 60, user=True)
        event.accept()

    def mouseMoveEvent(self, event):
        x = event.pos().x()
        minute = self._minute_at(x)
        if self._drag == "start":
            self.set_range(min(minute, self._end - self.MIN_SPAN), self._end, user=True)
        elif self._drag == "end":
            self.set_range(self._start, max(minute, self._start + self.MIN_SPAN), user=True)
        elif self._drag == "move":
            delta = minute - self._anchor
            self.set_range(self._press_start + delta, self._press_end + delta, user=True)
        elif self._drag == "new":
            start, end = min(self._anchor, minute), max(self._anchor, minute)
            if end - start < self.STEP:
                if self._anchor <= minute:
                    end = start + self.STEP
                else:
                    start = end - self.STEP
            self.set_range(start, end, user=True)
        else:
            self._hover_feedback(event)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag = None
        QToolTip.hideText()
        super().mouseReleaseEvent(event)

    def _hover_feedback(self, event) -> None:
        bar = self._track_rect()
        point = QPointF(event.pos())
        if not bar.contains(point):
            self.setCursor(Qt.ArrowCursor)
            QToolTip.hideText()
            return
        x = event.pos().x()
        if abs(x - self._x_of(self._start)) <= self.HANDLE_TOLERANCE or abs(
            x - self._x_of(self._end)
        ) <= self.HANDLE_TOLERANCE:
            self.setCursor(Qt.SizeHorCursor)
        elif self._x_of(self._start) < x < self._x_of(self._end):
            self.setCursor(Qt.SizeAllCursor)
        else:
            self.setCursor(Qt.CrossCursor)
        minute = self._minute_at(x, snap=False)
        for start, end, _color, title in self._busy:
            if start <= minute < end:
                QToolTip.showText(event.globalPos(), html.escape(title), self)
                return
        QToolTip.hideText()

    # ------------------------------------------------------------ 键盘
    def keyPressEvent(self, event):
        start, end = self._start, self._end
        span = end - start
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right):
            delta = self.STEP if key == Qt.Key_Right else -self.STEP
            if event.modifiers() & Qt.ShiftModifier:
                self.set_range(start, end + delta, user=True)
            else:
                moved = max(0, min(MINUTES_PER_DAY - span, start + delta))
                self.set_range(moved, moved + span, user=True)
        elif key == Qt.Key_Home:
            self.set_range(0, span, user=True)
        elif key == Qt.Key_End:
            self.set_range(MINUTES_PER_DAY - span, MINUTES_PER_DAY, user=True)
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()
