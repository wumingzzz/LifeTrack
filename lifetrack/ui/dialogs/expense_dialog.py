"""花销记录编辑弹窗。"""
from __future__ import annotations

from datetime import date

from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QComboBox, QDateEdit, QLineEdit

from ...models import Expense
from ...utils import fen_to_input
from ..components import FormDialog, fill_category_combo, select_combo_data


class ExpenseDialog(FormDialog):
    def __init__(self, services, parent=None, expense: Expense | None = None, initial_date: date | None = None):
        super().__init__(
            "编辑花销" if expense else "记一笔花销",
            "金额以「分」为单位精确存储，不会出现浮点误差。",
            parent,
            width=500,
        )
        self.services = services
        self.expense = expense

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy 年 M 月 d 日")
        self.add_field("日期", self.date_edit)

        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("例如 15.50")
        self.add_field("金额（元）", self.amount_edit, "使用人民币 ¥，支持两位小数。")

        self.category_combo = QComboBox()
        fill_category_combo(self.category_combo, services.categories.list("expense"))
        self.add_field("消费类别", self.category_combo)

        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText("可选：买了什么、和谁一起")
        self.add_field("备注", self.note_edit)

        if expense:
            day = date.fromisoformat(expense.date)
            self.date_edit.setDate(QDate(day.year, day.month, day.day))
            self.amount_edit.setText(fen_to_input(expense.amount_fen))
            select_combo_data(self.category_combo, expense.category_id)
            self.note_edit.setText(expense.note)
        else:
            initial_date = initial_date or date.today()
            self.date_edit.setDate(QDate(initial_date.year, initial_date.month, initial_date.day))
            self.amount_edit.setFocus()

    def perform_save(self) -> None:
        day = self.date_edit.date().toPyDate()
        amount = self.amount_edit.text()
        category_id = self.category_combo.currentData()
        note = self.note_edit.text()
        if self.expense:
            self.services.expense.update(self.expense.id, day, amount, category_id, note)
        else:
            self.services.expense.add(day, amount, category_id, note)
