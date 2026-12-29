"""把已有时间记录关联到某一天的日程（支持重复日程的具体发生日）。"""
from __future__ import annotations

from PyQt5.QtCore import QDate
from ..components import ComboBox, DateEdit, FormDialog, make_label
from ...i18n import tr


class LinkScheduleDialog(FormDialog):
    def __init__(self, services, entry, parent=None):
        super().__init__(
            tr("关联到日程"),
            tr("关联后，日程详情会显示计划时长、实际时长与执行偏差。重复日程按具体日期关联，互不影响。"),
            parent,
            width=520,
        )
        self.services = services
        self.entry = entry

        self.date_edit = DateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(tr("yyyy 年 M 月 d 日"))
        start = entry.start_dt
        self.date_edit.setDate(QDate(start.year, start.month, start.day))
        self.add_field(tr("日程日期"), self.date_edit)

        self.combo = ComboBox()
        self.combo.setMinimumHeight(36)
        self.add_field(tr("选择日程"), self.combo)

        self.hint = make_label("", "Muted", wrap=True)
        self.form.addWidget(self.hint)

        self.date_edit.dateChanged.connect(self._reload)
        self._reload()

    def _reload(self) -> None:
        day = self.date_edit.date().toPyDate()
        current = (self.entry.schedule_id, self.entry.occurrence_date)
        self.combo.clear()
        self.combo.addItem(tr("不关联任何日程"), None)
        occurrences = [
            occ for occ in self.services.schedule.day_occurrences(day) if occ.status != "cancelled"
        ]
        for occurrence in occurrences:
            text = f"{occurrence.schedule.time_text} · {occurrence.schedule.title}"
            if occurrence.is_recurring:
                text += tr("（重复）")
            self.combo.addItem(text, occurrence)
        if not occurrences:
            self.hint.setText(tr("这一天没有可关联的日程。可以换个日期，或先到日历里新建日程。"))
        else:
            self.hint.setText(tr("共 {0} 项日程；只关联真正执行的那一次。", len(occurrences)))
        for index in range(self.combo.count()):
            occurrence = self.combo.itemData(index)
            if (
                occurrence is not None
                and occurrence.schedule.id == current[0]
                and occurrence.date == current[1]
            ):
                self.combo.setCurrentIndex(index)
                break

    def perform_save(self) -> None:
        occurrence = self.combo.currentData()
        if occurrence is None:
            self.services.time.link_entry(self.entry.id, None, None)
            return
        self.services.time.link_entry(
            self.entry.id, occurrence.schedule.id, occurrence.date
        )
