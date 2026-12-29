"""日程日历页：月 / 周 / 日三种视图，关联日记与习惯。"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QCursor, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...models import Occurrence
from ...utils import ds, format_minutes, today, week_bounds
from .. import icons, theme
from ..components import (
    Card,
    ConfirmDialog,
    EmptyState,
    PageHeader,
    SoftCard,
    clear_layout,
    make_button,
    make_icon_button,
    make_label,
    rgba,
)
from ..dialogs.schedule_dialog import ScheduleDialog
from .base import BasePage
from ...i18n import tr, tr_pair, weekday_name, weekday_short


class DayCell(QFrame):
    clicked = pyqtSignal(object)
    activated = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._date: date | None = None
        self.setObjectName("DayCell")
        self.setMinimumHeight(62)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 5, 7, 5)
        layout.setSpacing(3)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.day_label = make_label("", weight=600, size=11)
        self.day_label.setFixedSize(20, 20)
        self.day_label.setAlignment(Qt.AlignCenter)
        top.addWidget(self.day_label)
        top.addStretch(1)
        self.today_badge = make_label(tr("今"), size=10, weight=600, color=theme.PRIMARY)
        self.today_badge.setVisible(False)
        top.addWidget(self.today_badge)
        layout.addLayout(top)
        # 有日程的日子用圆点标记：固定尺寸，能一眼数清数量
        self.events_row = QHBoxLayout()
        self.events_row.setContentsMargins(0, 0, 0, 0)
        self.events_row.setSpacing(3)
        self.bars = []
        for _ in range(3):
            bar = QFrame()
            bar.setFixedSize(7, 7)
            bar.setStyleSheet("border-radius: 3px; background: transparent;")
            bar.setVisible(False)
            self.events_row.addWidget(bar)
            self.bars.append(bar)
        self.events_row.addStretch(1)
        layout.addLayout(self.events_row)
        layout.addStretch(1)
        self.footer = QHBoxLayout()
        self.footer.setContentsMargins(0, 0, 0, 0)
        self.footer.setSpacing(4)
        self.diary_mark = QLabel()
        self.diary_mark.setFixedSize(12, 12)
        self.habit_mark = QLabel()
        self.habit_mark.setFixedSize(12, 12)
        self.footer.addWidget(self.diary_mark)
        self.footer.addWidget(self.habit_mark)
        self.footer.addStretch(1)
        self.time_label = make_label("", size=10, color=theme.MUTED)
        self.time_label.setStyleSheet(
            f'font-family: {theme.FONT_NUM}; font-size: 10px; color: {theme.MUTED}; background: transparent;'
        )
        self.footer.addWidget(self.time_label)
        self.more_label = make_label("", size=10, color=theme.MUTED)
        self.footer.addWidget(self.more_label)
        layout.addLayout(self.footer)

    def set_data(self, day: date, in_month: bool, selected: bool, is_today: bool, markers, colors: list[str], minutes: int = 0) -> None:
        self._date = day
        self.day_label.setText(str(day.day))
        self.today_badge.setVisible(False)
        if is_today and in_month:
            # 今天：蓝底白字，与选中态的浅蓝底区分开
            self.day_label.setStyleSheet(
                f"font-size: 12px; font-weight: 700; color: #FFFFFF; background: {theme.PRIMARY};"
                " border-radius: 10px;"
            )
        elif selected:
            self.day_label.setStyleSheet(
                f"font-size: 12px; font-weight: 700; color: {theme.PRIMARY_700};"
                f" background: {theme.PRIMARY_SOFT}; border-radius: 10px;"
            )
        else:
            color = theme.TEXT if in_month else "#B9C2D0"
            self.day_label.setStyleSheet(
                f"font-size: 12px; font-weight: 600; color: {color}; background: transparent;"
            )

        if selected:
            background, border = theme.SURFACE, theme.PRIMARY
        elif is_today:
            background, border = theme.SURFACE, "#C6D6F7"
        elif in_month:
            background, border = theme.SURFACE, theme.BORDER_SOFT
        else:
            background, border = "transparent", "transparent"
        style_key = (background, border)
        if getattr(self, "_style_key", None) != style_key:
            self._style_key = style_key
            self.setStyleSheet(
                f"QFrame#DayCell {{ background: {background}; border: 1px solid {border}; border-radius: 7px; }}"
                "QFrame#DayCell:hover { border: 1px solid #AFC4EE; }"
            )

        for index, bar in enumerate(self.bars):
            if index < len(colors[:3]):
                bar.setStyleSheet(f"border-radius: 3px; background: {colors[index]};")
                bar.setVisible(True)
            else:
                bar.setVisible(False)

        has_diary = bool(getattr(markers, "diary", False))
        habits_done = int(getattr(markers, "habits_done", 0))
        schedules = int(getattr(markers, "schedules", 0))
        # 已有日程竖条时不再叠小图标，避免格子过密
        show_marks = not colors and not minutes
        self.diary_mark.setPixmap(icons.icon_pixmap("book", theme.PRIMARY, 11) if has_diary else QPixmap())
        self.diary_mark.setVisible(has_diary and show_marks)
        self.habit_mark.setPixmap(icons.icon_pixmap("check", theme.SUCCESS_TEXT, 11) if habits_done else QPixmap())
        self.habit_mark.setVisible(habits_done > 0 and show_marks)
        self.more_label.setText(f"+{schedules - 3}" if schedules > 3 else "")
        if minutes and in_month:
            hours, rest = divmod(int(minutes), 60)
            self.time_label.setText(f"{hours}h{rest:02d}" if hours else f"{rest}m")
            self.time_label.setVisible(True)
        else:
            self.time_label.setText("")
            self.time_label.setVisible(False)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._date:
            self.clicked.emit(self._date)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._date:
            self.activated.emit(self._date)
        super().mouseDoubleClickEvent(event)


class MonthView(QWidget):
    dateSelected = pyqtSignal(object)
    dateActivated = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(4)
        for index in range(7):
            label = make_label(weekday_short(index), "Muted")
            label.setAlignment(Qt.AlignCenter)
            header.addWidget(label, 1)
        layout.addLayout(header)

        grid = QGridLayout()
        grid.setSpacing(5)
        self.cells: list[DayCell] = []
        for index in range(42):
            cell = DayCell()
            cell.clicked.connect(self.dateSelected)
            cell.activated.connect(self.dateActivated)
            self.cells.append(cell)
            grid.addWidget(cell, index // 7, index % 7)
        for row in range(6):
            grid.setRowStretch(row, 1)
        layout.addLayout(grid, 1)

    def set_month(
        self, year: int, month: int, selected: date, markers: dict, colors: dict[str, list[str]], daily: dict[str, int] | None = None
    ) -> None:
        first_weekday = date(year, month, 1).weekday()
        start = date(year, month, 1) - timedelta(days=first_weekday)
        today_date = today()
        for index, cell in enumerate(self.cells):
            day = start + timedelta(days=index)
            cell.set_data(
                day,
                in_month=(day.month == month),
                selected=(day == selected),
                is_today=(day == today_date),
                markers=markers.get(ds(day)),
                colors=colors.get(ds(day), []),
                minutes=(daily or {}).get(ds(day), 0),
            )


class WeekColumn(QFrame):
    clicked = pyqtSignal(object)
    activated = pyqtSignal(object)

    def __init__(self, day: date, selected: bool, items: list[Occurrence], parent=None):
        super().__init__(parent)
        self.day = day
        self.setObjectName("SoftCard")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        background = theme.PRIMARY_SOFT if selected else "#FAFBFE"
        border = theme.PRIMARY if selected else theme.BORDER_SOFT
        self.setStyleSheet(
            f"QFrame#SoftCard {{ background: {background}; border: 1px solid {border}; border-radius: 12px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 9)
        layout.setSpacing(5)
        head = QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(make_label(weekday_short(day.weekday()), "Muted"))
        if day == today():
            head.addWidget(make_label(tr("· 今天"), "Muted"))
        head.addStretch(1)
        layout.addLayout(head)
        number = make_label(str(day.day), size=18, weight=700, color=theme.PRIMARY if selected else theme.TEXT)
        layout.addWidget(number)
        layout.addWidget(make_label(tr("{0} 月", day.month), "Muted"))
        layout.addSpacing(2)
        for occurrence in items[:5]:
            chip = QFrame()
            chip.setStyleSheet(
                f"background: {rgba(occurrence.schedule.category_color, 0.10)}; border-radius: 6px;"
            )
            chip_layout = QVBoxLayout(chip)
            chip_layout.setContentsMargins(6, 4, 6, 4)
            chip_layout.setSpacing(1)
            title = make_label(occurrence.schedule.title, size=11, weight=600)
            title.setStyleSheet(
                f"color: {occurrence.schedule.category_color}; font-size: 11px; font-weight: 600;"
                + ("text-decoration: line-through;" if occurrence.status == "done" else "")
            )
            title.setWordWrap(True)
            chip_layout.addWidget(title)
            chip_layout.addWidget(make_label(occurrence.schedule.time_text, size=10, color=theme.MUTED))
            layout.addWidget(chip)
        if len(items) > 5:
            layout.addWidget(make_label(f"+{len(items) - 5}", "Muted"))
        layout.addStretch(1)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.day)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.activated.emit(self.day)
        super().mouseDoubleClickEvent(event)


class WeekView(QWidget):
    dateSelected = pyqtSignal(object)
    dateActivated = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)

    def set_week(self, start: date, selected: date, occurrences: dict[str, list[Occurrence]]) -> None:
        clear_layout(self._layout)
        for offset in range(7):
            day = start + timedelta(days=offset)
            column = WeekColumn(day, day == selected, occurrences.get(ds(day), []))
            column.clicked.connect(self.dateSelected)
            column.activated.connect(self.dateActivated)
            self._layout.addWidget(column, 1)


class CalendarPage(BasePage):
    def __init__(self, services, context):
        self.selected = date.today()
        self.year = self.selected.year
        self.month = self.selected.month
        self.view_mode = "month"
        super().__init__(services, context)

    @property
    def current_date(self) -> date:
        return self.selected

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 18)
        outer.setSpacing(12)
        self.header = PageHeader(tr("日程日历"), tr("日历是中心：一天里的日程、日记和打卡都能在这里看到。"))
        segment_frame = QFrame()
        segment_frame.setStyleSheet("QFrame { background: #EDF1F8; border-radius: 10px; }")
        segment_layout = QHBoxLayout(segment_frame)
        segment_layout.setContentsMargins(3, 3, 3, 3)
        segment_layout.setSpacing(2)
        self.segments = QButtonGroup(self)
        self.segments.setExclusive(True)
        for key, text in (("month", tr_pair("月", "Month")), ("week", tr_pair("周", "Week")), ("day", tr_pair("日", "Day"))):
            button = QPushButton(text)
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(QCursor(Qt.PointingHandCursor))
            button.setFixedHeight(30)
            button.setFixedWidth(40)
            button.setProperty("mode", key)
            self.segments.addButton(button)
            if key == "month":
                button.setChecked(True)
            segment_layout.addWidget(button)
        self.segments.buttonClicked.connect(self._on_segment)
        self.header.actions.addWidget(segment_frame)
        add_btn = make_button(tr("新建日程"), "Primary", "plus", "#FFFFFF")
        add_btn.clicked.connect(self._add_schedule)
        self.header.actions.addWidget(add_btn)
        outer.addWidget(self.header)

        body = QHBoxLayout()
        body.setSpacing(10)
        self.calendar_card = Card(padding=(16, 14, 16, 16), spacing=8)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        self.prev_btn = make_icon_button("chevron-left", tr("上一段"))
        self.next_btn = make_icon_button("chevron-right", tr("下一段"))
        self.period_label = make_label("", "H2")
        self.today_btn = make_button(tr("回到今天"), "Ghost")
        self.prev_btn.clicked.connect(lambda: self._shift(-1))
        self.next_btn.clicked.connect(lambda: self._shift(1))
        self.today_btn.clicked.connect(self._go_today)
        toolbar.addWidget(self.prev_btn)
        toolbar.addWidget(self.next_btn)
        toolbar.addWidget(self.period_label)
        toolbar.addStretch(1)
        toolbar.addWidget(self.today_btn)
        self.calendar_card.body.addLayout(toolbar)

        self.stack = QStackedWidget()
        self.month_view = MonthView()
        self.month_view.dateSelected.connect(self._select_date)
        self.month_view.dateActivated.connect(self._open_day)
        self.week_view = WeekView()
        self.week_view.dateSelected.connect(self._open_week_day)
        self.week_view.dateActivated.connect(self._open_day)
        self.day_view = QWidget()
        self.day_view_layout = QVBoxLayout(self.day_view)
        self.day_view_layout.setContentsMargins(0, 0, 0, 0)
        self.day_view_layout.setSpacing(6)
        self.stack.addWidget(self.month_view)
        self.stack.addWidget(self.week_view)
        self.stack.addWidget(self.day_view)
        self.calendar_card.body.addWidget(self.stack, 1)
        body.addWidget(self.calendar_card, 5)

        self.side_card = Card(padding=(18, 16, 18, 16), spacing=10)
        self.side_top = QHBoxLayout()
        self.side_title = make_label("", "H2")
        self.side_top.addWidget(self.side_title)
        self.side_top.addStretch(1)
        overview_btn = make_button(tr("概览"), "Ghost", "chevron-right")
        overview_btn.clicked.connect(lambda: self.context.open_dashboard(self.selected))
        self.side_top.addWidget(overview_btn)
        self.side_card.body.addLayout(self.side_top)
        self.side_sub = make_label("", "Muted")
        self.side_card.body.addWidget(self.side_sub)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        add_here = make_button(tr("添加日程"), "Secondary", "plus")
        add_here.clicked.connect(self._add_schedule)
        diary_here = make_button(tr("写日记"), "Secondary", "book")
        diary_here.clicked.connect(lambda: self.context.open_diary(self.selected))
        actions.addWidget(add_here)
        actions.addWidget(diary_here)
        self.side_card.body.addLayout(actions)

        self.side_schedules = QVBoxLayout()
        self.side_schedules.setSpacing(6)
        self.side_card.body.addLayout(self.side_schedules)

        self.side_card.body.addWidget(make_label(tr("当天记录"), "Caption"))
        self.side_diary = make_label("", "Secondary", wrap=True)
        self.side_card.body.addWidget(self.side_diary)
        self.side_habits = make_label("", "Secondary", wrap=True)
        self.side_card.body.addWidget(self.side_habits)
        self.side_card.body.addStretch(1)
        body.addWidget(self.side_card, 4)
        outer.addLayout(body, 1)

    # ------------------------------------------------------------ 期间导航
    def _on_segment(self, button) -> None:
        self.view_mode = button.property("mode")
        self.refresh()

    def _shift(self, direction: int) -> None:
        if self.view_mode == "month":
            month = self.month + direction
            year = self.year
            if month < 1:
                month, year = 12, year - 1
            elif month > 12:
                month, year = 1, year + 1
            self.year, self.month = year, month
            last_day = calendar.monthrange(year, month)[1]
            self.selected = date(year, month, min(self.selected.day, last_day))
        elif self.view_mode == "week":
            self.selected = self.selected + timedelta(days=7 * direction)
            self.year, self.month = self.selected.year, self.selected.month
        else:
            self.selected = self.selected + timedelta(days=direction)
            self.year, self.month = self.selected.year, self.selected.month
        self.refresh()

    def _go_today(self) -> None:
        self.selected = date.today()
        self.context.set_date(self.selected)
        self.year, self.month = self.selected.year, self.selected.month
        self.refresh()

    def _select_date(self, day: date) -> None:
        self.context.set_date(day)
        self.selected = day
        if day.month != self.month or day.year != self.year:
            self.year, self.month = day.year, day.month
        self.refresh()

    def _open_day(self, day: date) -> None:
        self.context.open_dashboard(day)

    def _open_week_day(self, day: date) -> None:
        """周视图点击某一天时进入该天的日视图，便于查看细节。"""
        self.context.set_date(day)
        self.selected = day
        self.year, self.month = day.year, day.month
        self.view_mode = "day"
        self.refresh()

    # ------------------------------------------------------------ 操作
    def _add_schedule(self) -> None:
        dialog = ScheduleDialog(self.services, self, initial_date=self.selected)
        if dialog.exec_():
            self.context.notify(tr("日程已创建"))
            self.refresh()

    def _edit_occurrence(self, occurrence: Occurrence) -> None:
        dialog = ScheduleDialog(self.services, self, schedule=occurrence.schedule)
        if dialog.exec_():
            self.context.notify(tr("日程已更新"))
            self.refresh()

    def _toggle_occurrence(self, occurrence: Occurrence) -> None:
        status = self.services.schedule.toggle_done(occurrence)
        self.context.notify(tr("已标记完成") if status == "done" else tr("已恢复待完成"))
        self.refresh()

    def set_date(self, day: date, focus: bool = False) -> None:
        """跨页联动/搜索跳转共用：同步选中日期，focus=True 时进入日视图。"""
        self.context.set_date(day)
        self.selected = day
        if focus:
            self.year, self.month = day.year, day.month
            self.view_mode = "day"
            for button in self.segments.buttons():
                button.setChecked(button.property("mode") == "day")
        elif day.month != self.month or day.year != self.year:
            self.year, self.month = day.year, day.month

    def focus_date(self, day: date) -> None:
        """供全局搜索跳转使用：选中当天并进入日视图。"""
        self.set_date(day, focus=True)

    def open_occurrence(self, occurrence: Occurrence) -> None:
        """从提醒/托盘跳转到某次日程：进入日视图并选中当天。"""
        self.selected = occurrence.date_obj
        self.year, self.month = self.selected.year, self.selected.month
        self.view_mode = "day"
        for button in self.segments.buttons():
            button.setChecked(button.property("mode") == "day")
        self.refresh()

    def _start_execution(self, occurrence: Occurrence) -> None:
        try:
            self.services.schedule.start_execution(occurrence, self.services.time)
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        self.context.notify(tr("已开始计时，结束后会自动关联到这条日程"))
        self.refresh()

    def _delete_occurrence(self, occurrence: Occurrence) -> None:
        message = f"{occurrence.schedule.title}（{occurrence.date}）"
        if occurrence.is_recurring:
            message += tr("\n这是重复日程，删除后整个重复系列都会被移除。")
        if ConfirmDialog.ask(self, tr("删除这个日程？"), message, tr("删除")):
            trash_id = self.services.schedule.delete(occurrence.schedule.id)
            self.context.notify_deleted(tr("日程已删除"), trash_id)
            self.refresh()

    def _cancel_occurrence(self, occurrence: Occurrence) -> None:
        if ConfirmDialog.ask(
            self,
            tr("取消这一次日程？"),
            tr("{0} 的「{1}」会被标记为已取消，重复规则和其余日期不受影响。", occurrence.date, occurrence.schedule.title),
            tr("取消本次"),
            danger=False,
        ):
            self.services.schedule.set_status(occurrence.schedule.id, occurrence.date, "cancelled")
            self.context.notify(tr("已取消这一次日程"))
            self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        for button in self.segments.buttons():
            button.setChecked(button.property("mode") == self.view_mode)
        self.stack.setCurrentIndex({"month": 0, "week": 1, "day": 2}[self.view_mode])
        self._refresh_period_label()

        markers, colors, daily = self._marker_data(*self._visible_range())
        if self.view_mode == "month":
            self.month_view.set_month(self.year, self.month, self.selected, markers, colors, daily)
        elif self.view_mode == "week":
            start, end = week_bounds(self.selected)
            occurrences = self._group_occurrences(start, end)
            self.week_view.set_week(start, self.selected, occurrences)
        else:
            self._refresh_day_view()

        self.side_card.setVisible(self.view_mode == "month")
        if self.view_mode == "month":
            self._refresh_side()

    def _refresh_period_label(self) -> None:
        if self.view_mode == "month":
            self.period_label.setText(tr("{0} 年 {1} 月", self.year, self.month))
        elif self.view_mode == "week":
            start, end = week_bounds(self.selected)
            self.period_label.setText(tr("{0} 月 {1} 日 – {2} 月 {3} 日", start.month, start.day, end.month, end.day))
        else:
            self.period_label.setText(
                tr("{0} 年 {1} 月 {2} 日 · {3}", self.selected.year, self.selected.month, self.selected.day, weekday_name(self.selected.weekday()))
            )

    def _visible_range(self) -> tuple[date, date]:
        if self.view_mode == "month":
            first = date(self.year, self.month, 1)
            grid_start = first - timedelta(days=first.weekday())
            return grid_start, grid_start + timedelta(days=41)
        if self.view_mode == "week":
            return week_bounds(self.selected)
        return self.selected, self.selected

    def _marker_data(self, start: date, end: date):
        """一次查询同时生成日历标记与类别颜色，避免重复展开重复日程。"""
        from ...services.schedule_service import DayMarkers

        markers: dict[str, DayMarkers] = {}
        colors: dict[str, list[str]] = {}
        for occurrence in self.services.schedule.range_occurrences(start, end):
            if occurrence.status == "cancelled":
                continue
            markers.setdefault(occurrence.date, DayMarkers()).schedules += 1
            bucket = colors.setdefault(occurrence.date, [])
            color = occurrence.schedule.category_color
            if color not in bucket:
                bucket.append(color)
        for day_text in self.services.diary_repo.dates_with_content(start, end):
            markers.setdefault(day_text, DayMarkers()).diary = True
        for (_, day_text), done in self.services.habit_repo.logs_in_range(start, end).items():
            if done:
                markers.setdefault(day_text, DayMarkers()).habits_done += 1
        try:
            _, _, daily = self.services.time.range_summary(start, end)
        except Exception:
            daily = {}
        return markers, colors, daily

    def _group_occurrences(self, start: date, end: date) -> dict[str, list[Occurrence]]:
        grouped: dict[str, list[Occurrence]] = {}
        for occurrence in self.services.schedule.range_occurrences(start, end):
            if occurrence.status == "cancelled":
                continue
            grouped.setdefault(occurrence.date, []).append(occurrence)
        return grouped

    def _refresh_day_view(self) -> None:
        clear_layout(self.day_view_layout)
        occurrences = self.services.schedule.day_occurrences(self.selected)
        occurrences = [o for o in occurrences if o.status != "cancelled"]
        self.day_view_layout.addWidget(make_label(tr("当日日程"), "Caption"))
        if not occurrences:
            self.day_view_layout.addWidget(
                EmptyState(
                    tr("这一天没有日程"), tr("直接在这一天安排点什么"), "calendar",
                    action_text=tr("添加日程"), on_action=self._add_schedule,
                )
            )
        else:
            for occurrence in occurrences:
                self.day_view_layout.addWidget(self._occurrence_row(occurrence))

        plan_summary = self.services.schedule.plan_actual_summary(self.selected, self.selected)
        if plan_summary.planned_minutes:
            actual_card = SoftCard(padding=(14, 10, 14, 10), spacing=4)
            head = QHBoxLayout()
            head.setSpacing(8)
            head.addWidget(make_label(tr("计划 vs 实际"), "H3"))
            head.addStretch(1)
            head.addWidget(
                make_label(
                    tr("计划 {0} · 实际 {1} · {2}%", format_minutes(plan_summary.planned_minutes, compact=True), format_minutes(plan_summary.actual_minutes, compact=True), f"{plan_summary.ratio:.0f}"),
                    "Secondary",
                    weight=600,
                )
            )
            actual_card.body.addLayout(head)
            actual_card.body.addWidget(
                make_label(
                    tr("{0} 项带时间的日程，其中 {1} 项已关联实际记录。计划时间本身不计入实际用时。", plan_summary.schedule_count, plan_summary.executed_count),
                    "Muted",
                    wrap=True,
                )
            )
            self.day_view_layout.addWidget(actual_card)

        # 当天记录：日记与打卡摘要
        summary = SoftCard(padding=(14, 12, 14, 12), spacing=6)
        summary.body.addWidget(make_label(tr("当天记录"), "H3"))
        entry = self.services.diary.load(self.selected)
        if entry and (entry.title or entry.content or entry.mood):
            mood = config.MOOD_MAP.get(entry.mood, ("", "", "", ""))[1] if entry.mood else ""
            snippet = entry.content.strip().replace("\n", " ")
            summary.body.addWidget(
                make_label(tr("{0} {1}", mood, entry.title or tr("无标题")), "Secondary", weight=600)
            )
            summary.body.addWidget(
                make_label(snippet[:100] + ("…" if len(snippet) > 100 else ""), "Muted", wrap=True)
            )
        else:
            summary.body.addWidget(make_label(tr("这一天还没有写日记。"), "Muted"))
        habits = self.services.habit.summaries(self.selected)
        if habits:
            done = sum(1 for habit in habits if habit.done_today)
            summary.body.addWidget(make_label(tr("习惯打卡 {0}/{1}", done, len(habits)), "Muted"))
        actions = QHBoxLayout()
        actions.setSpacing(8)
        diary_btn = make_button(tr("写日记"), "Secondary", "book")
        diary_btn.clicked.connect(lambda: self.context.open_diary(self.selected))
        overview_btn = make_button(tr("查看当日概览"), "Secondary", "chevron-right")
        overview_btn.clicked.connect(lambda: self.context.open_dashboard(self.selected))
        actions.addWidget(diary_btn)
        actions.addWidget(overview_btn)
        actions.addStretch(1)
        summary.body.addLayout(actions)
        self.day_view_layout.addWidget(summary)
        self.day_view_layout.addStretch(1)

    def _occurrence_row(self, occurrence: Occurrence) -> QWidget:
        frame = QFrame()
        frame.setObjectName("SoftCard")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)
        done = occurrence.status == "done"
        status_btn = QPushButton()
        status_btn.setFixedSize(22, 22)
        status_btn.setCursor(QCursor(Qt.PointingHandCursor))
        if done:
            status_btn.setIcon(icons.make_icon("check", "#FFFFFF", 14))
            status_btn.setStyleSheet(
                f"QPushButton {{ background: {theme.SUCCESS_SOLID}; border: none; border-radius: 11px; }}"
            )
        else:
            status_btn.setStyleSheet(
                "QPushButton { background: #FFFFFF; border: 1.5px solid #D5DDEB; border-radius: 11px; }"
                "QPushButton:hover { border-color: #4B7BF0; }"
            )
        status_btn.clicked.connect(lambda: self._toggle_occurrence(occurrence))
        layout.addWidget(status_btn)

        bar = QFrame()
        bar.setFixedSize(3, 26)
        bar.setStyleSheet(f"background: {occurrence.schedule.category_color}; border-radius: 1px;")
        layout.addWidget(bar)

        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        title = make_label(occurrence.schedule.title, "Secondary", weight=600)
        title.setWordWrap(True)
        if done:
            title.setStyleSheet(f"color: {theme.MUTED}; text-decoration: line-through;")
        text_box.addWidget(title)
        meta = occurrence.schedule.time_text
        if occurrence.schedule.note:
            meta += f" · {occurrence.schedule.note}"
        meta_label = make_label(meta, "Muted")
        meta_label.setWordWrap(True)
        text_box.addWidget(meta_label)

        plan = self.services.schedule.plan_actual(occurrence)
        if plan.planned_minutes or plan.actual_minutes:
            parts = []
            if plan.planned_minutes:
                parts.append(tr("计划 {0}", format_minutes(plan.planned_minutes, compact=True)))
            if plan.actual_minutes:
                parts.append(tr("实际 {0}", format_minutes(plan.actual_minutes, compact=True)))
                if plan.planned_minutes:
                    parts.append(f"{plan.ratio:.0f}%")
            else:
                parts.append(tr("还没有实际记录"))
            plan_label = make_label(" · ".join(parts), "Muted")
            plan_label.setWordWrap(True)
            tip = []
            if plan.start_delay is not None:
                tip.append(
                    tr("比计划晚开始 {0} 分钟", plan.start_delay)
                    if plan.start_delay >= 0
                    else tr("比计划早开始 {0} 分钟", -plan.start_delay)
                )
            if plan.end_delta is not None:
                tip.append(
                    tr("比计划晚结束 {0} 分钟", plan.end_delta)
                    if plan.end_delta >= 0
                    else tr("比计划早结束 {0} 分钟", -plan.end_delta)
                )
            if tip:
                plan_label.setToolTip("；".join(tip))
            text_box.addWidget(plan_label)
        layout.addLayout(text_box, 1)

        if not occurrence.schedule.is_all_day:
            start_btn = make_icon_button("play", tr("开始执行并计时"))
            start_btn.clicked.connect(lambda: self._start_execution(occurrence))
            layout.addWidget(start_btn)
        if occurrence.is_recurring:
            layout.addWidget(make_label(tr("重复"), "Muted"))
            cancel_btn = make_icon_button("x", tr("取消这一次"))
            cancel_btn.clicked.connect(lambda: self._cancel_occurrence(occurrence))
            layout.addWidget(cancel_btn)
        edit_btn = make_icon_button("edit", tr("编辑"))
        edit_btn.clicked.connect(lambda: self._edit_occurrence(occurrence))
        delete_btn = make_icon_button("trash", tr("删除"))
        delete_btn.clicked.connect(lambda: self._delete_occurrence(occurrence))
        layout.addWidget(edit_btn)
        layout.addWidget(delete_btn)
        return frame

    def _refresh_side(self) -> None:
        day = self.selected
        self.side_title.setText(tr("{0} 月 {1} 日", day.month, day.day))
        self.side_sub.setText(weekday_name(day.weekday()) + (tr(" · 今天") if day == today() else ""))

        clear_layout(self.side_schedules)
        occurrences = [o for o in self.services.schedule.day_occurrences(day) if o.status != "cancelled"]
        if not occurrences:
            self.side_schedules.addWidget(
                EmptyState(
                    tr("这一天是空的"), tr("写篇日记，把今天记下来"), "calendar",
                    action_text=tr("写日记"), on_action=lambda: self.context.open_diary(self.selected),
                )
            )
        else:
            for occurrence in occurrences:
                self.side_schedules.addWidget(self._occurrence_row(occurrence))

        entry = self.services.diary.load(day)
        if entry and (entry.title or entry.content or entry.mood):
            mood = config.MOOD_MAP.get(entry.mood, ("", "", "", ""))[1] if entry.mood else ""
            title = entry.title or tr("无标题")
            snippet = entry.content.strip().replace("\n", " ")
            self.side_diary.setText(
                f"{mood} {title}\n{snippet[:60]}{'…' if len(snippet) > 60 else ''}"
            )
        else:
            self.side_diary.setText(tr("还没有写日记。"))

        habits = self.services.habit.summaries(day)
        if habits:
            done = sum(1 for habit in habits if habit.done_today)
            self.side_habits.setText(tr("习惯打卡 {0}/{1}", done, len(habits)))
        else:
            self.side_habits.setText(tr("还没有建立习惯。"))
