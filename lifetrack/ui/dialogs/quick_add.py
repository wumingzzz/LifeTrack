"""全局快速记录：一笔花销 / 一段时间 / 一条日程，尽量少的点击与切换。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt5.QtCore import QDate, QTime, Qt
from PyQt5.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from ..components import (
    Card,
    CheckBox,
    ChipPicker,
    ComboBox,
    DateEdit,
    fill_category_combo,
    make_button,
    make_label,
    select_combo_data,
)
from ...i18n import tr

MODES = (("expense", "花销"), ("time", "时间"), ("schedule", "日程"))


class QuickAddDialog(QDialog):
    """三段式快速记录。保存失败时停留在弹窗内并给出明确原因，不会静默丢失。"""

    def __init__(
        self,
        services,
        parent=None,
        initial_date: date | None = None,
        mode: str = "expense",
        keyword: str = "",
    ):
        super().__init__(parent)
        self.services = services
        # 命令面板的「开始计时」用的是 timer；真实表单只有 expense/time/schedule 三态。
        mode = {"timer": "time"}.get(mode, mode)
        self.mode = mode if mode in dict(MODES) else "expense"
        self.keyword = keyword.strip()
        self.saved_kind = ""
        self.saved_id: int | None = None
        self.initial_date = initial_date or date.today()

        self.setWindowTitle(tr("快速记录"))
        self.setModal(True)
        self.setMinimumWidth(560)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

        head = QHBoxLayout()
        head.addWidget(make_label(tr("快速记录"), "H1"))
        head.addStretch(1)
        head.addWidget(make_label("Ctrl + Shift + A", "Muted"))
        outer.addLayout(head)

        segment = QFrame()
        segment.setStyleSheet("QFrame { background: #EDF1F8; border-radius: 10px; }")
        segment_layout = QHBoxLayout(segment)
        segment_layout.setContentsMargins(3, 3, 3, 3)
        segment_layout.setSpacing(2)
        self.segment_group = QButtonGroup(self)
        self.segment_group.setExclusive(True)
        self.buttons = {}
        for key, text in MODES:
            button = QPushButton(tr(text))
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedHeight(30)
            button.setMinimumWidth(74)
            button.setProperty("mode", key)
            self.segment_group.addButton(button)
            self.buttons[key] = button
            segment_layout.addWidget(button)
        self.segment_group.buttonClicked.connect(self._on_mode)
        outer.addWidget(segment, 0, Qt.AlignLeft)

        self.stack = QStackedWidget()
        self.expense_page = self._build_expense_page()
        self.time_page = self._build_time_page()
        self.schedule_page = self._build_schedule_page()
        self.stack.addWidget(self.expense_page)
        self.stack.addWidget(self.time_page)
        self.stack.addWidget(self.schedule_page)
        outer.addWidget(self.stack)

        self.error_label = make_label("", "ErrorText", wrap=True)
        self.error_label.setVisible(False)
        outer.addWidget(self.error_label)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.hint_label = make_label("", "Muted")
        footer.addWidget(self.hint_label)
        footer.addStretch(1)
        self.timer_btn = make_button(tr("开始计时"), "Secondary", "play")
        self.timer_btn.clicked.connect(self._start_timer)
        self.timer_btn.setVisible(False)
        footer.addWidget(self.timer_btn)
        cancel = make_button(tr("取消"), "Secondary")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.save_btn = make_button(tr("保存"), "Primary")
        self.save_btn.clicked.connect(self._save)
        footer.addWidget(self.save_btn)
        outer.addLayout(footer)

        self._set_mode(self.mode)
        self._refresh_categories()
        if self.keyword:
            self._prefill_keyword()

    # ------------------------------------------------------------ 页面
    def _build_expense_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        card = Card(padding=(18, 16, 18, 16), spacing=10)
        amount_row = QHBoxLayout()
        amount_row.setSpacing(10)
        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("0.00")
        self.amount_edit.setStyleSheet(
            "QLineEdit { font-size: 26px; font-weight: 700; padding: 6px 10px; border-radius: 12px; }"
        )
        self.amount_edit.setMinimumHeight(54)
        amount_row.addWidget(self.amount_edit, 1)
        quick_amounts = QVBoxLayout()
        quick_amounts.setSpacing(4)
        quick_row = QHBoxLayout()
        quick_row.setSpacing(4)
        for value in ("10", "15", "20", "30", "50"):
            chip = QPushButton(f"¥{value}")
            chip.setObjectName("Chip")
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _checked=False, v=value: self.amount_edit.setText(v))
            quick_row.addWidget(chip)
        quick_amounts.addLayout(quick_row)
        quick_amounts.addWidget(make_label(tr("点击填入常用金额，可直接输入小数"), "Muted"))
        amount_row.addLayout(quick_amounts)
        card.body.addLayout(amount_row)

        card.body.addWidget(make_label(tr("分类"), "Secondary", weight=500))
        self.expense_chips = ChipPicker(columns=4)
        card.body.addWidget(self.expense_chips)

        note_row = QHBoxLayout()
        note_row.setSpacing(10)
        self.expense_note = QLineEdit()
        self.expense_note.setPlaceholderText(tr("备注（可选）：午饭、地铁…"))
        note_row.addWidget(self.expense_note, 2)
        self.expense_date = DateEdit()
        self.expense_date.setCalendarPopup(True)
        self.expense_date.setDisplayFormat(tr("M 月 d 日"))
        self.expense_date.setDate(QDate(self.initial_date.year, self.initial_date.month, self.initial_date.day))
        note_row.addWidget(self.expense_date, 1)
        card.body.addLayout(note_row)
        layout.addWidget(card)

        self.amount_edit.returnPressed.connect(self._save)
        self.expense_note.returnPressed.connect(self._save)
        return page

    def _build_time_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)
        card = Card(padding=(18, 16, 18, 16), spacing=10)

        self.time_title = QLineEdit()
        self.time_title.setPlaceholderText(tr("做了什么？例如：写论文"))
        self.time_title.setMinimumHeight(38)
        card.body.addWidget(self.time_title)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.time_date = DateEdit()
        self.time_date.setCalendarPopup(True)
        self.time_date.setDisplayFormat(tr("M 月 d 日"))
        self.time_date.setDate(QDate(self.initial_date.year, self.initial_date.month, self.initial_date.day))
        row.addWidget(self.time_date, 2)
        self.time_start = QTimeEdit()
        self.time_start.setDisplayFormat("HH:mm")
        self.time_start.setTime(QTime(datetime.now().hour, 0))
        row.addWidget(self.time_start, 1)
        row.addWidget(make_label("–", "Muted"))
        self.time_end = QTimeEdit()
        self.time_end.setDisplayFormat("HH:mm")
        self.time_end.setTime(QTime((datetime.now().hour + 1) % 24, 0))
        row.addWidget(self.time_end, 1)
        card.body.addLayout(row)

        self.time_hint = make_label("", "Muted")
        card.body.addWidget(self.time_hint)

        self.time_category = ComboBox()
        self.time_category.setMinimumHeight(36)
        card.body.addWidget(self.time_category)
        layout.addWidget(card)
        self.time_start.timeChanged.connect(self._update_time_hint)
        self.time_end.timeChanged.connect(self._update_time_hint)
        self._update_time_hint()
        return page

    def _build_schedule_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)
        card = Card(padding=(18, 16, 18, 16), spacing=10)

        self.schedule_title = QLineEdit()
        self.schedule_title.setPlaceholderText(tr("要安排什么？例如：组会"))
        self.schedule_title.setMinimumHeight(38)
        card.body.addWidget(self.schedule_title)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.schedule_date = DateEdit()
        self.schedule_date.setCalendarPopup(True)
        self.schedule_date.setDisplayFormat(tr("M 月 d 日"))
        self.schedule_date.setDate(QDate(self.initial_date.year, self.initial_date.month, self.initial_date.day))
        row.addWidget(self.schedule_date, 2)
        self.all_day = CheckBox(tr("全天"))
        row.addWidget(self.all_day)
        row.addStretch(1)
        card.body.addLayout(row)

        self.schedule_time_row = QWidget()
        time_row = QHBoxLayout(self.schedule_time_row)
        time_row.setContentsMargins(0, 0, 0, 0)
        time_row.setSpacing(8)
        self.schedule_start = QTimeEdit()
        self.schedule_start.setDisplayFormat("HH:mm")
        self.schedule_start.setTime(QTime((datetime.now().hour + 1) % 24, 0))
        self.schedule_end = QTimeEdit()
        self.schedule_end.setDisplayFormat("HH:mm")
        self.schedule_end.setTime(QTime((datetime.now().hour + 2) % 24, 0))
        time_row.addWidget(self.schedule_start, 1)
        time_row.addWidget(make_label("–", "Muted"))
        time_row.addWidget(self.schedule_end, 1)
        card.body.addWidget(self.schedule_time_row)

        self.schedule_category = ComboBox()
        self.schedule_category.setMinimumHeight(36)
        card.body.addWidget(self.schedule_category)
        self.reminder_hint = make_label("", "Muted", wrap=True)
        card.body.addWidget(self.reminder_hint)
        layout.addWidget(card)

        self.all_day.toggled.connect(self.schedule_time_row.setHidden)
        self.schedule_title.returnPressed.connect(self._save)
        return page

    # ------------------------------------------------------------ 状态
    def _on_mode(self, button) -> None:
        self._set_mode(button.property("mode"))
        if self.keyword:
            self._prefill_keyword(only_if_empty=True)

    def _prefill_keyword(self, only_if_empty: bool = False) -> None:
        """命令面板「无结果直接新建」时，把搜索词带进表单。"""
        targets = {
            "expense": self.expense_note,
            "time": self.time_title,
            "schedule": self.schedule_title,
        }
        edit = targets.get(self.mode)
        if edit is not None and (not only_if_empty or not edit.text().strip()):
            edit.setText(self.keyword)

    def _set_mode(self, mode: str) -> None:
        self.mode = mode
        self.buttons[mode].setChecked(True)
        index = [key for key, _ in MODES].index(mode)
        self.stack.setCurrentIndex(index)
        self.timer_btn.setVisible(mode == "time")
        self.save_btn.setText(tr("保存") if mode != "time" else tr("保存记录"))
        self.hint_label.setText(
            {
                "expense": tr("输入金额 → 选分类 → 回车保存"),
                "time": tr("填写活动与时间段；也可以直接开始计时"),
                "schedule": tr("日程会在日历中显示，并按设置提前提醒"),
            }[mode]
        )
        self.error_label.setVisible(False)
        if mode == "expense":
            self.amount_edit.setFocus()
        elif mode == "time":
            self.time_title.setFocus()
        else:
            self.schedule_title.setFocus()
        self._update_time_hint()
        self._update_reminder_hint()

    def _refresh_categories(self) -> None:
        expense = self.services.categories.list("expense")
        time_categories = self.services.categories.list("time")
        self.expense_chips.set_items(
            [(c.id, c.name, c.color) for c in expense],
            self.services.preferences.last_category("expense"),
        )
        for combo in (self.time_category, self.schedule_category):
            fill_category_combo(combo, time_categories, tr("未分类"))
        select_combo_data(self.time_category, self.services.preferences.last_category("time"))
        select_combo_data(self.schedule_category, self.services.preferences.last_category("time"))

    def _update_time_hint(self) -> None:
        start = self.time_start.time().toPyTime()
        end = self.time_end.time().toPyTime()
        if end <= start:
            self.time_hint.setText(tr("结束时间早于开始时间，将按次日结束记录（跨天）。"))
        else:
            minutes = (
                datetime.combine(date.today(), end) - datetime.combine(date.today(), start)
            ).seconds // 60
            self.time_hint.setText(tr("时长约 {0} 分钟。", minutes))

    def _update_reminder_hint(self) -> None:
        if self.services.preferences.reminders_enabled:
            lead = self.services.preferences.reminder_lead_minutes
            text = tr("将在开始前 {0} 分钟提醒（需程序运行中）。", lead) if lead else tr("将在开始时刻提醒（需程序运行中）。")
        else:
            text = tr("提醒已在设置中关闭，可在「设置 → 提醒」重新开启。")
        self.reminder_hint.setText(text)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.mode == "expense":
            self.amount_edit.setFocus()

    # ------------------------------------------------------------ 保存
    def _save(self) -> None:
        self.error_label.setVisible(False)
        try:
            if self.mode == "expense":
                self._save_expense()
            elif self.mode == "time":
                self._save_time()
            else:
                self._save_schedule()
        except ValueError as exc:
            self._show_error(str(exc))
            return
        except Exception as exc:  # 数据库/磁盘异常也要明确告知
            self._show_error(tr("保存失败：{0}", exc))
            return
        self.accept()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(True)
        self.adjustSize()

    def _save_expense(self) -> None:
        day = self.expense_date.date().toPyDate()
        category_id = self.expense_chips.value()
        expense_id = self.services.expense.add(
            day, self.amount_edit.text(), category_id, self.expense_note.text()
        )
        self.services.preferences.remember_category("expense", category_id)
        self.saved_kind = "expense"
        self.saved_id = expense_id

    def _save_time(self) -> None:
        day = self.time_date.date().toPyDate()
        start = datetime.combine(day, self.time_start.time().toPyTime())
        end = datetime.combine(day, self.time_end.time().toPyTime())
        if end <= start:
            end += timedelta(days=1)
        category_id = self.time_category.currentData()
        entry_id = self.services.time.save_entry(
            start, end, self.time_title.text(), category_id
        )
        self.services.preferences.remember_category("time", category_id)
        self.saved_kind = "time"
        self.saved_id = entry_id

    def _save_schedule(self) -> None:
        day = self.schedule_date.date().toPyDate()
        all_day = self.all_day.isChecked()
        start_text = None if all_day else self.schedule_start.time().toString("HH:mm")
        end_text = None if all_day else self.schedule_end.time().toString("HH:mm")
        category_id = self.schedule_category.currentData()
        schedule_id = self.services.schedule.save(
            day, self.schedule_title.text(), start_text, end_text, category_id
        )
        self.services.preferences.remember_category("time", category_id)
        self.saved_kind = "schedule"
        self.saved_id = schedule_id

    def _start_timer(self) -> None:
        self.error_label.setVisible(False)
        try:
            category_id = self.time_category.currentData()
            self.services.time.start_timer(self.time_title.text(), category_id)
            self.services.preferences.remember_category("time", category_id)
        except ValueError as exc:
            self._show_error(str(exc))
            return
        self.saved_kind = "timer"
        self.accept()
