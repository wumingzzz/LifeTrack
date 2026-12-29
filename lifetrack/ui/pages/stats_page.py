"""数据统计页：周 / 月 / 年 / 近 30 天回顾，包含真实数据生成的结论。"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ...utils import format_hours, format_minutes, format_money, format_money_short, today
from .. import theme
from ..charts import BarChart, DonutChart, HBarChart
from ..components import (
    Card,
    Dot,
    PageHeader,
    ProgressLine,
    SectionHeader,
    StatCard,
    clear_layout,
    make_button,
    make_icon_button,
    make_label,
)
from .base import ScrollPage
from ...i18n import cat_label, tr


class StatsPage(ScrollPage):
    def __init__(self, services, context):
        self.mode = "week"
        self.offset = 0
        self._time_series: list[tuple[date, float]] = []
        self._money_series: list[tuple[date, float]] = []
        self._month_keys: list[str] = []
        self._period_end = today()
        super().__init__(services, context)
        self._connect_drilldowns()

    def _connect_drilldowns(self) -> None:
        """统计页不再只是「看」，每张卡和图表都能下钻到产生它的记录。"""
        for card, key in (
            (self.time_stat, "time"),
            (self.money_stat, "expense"),
            (self.schedule_stat, "calendar"),
            (self.habit_stat, "habit"),
        ):
            card.clicked.connect(lambda k=key: self._open_module(k))
        self.daily_time_chart.clicked.connect(lambda i: self._open_day(i, "time"))
        self.daily_money_chart.clicked.connect(lambda i: self._open_day(i, "expense"))
        self.monthly_chart.clicked.connect(self._open_month)
        self.expense_donut.clicked.connect(self._open_expense_category)
        self.time_hbar.clicked.connect(self._open_time_category)

    def _export_period(self) -> None:
        """按当前选定的周期导出时间与花销 CSV（复用备份服务的区间能力）。"""
        start, end, _label, _prev = self._period()
        try:
            time_path, time_rows = self.services.backup.export_time_csv(start, end)
            money_path, money_rows = self.services.backup.export_expense_csv(start, end)
        except Exception as exc:
            self.context.toast(tr("导出失败：{0}", exc), "error")
            return
        self.context.toast(
            tr("已导出 {0} 条记录到 {1}/", time_rows + money_rows, time_path.parent.name),
            "success",
        )

    def _open_module(self, key: str) -> None:
        day = self._period_end
        if key == "time":
            self.context.open_time(day)
        elif key == "expense":
            self.context.open_expense(day)
        elif key == "calendar":
            self.context.open_calendar(day)
        elif key == "habit":
            self.context.open_habit(day)

    def _open_day(self, index: int, target: str) -> None:
        if self.mode == "year":
            # 年视图的柱子是月份，点击落到该月 1 号
            start, _end, _label, _prev = self._period()
            month = index + 1
            if not 1 <= month <= 12:
                return
            day = date(start.year, month, 1)
        else:
            series = self._time_series if target == "time" else self._money_series
            if not 0 <= index < len(series):
                return
            day = series[index][0]
        if target == "time":
            self.context.open_time(day)
        else:
            self.context.open_expense(day)

    def _open_month(self, index: int) -> None:
        if not 0 <= index < len(self._month_keys):
            return
        year, month = (int(part) for part in self._month_keys[index].split("-"))
        self.context.open_expense(date(year, month, 1))

    def _open_expense_category(self, name: str) -> None:
        self.context.open_expense(self._period_end, keyword=name)

    def _open_time_category(self, index: int) -> None:
        self.context.open_time(self._period_end)

    def build_content(self) -> None:
        self.header = PageHeader(tr("数据统计"), tr("所有结论都由真实记录计算得出。"))
        segment_frame = QFrame()
        segment_frame.setStyleSheet("QFrame { background: #EDF1F8; border-radius: 10px; }")
        segment_layout = QHBoxLayout(segment_frame)
        segment_layout.setContentsMargins(3, 3, 3, 3)
        segment_layout.setSpacing(2)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in (
            ("week", tr("本周")),
            ("month", tr("本月")),
            ("year", tr("本年")),
            ("days30", tr("近 30 天")),
        ):
            button = QPushButton(text)
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(QCursor(Qt.PointingHandCursor))
            button.setProperty("mode", key)
            button.setFixedHeight(30)
            group.addButton(button)
            if key == "week":
                button.setChecked(True)
            segment_layout.addWidget(button)
        group.buttonClicked.connect(self._on_mode)
        self.mode_group = group
        self.header.actions.addWidget(segment_frame)
        self.header.actions.addSpacing(6)
        self.prev_btn = make_icon_button("chevron-left", tr("上一个周期"))
        self.next_btn = make_icon_button("chevron-right", tr("下一个周期"))
        self.prev_btn.clicked.connect(lambda: self._shift(-1))
        self.next_btn.clicked.connect(lambda: self._shift(1))
        self.header.actions.addWidget(self.prev_btn)
        self.header.actions.addWidget(self.next_btn)
        self.reset_btn = make_button(tr("回到本期"), "Ghost")
        self.reset_btn.clicked.connect(self._reset)
        self.header.actions.addWidget(self.reset_btn)
        self.export_btn = make_button(tr("导出本期"), "Ghost", "download")
        self.export_btn.setToolTip(tr("把当前周期的时间与花销分别导出为 CSV"))
        self.export_btn.clicked.connect(self._export_period)
        self.header.actions.addWidget(self.export_btn)
        self.content.addWidget(self.header)

        # 结论
        self.insight_card = Card(padding=(22, 18, 22, 18), spacing=8)
        insight_head = QHBoxLayout()
        insight_head.setSpacing(8)
        self.insight_title = make_label(tr("本期回顾"), "H2")
        insight_head.addWidget(self.insight_title)
        self.range_label = make_label("", "Muted")
        insight_head.addWidget(self.range_label)
        insight_head.addStretch(1)
        insight_head.addWidget(make_label(tr("由真实记录自动生成"), "Muted"))
        self.insight_card.body.addLayout(insight_head)
        self.insight_box = QVBoxLayout()
        self.insight_box.setSpacing(6)
        self.insight_card.body.addLayout(self.insight_box)
        self.content.addWidget(self.insight_card)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.time_stat = StatCard(tr("记录时间"), "clock", theme.PRIMARY, clickable=True)
        self.money_stat = StatCard(tr("总支出"), "wallet", "#F5A623", clickable=True)
        self.schedule_stat = StatCard(tr("日程完成率"), "calendar", theme.PURPLE, clickable=True)
        self.habit_stat = StatCard(tr("习惯完成率"), "check", "#2FA8A0", clickable=True)
        for card in (self.time_stat, self.money_stat, self.schedule_stat, self.habit_stat):
            stats.addWidget(card, 1)
        self.content.addLayout(stats)

        # 计划 vs 实际
        self.plan_card = Card(padding=(20, 16, 20, 16), spacing=8)
        plan_head = SectionHeader(tr("计划 vs 实际"), tr("只统计关联到日程的时间记录；计划时间本身不计入实际用时"))
        self.plan_today = make_label("", "Muted")
        plan_head.actions.addWidget(self.plan_today)
        self.plan_card.body.addWidget(plan_head)
        plan_row = QHBoxLayout()
        plan_row.setSpacing(18)
        self.plan_planned = make_label("—", "StatValueSmall")
        self.plan_actual = make_label("—", "StatValueSmall")
        self.plan_ratio = make_label("—", "StatValueSmall")
        for title, value in (
            (tr("计划时长"), self.plan_planned),
            (tr("实际时长"), self.plan_actual),
            (tr("达成率"), self.plan_ratio),
        ):
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(make_label(title, "Muted"))
            box.addWidget(value)
            plan_row.addLayout(box, 1)
        self.plan_note = make_label("", "Muted", wrap=True)
        plan_row.addWidget(self.plan_note, 3)
        self.plan_card.body.addLayout(plan_row)
        self.content.addWidget(self.plan_card)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        time_cat_card = Card()
        time_cat_card.body.addWidget(SectionHeader(tr("时间投向"), tr("按活动类别汇总")))
        self.time_hbar = HBarChart(value_formatter=lambda value: format_minutes(int(value), compact=True))
        time_cat_card.body.addWidget(self.time_hbar, 1)
        row1.addWidget(time_cat_card, 1)

        expense_cat_card = Card()
        expense_cat_card.body.addWidget(SectionHeader(tr("消费结构"), tr("按类别汇总")))
        exp_body = QHBoxLayout()
        exp_body.setSpacing(10)
        self.expense_donut = DonutChart()
        self.expense_donut.setMinimumWidth(160)
        self.expense_donut.setMaximumWidth(180)
        exp_body.addWidget(self.expense_donut)
        self.expense_legend = QVBoxLayout()
        self.expense_legend.setSpacing(7)
        exp_body.addLayout(self.expense_legend, 1)
        expense_cat_card.body.addLayout(exp_body)
        expense_cat_card.body.addStretch(1)
        row1.addWidget(expense_cat_card, 1)
        self.content.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        daily_time_card = Card()
        self.daily_time_head = SectionHeader(tr("每日时间"), tr("单位：小时"))
        daily_time_card.body.addWidget(self.daily_time_head)
        self.daily_time_chart = BarChart(
            color=theme.PRIMARY, value_formatter=lambda value: format_minutes(int(value))
        )
        daily_time_card.body.addWidget(self.daily_time_chart, 1)
        row2.addWidget(daily_time_card, 1)

        daily_money_card = Card()
        self.daily_money_head = SectionHeader(tr("每日支出"), tr("单位：元"))
        daily_money_card.body.addWidget(self.daily_money_head)
        self.daily_money_chart = BarChart(
            color="#F5A623", value_formatter=lambda value: format_money(int(value))
        )
        daily_money_card.body.addWidget(self.daily_money_chart, 1)
        row2.addWidget(daily_money_card, 1)
        self.content.addLayout(row2)

        monthly_card = Card()
        monthly_card.body.addWidget(SectionHeader(tr("近 6 个月支出"), tr("按月汇总，观察长期变化")))
        self.monthly_chart = BarChart(
            color="#F5A623", value_formatter=lambda value: format_money(int(value))
        )
        self.monthly_chart.setMinimumHeight(150)
        monthly_card.body.addWidget(self.monthly_chart)
        self.monthly_card = monthly_card
        self.content.addWidget(monthly_card)

        row3 = QHBoxLayout()
        row3.setSpacing(10)
        habit_card = Card()
        habit_card.body.addWidget(SectionHeader(tr("习惯完成情况"), tr("本周期内各习惯完成率")))
        self.habit_rates_box = QVBoxLayout()
        self.habit_rates_box.setSpacing(10)
        habit_card.body.addLayout(self.habit_rates_box)
        habit_card.body.addStretch(1)
        row3.addWidget(habit_card, 1)

        schedule_card = Card()
        schedule_card.body.addWidget(SectionHeader(tr("日程执行"), tr("不含已取消的日程")))
        self.schedule_value = make_label("", size=34, weight=700)
        self.schedule_sub = make_label("", "Muted")
        schedule_card.body.addWidget(self.schedule_value)
        schedule_card.body.addWidget(self.schedule_sub)
        self.schedule_bar = ProgressLine(height=9)
        schedule_card.body.addWidget(self.schedule_bar)
        self.schedule_breakdown = make_label("", "Muted")
        schedule_card.body.addWidget(self.schedule_breakdown)
        schedule_card.body.addStretch(1)
        row3.addWidget(schedule_card, 1)
        self.content.addLayout(row3)
        self.content.addStretch(1)

    # ------------------------------------------------------------ 周期计算
    def _period(self) -> tuple[date, date, str, str]:
        if self.mode == "week":
            base = today() + timedelta(days=7 * self.offset)
            start = base - timedelta(days=base.weekday())
            end = start + timedelta(days=6)
            label = tr("本周") if self.offset == 0 else (tr("上周") if self.offset == -1 else tr("{0} 周前", -self.offset))
            return start, end, label, (tr("上周") if self.offset == 0 else tr("上一周期"))
        if self.mode == "month":
            ref = today().replace(day=1)
            month = ref.month + self.offset
            year = ref.year
            while month < 1:
                month += 12
                year -= 1
            while month > 12:
                month -= 12
                year += 1
            start = date(year, month, 1)
            if month == 12:
                end = date(year + 1, 1, 1) - timedelta(days=1)
            else:
                end = date(year, month + 1, 1) - timedelta(days=1)
            label = tr("本月") if self.offset == 0 else (tr("上月") if self.offset == -1 else tr("{0} 年 {1} 月", year, month))
            return start, end, label, (tr("上月") if self.offset == 0 else tr("上一周期"))
        if self.mode == "year":
            year = today().year + self.offset
            start = date(year, 1, 1)
            # 本年只统计到今天：未来月份不该被算成 0，否则月均会被稀释
            end = today() if year == today().year else date(year, 12, 31)
            label = tr("本年") if self.offset == 0 else tr("{0} 年", year)
            return start, end, label, (tr("去年同期") if self.offset == 0 else tr("上一年"))
        end = today() + timedelta(days=30 * self.offset)
        start = end - timedelta(days=29)
        label = tr("近 30 天") if self.offset == 0 else tr("前 30 天")
        return start, end, label, (tr("前 30 天") if self.offset == 0 else tr("上一周期"))

    def open_mode(self, mode: str) -> None:
        """从别的页面带周期跳进来（例如花销页的「本年支出」卡）。"""
        if mode not in {"week", "month", "year", "days30"}:
            return
        self.mode = mode
        self.offset = 0
        for button in self.mode_group.buttons():
            button.setChecked(button.property("mode") == mode)
        self.refresh()

    def _on_mode(self, button) -> None:
        self.mode = button.property("mode")
        self.offset = 0
        self.refresh()

    def _shift(self, direction: int) -> None:
        new_offset = self.offset + direction
        if new_offset > 0:
            return
        self.offset = new_offset
        self.refresh()

    def _reset(self) -> None:
        self.offset = 0
        self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        start, end, label, prev_label = self._period()
        self._period_end = end
        self.next_btn.setEnabled(self.offset < 0)
        self.range_label.setText(
            tr("{0} 年 {1} 月 {2} 日 – {3} 月 {4} 日", start.year, start.month, start.day, end.month, end.day)
        )
        current = self.services.stats.build(start, end, label)
        if self.mode == "month":
            # 月度对比使用完整的上一个自然月，而不是固定 30 天窗口
            prev_end = start - timedelta(days=1)
            prev_start = prev_end.replace(day=1)
        elif self.mode == "year":
            # 年对比用「去年同期」：本年 1/1–今天 vs 去年 1/1–同一天
            prev_year = start.year - 1
            prev_start = date(prev_year, 1, 1)
            if start.year == today().year:
                last_day = calendar.monthrange(prev_year, end.month)[1]
                prev_end = date(prev_year, end.month, min(end.day, last_day))
            else:
                prev_end = date(prev_year, 12, 31)
        else:
            prev_start, prev_end = self.services.stats.previous_period(start, end)
        # 对比期只用于四个指标的同比与回顾文案，不需要消费分类和习惯明细
        previous = self.services.stats.build(prev_start, prev_end, prev_label, detail=False)
        self._previous_range = (prev_start, prev_end)

        # 结论
        self.insight_title.setText(
            {
                "week": tr("本周回顾"),
                "month": tr("本月回顾"),
                "year": tr("年度回顾") if self.offset == 0 else tr("{0} 年回顾", start.year),
                "days30": tr("近 30 天回顾"),
            }.get(self.mode, tr("本期回顾"))
        )
        clear_layout(self.insight_box)
        for line in self.services.stats.insights_from(current, previous, label, prev_label):
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
            dot = Dot(theme.PRIMARY, 6)
            layout.addWidget(dot, 0, Qt.AlignTop)
            text = make_label(line, "Secondary", wrap=True)
            layout.addWidget(text, 1)
            self.insight_box.addWidget(row)

        # 指标
        time_series = self.services.stats.daily_time_series(start, end)
        money_series = self.services.stats.daily_expense_series(start, end)
        self._time_series = list(time_series)
        self._money_series = list(money_series)
        self.time_stat.set_value(format_hours(current.time_minutes) if current.time_minutes else tr("0 小时"))
        days_with_time = sum(1 for _, minutes in time_series if minutes)
        self.time_stat.set_sub(tr("{0} 天有记录", days_with_time))
        if previous.time_minutes:
            diff = current.time_minutes - previous.time_minutes
            self.time_stat.set_delta(
                tr("较{0} {1}{2}", prev_label, '+' if diff >= 0 else '−', format_hours(abs(diff))),
                "primary",
            )
        else:
            self.time_stat.set_delta("", "muted")

        self.money_stat.set_value(format_money(current.expense_fen))
        if self.mode == "year":
            months = max(1, end.month if end.year == today().year else 12)
            self.money_stat.set_sub(tr("月均 {0}", format_money(int(current.expense_fen / months))))
        else:
            days = max(1, (end - start).days + 1)
            self.money_stat.set_sub(tr("日均 {0}", format_money(int(current.expense_fen / days))))
        if previous.expense_fen:
            diff = current.expense_fen - previous.expense_fen
            self.money_stat.set_delta(
                tr("较{0} {1}{2}", prev_label, '+' if diff >= 0 else '−', format_money_short(abs(diff))),
                "down" if diff > 0 else "up" if diff < 0 else "muted",
            )
        else:
            self.money_stat.set_delta("", "muted")

        self.schedule_stat.set_value(f"{current.schedule_rate:.0f}%" if current.schedule_total else "—")
        self.schedule_stat.set_sub(tr("完成 {0} / {1}", current.schedule_done, current.schedule_total))
        if previous.schedule_total:
            diff = current.schedule_rate - previous.schedule_rate
            self.schedule_stat.set_delta(
                f"{'+' if diff >= 0 else '−'}{abs(diff):.0f} pp",
                "up" if diff > 0 else "down" if diff < 0 else "muted",
            )
        else:
            self.schedule_stat.set_delta("", "muted")

        habit_rates = [item for item in current.habit_rates if item[2] > 0]
        average = sum(rate for _, rate, _ in habit_rates) / len(habit_rates) if habit_rates else 0
        self.habit_stat.set_value(f"{average:.0f}%" if habit_rates else "—")
        self.habit_stat.set_sub(tr("{0} 个习惯有打卡", len(habit_rates)))
        self.habit_stat.set_delta(label, "muted")

        # 计划 vs 实际
        plan = self.services.schedule.plan_actual_summary(start, end)
        self.plan_planned.setText(
            format_minutes(plan.planned_minutes) if plan.planned_minutes else "—"
        )
        self.plan_actual.setText(
            format_minutes(plan.actual_minutes) if plan.actual_minutes else "—"
        )
        self.plan_ratio.setText(f"{plan.ratio:.0f}%" if plan.planned_minutes else "—")
        today_plan = self.services.schedule.plan_actual_summary(today(), today())
        self.plan_today.setText(
            tr("今天：计划 {0} · 实际 {1}", format_minutes(today_plan.planned_minutes, compact=True), format_minutes(today_plan.actual_minutes, compact=True))
            if today_plan.planned_minutes
            else tr("今天没有带时间的日程")
        )
        note = (
            tr("{0} 项带时间的日程，其中 {1} 项已关联实际记录。", plan.schedule_count, plan.executed_count)
            if plan.schedule_count
            else tr("{0}没有带具体时间的日程；可在日历中创建 09:00–11:00 这样的日程，再用「开始执行」计时。", label)
        )
        if plan.planned_minutes and plan.actual_minutes > plan.planned_minutes:
            note += tr(" 实际用时超过计划，注意留出缓冲。")
        self.plan_note.setText(note)

        # 图表
        self.time_hbar.set_data(
            [(name, minutes, color) for name, minutes, color in current.time_by_category]
        )
        self.expense_donut.set_data(
            [(name, amount, color) for name, amount, color in current.expense_by_category],
            center_title=format_money_short(current.expense_fen) if current.expense_fen else "¥0",
            center_sub=tr("总支出"),
        )
        clear_layout(self.expense_legend)
        if not current.expense_by_category:
            self.expense_legend.addWidget(make_label(tr("暂无支出记录"), "Muted", wrap=True))
            self.expense_legend.addStretch(1)
        else:
            for name, amount, color in current.expense_by_category[:5]:
                row = QHBoxLayout()
                row.setSpacing(6)
                row.addWidget(Dot(color, 8))
                row.addWidget(make_label(cat_label(name), "Secondary"))
                row.addStretch(1)
                row.addWidget(make_label(format_money(amount), "Secondary", weight=600))
                self.expense_legend.addLayout(row)
            self.expense_legend.addStretch(1)

        # 图表：本年按 12 个月聚合，其余周期保留逐日
        if self.mode == "year":
            chart_time = _monthly_series(time_series, end)
            chart_money = _monthly_series(money_series, end)
            self.daily_time_head.title_label.setText(tr("每月时间"))
            self.daily_money_head.title_label.setText(tr("每月支出"))
        else:
            chart_time = [(f"{day.month}/{day.day}", minutes) for day, minutes in time_series]
            chart_money = [(f"{day.month}/{day.day}", fen) for day, fen in money_series]
            self.daily_time_head.title_label.setText(tr("每日时间"))
            self.daily_money_head.title_label.setText(tr("每日支出"))
        self.daily_time_chart.set_data(chart_time, color=theme.PRIMARY)
        self.daily_money_chart.set_data(chart_money, color="#F5A623")
        # 本年视图里「近 6 个月」与上面的每月图重复，先收起来
        self.monthly_card.setVisible(self.mode != "year")
        monthly = self.services.expense.month_trend(6)
        self._month_keys = [key for key, _amount in monthly]
        self.monthly_chart.set_data(
            [(tr("{0} 月", int(key.split('-')[1])), amount) for key, amount in monthly],
            color="#F5A623",
        )

        # 习惯列表
        clear_layout(self.habit_rates_box)
        if not current.habit_rates:
            self.habit_rates_box.addWidget(make_label(tr("还没有建立习惯。"), "Muted"))
        else:
            for name, rate, done_days in current.habit_rates[:6]:
                row = QVBoxLayout()
                row.setSpacing(4)
                head = QHBoxLayout()
                head.addWidget(make_label(name, "Secondary", weight=500))
                head.addStretch(1)
                head.addWidget(make_label(tr("{0} 天 · {1}%", done_days, f"{rate:.0f}"), "Muted"))
                row.addLayout(head)
                bar = ProgressLine(height=6)
                bar.set_value(rate, theme.SUCCESS)
                row.addWidget(bar)
                container = QWidget()
                container.setLayout(row)
                self.habit_rates_box.addWidget(container)

        # 日程
        self.schedule_value.setText(
            f"{current.schedule_rate:.0f}%" if current.schedule_total else "—"
        )
        self.schedule_sub.setText(
            tr("完成 {0} 项 · 共 {1} 项", current.schedule_done, current.schedule_total) if current.schedule_total else tr("本周期没有日程")
        )
        self.schedule_bar.set_value(current.schedule_rate, theme.PURPLE)
        self.schedule_breakdown.setText(
            tr("已完成 {0} · 待完成 {1} · 已取消 {2}", current.schedule_done, current.schedule_pending, current.schedule_cancelled)
        )


def _monthly_series(series: list[tuple[date, int]], end: date) -> list[tuple[str, int]]:
    """把逐日序列聚合成月；本年只到当前月，避免右侧一排 0。"""
    buckets = [0] * 12
    for day, value in series:
        buckets[day.month - 1] += value
    months = end.month if end.year == today().year else 12
    return [(tr("{0} 月", month), buckets[month - 1]) for month in range(1, months + 1)]
