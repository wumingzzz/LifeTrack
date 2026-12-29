"""设置页用到的弹窗：分类管理、月度预算。"""
from __future__ import annotations

from PyQt5.QtWidgets import QLineEdit

from ...models import Category
from ...utils import fen_to_input, format_money
from .. import theme
from ..components import ColorButton, FormDialog, make_label
from ...i18n import tr


class CategoryDialog(FormDialog):
    def __init__(self, services, kind: str, parent=None, category: Category | None = None):
        kind_label = tr("时间") if kind == "time" else tr("花销")
        super().__init__(
            tr("编辑{0}分类", kind_label) if category else tr("新建{0}分类", kind_label),
            tr("分类颜色会用于图表、标签和时间轴。"),
            parent,
            width=460,
        )
        self.services = services
        self.kind = kind
        self.category = category

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("例如：餐饮、交通、科研"))
        self.add_field(tr("分类名称"), self.name_edit)

        self.color_button = ColorButton(theme.PRIMARY)
        self.add_field(tr("颜色"), self.color_button)

        if category:
            self.name_edit.setText(category.name)
            self.color_button.set_color(category.color)
            used = services.categories.usage_count(category.id)
            if used:
                self.form.addWidget(
                    make_label(tr("该分类已被 {0} 条记录使用，删除分类不会删除记录。", used), "Muted", wrap=True)
                )
        self.name_edit.setFocus()

    def perform_save(self) -> None:
        if self.category:
            self.services.categories.update(
                self.category.id, self.name_edit.text(), self.color_button.color()
            )
        else:
            self.services.categories.create(
                self.name_edit.text(), self.color_button.color(), self.kind
            )


class BudgetDialog(FormDialog):
    def __init__(self, services, year: int, month: int, parent=None):
        super().__init__(
            tr("设置 {0} 年 {1} 月预算", year, month),
            tr("预算只影响本月的进度展示，不会修改历史记录。"),
            parent,
            width=440,
        )
        self.services = services
        self.year = year
        self.month = month
        self.clear_requested = False

        current = services.expense.budget_status(year, month)
        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText(tr("例如 3000"))
        if current.budget_fen:
            self.amount_edit.setText(fen_to_input(current.budget_fen))
        self.add_field(tr("月度预算（元）"), self.amount_edit)
        self.form.addWidget(
            make_label(tr("本月已支出 {0}", format_money(current.spent_fen)), "Muted")
        )

        if current.budget_fen:
            from ..components import make_button

            clear_button = make_button(tr("清除预算"), "Ghost")
            clear_button.clicked.connect(self._clear)
            self.extra_actions.addWidget(clear_button)

    def _clear(self) -> None:
        self.clear_requested = True
        self.amount_edit.setText("")
        self._on_save()

    def perform_save(self) -> None:
        self.services.expense.set_budget(
            self.year, self.month, self.amount_edit.text() if not self.clear_requested else ""
        )
