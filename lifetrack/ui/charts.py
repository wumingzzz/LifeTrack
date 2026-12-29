"""自绘图表：环形图、柱状图、横向排行、日程时间轴、习惯热力图。

不引入 Matplotlib，避免额外依赖和打包体积，同时在高 DPI 下保持清晰。
"""
from __future__ import annotations

import html
import math
from datetime import date, datetime

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QSizePolicy, QToolTip, QWidget

from . import theme
from ..i18n import cat_label, tr


def _font(size: int = 11, weight: int = QFont.Normal) -> QFont:
    # 以应用级字体为底：家族、抗锯齿策略（高分屏关次像素）都要跟着走，
    # 否则图表里的文字会偷偷退回 ClearType，同一屏出现两种渲染。
    font = QFont(QApplication.font())
    font.setFamily(theme.FONT_FAMILY.split(",")[0].strip('"'))
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def _has_click_handler(widget) -> bool:
    """只有外部真正连接了 clicked，图表才算「可下钻」。

    时间页、花销页里的图表只是展示数据，并没有接下钻处理；过去统一写死
    「点击查看明细」，用户点了却什么都不会发生。以信号接收者为准，避免
    以后新增图表时再次出现这种假承诺。
    """
    try:
        return widget.receivers(widget.clicked) > 0
    except (AttributeError, TypeError):
        return False


def _click_hint(widget) -> str:
    """不能点的图表不显示「点击查看明细」。"""
    return tr("（点击查看明细）") if _has_click_handler(widget) else ""


def _sync_cursor(widget, over_target: bool) -> None:
    """命中区域且确实能下钻时才显示手型光标。"""
    shape = Qt.PointingHandCursor if over_target and _has_click_handler(widget) else Qt.ArrowCursor
    if widget.cursor().shape() != shape:
        widget.setCursor(QCursor(shape))


class DonutChart(QWidget):
    """环形图：点击某个扇区可下钻到对应分类的明细。"""

    clicked = pyqtSignal(str)  # 分类名

    def __init__(self, parent=None, thickness_ratio: float = 0.16):
        super().__init__(parent)
        self._items: list[tuple[str, float, str]] = []
        self._slices: list[tuple[str, float, float]] = []  # (名称, 起始角, 结束角)
        self._center_title = ""
        self._center_sub = ""
        self._thickness_ratio = thickness_ratio
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)

    def set_data(
        self,
        items: list[tuple[str, float, str]],
        center_title: str = "",
        center_sub: str = "",
    ) -> None:
        self._items = [(name, float(value), color) for name, value, color in items if value > 0]
        total = sum(value for _, value, _ in self._items)
        angle = 90.0
        self._slices = []
        if total > 0:
            for name, value, _color in self._items:
                span = value / total * 360.0
                self._slices.append((name, angle - span, angle))
                angle -= span
        self._center_title = center_title
        self._center_sub = center_sub
        self.update()

    def _slice_at(self, pos) -> str | None:
        if not self._slices:
            return None
        side = min(self.width(), self.height()) - 8
        if side <= 0:
            return None
        thickness = max(10.0, side * self._thickness_ratio)
        cx, cy = self.width() / 2, self.height() / 2
        dx, dy = pos.x() - cx, cy - pos.y()  # Qt 的 y 轴向下，转成数学坐标
        radius = math.hypot(dx, dy)
        ring = (side - thickness) / 2
        if abs(radius - ring) > thickness / 2 + 4:
            return None
        degrees = math.degrees(math.atan2(dy, dx))
        for name, low, high in self._slices:
            if (degrees - low) % 360 <= high - low:
                return name
        return None

    def mouseMoveEvent(self, event):
        name = self._slice_at(event.pos())
        _sync_cursor(self, bool(name))
        if name:
            value = next((v for n, v, _ in self._items if n == name), 0)
            QToolTip.showText(
                event.globalPos(), html.escape(tr("{0}：{1}", cat_label(name), f"{value:g}") + _click_hint(self)), self
            )
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and _has_click_handler(self):
            name = self._slice_at(event.pos())
            if name:
                self.clicked.emit(name)
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self.unsetCursor()
        QToolTip.hideText()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 8
        if side <= 0:
            return
        rect = QRectF(
            (self.width() - side) / 2, (self.height() - side) / 2, side, side
        )
        thickness = max(10.0, side * self._thickness_ratio)
        arc_rect = rect.adjusted(thickness / 2, thickness / 2, -thickness / 2, -thickness / 2)
        total = sum(value for _, value, _ in self._items)

        if total <= 0:
            painter.setPen(QPen(QColor("#EDF1F8"), thickness, Qt.SolidLine, Qt.FlatCap))
            painter.drawArc(arc_rect, 0, 360 * 16)
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(13))
            painter.drawText(self.rect(), Qt.AlignCenter, tr("暂无数据"))
            return

        start_angle = 90.0
        gap = 2.2 if len(self._items) > 1 else 0.0
        for _name, value, color in self._items:
            span = value / total * 360.0
            pen = QPen(QColor(color), thickness, Qt.SolidLine, Qt.FlatCap)
            painter.setPen(pen)
            painter.drawArc(arc_rect, int((start_angle - span + gap / 2) * 16), int((span - gap) * 16))
            start_angle -= span

        painter.setPen(QColor(theme.TEXT))
        painter.setFont(_font(20, QFont.Bold))
        center_rect = rect.adjusted(0, -10, 0, -10)
        painter.drawText(center_rect, Qt.AlignCenter, self._center_title)
        if self._center_sub:
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(11))
            painter.drawText(rect.adjusted(0, 26, 0, 26), Qt.AlignCenter, self._center_sub)


class BarChart(QWidget):
    """柱状图：点击某根柱子可下钻到那一天/那个月的明细。"""

    clicked = pyqtSignal(int)  # 数据索引

    def __init__(self, parent=None, color: str = theme.PRIMARY, value_formatter=None):
        super().__init__(parent)
        self._values: list[tuple[str, float]] = []
        self._labels: list[str] = []
        self._color = color
        self._formatter = value_formatter or (lambda value: f"{value:g}")
        self._hover = -1
        self._max_override: float | None = None
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(
        self,
        values: list[tuple[str, float]],
        labels: list[str] | None = None,
        color: str | None = None,
        max_value: float | None = None,
    ) -> None:
        self._values = [(str(label), float(value)) for label, value in values]
        # labels 是可选的悬停说明（如完整日期），不提供时回退到柱子的 x 轴标签
        self._labels = list(labels) if labels else []
        if color:
            self._color = color
        self._max_override = max_value
        self.update()

    def _geometry(self):
        left, right, top, bottom = 6, 6, 22, 24
        plot = QRectF(left, top, max(1, self.width() - left - right), max(1, self.height() - top - bottom))
        return plot

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        plot = self._geometry()
        painter.setFont(_font(11))
        if not self._values or all(value <= 0 for _, value in self._values):
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(12))
            painter.drawText(self.rect(), Qt.AlignCenter, tr("暂无数据"))
            return

        max_value = self._max_override or max(value for _, value in self._values)
        max_value = max(max_value, 1)
        grid_pen = QPen(QColor("#F0F3F9"), 1, Qt.DashLine)
        painter.setPen(grid_pen)
        for index in range(4):
            y = plot.top() + plot.height() * index / 3
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

        count = len(self._values)
        slot = plot.width() / count
        bar_width = min(26.0, max(4.0, slot * 0.52))
        label_step = max(1, math.ceil(count / 10))
        for index, (label, value) in enumerate(self._values):
            x = plot.left() + slot * index + (slot - bar_width) / 2
            height = plot.height() * value / max_value if value > 0 else 0
            if height > 0:
                height = max(3.0, height)
                color = QColor(self._color)
                if self._hover == index:
                    color = color.lighter(112)
                painter.setPen(Qt.NoPen)
                painter.setBrush(color)
                painter.drawRoundedRect(QRectF(x, plot.bottom() - height, bar_width, height), 4, 4)
            if index % label_step == 0:
                painter.setPen(QColor(theme.MUTED))
                painter.setFont(_font(11))
                text_rect = QRectF(x - slot / 2 + bar_width / 2, plot.bottom() + 6, slot, 16)
                painter.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop, label)

    def mouseMoveEvent(self, event):
        plot = self._geometry()
        if not self._values:
            _sync_cursor(self, False)
            return
        slot = plot.width() / len(self._values)
        index = int((event.pos().x() - plot.left()) // slot) if slot > 0 else -1
        over_bar = 0 <= index < len(self._values)
        _sync_cursor(self, over_bar)
        if over_bar:
            if index != self._hover:
                self._hover = index
                self.update()
            label, value = self._values[index]
            tip = self._labels[index] if index < len(self._labels) and self._labels[index] else label
            QToolTip.showText(
                event.globalPos(),
                html.escape(f"{tip}：{self._formatter(value)}{_click_hint(self)}"),
                self,
            )
        else:
            if self._hover != -1:
                self._hover = -1
                self.update()

    def _index_at(self, pos) -> int:
        if not self._values:
            return -1
        plot = self._geometry()
        slot = plot.width() / len(self._values)
        if slot <= 0 or not (plot.top() - 6 <= pos.y() <= plot.bottom() + 22):
            return -1
        index = int((pos.x() - plot.left()) // slot)
        return index if 0 <= index < len(self._values) else -1

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and _has_click_handler(self):
            index = self._index_at(event.pos())
            if index >= 0:
                self.clicked.emit(index)
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self._hover = -1
        self.unsetCursor()
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)


class HBarChart(QWidget):
    """横向排行：点击某一行可下钻到该分类的明细。"""

    clicked = pyqtSignal(int)  # 行索引

    def __init__(self, parent=None, value_formatter=None, label_width: int = 64):
        super().__init__(parent)
        self._rows: list[tuple[str, float, str]] = []
        self._formatter = value_formatter or (lambda value: f"{value:g}")
        self._label_width = label_width
        # 允许纵向拉伸：卡片更高时行距自动摊开，而不是在底部留一片空白
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def enterEvent(self, event):
        # 光标也跟着「是否真的能点」走，不再无条件伪装成链接
        shape = Qt.PointingHandCursor if _has_click_handler(self) else Qt.ArrowCursor
        self.setCursor(QCursor(shape))
        super().enterEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and _has_click_handler(self):
            index = int(event.pos().y() // self._row_height())
            if 0 <= index < len(self._rows):
                self.clicked.emit(index)
        super().mouseReleaseEvent(event)

    def _row_height(self) -> float:
        return max(34.0, self.height() / max(1, len(self._rows)))

    def set_data(self, rows: list[tuple[str, float, str]]) -> None:
        self._rows = [(name, float(value), color) for name, value, color in rows]
        self.setMinimumHeight(max(74, len(self._rows) * 34 + 6))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self._rows or sum(value for _, value, _ in self._rows) <= 0:
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(12))
            painter.drawText(self.rect(), Qt.AlignCenter, tr("暂无数据"))
            return
        max_value = max(value for _, value, _ in self._rows) or 1
        row_height = self._row_height()
        label_width = self._label_width
        value_width = 74
        bar_left = label_width + 8
        bar_width = max(20.0, self.width() - bar_left - value_width - 6)
        metrics = QFontMetrics(_font(12))

        for index, (name, value, color) in enumerate(self._rows):
            y = index * row_height + row_height / 2
            painter.setFont(_font(12))
            painter.setPen(QColor(theme.TEXT_SECONDARY))
            elided = metrics.elidedText(name, Qt.ElideRight, label_width)
            painter.drawText(QRectF(0, y - 10, label_width, 20), Qt.AlignLeft | Qt.AlignVCenter, elided)

            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#F0F3F9"))
            painter.drawRoundedRect(QRectF(bar_left, y - 5, bar_width, 10), 5, 5)
            filled = max(6.0, bar_width * value / max_value)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(bar_left, y - 5, filled, 10), 5, 5)

            painter.setFont(_font(12, QFont.DemiBold))
            painter.setPen(QColor(theme.TEXT))
            painter.drawText(
                QRectF(self.width() - value_width - 4, y - 10, value_width, 20),
                Qt.AlignRight | Qt.AlignVCenter,
                self._formatter(value),
            )


class TimelineBar(QWidget):
    """24 小时时间轴：上方细条是日程计划，下方粗条是实际记录。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._segments: list[tuple[int, int, str, str]] = []
        self._planned: list[tuple[int, int, str, str]] = []
        self._is_today = False
        self._now_minute = 0
        self.setMinimumHeight(88)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_segments(self, segments: list[tuple[int, int, str, str]], is_today: bool = False) -> None:
        self._segments = segments
        self._is_today = is_today
        now = datetime.now()
        self._now_minute = now.hour * 60 + now.minute
        self.update()

    def set_planned(self, segments: list[tuple[int, int, str, str]]) -> None:
        self._planned = segments
        self.update()

    def _bar_rect(self) -> QRectF:
        return QRectF(46, 36, max(1, self.width() - 54), 24)

    def _plan_rect(self) -> QRectF:
        return QRectF(46, 20, max(1, self.width() - 54), 9)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        bar = self._bar_rect()
        plan_bar = self._plan_rect()

        painter.setFont(_font(11))
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(QRectF(0, 15, 40, 14), Qt.AlignRight | Qt.AlignVCenter, tr("计划"))
        painter.drawText(QRectF(0, 40, 40, 14), Qt.AlignRight | Qt.AlignVCenter, tr("实际"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#F4F6FB"))
        painter.drawRoundedRect(plan_bar, 4, 4)
        painter.setBrush(QColor("#EEF2F9"))
        painter.drawRoundedRect(bar, 6, 6)

        for start, end, color, _title in self._planned:
            x1 = plan_bar.left() + plan_bar.width() * max(0, start) / 1440
            x2 = plan_bar.left() + plan_bar.width() * min(1440, end) / 1440
            width = max(2.0, x2 - x1)
            fill = QColor(color)
            fill.setAlpha(60)
            painter.setPen(Qt.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(x1, plan_bar.top(), width, plan_bar.height()), 3, 3)
        painter.setPen(Qt.NoPen)

        for start, end, color, _title in self._segments:
            x1 = bar.left() + bar.width() * max(0, start) / 1440
            x2 = bar.left() + bar.width() * min(1440, end) / 1440
            width = max(2.0, x2 - x1)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(x1, bar.top(), width, bar.height()), 3, 3)

        painter.setFont(_font(11))
        painter.setPen(QColor(theme.MUTED))
        for hour in range(0, 25, 3):
            x = bar.left() + bar.width() * hour / 24
            painter.drawLine(QPointF(x, bar.bottom() + 3), QPointF(x, bar.bottom() + 7))
            if hour == 0:
                text_rect = QRectF(bar.left(), bar.bottom() + 8, 44, 14)
                align = Qt.AlignLeft | Qt.AlignTop
            elif hour == 24:
                text_rect = QRectF(bar.right() - 44, bar.bottom() + 8, 44, 14)
                align = Qt.AlignRight | Qt.AlignTop
            else:
                text_rect = QRectF(x - 24, bar.bottom() + 8, 48, 14)
                align = Qt.AlignHCenter | Qt.AlignTop
            painter.drawText(text_rect, align, f"{hour:02d}:00")

        if self._is_today:
            x = bar.left() + bar.width() * min(1440, self._now_minute) / 1440
            painter.setPen(QPen(QColor(theme.DANGER), 1.6))
            painter.drawLine(QPointF(x, plan_bar.top() - 2), QPointF(x, bar.bottom() + 4))

    def mouseMoveEvent(self, event):
        bar = self._bar_rect()
        plan_bar = self._plan_rect()
        point = QPointF(event.pos())
        if self._segments and bar.contains(point):
            minute = int((event.pos().x() - bar.left()) / bar.width() * 1440)
            for start, end, _color, title in self._segments:
                if start <= minute < end:
                    QToolTip.showText(event.globalPos(), html.escape(title), self)
                    return
        if self._planned and plan_bar.contains(point):
            minute = int((event.pos().x() - plan_bar.left()) / plan_bar.width() * 1440)
            for start, end, _color, title in self._planned:
                if start <= minute < end:
                    QToolTip.showText(event.globalPos(), html.escape(title), self)
                    return


class HabitHeatmap(QWidget):
    """习惯打卡热力图：列＝一周，行＝周一到周日，最右一列是本周。

    沿用 GitHub 贡献图 / flomo 热力图的排法：横向一格一周、纵向一格一天，
    越靠右越新，本周在最右边；今天的格子带描边，本周还没到的日子是浅色。
    格子总数固定 ``WEEKS × 7``（默认 14 周 = 98 格），和窗口长度无关。
    """

    WEEKS = 14
    ROWS = 7
    GUTTER = 20  # 左侧星期标签占位

    def __init__(self, parent=None):
        super().__init__(parent)
        self._days: list[tuple[date, bool]] = []
        self._color = theme.PRIMARY
        self._start: date | None = None
        self._cell = 15
        self._gap = 4
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(152)

    def set_data(
        self, days: list[tuple[date, bool]], color: str = theme.PRIMARY, start_date: date | None = None
    ) -> None:
        self._days = days
        self._color = color
        self._start = start_date
        self.update()

    def _layout(self) -> tuple[float, float]:
        """网格左上角坐标：整块（含左侧标签栏）水平居中。"""
        grid_width = self.WEEKS * (self._cell + self._gap) - self._gap
        total = self.GUTTER + grid_width
        left = max(2.0, (self.width() - total) / 2) + self.GUTTER
        return left, 18.0

    def _cell_color(self, day: date, done: bool) -> QColor:
        if day > date.today():
            return QColor("#F5F7FC")
        return QColor(self._color) if done else QColor("#E7ECF5")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self._days:
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(12))
            painter.drawText(self.rect(), Qt.AlignCenter, tr("暂无打卡记录"))
            return
        cell, gap = self._cell, self._gap
        left, top = self._layout()
        today = date.today()
        columns = min(self.WEEKS, len(self._days) // self.ROWS)

        # 顶部月份刻度：列首换月时标一次，间隔不足 3 列就跳过，免得挤在一起。
        painter.setFont(_font(11))
        last_label = -9
        for col in range(columns):
            monday = self._days[col * self.ROWS][0]
            if col:
                previous = self._days[(col - 1) * self.ROWS][0]
                if previous.month == monday.month:
                    continue
            if col and col - last_label < 3:
                continue
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(QPointF(left + col * (cell + gap), 11), tr("{0} 月", monday.month))
            last_label = col

        # 左侧只标四个星期刻度，密排反而看不清。
        for row, label in ((0, tr("一")), (2, tr("三")), (4, tr("五")), (6, tr("日"))):
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(
                QRectF(left - self.GUTTER, top + row * (cell + gap), self.GUTTER - 5, cell),
                int(Qt.AlignRight | Qt.AlignVCenter),
                label,
            )

        for index, (day, done) in enumerate(self._days):
            col, row = divmod(index, self.ROWS)
            x = left + col * (cell + gap)
            y = top + row * (cell + gap)
            if day == today:
                painter.setPen(QPen(QColor(theme.TEXT_SECONDARY), 1.4))
            else:
                painter.setPen(Qt.NoPen)
            painter.setBrush(self._cell_color(day, done))
            painter.drawRoundedRect(QRectF(x, y, cell, cell), 3, 3)

    def mouseMoveEvent(self, event):
        if not self._days:
            return
        cell, gap = self._cell, self._gap
        left, top = self._layout()
        col = int((event.pos().x() - left) // (cell + gap))
        row = int((event.pos().y() - top) // (cell + gap))
        if not 0 <= col < self.WEEKS or not 0 <= row < self.ROWS:
            return
        index = col * self.ROWS + row
        if 0 <= index < len(self._days):
            day, done = self._days[index]
            if day > date.today():
                text = tr("{0} 月 {1} 日 · 尚未到来", day.month, day.day)
            elif self._start and day < self._start:
                text = tr("{0} 月 {1} 日 · 尚未开始", day.month, day.day)
            else:
                text = tr("{0} 月 {1} 日 · {2}", day.month, day.day, tr("已完成") if done else tr("未完成"))
            QToolTip.showText(event.globalPos(), text, self)
