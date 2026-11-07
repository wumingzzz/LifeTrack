"""时间记录编辑弹窗。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt5.QtCore import QDate, QTime
from PyQt5.QtWidgets import QComboBox, QDateEdit, QHBoxLayout, QLineEdit, QTextEdit, QTimeEdit, QVBoxLayout, QWidget

from ...models import TimeEntry
from ..components import FormDialog, fill_category_combo, make_label, select_combo_data


class TimeEntryDialog(FormDialog):
    def __init__(self, services, parent=None, entry: TimeEntry | None = None, initial_date: date | None = None):
        super().__init__(
            "编辑时间记录" if entry else "新增时间记录",
            "记录一段时间内做了什么。结束时间早于开始时间时，会自动按次日计算（支持跨午夜）。",
            parent,
            width=560,
        )
        self.services = services
        self.entry = entry

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy 年 M 月 d 日")
        self.start_edit = QTimeEdit()
        self.start_edit.setDisplayFormat("HH:mm")
        self.start_edit.setFixedWidth(96)
        self.end_edit = QTimeEdit()
        self.end_edit.setDisplayFormat("HH:mm")
        self.end_edit.setFixedWidth(96)

        time_row = QWidget()
        row = QHBoxLayout(time_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        for label_text, widget in (
            ("日期", self.date_edit),
            ("开始", self.start_edit),
            ("结束", self.end_edit),
        ):
            box = QVBoxLayout()
            box.setSpacing(4)
            box.addWidget(make_label(label_text, "Muted"))
            box.addWidget(widget)
            row.addLayout(box, 2 if label_text == "日期" else 1)
        self.add_field("时间", time_row)
        self.cross_hint = make_label("", "Muted")
        self.form.addWidget(self.cross_hint)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("例如：写论文、英语阅读、跑步")
        self.add_field("活动名称", self.title_edit)

        self.category_combo = QComboBox()
        fill_category_combo(self.category_combo, services.categories.list("time"), "未分类")
        self.add_field("分类", self.category_combo)

        self.note_edit = QTextEdit()
        self.note_edit.setFixedHeight(72)
        self.note_edit.setPlaceholderText("可选：补充说明")
        self.add_field("备注", self.note_edit)

        self.start_edit.timeChanged.connect(self._update_hint)
        self.end_edit.timeChanged.connect(self._update_hint)

        if entry:
            start = entry.start_dt
            end = entry.end_dt
            self.date_edit.setDate(QDate(start.year, start.month, start.day))
            self.start_edit.setTime(QTime(start.hour, start.minute))
            self.end_edit.setTime(QTime(end.hour, end.minute))
            self.title_edit.setText(entry.title)
            select_combo_data(self.category_combo, entry.category_id)
            self.note_edit.setPlainText(entry.note)
        else:
            now = datetime.now()
            initial_date = initial_date or now.date()
            self.date_edit.setDate(QDate(initial_date.year, initial_date.month, initial_date.day))
            rounded = now.replace(minute=0, second=0, microsecond=0)
            self.start_edit.setTime(QTime(rounded.hour, rounded.minute))
            end = rounded + timedelta(hours=1)
            self.end_edit.setTime(QTime(end.hour, end.minute))
            self.title_edit.setFocus()
        self._update_hint()

    def _update_hint(self) -> None:
        start = self.start_edit.time().toPyTime()
        end = self.end_edit.time().toPyTime()
        if end <= start:
            self.cross_hint.setText("结束时间早于开始时间：将记录为次日结束（跨天）。")
        else:
            minutes = (datetime.combine(date.today(), end) - datetime.combine(date.today(), start)).seconds // 60
            self.cross_hint.setText(f"时长约 {minutes} 分钟。")

    def perform_save(self) -> None:
        day = self.date_edit.date().toPyDate()
        start_time = self.start_edit.time().toPyTime()
        end_time = self.end_edit.time().toPyTime()
        start = datetime.combine(day, start_time)
        end = datetime.combine(day, end_time)
        if end <= start:
            end += timedelta(days=1)
        self.services.time.save_entry(
            start,
            end,
            self.title_edit.text(),
            self.category_combo.currentData(),
            self.note_edit.toPlainText(),
            entry_id=self.entry.id if self.entry else None,
        )
