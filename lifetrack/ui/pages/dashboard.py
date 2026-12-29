"""今日概览：整个软件的核心页面，围绕某一天聚合所有模块。"""
from __future__ import annotations

from datetime import date, datetime

from PyQt5.QtCore import QPoint, Qt, QTimer
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...models import Occurrence
from ...utils import (
    format_hours,
    format_minutes,
    format_money,
    parse_hhmm,
)
from .. import icons, theme
from ..components import (
    Card,
    ClickableCard,
    DateNav,
    EmptyState,
    PageHeader,
    SectionHeader,
    StatCard,
    clear_layout,
    make_button,
    make_label,
)
from ..charts import DonutChart, TimelineBar
from ..dialogs.expense_dialog import ExpenseDialog
from ..dialogs.habit_dialog import HabitDialog
from ..dialogs.quick_add import QuickAddDialog
from ..dialogs.schedule_dialog import ScheduleDialog
from ..dialogs.time_dialog import TimeEntryDialog
from .base import ScrollPage
from ...i18n import cat_label, tr


class DashboardPage(ScrollPage):
    def __init__(self, services, context):
        self.current_date = date.today()
        super().__init__(services, context)

    # ------------------------------------------------------------ 布局
    def build_content(self) -> None:
        self.header = PageHeader(tr("今日概览"), "")
        self.date_nav = DateNav(self.current_date)
        self.date_nav.changed.connect(self._on_date_changed)
        self.header.actions.addWidget(self.date_nav)
        self.quick_btn = make_button(tr("快速记录"), "Primary", "plus", "#FFFFFF")
        self.quick_btn.setToolTip(tr("快速记录花销 / 时间 / 日程（Ctrl + Shift + A）"))
        self.quick_btn.clicked.connect(self._quick_record)
        self.header.actions.addWidget(self.quick_btn)
        self.more_btn = make_button("", "IconButton", "chevron-down")
        self.more_btn.setFixedSize(30, 30)
        self.more_btn.setToolTip(tr("更多操作"))
        self.more_btn.clicked.connect(self._show_quick_menu)
        self.header.actions.addWidget(self.more_btn)
        self.content.addWidget(self.header)

        # 当前正在进行的活动
        self.active_card = QFrame()
        self.active_card.setObjectName("ActiveSession")
        self.active_card.setStyleSheet(
            "QFrame#ActiveSession { background: #EEF4FF; border: 1px solid #CBDCFB;"
            " border-radius: 14px; }"
        )
        active_layout = QHBoxLayout(self.active_card)
        active_layout.setContentsMargins(16, 10, 12, 10)
        active_layout.setSpacing(10)
        self.active_dot = QLabel("●")
        self.active_dot.setStyleSheet(f"color: {theme.PRIMARY}; font-size: 15px;")
        active_layout.addWidget(self.active_dot)
        self.active_title = make_label("", "Secondary", weight=600)
        active_layout.addWidget(self.active_title)
        self.active_time = make_label("", size=18, weight=700, color=theme.PRIMARY_DARK)
        active_layout.addWidget(self.active_time)
        self.active_hint = make_label("", "Muted")
        active_layout.addWidget(self.active_hint)
        active_layout.addStretch(1)
        self.active_open_btn = make_button(tr("查看"), "Ghost")
        self.active_open_btn.clicked.connect(lambda: self._open_module("time"))
        active_layout.addWidget(self.active_open_btn)
        self.active_pause_btn = make_button(tr("暂停"), "Ghost")
        self.active_pause_btn.clicked.connect(self._toggle_active_timer)
        active_layout.addWidget(self.active_pause_btn)
        self.active_stop_btn = make_button(tr("结束并保存"), "Secondary", "stop")
        self.active_stop_btn.setFixedHeight(30)
        self.active_stop_btn.clicked.connect(self._stop_active_timer)
        active_layout.addWidget(self.active_stop_btn)
        self.active_card.setVisible(False)
        self.content.addWidget(self.active_card)

        self._active_timer = QTimer(self)
        self._active_timer.setInterval(10_000)
        self._active_timer.timeout.connect(self._refresh_active)
        self._active_timer.start()

        # 四张核心指标卡（宽度不足时自动折成 2×2）
        self._stat_cards = [
            StatCard(tr("时间记录"), "clock", theme.PRIMARY, clickable=True),
            StatCard(tr("花销"), "wallet", "#F5A623", clickable=True),
            StatCard(tr("今日日程"), "calendar", theme.PURPLE, clickable=True),
            StatCard(tr("习惯打卡"), "check", "#2FA8A0", clickable=True),
        ]
        self.time_card, self.money_card, self.schedule_card, self.habit_card = self._stat_cards
        for card, target in zip(self._stat_cards, ("time", "expense", "calendar", "habit")):
            card.clicked.connect(lambda key=target: self._open_module(key))
        self.stats_host = QWidget()
        self.stats_grid = QGridLayout(self.stats_host)
        self.stats_grid.setContentsMargins(0, 0, 0, 0)
        self.stats_grid.setSpacing(10)
        self.content.addWidget(self.stats_host)

        # 时间分配 + 今日日程
        self.middle_host = QWidget()
        self.middle_grid = QGridLayout(self.middle_host)
        self.middle_grid.setContentsMargins(0, 0, 0, 0)
        self.middle_grid.setSpacing(10)
        self.time_card_body = Card()
        time_head = SectionHeader(tr("时间分配"), tr("按活动类别统计当日投入"))
        view_time = make_button(tr("时间记录"), "Ghost", "chevron-right")
        view_time.clicked.connect(lambda: self._open_module("time"))
        time_head.actions.addWidget(view_time)
        self.time_card_body.body.addWidget(time_head)
        time_body = QHBoxLayout()
        time_body.setSpacing(6)
        self.donut = DonutChart()
        self.donut.setMinimumWidth(168)
        self.donut.setMaximumWidth(190)
        self.donut.clicked.connect(lambda _name: self._open_module("time"))
        time_body.addWidget(self.donut)
        self.legend_box = QVBoxLayout()
        self.legend_box.setSpacing(9)
        self.legend_box.setContentsMargins(0, 6, 0, 6)
        time_body.addLayout(self.legend_box, 1)
        self.time_card_body.body.addLayout(time_body)
        self.time_card_body.body.addSpacing(2)
        # 全站共享的 24 小时时刻尺：上方是日程计划，下方是实际记录
        self.timeline = TimelineBar()
        self.timeline.setMinimumHeight(96)
        self.time_card_body.body.addWidget(self.timeline)
        self.time_hint = make_label("", "Muted", wrap=True)
        self.time_card_body.body.addWidget(self.time_hint)
        self.middle_grid.addWidget(self.time_card_body, 0, 0)
        self.middle_grid.setColumnStretch(0, 5)

        self.schedule_card_body = Card()
        schedule_head = SectionHeader(tr("日程"), tr("点击圆圈标记完成"))
        view_calendar = make_button(tr("日历"), "Ghost", "chevron-right")
        view_calendar.clicked.connect(lambda: self._open_module("calendar"))
        schedule_head.actions.addWidget(view_calendar)
        self.schedule_card_body.body.addWidget(schedule_head)
        self.schedule_list = QVBoxLayout()
        self.schedule_list.setSpacing(6)
        self.schedule_card_body.body.addLayout(self.schedule_list)
        self.schedule_card_body.body.addStretch(1)
        self.add_schedule_btn = make_button(tr("添加日程"), "Secondary", "plus")
        self.add_schedule_btn.clicked.connect(self._add_schedule)
        self.schedule_card_body.body.addWidget(self.add_schedule_btn)
        self.middle_grid.addWidget(self.schedule_card_body, 0, 1)
        self.middle_grid.setColumnStretch(1, 4)
        self.content.addWidget(self.middle_host)

        # 习惯 + 日记
        self.bottom_host = QWidget()
        self.bottom_grid = QGridLayout(self.bottom_host)
        self.bottom_grid.setContentsMargins(0, 0, 0, 0)
        self.bottom_grid.setSpacing(10)
        self.habit_card_body = Card()
        habit_head = SectionHeader(tr("习惯"), tr("每天一点点"))
        view_habits = make_button(tr("全部习惯"), "Ghost", "chevron-right")
        view_habits.clicked.connect(lambda: self._open_module("habit"))
        habit_head.actions.addWidget(view_habits)
        self.habit_card_body.body.addWidget(habit_head)
        self.habit_list = QVBoxLayout()
        self.habit_list.setSpacing(4)
        self.habit_card_body.body.addLayout(self.habit_list)
        self.habit_card_body.body.addStretch(1)
        self.bottom_grid.addWidget(self.habit_card_body, 0, 0)
        self.bottom_grid.setColumnStretch(0, 1)

        self.diary_card_body = ClickableCard()
        self.diary_card_body.clicked.connect(self._open_diary)
        diary_head = SectionHeader(tr("日记"), tr("记录当天的感受"))
        view_diary = make_button(tr("打开"), "Ghost", "chevron-right")
        view_diary.clicked.connect(self._open_diary)
        diary_head.actions.addWidget(view_diary)
        self.diary_card_body.body.addWidget(diary_head)
        self.diary_mood = make_label("", size=30)
        self.diary_mood.setStyleSheet('font-family: "Segoe UI Emoji"; font-size: 30px;')
        self.diary_card_body.body.addWidget(self.diary_mood)
        self.diary_title = make_label("", "H2", wrap=True)
        self.diary_card_body.body.addWidget(self.diary_title)
        self.diary_snippet = make_label("", "Secondary", wrap=True)
        self.diary_snippet.setWordWrap(True)
        self.diary_card_body.body.addWidget(self.diary_snippet)
        self.diary_card_body.body.addStretch(1)
        self.diary_meta = make_label("", "Muted")
        self.diary_card_body.body.addWidget(self.diary_meta)
        self.bottom_grid.addWidget(self.diary_card_body, 0, 1)
        self.bottom_grid.setColumnStretch(1, 1)
        self.content.addWidget(self.bottom_host)
        self.content.addStretch(1)
        self._compact = None
        self._apply_responsive()

    def _apply_responsive(self) -> None:
        """窄窗口（< 1040px 内容宽度）下改为 2×2 指标卡和单列卡片，避免横向裁切。"""
        compact = self.width() < 1040
        if self._compact == compact:
            return
        self._compact = compact

        for card in self._stat_cards:
            self.stats_grid.removeWidget(card)
        for index, card in enumerate(self._stat_cards):
            if compact:
                self.stats_grid.addWidget(card, index // 2, index % 2)
            else:
                self.stats_grid.addWidget(card, 0, index)
        for column in range(4):
            active = column < 2 if compact else True
            self.stats_grid.setColumnStretch(column, 1 if active else 0)

        for widget in (self.time_card_body, self.schedule_card_body):
            self.middle_grid.removeWidget(widget)
        if compact:
            self.middle_grid.addWidget(self.time_card_body, 0, 0)
            self.middle_grid.addWidget(self.schedule_card_body, 1, 0)
            self.middle_grid.setColumnStretch(0, 1)
            self.middle_grid.setColumnStretch(1, 0)
        else:
            self.middle_grid.addWidget(self.time_card_body, 0, 0)
            self.middle_grid.addWidget(self.schedule_card_body, 0, 1)
            self.middle_grid.setColumnStretch(0, 5)
            self.middle_grid.setColumnStretch(1, 4)

        for widget in (self.habit_card_body, self.diary_card_body):
            self.bottom_grid.removeWidget(widget)
        if compact:
            self.bottom_grid.addWidget(self.habit_card_body, 0, 0)
            self.bottom_grid.addWidget(self.diary_card_body, 1, 0)
            self.bottom_grid.setColumnStretch(0, 1)
            self.bottom_grid.setColumnStretch(1, 0)
        else:
            self.bottom_grid.addWidget(self.habit_card_body, 0, 0)
            self.bottom_grid.addWidget(self.diary_card_body, 0, 1)
            self.bottom_grid.setColumnStretch(0, 1)
            self.bottom_grid.setColumnStretch(1, 1)

        self.stats_host.updateGeometry()
        self.middle_host.updateGeometry()
        self.bottom_host.updateGeometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_stat_cards") and hasattr(self, "_compact"):
            self._apply_responsive()

    # ------------------------------------------------------------ 交互
    def _open_module(self, key: str) -> None:
        """概览上的所有「去看看」动作都带上当前日期，避免跳过去后日期漂移。"""
        day = self.current_date
        if key == "time":
            self.context.open_time(day)
        elif key == "expense":
            self.context.open_expense(day)
        elif key == "calendar":
            self.context.open_calendar(day)
        elif key == "habit":
            self.context.open_habit(day)
        elif key == "stats":
            self.context.open_stats()

    def set_date(self, day: date) -> None:
        self.current_date = day
        self.context.set_date(day)
        self.date_nav.set_date(day)
        self.refresh()

    def _on_date_changed(self, value: date) -> None:
        self.current_date = value
        self.context.set_date(value)
        self.refresh()

    def _show_quick_menu(self) -> None:
        menu = QMenu(self)
        entries = [
            (tr("快速记录（花销 / 时间 / 日程）"), "zap", self._quick_record),
            (tr("记录时间"), "clock", self._quick_time),
            (tr("记一笔花销"), "wallet", self._quick_expense),
            (tr("新建日程"), "calendar", self._add_schedule),
            (tr("写日记"), "book", self._open_diary),
            (tr("新建习惯"), "check", self._quick_habit),
        ]
        for text, icon_name, handler in entries:
            action = menu.addAction(icons.make_icon(icon_name, theme.TEXT_SECONDARY, 16), text)
            action.triggered.connect(handler)
        menu.exec_(self.more_btn.mapToGlobal(QPoint(0, self.more_btn.height() + 6)))

    def _quick_record(self) -> None:
        dialog = QuickAddDialog(self.services, self, initial_date=self.current_date)
        if not dialog.exec_():
            return
        messages = {
            "expense": tr("已记录一笔花销"),
            "time": tr("已保存时间记录"),
            "schedule": tr("日程已创建"),
            "timer": tr("计时开始"),
        }
        self.context.notify(messages.get(dialog.saved_kind, tr("已保存")))

    def _quick_time(self) -> None:
        dialog = TimeEntryDialog(self.services, self, initial_date=self.current_date)
        if dialog.exec_():
            self.context.notify(tr("已保存时间记录"))
            self.refresh()

    def _quick_expense(self) -> None:
        dialog = ExpenseDialog(self.services, self, initial_date=self.current_date)
        if dialog.exec_():
            self.context.notify(tr("已记录花销"))
            self.refresh()

    def _add_schedule(self) -> None:
        dialog = ScheduleDialog(self.services, self, initial_date=self.current_date)
        if dialog.exec_():
            self.context.notify(tr("日程已创建"))
            self.refresh()

    def _quick_habit(self) -> None:
        dialog = HabitDialog(self.services, self)
        if dialog.exec_():
            self.context.notify(tr("习惯已创建"))
            self.refresh()

    def _open_diary(self) -> None:
        self.context.open_diary(self.current_date)

    def _edit_occurrence(self, occurrence: Occurrence) -> None:
        dialog = ScheduleDialog(self.services, self, schedule=occurrence.schedule)
        if dialog.exec_():
            self.context.notify(tr("日程已更新"))
            self.refresh()

    def _toggle_occurrence(self, occurrence: Occurrence) -> None:
        new_status = self.services.schedule.toggle_done(occurrence)
        self.context.notify(tr("已标记为已完成") if new_status == "done" else tr("已恢复为待完成"))
        self.refresh()

    def _toggle_habit(self, habit, day: date) -> None:
        done = self.services.habit.toggle(habit.id, day)
        self.context.notify(tr("「{0}」{1}打卡", habit.name, tr("已完成") if done else tr("已取消")))
        self.refresh()

    # ------------------------------------------------------------ 当前活动
    @staticmethod
    def _clock(seconds: int) -> str:
        seconds = max(0, int(seconds))
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def _refresh_active(self) -> None:
        if not hasattr(self, "active_card"):
            return
        try:
            state = self.services.time.timer_state()
        except Exception:
            self.active_card.setVisible(False)
            return
        active = bool(state.title)
        self.active_card.setVisible(active)
        if not active:
            return
        self.active_title.setText(tr("正在计时 · {0}", state.title))
        self.active_time.setText(self._clock(state.elapsed_seconds()))
        if state.schedule_id:
            self.active_hint.setText(tr("已关联日程") if state.running else tr("已暂停 · 关联日程"))
        else:
            self.active_hint.setText(tr("计时中") if state.running else tr("已暂停"))
        self.active_dot.setStyleSheet(
            f"color: {theme.PRIMARY if state.running else theme.MUTED}; font-size: 15px;"
        )
        self.active_pause_btn.setText(tr("暂停") if state.running else tr("继续"))

    def _toggle_active_timer(self) -> None:
        try:
            state = self.services.time.timer_state()
            if state.running:
                self.services.time.pause_timer()
                message = tr("计时已暂停")
            else:
                self.services.time.resume_timer()
                message = tr("计时已继续")
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        self.context.notify(message)
        self._refresh_active()

    def _stop_active_timer(self) -> None:
        try:
            created, trimmed, split = self.services.time.stop_timer()
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        if not created:
            self.context.notify(tr("没有可保存的时间段"), "error")
        else:
            message = tr("已结束计时并保存")
            if split:
                message += tr("；超过 24 小时，已按天拆分为 {0} 条记录", len(created))
            self.context.notify(message)
        self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        day = self.current_date
        today = date.today()

        if day == today:
            hour = datetime.now().hour
            if hour < 6:
                greeting = tr("夜深了，注意休息")
            elif hour < 11:
                greeting = tr("早上好，开始今天")
            elif hour < 14:
                greeting = tr("中午好，稍作休息")
            elif hour < 18:
                greeting = tr("下午好，继续保持")
            else:
                greeting = tr("晚上好，回顾今天")
        else:
            greeting = tr("{0} 月 {1} 日的记录", day.month, day.day)
        self.header.title_label.setText(greeting)
        # 日期已经在右上角的日期控件里，副标题不再重复一遍
        self.header.subtitle_label.setVisible(False)

        self._refresh_time(day)
        self._refresh_money(day)
        self._refresh_schedule(day)
        self._refresh_habits(day)
        self._refresh_diary(day)
        self._refresh_active()

    def _refresh_time(self, day: date) -> None:
        summary = self.services.time.day_summary(day)
        total = summary.total_minutes
        self.time_card.set_value(format_hours(total) if total else tr("0 小时"))
        self.time_card.set_sub(
            tr("已过去 {0} · 未记录 {1}", format_hours(summary.elapsed_minutes), format_hours(summary.unrecorded_minutes))
        )
        self.time_card.set_delta(tr("{0} 个分类", len(summary.by_category)), "muted")

        self.donut.set_data(
            [(name, minutes, color) for name, minutes, color in summary.by_category],
            center_title=format_hours(total) if total else "0h",
            center_sub=tr("已记录"),
        )
        segments = [
            (
                seg.start_minute,
                seg.end_minute,
                seg.entry.category_color,
                f"{seg.entry.title} · {format_minutes(seg.minutes)}",
            )
            for seg in getattr(summary, "timeline", [])
        ]
        self.timeline.set_segments(segments, is_today=day == date.today())
        planned = []
        for occurrence in self.services.schedule.day_occurrences(day):
            schedule = occurrence.schedule
            if occurrence.status == "cancelled" or schedule.is_all_day:
                continue
            if not schedule.start_time or not schedule.end_time:
                continue
            try:
                start_clock = parse_hhmm(schedule.start_time)
                end_clock = parse_hhmm(schedule.end_time)
            except ValueError:
                continue
            planned.append(
                (
                    start_clock.hour * 60 + start_clock.minute,
                    end_clock.hour * 60 + end_clock.minute,
                    schedule.category_color,
                    tr("计划：{0} · {1}", schedule.title, schedule.time_text),
                )
            )
        self.timeline.set_planned(planned)
        clear_layout(self.legend_box)
        if not summary.by_category:
            hint = make_label(tr("还没有时间记录。\n点击右上角「快速记录」开始。"), "Muted", wrap=True)
            self.legend_box.addWidget(hint)
            self.legend_box.addStretch(1)
            self.time_hint.setText(tr("未记录的时间不会被算作已利用时间。"))
            return
        for name, minutes, color in summary.by_category[:5]:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
            from ..components import Dot

            layout.addWidget(Dot(color, 8))
            layout.addWidget(make_label(cat_label(name), "Secondary"))
            layout.addStretch(1)
            layout.addWidget(make_label(format_minutes(minutes, compact=True), "Muted"))
            percent = minutes / total * 100 if total else 0
            percent_label = make_label(f"{percent:.0f}%", size=12, weight=600, color=theme.TEXT)
            percent_label.setFixedWidth(38)
            percent_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            layout.addWidget(percent_label)
            self.legend_box.addWidget(row)
        self.legend_box.addStretch(1)
        if summary.total_minutes > summary.elapsed_minutes:
            self.time_hint.setText(
                tr("已记录 {0}，其中包含尚未到来的时段。", format_minutes(summary.total_minutes))
            )
        elif summary.unrecorded_minutes:
            self.time_hint.setText(
                tr("今天还有 {0} 没有记录，不代表已经浪费。", format_minutes(summary.unrecorded_minutes))
            )
        else:
            self.time_hint.setText(tr("今天的时间已经全部有记录。"))

    def _refresh_money(self, day: date) -> None:
        day_summary = self.services.expense.day_summary(day)
        month = self.services.expense.month_summary(day.year, day.month)
        self.money_card.title_label.setText(tr("今日花销") if day == date.today() else tr("当日花销"))
        self.money_card.set_value(format_money(day_summary.total_fen))
        self.money_card.set_sub(tr("本月累计 {0}", format_money(month['total_fen'])))
        self.money_card.set_delta(tr("{0} 笔", day_summary.count), "muted")

    def _refresh_schedule(self, day: date) -> None:
        occurrences = [o for o in self.services.schedule.day_occurrences(day) if o.status != "cancelled"]
        done = sum(1 for o in occurrences if o.status == "done")
        total = len(occurrences)
        self.schedule_card.set_value(f"{done} / {total}" if total else tr("0 项"))
        if total:
            self.schedule_card.set_sub(tr("已完成 {0} 项 · 待办 {1} 项", done, total - done))
            self.schedule_card.set_delta(f"{done / total * 100:.0f}%", "primary")
        else:
            self.schedule_card.set_sub(tr("这一天没有安排"))
            self.schedule_card.set_delta("", "muted")

        clear_layout(self.schedule_list)
        if not occurrences:
            self.schedule_list.addWidget(
                EmptyState(
                    tr("还没有日程"), tr("把要做的事安排到这一天"), "calendar",
                    action_text=tr("添加日程"), on_action=self._add_schedule,
                )
            )
            return
        for occurrence in occurrences[:4]:
            self.schedule_list.addWidget(self._schedule_row(occurrence))
        if len(occurrences) > 4:
            self.schedule_list.addWidget(make_label(tr("还有 {0} 项日程…", len(occurrences) - 4), "Muted"))

    def _schedule_row(self, occurrence: Occurrence) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(6, 6, 4, 6)
        layout.setSpacing(10)
        done = occurrence.status == "done"
        status_btn = QPushButton()
        status_btn.setFixedSize(24, 24)
        status_btn.setCursor(QCursor(Qt.PointingHandCursor))
        status_btn.setToolTip(tr("标记完成 / 取消完成"))
        if done:
            status_btn.setIcon(icons.make_icon("check", "#FFFFFF", 15))
            status_btn.setStyleSheet(
                f"QPushButton {{ background: {theme.SUCCESS_SOLID}; border: none; border-radius: 12px; }}"
            )
        else:
            status_btn.setStyleSheet(
                "QPushButton { background: #FFFFFF; border: 1.6px solid #D5DDEB; border-radius: 12px; }"
                "QPushButton:hover { border-color: #4B7BF0; background: #F4F7FF; }"
            )
        status_btn.clicked.connect(lambda: self._toggle_occurrence(occurrence))
        layout.addWidget(status_btn)

        from ..components import SoftCard, Dot

        card = SoftCard(padding=(10, 7, 10, 7), spacing=3)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(Dot(occurrence.schedule.category_color, 6))
        title = make_label(occurrence.schedule.title, "Secondary", weight=500)
        if done:
            title.setStyleSheet(f"color: {theme.MUTED}; text-decoration: line-through;")
        top.addWidget(title, 1)
        top.addWidget(make_label(occurrence.schedule.time_text, "Muted"))
        card.body.addLayout(top)
        plan = self.services.schedule.plan_actual(occurrence)
        if plan.planned_minutes:
            meta = tr("计划 {0}", format_minutes(plan.planned_minutes, compact=True))
            if plan.actual_minutes:
                meta += (
                    tr(" · 实际 {0} · {1}%", format_minutes(plan.actual_minutes, compact=True), f"{plan.ratio:.0f}")
                )
            card.body.addWidget(make_label(meta, "Muted"))
        elif occurrence.is_recurring:
            card.body.addWidget(make_label(tr("重复日程"), "Muted"))
        layout.addWidget(card, 1)
        return row

    def _refresh_habits(self, day: date) -> None:
        habits = self.services.habit.summaries(day)
        done = sum(1 for habit in habits if habit.done_today)
        total = len(habits)
        self.habit_card.set_value(f"{done} / {total}" if total else tr("0 项"))
        if total:
            self.habit_card.set_sub(tr("完成率 {0}%", f"{done / total * 100:.0f}"))
            longest = max((habit.streak for habit in habits), default=0)
            self.habit_card.set_delta(tr("最长连续 {0} 天", longest), "muted")
        else:
            self.habit_card.set_sub(tr("还没有建立习惯"))
            self.habit_card.set_delta("", "muted")

        clear_layout(self.habit_list)
        if not habits:
            self.habit_list.addWidget(
                EmptyState(
                    tr("还没有打卡项目"), tr("从一个小习惯开始"), "check",
                    action_text=tr("新建习惯"), on_action=self._quick_habit,
                )
            )
            return
        for habit in habits[:4]:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(4, 5, 4, 5)
            layout.setSpacing(10)
            badge = QLabel(habit.icon)
            badge.setTextFormat(Qt.PlainText)
            badge.setFixedSize(32, 32)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                'font-family: "Segoe UI Emoji"; font-size: 17px;'
                "background: #F2F5FB; border-radius: 9px;"
            )
            layout.addWidget(badge)
            text_box = QVBoxLayout()
            text_box.setSpacing(1)
            text_box.addWidget(make_label(habit.name, "Secondary", weight=500))
            text_box.addWidget(make_label(tr("连续 {0} 天 · 累计 {1} 天", habit.streak, habit.total_done), "Muted"))
            layout.addLayout(text_box, 1)
            check = QPushButton(tr("已完成") if habit.done_today else tr("打卡"))
            check.setCursor(QCursor(Qt.PointingHandCursor))
            check.setFixedHeight(28)
            check.setMinimumWidth(64)
            if habit.done_today:
                check.setStyleSheet(
                    f"QPushButton {{ background: {theme.SUCCESS_SOFT}; color: {theme.SUCCESS_TEXT}; border: none;"
                    " border-radius: 8px; font-size: 12px; font-weight: 600; padding: 0 10px; }}"
                )
            else:
                check.setStyleSheet(
                    f"QPushButton {{ background: #FFFFFF; color: {theme.PRIMARY_700}; border: 1px solid #D7E1F8;"
                    " border-radius: 8px; font-size: 12px; font-weight: 600; padding: 0 10px; }}"
                    "QPushButton:hover { border-color: #4B7BF0; background: #F5F8FF; }"
                )
            check.clicked.connect(lambda _checked=False, h=habit: self._toggle_habit(h, day))
            layout.addWidget(check)
            self.habit_list.addWidget(row)

    def _refresh_diary(self, day: date) -> None:
        entry = self.services.diary.load(day)
        if entry and (entry.title or entry.content or entry.mood):
            mood = config.MOOD_MAP.get(entry.mood) if entry.mood else None
            mood_label = mood[1] if mood else ""
            self.diary_mood.setText(mood_label)
            self.diary_mood.setVisible(bool(mood_label))
            self.diary_title.setText(entry.title or tr("无标题"))
            snippet = entry.content.strip().replace("\n", " ")
            self.diary_snippet.setText(snippet[:90] + ("…" if len(snippet) > 90 else "") or tr("（空白日记）"))
            self.diary_meta.setText(tr("最后更新 {0}", entry.updated_at[11:16]) if entry.updated_at else "")
        else:
            self.diary_mood.setVisible(False)
            self.diary_title.setText(tr("今天还没有写日记"))
            self.diary_snippet.setText(tr("点一下这张卡片，花几分钟记录今天。"))
            self.diary_meta.setText(tr("点击开始书写 →"))
