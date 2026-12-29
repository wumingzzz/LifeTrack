"""日程编辑弹窗：全天、重复规则与状态。"""
from __future__ import annotations

from datetime import date, datetime

from PyQt5.QtCore import QDate, QTime
from PyQt5.QtWidgets import QHBoxLayout, QLineEdit, QTimeEdit, QVBoxLayout, QWidget

from ...models import Schedule
from ..components import CheckBox, ComboBox, DateEdit, FormDialog, fill_category_combo, make_label, select_combo_data
from ...i18n import tr

RECURRENCE_OPTIONS = [("不重复", "none"), ("每天", "daily"), ("每周", "weekly"), ("每月", "monthly")]
STATUS_OPTIONS = [("待完成", "pending"), ("已完成", "done"), ("已取消", "cancelled")]


class ScheduleDialog(FormDialog):
    def __init__(self, services, parent=None, schedule: Schedule | None = None, initial_date: date | None = None):
        super().__init__(
            tr("编辑日程") if schedule else tr("新建日程"),
            tr("重复日程会按规则出现在日历中；标记完成不会删除原始安排。"),
            parent,
            width=540,
        )
        self.services = services
        self.schedule = schedule

        self.date_edit = DateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(tr("yyyy 年 M 月 d 日"))
        self.add_field(tr("日期"), self.date_edit)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(tr("例如：组会、体检、和朋友吃饭"))
        self.add_field(tr("日程名称"), self.title_edit)

        self.all_day_check = CheckBox(tr("全天事件"))
        self.form.addWidget(self.all_day_check)

        self.start_edit = QTimeEdit()
        self.start_edit.setDisplayFormat("HH:mm")
        self.end_edit = QTimeEdit()
        self.end_edit.setDisplayFormat("HH:mm")
        time_row = QWidget()
        row = QHBoxLayout(time_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        for label_text, widget in ((tr("开始时间"), self.start_edit), (tr("结束时间"), self.end_edit)):
            box = QVBoxLayout()
            box.setSpacing(4)
            box.addWidget(make_label(label_text, "Muted"))
            box.addWidget(widget)
            row.addLayout(box, 1)
        self.time_row = time_row
        self.form.addWidget(time_row)

        self.category_combo = ComboBox()
        fill_category_combo(self.category_combo, services.categories.list("time"), tr("无分类"))
        self.add_field(tr("类别"), self.category_combo)

        self.recurrence_combo = ComboBox()
        for text, value in RECURRENCE_OPTIONS:
            self.recurrence_combo.addItem(text, value)
        self.recurrence_end = DateEdit()
        self.recurrence_end.setCalendarPopup(True)
        self.recurrence_end.setDisplayFormat(tr("yyyy 年 M 月 d 日"))
        self.recurrence_end.setEnabled(False)
        recurrence_hint = make_label(tr("设置重复后，可指定结束日期；不设置则长期重复。"), "Muted", wrap=True)
        self.recurrence_box = QWidget()
        box = QVBoxLayout(self.recurrence_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(self.recurrence_combo)
        box.addWidget(self.recurrence_end)
        box.addWidget(recurrence_hint)
        self.add_field(tr("重复"), self.recurrence_box)

        self.status_combo = ComboBox()
        for text, value in STATUS_OPTIONS:
            self.status_combo.addItem(text, value)
        self.status_box = self.add_field(tr("状态"), self.status_combo)
        if not schedule:
            self.status_box.setVisible(False)

        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText(tr("可选：地点、参与人、备注"))
        self.add_field(tr("备注"), self.note_edit)

        self.all_day_check.toggled.connect(self._toggle_all_day)
        self.recurrence_combo.currentIndexChanged.connect(self._toggle_recurrence)

        if schedule:
            base = date.fromisoformat(schedule.date)
            self.date_edit.setDate(QDate(base.year, base.month, base.day))
            self.title_edit.setText(schedule.title)
            self.all_day_check.setChecked(schedule.is_all_day)
            start = schedule.start_time or "09:00"
            end = schedule.end_time or "10:00"
            self.start_edit.setTime(QTime.fromString(start, "HH:mm"))
            self.end_edit.setTime(QTime.fromString(end, "HH:mm"))
            select_combo_data(self.category_combo, schedule.category_id)
            index = self.recurrence_combo.findData(schedule.recurrence)
            self.recurrence_combo.setCurrentIndex(max(0, index))
            if schedule.recurrence_end:
                end_date = date.fromisoformat(schedule.recurrence_end)
                self.recurrence_end.setDate(QDate(end_date.year, end_date.month, end_date.day))
            else:
                self.recurrence_end.setDate(QDate(base.year + 1, base.month, base.day))
            status_index = self.status_combo.findData(schedule.status)
            self.status_combo.setCurrentIndex(max(0, status_index))
            self.note_edit.setText(schedule.note)
        else:
            initial_date = initial_date or date.today()
            self.date_edit.setDate(QDate(initial_date.year, initial_date.month, initial_date.day))
            self.recurrence_end.setDate(QDate(initial_date.year, initial_date.month, initial_date.day).addDays(30))
            now = datetime.now()
            next_hour = min(23, now.hour + 1)
            self.start_edit.setTime(QTime(next_hour, 0))
            self.end_edit.setTime(QTime(min(23, next_hour + 1), 0))
            self.title_edit.setFocus()

        self._toggle_all_day(self.all_day_check.isChecked())
        self._toggle_recurrence(self.recurrence_combo.currentIndex())

    def _toggle_all_day(self, checked: bool) -> None:
        self.time_row.setVisible(not checked)

    def _toggle_recurrence(self, _index: int) -> None:
        enabled = self.recurrence_combo.currentData() != "none"
        self.recurrence_end.setVisible(enabled)

    def perform_save(self) -> None:
        all_day = self.all_day_check.isChecked()
        start_text = None if all_day else self.start_edit.time().toString("HH:mm")
        end_text = None if all_day else self.end_edit.time().toString("HH:mm")
        recurrence = self.recurrence_combo.currentData()
        recurrence_end = self.recurrence_end.date().toPyDate() if recurrence != "none" else None
        self.services.schedule.save(
            self.date_edit.date().toPyDate(),
            self.title_edit.text(),
            start_text,
            end_text,
            self.category_combo.currentData(),
            self.note_edit.text(),
            recurrence,
            recurrence_end,
            schedule_id=self.schedule.id if self.schedule else None,
            status=self.status_combo.currentData() if self.schedule else "pending",
        )
