"""时间记录页：计时器、当日分布、24 小时时间轴与明细管理。"""
from __future__ import annotations

from ...i18n import cat_label, tr, weekday_name

from datetime import date, datetime, time as dt_time, timedelta

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QComboBox,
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
from ..time_range import TimeRangeBar, clock_text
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
            tr("时间记录"),
            tr("了解每天的时间去向。未记录的时间会单独提示，不会被当作已利用时间。"),
        )
        self.date_nav = DateNav(self.current_date)
        self.date_nav.changed.connect(self._on_date_changed)
        self.header.actions.addWidget(self.date_nav)
        add_btn = make_button(tr("新增记录"), "Primary", "plus", "#FFFFFF")
        add_btn.clicked.connect(self._add_entry)
        self.header.actions.addWidget(add_btn)
        self.content.addWidget(self.header)

        self._build_timer()
        self._build_quick_add()

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.total_card = StatCard(tr("已记录"), "clock", theme.PRIMARY)
        self.free_card = StatCard(tr("未记录"), "sun", "#F5A623")
        self.top_card = StatCard(tr("主要投入"), "target", "#2FA8A0")
        self.count_card = StatCard(tr("记录条数"), "book", "#7C5CFC")
        for card in (self.total_card, self.free_card, self.top_card, self.count_card):
            stats.addWidget(card, 1)
        self.content.addLayout(stats)

        # 分布卡片
        self.dist_card = Card()
        self.dist_card.body.addWidget(SectionHeader(tr("今日分布"), tr("按类别汇总，跨天记录会按自然日拆分")))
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
        self.week_title = make_label(tr("近 7 天记录"), "Caption")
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
        entry_head = SectionHeader(tr("时间明细"), "")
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
        head.addWidget(make_label(tr("计时器"), "H2"))
        self.timer_status = make_label("", "Muted")
        head.addWidget(self.timer_status)
        self.timer_link = make_label("", "Muted")
        head.addWidget(self.timer_link)
        head.addStretch(1)
        head.addWidget(make_label(tr("支持暂停、继续；关闭软件时会自动暂停并保留计时状态"), "Muted"))
        self.timer_card.body.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.timer_title = QLineEdit()
        self.timer_title.setPlaceholderText(tr("正在做什么？例如：写论文"))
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

        self.start_btn = make_button(tr("开始"), "Primary", "play", "#FFFFFF")
        self.pause_btn = make_button(tr("暂停"), "Secondary", "pause")
        self.resume_btn = make_button(tr("继续"), "Primary", "play", "#FFFFFF")
        self.stop_btn = make_button(tr("结束并保存"), "Secondary", "stop")
        self.cancel_btn = make_button(tr("放弃"), "Ghost")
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
        template_row.addWidget(make_label(tr("常用活动"), "Caption"))
        self.template_box = QHBoxLayout()
        self.template_box.setSpacing(6)
        template_row.addLayout(self.template_box)
        template_row.addStretch(1)
        manage_btn = make_button(tr("管理模板"), "TinyGhost")
        manage_btn.clicked.connect(self._manage_templates)
        template_row.addWidget(manage_btn)
        self.timer_card.body.addLayout(template_row)
        self.content.addWidget(self.timer_card)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._update_clock)
        self._timer_running = False

    def _build_quick_add(self) -> None:
        """拖选时间段 + 选事件的快速录入（Toggl 日历视图的补记方式）。"""
        self.quick_card = Card()
        head = SectionHeader(tr("快速记录"), tr("在时间条上拖出起止时间，再选一个事件即可添加"))
        self.quick_date_label = make_label("", "Muted")
        head.actions.addWidget(self.quick_date_label)
        self.quick_card.body.addWidget(head)
        self.quick_card.body.addWidget(
            make_label(
                tr("空白处按住拖动创建时间段；拖两端拉伸、拖中间平移；方向键每次微调 15 分钟，Shift + 方向键调整结束时间"),
                "Muted",
                wrap=True,
            )
        )

        self.range_bar = TimeRangeBar()
        self.range_bar.rangeChanged.connect(self._update_quick_status)
        self.range_bar.userChanged.connect(self._on_range_touched)
        self.quick_card.body.addWidget(self.range_bar)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.quick_event = ComboBox()
        self.quick_event.setEditable(True)
        self.quick_event.setInsertPolicy(QComboBox.NoInsert)
        self.quick_event.lineEdit().setPlaceholderText(tr("选择事件，或直接输入新的活动名称"))
        self.quick_event.setMinimumHeight(36)
        self.quick_event.currentIndexChanged.connect(self._on_event_changed)
        self.quick_event.editTextChanged.connect(self._update_quick_status)
        row.addWidget(self.quick_event, 3)

        self.quick_category = ComboBox()
        self.quick_category.setMinimumHeight(36)
        self.quick_category.setFixedWidth(140)
        row.addWidget(self.quick_category)

        self.quick_add_btn = make_button(tr("添加记录"), "Primary", "plus", "#FFFFFF")
        self.quick_add_btn.setFixedHeight(36)
        self.quick_add_btn.clicked.connect(self._add_from_range)
        row.addWidget(self.quick_add_btn)
        self.quick_card.body.addLayout(row)

        self.quick_status = make_label("", "Muted")
        self.quick_card.body.addWidget(self.quick_status)
        self.content.addWidget(self.quick_card)

        self._range_touched = False
        # 事件的标题/分类/日程信息放在 Python 列表里，下拉项只存整数索引。
        # 不把 dict 塞进 QVariant：PyInstaller 打包版在退出析构 model 时，
        # 释放这些 Python 对象会触发 access violation（源码运行不复现）。
        self._event_payloads: list[dict] = []
        self._reload_categories()
        self._reload_events()

    # ------------------------------------------------------------ 拖选快速记录
    def _event_choices(self) -> list[tuple[str, list[tuple[str, dict]]]]:
        """事件来源：今日日程、常用活动、最近记录；都不需要新增数据表。"""
        day = self.current_date
        schedules: list[tuple[str, dict]] = []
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
            start_minute = start_clock.hour * 60 + start_clock.minute
            end_minute = end_clock.hour * 60 + end_clock.minute
            if end_minute <= start_minute:
                end_minute += 1440
            schedules.append(
                (
                    f"{schedule.time_text}  {schedule.title}",
                    {
                        "title": schedule.title,
                        "category_id": schedule.category_id,
                        "note": schedule.note,
                        "schedule_id": schedule.id,
                        "occurrence_date": occurrence.date,
                        "start": start_minute,
                        "end": min(1440, end_minute),
                    },
                )
            )

        templates = [
            (
                template.name,
                {
                    "title": template.title,
                    "category_id": template.category_id,
                    "note": template.note,
                    "template_id": template.id,
                },
            )
            for template in self.services.templates.list()[:8]
        ]

        recent: list[tuple[str, dict]] = []
        seen: set[tuple[str, int | None]] = set()
        for entry in self.services.time_repo.list_recent(60):
            key = (entry.title, entry.category_id)
            if key in seen:
                continue
            seen.add(key)
            recent.append(
                (
                    entry.title,
                    {"title": entry.title, "category_id": entry.category_id, "note": entry.note},
                )
            )
            if len(recent) >= 8:
                break

        return [(tr("今日日程"), schedules), (tr("常用活动"), templates), (tr("最近记录"), recent)]

    def _reload_events(self) -> None:
        combo = self.quick_event
        previous = combo.currentText()
        combo.blockSignals(True)
        combo.clear()
        self._event_payloads = []
        for group_name, items in self._event_choices():
            if not items:
                continue
            combo.addItem(f"── {group_name} ──")
            model = combo.model()
            header = model.item(combo.count() - 1) if hasattr(model, "item") else None
            if header is not None:
                header.setEnabled(False)
            for label, data in items:
                self._event_payloads.append(data)
                combo.addItem(label, len(self._event_payloads) - 1)
        index = combo.findText(previous)
        if index >= 0:
            combo.setCurrentIndex(index)
        else:
            combo.setEditText(previous)
        combo.blockSignals(False)
        self._update_quick_status()

    def _event_payload(self) -> dict | None:
        data = self.quick_event.currentData()
        if not isinstance(data, int) or not 0 <= data < len(self._event_payloads):
            return None
        return self._event_payloads[data]

    def _on_event_changed(self, _index=None) -> None:
        data = self._event_payload()
        if not isinstance(data, dict):
            return
        select_combo_data(self.quick_category, data.get("category_id"))
        if data.get("schedule_id") and not self._range_touched:
            # 选日程事件时自动带入它的计划时间；用户已经拖过选区就不覆盖。
            self.range_bar.set_range(data.get("start", 0), data.get("end", 1440))
        self._update_quick_status()

    def _on_range_touched(self, *_args) -> None:
        self._range_touched = True

    def _selected_event(self) -> tuple[str, dict | None]:
        """可编辑下拉里手改过文字时，不再套用原事件的标题与分类。"""
        combo = self.quick_event
        text = combo.currentText().strip()
        data = self._event_payload()
        index = combo.currentIndex()
        if isinstance(data, dict) and index >= 0 and text == combo.itemText(index).strip():
            return str(data.get("title") or text), data
        return text, None

    def _update_quick_status(self, *_args) -> None:
        if not hasattr(self, "quick_status"):
            return
        start, end = self.range_bar.range()
        day = self.current_date
        self.quick_date_label.setText(tr("{0} 月 {1} 日", day.month, day.day))
        base = datetime.combine(day, dt_time(0, 0))
        title, _ = self._selected_event()
        conflicts = (
            self.services.time.check_conflicts(
                base + timedelta(minutes=start), base + timedelta(minutes=end)
            )
            if title
            else []
        )
        self.range_bar.set_conflict(bool(conflicts))
        text = f"{clock_text(start)} – {clock_text(end)} · {format_minutes(end - start)}"
        if conflicts:
            first = conflicts[0]
            self.quick_status.setText(
                tr("{0} · 与「{1} {2}–{3}」重叠，请调整时间段", text, first.title, first.start_at[11:], first.end_at[11:])
            )
            self.quick_status.setStyleSheet(f"color: {theme.DANGER_TEXT}; font-size: 12px;")
            self.quick_add_btn.setEnabled(False)
            return
        if not title:
            self.quick_status.setText(tr("{0} · 请选择或输入活动名称", text))
            self.quick_status.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
            self.quick_add_btn.setEnabled(False)
            return
        self.quick_status.setText(tr("{0} · 将记录到 {1}/{2}/{3}", text, day.year, day.month, day.day))
        self.quick_status.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self.quick_add_btn.setEnabled(True)

    def _add_from_range(self) -> None:
        start, end = self.range_bar.range()
        title, payload = self._selected_event()
        if not title:
            self.context.toast(tr("请先选择或输入活动名称"), "error")
            return
        day = self.current_date
        base = datetime.combine(day, dt_time(0, 0))
        schedule_id = payload.get("schedule_id") if payload else None
        occurrence_date = payload.get("occurrence_date") if schedule_id else None
        try:
            self.services.time.save_entry(
                base + timedelta(minutes=start),
                base + timedelta(minutes=end),
                title,
                self.quick_category.currentData(),
                payload.get("note", "") if payload else "",
                schedule_id=schedule_id,
                occurrence_date=occurrence_date,
            )
            if payload and payload.get("template_id"):
                self.services.templates.touch(payload["template_id"])
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        except Exception as exc:
            self.context.toast(tr("添加失败：{0}", exc), "error")
            return
        self.context.notify(tr("已添加「{0}」{1} – {2}", title, clock_text(start), clock_text(end)))
        # 补记往往是一段接一段：顺移到下一段等长的时间，避免刚保存就显示「与刚添加的记录重叠」。
        span = end - start
        if end + span <= 1440:
            self.range_bar.set_range(end, end + span)
        else:
            self.range_bar.set_range(0, span)
        self._range_touched = False
        self.refresh()

    def _refresh_range_busy(self, summary) -> None:
        self.range_bar.set_busy(
            [
                (
                    seg.start_minute,
                    seg.end_minute,
                    seg.entry.category_color,
                    f"{seg.entry.title} · {format_minutes(seg.minutes)}",
                )
                for seg in summary.timeline
            ]
        )
        now = datetime.now()
        self.range_bar.set_now(
            now.hour * 60 + now.minute if self.current_date == today() else None
        )
        self._update_quick_status()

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
            self.context.toast(tr("计时开始失败：{0}", exc), "error")
            return
        self.context.notify(tr("计时开始"))
        self.refresh()

    def _pause_timer(self) -> None:
        try:
            self.services.time.pause_timer()
        except Exception as exc:
            self.context.toast(tr("暂停失败：{0}", exc), "error")
            return
        self.context.notify(tr("计时已暂停"))
        self.refresh()

    def _resume_timer(self) -> None:
        try:
            self.services.time.resume_timer()
        except Exception as exc:
            self.context.toast(tr("继续计时失败：{0}", exc), "error")
            return
        self.context.notify(tr("继续计时"))
        self.refresh()

    def _stop_timer(self) -> None:
        try:
            created, trimmed, split = self.services.time.stop_timer()
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            return
        except Exception as exc:
            self.context.toast(tr("结束计时失败：{0}", exc), "error")
            return
        if not created:
            self.context.notify(tr("没有可保存的时间段（可能与已有记录完全重叠）"), "error")
        else:
            message = tr("已结束计时并保存")
            if trimmed:
                message = tr("已保存 {0} 段记录，自动避开了 {1} 分钟的已有记录", len(created), trimmed)
            if split:
                message += tr("；计时超过 24 小时，已按天拆分为 {0} 条记录，时长完整保留", len(created))
            self.context.notify(message)
        self.refresh()

    def _cancel_timer(self) -> None:
        if ConfirmDialog.ask(self, tr("放弃本次计时"), tr("计时时长将不会保存，此操作不可撤销。"), tr("放弃计时")):
            try:
                self.services.time.cancel_timer()
            except Exception as exc:
                self.context.toast(tr("放弃计时失败：{0}", exc), "error")
                return
            self.context.notify(tr("已放弃本次计时"))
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
                tr("· 关联日程「{0}」", schedule.title) if schedule else tr("· 关联日程已删除")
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
            self.timer_status.setText(tr("已超过 24 小时，结束时按 24 小时保存"))
            self.timer_status.setStyleSheet(f"color: {theme.DANGER_TEXT}; font-size: 12px;")
        elif state.running:
            self.timer_status.setText(tr("● 计时中"))
            self.timer_status.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px; font-weight: 600;")
        else:
            self.timer_status.setText(tr("已暂停"))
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
        # 换一天后选日程事件，仍允许它自动带入当天的计划时间
        if hasattr(self, "range_bar"):
            self._range_touched = False
        self.refresh()

    def _add_entry(self) -> None:
        dialog = TimeEntryDialog(self.services, self, initial_date=self.current_date)
        if dialog.exec_():
            self.context.notify(tr("已保存时间记录"))
            self.refresh()

    def _edit_entry(self, entry: TimeEntry) -> None:
        dialog = TimeEntryDialog(self.services, self, entry=entry)
        if dialog.exec_():
            self.context.notify(tr("时间记录已更新"))
            self.refresh()

    def _delete_entry(self, entry: TimeEntry) -> None:
        if ConfirmDialog.ask(
            self,
            tr("删除这条时间记录？"),
            tr("{0} – {1} · {2}\n删除后会先进入回收站，可以撤销。", entry.start_at[11:], entry.end_at[11:], entry.title),
            tr("删除"),
        ):
            trash_id = self.services.time.delete_entry(entry.id)
            self.context.notify_deleted(tr("时间记录已删除"), trash_id)
            self.refresh()

    def _link_entry(self, entry: TimeEntry) -> None:
        dialog = LinkScheduleDialog(self.services, entry, self)
        if dialog.exec_():
            self.context.notify(tr("日程关联已更新"))
            self.refresh()

    # ------------------------------------------------------------ 刷新
    def _reload_categories(self) -> None:
        """设置页增删分类后，计时器与快速记录的下拉框要同步刷新。"""
        categories = self.services.categories.list("time")
        current = self.timer_category.currentData()
        fill_category_combo(self.timer_category, categories, tr("未分类"))
        index = self.timer_category.findData(current)
        self.timer_category.setCurrentIndex(index if index >= 0 else 0)
        if not hasattr(self, "quick_category"):
            return
        current_quick = self.quick_category.currentData()
        fill_category_combo(self.quick_category, categories, tr("未分类"))
        index = self.quick_category.findData(current_quick)
        self.quick_category.setCurrentIndex(index if index >= 0 else 0)

    # ------------------------------------------------------------ 模板
    def _refresh_templates(self) -> None:
        if not hasattr(self, "template_box"):
            return
        clear_layout(self.template_box)
        templates = self.services.templates.list()[:5]
        if not templates:
            empty = make_button(tr("新建常用活动，一键开始计时"), "LinkAction", "plus", theme.PRIMARY_700)
            empty.clicked.connect(self._manage_templates)
            self.template_box.addWidget(empty)
            return
        for template in templates:
            button = QPushButton(template.name)
            button.setObjectName("TemplateChip")
            button.setCursor(Qt.PointingHandCursor)
            button.setIcon(icons.make_icon("play", template.category_color, 12))
            button.setToolTip(
                tr("{0} · 记录为「{1}」", cat_label(template.category_name), template.title)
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
        self.context.notify(tr("已开始「{0}」计时", template.title))
        self.refresh()

    def _manage_templates(self) -> None:
        TemplateManagerDialog(self.services, self).exec_()
        self.refresh()

    def refresh(self) -> None:
        day = self.current_date
        self._reload_categories()
        self._reload_events()
        self._refresh_templates()
        summary = self.services.time.day_summary(day)
        self._refresh_timer()
        self.header.subtitle_label.setText(
            tr("{0} 年 {1} 月 {2} 日 · 已记录 {3}", day.year, day.month, day.day, format_minutes(summary.total_minutes))
        )

        self.total_card.set_value(format_minutes(summary.total_minutes))
        self.total_card.set_sub(tr("共 {0} 条记录", len(summary.entries)))
        self.total_card.set_delta(tr("{0} 个分类", len(summary.by_category)), "muted")

        self.free_card.set_value(
            format_minutes(summary.unrecorded_minutes) if summary.unrecorded_minutes else tr("0 分钟")
        )
        if day > today():
            self.free_card.set_sub(tr("未来日期"))
        elif summary.total_minutes > summary.elapsed_minutes:
            self.free_card.set_sub(tr("记录中包含未来时段"))
        else:
            self.free_card.set_sub(tr("已过去 {0}", format_minutes(summary.elapsed_minutes)))
        self.free_card.set_delta(
            tr("{0}% 空闲", summary.unrecorded_minutes / 1440 * 100), "muted"
        )

        if summary.by_category:
            top_name, top_minutes, _ = summary.by_category[0]
            self.top_card.set_value(cat_label(top_name))
            self.top_card.set_sub(format_minutes(top_minutes))
            self.top_card.set_delta(
                f"{top_minutes / summary.total_minutes * 100:.0f}%", "primary"
            )
        else:
            self.top_card.set_value("—")
            self.top_card.set_sub(tr("暂无记录"))
            self.top_card.set_delta("", "muted")

        self.count_card.set_value(str(len(summary.entries)))
        self.count_card.set_sub(tr("在下方「时间明细」中编辑"))
        multi = sum(1 for entry in summary.entries if entry.start_at[:10] != entry.end_at[:10])
        self.count_card.set_delta(tr("{0} 条跨天", multi) if multi else "", "muted")

        self._refresh_distribution(summary)
        self._refresh_range_busy(summary)
        self._refresh_entries(summary)

    def _refresh_distribution(self, summary) -> None:
        self.donut.set_data(
            [(name, minutes, color) for name, minutes, color in summary.by_category],
            center_title=format_minutes(summary.total_minutes, compact=True)
            if summary.total_minutes
            else "0m",
            center_sub=tr("已记录"),
        )
        clear_layout(self.legend_box)
        if not summary.by_category:
            self.legend_box.addWidget(
                make_label(tr("这一天还没有时间记录。\n点击右上角「新增记录」或使用计时器开始。"), "Muted", wrap=True)
            )
            self.legend_box.addStretch(1)
        else:
            for name, minutes, color in summary.by_category:
                row = QWidget()
                layout = QHBoxLayout(row)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(8)
                layout.addWidget(Dot(color, 9))
                layout.addWidget(make_label(cat_label(name), "Secondary", weight=500))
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
                    tr("计划：{0} · {1}", schedule.title, schedule.time_text),
                )
            )
        self.timeline.set_planned(planned)

        # 近 7 天是「选中日期往前 6 天」的滚动窗口，标签必须按每天的真实星期生成，
        # 不能写死周一~周日，否则日期与星期会整体错位。
        week_start = self.current_date - timedelta(days=6)
        _, _, daily = self.services.time.range_summary(week_start, self.current_date)
        days = [week_start + timedelta(days=index) for index in range(7)]
        self.week_title.setText(
            tr("近 7 天记录 · {0}/{1} – {2}/{3}", week_start.month, week_start.day, self.current_date.month, self.current_date.day)
        )
        self.week_chart.set_data(
            [
                (weekday_name(day.weekday()), daily.get(ds(day), 0))
                for day in days
            ],
            labels=[
                f"{ds(day)} {weekday_name(day.weekday())}" for day in days
            ],
            color=theme.PRIMARY,
        )
        if summary.total_minutes:
            self.timeline_caption.setText(
                tr("上方细条是日程计划，下方色块是实际记录，红色竖线为当前时刻；两者错开的位置就是偏差。")
            )
        else:
            self.timeline_caption.setText(
                tr("上方细条是日程计划，下方色块是实际记录；还没有实际记录时会只显示计划。")
            )

    def _refresh_entries(self, summary) -> None:
        clear_layout(self.entries_box)
        self.entry_count.setText(tr("{0} 条", len(summary.entries)))
        if not summary.entries:
            self.entries_box.addWidget(
                EmptyState(
                    tr("这一天还没有记录"), tr("记录之后，分类统计和时间轴会同步更新"), "clock",
                    action_text=tr("记录时间"), on_action=self._add_entry,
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
            title_row.addWidget(make_label(tr("跨天"), "Muted"))
        if entry.schedule_id:
            title_row.addWidget(make_label(tr("· 已关联日程"), "Muted"))
        title_row.addStretch(1)
        text_box.addLayout(title_row)
        if entry.note:
            text_box.addWidget(make_label(entry.note, "Muted", wrap=False))
        layout.addLayout(text_box, 1)

        pill = QLabel(cat_label(entry.category_name))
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

        edit_btn = make_icon_button("edit", tr("编辑"))
        edit_btn.clicked.connect(lambda: self._edit_entry(entry))
        link_btn = make_icon_button("calendar", tr("关联到日程"))
        link_btn.clicked.connect(lambda: self._link_entry(entry))
        delete_btn = make_icon_button("trash", tr("删除"))
        delete_btn.clicked.connect(lambda: self._delete_entry(entry))
        layout.addWidget(link_btn)
        layout.addWidget(edit_btn)
        layout.addWidget(delete_btn)
        return row
