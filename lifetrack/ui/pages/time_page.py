"""时间记录页：计时器、当日分布、24 小时时间轴与明细管理。"""
from __future__ import annotations

from datetime import date, timedelta

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...models import TimeEntry
from ...utils import ds, format_minutes, parse_hhmm, today
from .. import icons, theme
from ..charts import BarChart, DonutChart, TimelineBar
from ..components import (
    Card,
    ComboBox,
    ConfirmDialog,
    DateNav,
    Dot,
    EmptyState,
    PageHeader,
    SectionHeader,
    StatCard,
    clear_layout,
    divider,
    fill_category_combo,
    make_button,
    make_icon_button,
    make_label,
    rgba,
    select_combo_data,
)
from ..dialogs.link_dialog import LinkScheduleDialog
from ..dialogs.template_dialog import TemplateManagerDialog
from ..dialogs.time_dialog import TimeEntryDialog
from .base import ScrollPage


def _clock(seconds: int) -> str:
    seconds = max(0, int(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


class TimePage(ScrollPage):
    def __init__(self, services, context):
        self.current_date = date.today()
        super().__init__(services, context)

    def build_content(self) -> None:
        self.header = PageHeader(
            "时间记录",
            "了解每天的时间去向。未记录的时间会单独提示，不会被当作已利用时间。",
        )
        self.date_nav = DateNav(self.current_date)
        self.date_nav.changed.connect(self._on_date_changed)
        self.header.actions.addWidget(self.date_nav)
        add_btn = make_button("新增记录", "Primary", "plus", "#FFFFFF")
        add_btn.clicked.connect(self._add_entry)
        self.header.actions.addWidget(add_btn)
        self.content.addWidget(self.header)

        self._build_timer()

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.total_card = StatCard("已记录", "clock", theme.PRIMARY)
        self.free_card = StatCard("未记录", "sun", "#F5A623")
        self.top_card = StatCard("主要投入", "target", "#2FA8A0")
        self.count_card = StatCard("记录条数", "book", "#7C5CFC")
        for card in (self.total_card, self.free_card, self.top_card, self.count_card):
            stats.addWidget(card, 1)
        self.content.addLayout(stats)

        # 分布卡片
        self.dist_card = Card()
        self.dist_card.body.addWidget(SectionHeader("今日分布", "按类别汇总，跨天记录会按自然日拆分"))
        body = QHBoxLayout()
        body.setSpacing(10)
        self.donut = DonutChart()
        self.donut.setMinimumWidth(165)
        self.donut.setMaximumWidth(190)
        body.addWidget(self.donut)
        self.legend_box = QVBoxLayout()
        self.legend_box.setSpacing(10)
        self.legend_box.setContentsMargins(6, 8, 6, 8)
        legend_host = QWidget()
        legend_host.setLayout(self.legend_box)
        legend_host.setMaximumWidth(480)
        body.addWidget(legend_host, 1)
        body.addStretch(1)
        body.addWidget(divider(vertical=True))
        week_panel = QVBoxLayout()
        week_panel.setContentsMargins(4, 4, 4, 4)
        week_panel.setSpacing(2)
        self.week_title = make_label("近 7 天记录", "Caption")
        week_panel.addWidget(self.week_title)
        self.week_chart = BarChart(
            color=theme.PRIMARY, value_formatter=lambda value: format_minutes(int(value), compact=True)
        )
        self.week_chart.setMinimumHeight(128)
        week_panel.addWidget(self.week_chart)
        week_host = QWidget()
        week_host.setLayout(week_panel)
        week_host.setFixedWidth(270)
        body.addWidget(week_host)
        self.dist_card.body.addLayout(body)
        self.timeline = TimelineBar()
        self.dist_card.body.addWidget(self.timeline)
        self.timeline_caption = make_label("", "Muted")
        self.dist_card.body.addWidget(self.timeline_caption)
        self.content.addWidget(self.dist_card)

        # 明细卡片
        self.entries_card = Card()
        entry_head = SectionHeader("时间明细", "")
        self.entry_count = make_label("", "Muted")
        entry_head.actions.addWidget(self.entry_count)
        self.entries_card.body.addWidget(entry_head)
        self.entries_box = QVBoxLayout()
        self.entries_box.setSpacing(0)
        self.entries_card.body.addLayout(self.entries_box)
        self.content.addWidget(self.entries_card)
        self.content.addStretch(1)

    def _build_timer(self) -> None:
        self.timer_card = Card()
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(make_label("计时器", "H2"))
        self.timer_status = make_label("", "Muted")
        head.addWidget(self.timer_status)
        self.timer_link = make_label("", "Muted")
        head.addWidget(self.timer_link)
        head.addStretch(1)
        head.addWidget(make_label("支持暂停、继续；关闭软件时会自动暂停并保留计时状态", "Muted"))
        self.timer_card.body.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.timer_title = QLineEdit()
        self.timer_title.setPlaceholderText("正在做什么？例如：写论文")
        self.timer_title.setMinimumHeight(38)
        row.addWidget(self.timer_title, 3)
        self.timer_category = ComboBox()
        self.timer_category.setMinimumHeight(38)
        self.timer_category.setFixedWidth(130)
        row.addWidget(self.timer_category)
        self._reload_categories()

        self.timer_display = QLabel("00:00:00")
        self.timer_display.setStyleSheet(
            f'font-family: "Consolas", "Microsoft YaHei UI"; font-size: 26px; font-weight: 700;'
            f" color: {theme.TEXT}; letter-spacing: 1px;"
        )
        self.timer_display.setAlignment(Qt.AlignCenter)
        self.timer_display.setMinimumWidth(130)
        row.addWidget(self.timer_display)

        self.start_btn = make_button("开始", "Primary", "play", "#FFFFFF")
        self.pause_btn = make_button("暂停", "Secondary", "pause")
        self.resume_btn = make_button("继续", "Primary", "play", "#FFFFFF")
        self.stop_btn = make_button("结束并保存", "Secondary", "stop")
        self.cancel_btn = make_button("放弃", "Ghost")
        self.start_btn.clicked.connect(self._start_timer)
        self.pause_btn.clicked.connect(self._pause_timer)
        self.resume_btn.clicked.connect(self._resume_timer)
        self.stop_btn.clicked.connect(self._stop_timer)
        self.cancel_btn.clicked.connect(self._cancel_timer)
        for button in (self.start_btn, self.pause_btn, self.resume_btn, self.stop_btn, self.cancel_btn):
            button.setFixedHeight(38)
            row.addWidget(button)
        self.timer_card.body.addLayout(row)

        # 常用活动模板：点一下直接开始计时
        template_row = QHBoxLayout()
        template_row.setSpacing(6)
        template_row.addWidget(make_label("常用活动", "Caption"))
        self.template_box = QHBoxLayout()
        self.template_box.setSpacing(6)
        template_row.addLayout(self.template_box)
        template_row.addStretch(1)
        manage_btn = make_button("管理模板", "TinyGhost")
        manage_btn.clicked.connect(self._manage_templates)
        template_row.addWidget(manage_btn)
        self.timer_card.body.addLayout(template_row)
        self.content.addWidget(self.timer_card)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._update_clock)
        self._timer_running = False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if hasattr(self, "_tick_timer"):
            self._tick_timer.start()
            self._update_clock()

    def hideEvent(self, event) -> None:
        if hasattr(self, "_tick_timer"):
            self._tick_timer.stop()
        super().hideEvent(event)

    # ------------------------------------------------------------ 计时器
    def _start_timer(self) -> None:
        try:
            self.services.time.start_timer(
                self.timer_title.text(), self.timer_category.currentData()
            )
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        except Exception as exc:
            self.context.toast(f"计时开始失败：{exc}", "error")
            return
        self.context.notify("计时开始")
        self.refresh()

    def _pause_timer(self) -> None:
        try:
            self.services.time.pause_timer()
        except Exception as exc:
            self.context.toast(f"暂停失败：{exc}", "error")
            return
        self.context.notify("计时已暂停")
        self.refresh()

    def _resume_timer(self) -> None:
        try:
            self.services.time.resume_timer()
        except Exception as exc:
            self.context.toast(f"继续计时失败：{exc}", "error")
            return
        self.context.notify("继续计时")
        self.refresh()

    def _stop_timer(self) -> None:
        try:
            created, trimmed, split = self.services.time.stop_timer()
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        except Exception as exc:
            self.context.toast(f"结束计时失败：{exc}", "error")
            return
        if not created:
            self.context.notify("没有可保存的时间段（可能与已有记录完全重叠）", "error")
        else:
            message = "已结束计时并保存"
            if trimmed:
                message = f"已保存 {len(created)} 段记录，自动避开了 {trimmed} 分钟的已有记录"
            if split:
                message += f"；计时超过 24 小时，已按天拆分为 {len(created)} 条记录，时长完整保留"
            self.context.notify(message)
        self.refresh()

    def _cancel_timer(self) -> None:
        if ConfirmDialog.ask(self, "放弃本次计时", "计时时长将不会保存，此操作不可撤销。", "放弃计时"):
            try:
                self.services.time.cancel_timer()
            except Exception as exc:
                self.context.toast(f"放弃计时失败：{exc}", "error")
                return
            self.context.notify("已放弃本次计时")
            self.refresh()

    def _update_clock(self) -> None:
        if not getattr(self, "_timer_running", False):
            return
        try:
            state = self.services.time.timer_state()
        except Exception:
            self._tick_timer.stop()
            return
        limit = self.services.time.MAX_TIMER_SECONDS
        if state.running:
            self.timer_display.setText(_clock(min(state.elapsed_seconds(), limit)))

    def _refresh_timer(self) -> None:
        state = self.services.time.timer_state()
        active = bool(state.title)
        if active or not self.timer_title.hasFocus():
            self.timer_title.setText(state.title)
        if active or not self.timer_category.hasFocus():
            select_combo_data(self.timer_category, state.category_id)
        self.timer_title.setReadOnly(active)
        self.timer_category.setEnabled(not active)
        limit = self.services.time.MAX_TIMER_SECONDS
        elapsed = state.elapsed_seconds()
        self._timer_running = bool(active and state.running)
        self.timer_display.setText(_clock(min(elapsed, limit)))
        if state.schedule_id:
            schedule = self.services.schedule_repo.get(state.schedule_id)
            self.timer_link.setText(
                f"· 关联日程「{schedule.title}」" if schedule else "· 关联日程已删除"
            )
        else:
            self.timer_link.setText("")

        self.start_btn.setVisible(not active)
        self.pause_btn.setVisible(active and state.running)
        self.resume_btn.setVisible(active and not state.running)
        self.stop_btn.setVisible(active)
        self.cancel_btn.setVisible(active)
        if not active:
            self.timer_status.setText("")
        elif elapsed > limit:
            self.timer_status.setText("已超过 24 小时，结束时按 24 小时保存")
            self.timer_status.setStyleSheet(f"color: {theme.DANGER_TEXT}; font-size: 12px;")
        elif state.running:
            self.timer_status.setText("● 计时中")
            self.timer_status.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px; font-weight: 600;")
        else:
            self.timer_status.setText("已暂停")
            self.timer_status.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")

    # ------------------------------------------------------------ 页面交互
    def set_date(self, day: date) -> None:
        """供跨页跳转使用：只改状态，由 navigate/on_show 统一刷新。"""
        self.current_date = day
        self.context.set_date(day)
        self.date_nav.set_date(day)

    def _on_date_changed(self, value: date) -> None:
        self.current_date = value
        self.context.set_date(value)
        self.refresh()

    def _add_entry(self) -> None:
        dialog = TimeEntryDialog(self.services, self, initial_date=self.current_date)
        if dialog.exec_():
            self.context.notify("已保存时间记录")
            self.refresh()

    def _edit_entry(self, entry: TimeEntry) -> None:
        dialog = TimeEntryDialog(self.services, self, entry=entry)
        if dialog.exec_():
            self.context.notify("时间记录已更新")
            self.refresh()

    def _delete_entry(self, entry: TimeEntry) -> None:
        if ConfirmDialog.ask(
            self,
            "删除这条时间记录？",
            f"{entry.start_at[11:]} – {entry.end_at[11:]} · {entry.title}\n删除后会先进入回收站，可以撤销。",
            "删除",
        ):
            trash_id = self.services.time.delete_entry(entry.id)
            self.context.notify_deleted("时间记录已删除", trash_id)
            self.refresh()

    def _link_entry(self, entry: TimeEntry) -> None:
        dialog = LinkScheduleDialog(self.services, entry, self)
        if dialog.exec_():
            self.context.notify("日程关联已更新")
            self.refresh()

    # ------------------------------------------------------------ 刷新
    def _reload_categories(self) -> None:
        """设置页增删分类后，计时器的下拉框要同步刷新。"""
        current = self.timer_category.currentData()
        fill_category_combo(
            self.timer_category, self.services.categories.list("time"), "未分类"
        )
        index = self.timer_category.findData(current)
        self.timer_category.setCurrentIndex(index if index >= 0 else 0)

    # ------------------------------------------------------------ 模板
    def _refresh_templates(self) -> None:
        if not hasattr(self, "template_box"):
            return
        clear_layout(self.template_box)
        templates = self.services.templates.list()[:5]
        if not templates:
            empty = make_button("新建常用活动，一键开始计时", "LinkAction", "plus", theme.PRIMARY_700)
            empty.clicked.connect(self._manage_templates)
            self.template_box.addWidget(empty)
            return
        for template in templates:
            button = QPushButton(template.name)
            button.setObjectName("TemplateChip")
            button.setCursor(Qt.PointingHandCursor)
            button.setIcon(icons.make_icon("play", template.category_color, 12))
            button.setToolTip(
                f"{template.category_name} · 记录为「{template.title}」"
                + (f"\n{template.note}" if template.note else "")
            )
            button.clicked.connect(lambda _checked=False, t=template: self._run_template(t))
            self.template_box.addWidget(button)

    def _run_template(self, template) -> None:
        try:
            self.services.templates.start(template, self.services.time)
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        self.context.notify(f"已开始「{template.title}」计时")
        self.refresh()

    def _manage_templates(self) -> None:
        TemplateManagerDialog(self.services, self).exec_()
        self.refresh()

    def refresh(self) -> None:
        day = self.current_date
        self._reload_categories()
        self._refresh_templates()
        summary = self.services.time.day_summary(day)
        self._refresh_timer()
        self.header.subtitle_label.setText(
            f"{day.year} 年 {day.month} 月 {day.day} 日 · 已记录 "
            f"{format_minutes(summary.total_minutes)}"
        )

        self.total_card.set_value(format_minutes(summary.total_minutes))
        self.total_card.set_sub(f"共 {len(summary.entries)} 条记录")
        self.total_card.set_delta(f"{len(summary.by_category)} 个分类", "muted")

        self.free_card.set_value(
            format_minutes(summary.unrecorded_minutes) if summary.unrecorded_minutes else "0 分钟"
        )
        if day > today():
            self.free_card.set_sub("未来日期")
        elif summary.total_minutes > summary.elapsed_minutes:
            self.free_card.set_sub("记录中包含未来时段")
        else:
            self.free_card.set_sub(f"已过去 {format_minutes(summary.elapsed_minutes)}")
        self.free_card.set_delta(
            f"{(summary.unrecorded_minutes / 1440 * 100):.0f}% 空闲", "muted"
        )

        if summary.by_category:
            top_name, top_minutes, _ = summary.by_category[0]
            self.top_card.set_value(top_name)
            self.top_card.set_sub(format_minutes(top_minutes))
            self.top_card.set_delta(
                f"{top_minutes / summary.total_minutes * 100:.0f}%", "primary"
            )
        else:
            self.top_card.set_value("—")
            self.top_card.set_sub("暂无记录")
            self.top_card.set_delta("", "muted")

        self.count_card.set_value(str(len(summary.entries)))
        self.count_card.set_sub("在下方「时间明细」中编辑")
        multi = sum(1 for entry in summary.entries if entry.start_at[:10] != entry.end_at[:10])
        self.count_card.set_delta(f"{multi} 条跨天" if multi else "", "muted")

        self._refresh_distribution(summary)
        self._refresh_entries(summary)

    def _refresh_distribution(self, summary) -> None:
        self.donut.set_data(
            [(name, minutes, color) for name, minutes, color in summary.by_category],
            center_title=format_minutes(summary.total_minutes, compact=True)
            if summary.total_minutes
            else "0m",
            center_sub="已记录",
        )
        clear_layout(self.legend_box)
        if not summary.by_category:
            self.legend_box.addWidget(
                make_label("这一天还没有时间记录。\n点击右上角「新增记录」或使用计时器开始。", "Muted", wrap=True)
            )
            self.legend_box.addStretch(1)
        else:
            for name, minutes, color in summary.by_category:
                row = QWidget()
                layout = QHBoxLayout(row)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(8)
                layout.addWidget(Dot(color, 9))
                layout.addWidget(make_label(name, "Secondary", weight=500))
                layout.addStretch(1)
                layout.addWidget(make_label(format_minutes(minutes), "Muted"))
                percent = minutes / summary.total_minutes * 100
                badge = make_label(f"{percent:.0f}%", size=12, weight=600, color=theme.TEXT)
                badge.setFixedWidth(40)
                badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                layout.addWidget(badge)
                self.legend_box.addWidget(row)
            self.legend_box.addStretch(1)

        segments = [
            (seg.start_minute, seg.end_minute, seg.entry.category_color, f"{seg.entry.title} · {format_minutes(seg.minutes)}")
            for seg in summary.timeline
        ]
        self.timeline.set_segments(segments, is_today=self.current_date == today())

        planned = []
        for occurrence in self.services.schedule.day_occurrences(self.current_date):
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
            start_minute = start_clock.hour * 60 + start_clock.minute
            end_minute = end_clock.hour * 60 + end_clock.minute
            planned.append(
                (
                    start_minute,
                    end_minute,
                    schedule.category_color,
                    f"计划：{schedule.title} · {schedule.time_text}",
                )
            )
        self.timeline.set_planned(planned)

        # 近 7 天是「选中日期往前 6 天」的滚动窗口，标签必须按每天的真实星期生成，
        # 不能写死周一~周日，否则日期与星期会整体错位。
        week_start = self.current_date - timedelta(days=6)
        _, _, daily = self.services.time.range_summary(week_start, self.current_date)
        days = [week_start + timedelta(days=index) for index in range(7)]
        self.week_title.setText(
            f"近 7 天记录 · {week_start.month}/{week_start.day} – "
            f"{self.current_date.month}/{self.current_date.day}"
        )
        self.week_chart.set_data(
            [
                (config.WEEKDAY_NAMES[day.weekday()], daily.get(ds(day), 0))
                for day in days
            ],
            labels=[
                f"{ds(day)} {config.WEEKDAY_NAMES[day.weekday()]}" for day in days
            ],
            color=theme.PRIMARY,
        )
        if summary.total_minutes:
            self.timeline_caption.setText(
                "上方细条是日程计划，下方色块是实际记录，红色竖线为当前时刻；两者错开的位置就是偏差。"
            )
        else:
            self.timeline_caption.setText(
                "上方细条是日程计划，下方色块是实际记录；还没有实际记录时会只显示计划。"
            )

    def _refresh_entries(self, summary) -> None:
        clear_layout(self.entries_box)
        self.entry_count.setText(f"{len(summary.entries)} 条")
        if not summary.entries:
            self.entries_box.addWidget(
                EmptyState(
                    "这一天还没有记录", "记录之后，分类统计和时间轴会同步更新", "clock",
                    action_text="记录时间", on_action=self._add_entry,
                )
            )
            return
        for index, entry in enumerate(summary.entries):
            if index:
                self.entries_box.addWidget(divider())
            self.entries_box.addWidget(self._entry_row(entry))

    def _entry_row(self, entry: TimeEntry) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(6, 10, 6, 10)
        layout.setSpacing(12)

        start = entry.start_at[11:]
        end = entry.end_at[11:]
        cross = entry.start_at[:10] != entry.end_at[:10]
        time_label = make_label(f"{start} – {end}", "Secondary", weight=500)
        time_label.setFixedWidth(118)
        layout.addWidget(time_label)

        bar = QFrame()
        bar.setFixedSize(4, 30)
        bar.setStyleSheet(f"background: {entry.category_color}; border-radius: 2px;")
        layout.addWidget(bar)

        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(make_label(entry.title, "Secondary", weight=600))
        if cross:
            title_row.addWidget(make_label("跨天", "Muted"))
        if entry.schedule_id:
            title_row.addWidget(make_label("· 已关联日程", "Muted"))
        title_row.addStretch(1)
        text_box.addLayout(title_row)
        if entry.note:
            text_box.addWidget(make_label(entry.note, "Muted", wrap=False))
        layout.addLayout(text_box, 1)

        pill = QLabel(entry.category_name)
        pill.setTextFormat(Qt.PlainText)
        pill.setStyleSheet(
            f"background: {rgba(entry.category_color, 0.12)}; color: {entry.category_color};"
            "border-radius: 8px; padding: 3px 9px; font-size: 11px; font-weight: 600;"
        )
        layout.addWidget(pill)

        minutes = make_label(format_minutes(entry.minutes), "Secondary", weight=600)
        minutes.setFixedWidth(88)
        minutes.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(minutes)

        edit_btn = make_icon_button("edit", "编辑")
        edit_btn.clicked.connect(lambda: self._edit_entry(entry))
        link_btn = make_icon_button("calendar", "关联到日程")
        link_btn.clicked.connect(lambda: self._link_entry(entry))
        delete_btn = make_icon_button("trash", "删除")
        delete_btn.clicked.connect(lambda: self._delete_entry(entry))
        layout.addWidget(link_btn)
        layout.addWidget(edit_btn)
        layout.addWidget(delete_btn)
        return row
