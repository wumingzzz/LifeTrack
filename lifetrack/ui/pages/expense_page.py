"""花销管理页：快捷记账、月度统计、预算、分类占比与明细。"""
from __future__ import annotations

from ...i18n import cat_label, is_english, tr


from datetime import date, timedelta
from pathlib import Path

from PyQt5.QtCore import QDate, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...models import Expense
from ...services.bill_import import BillFormatError, parse_bill_file
from ...utils import format_money, format_money_short, month_bounds
from .. import theme
from ..charts import BarChart, DonutChart
from ..components import (
    Card,
    ComboBox,
    ConfirmDialog,
    DateEdit,
    Dot,
    EmptyState,
    PageHeader,
    SectionHeader,
    StatCard,
    category_icon,
    clear_layout,
    make_button,
    make_icon_button,
    make_label,
    rgba,
)
from ..dialogs.bill_import_dialog import BillImportDialog
from ..dialogs.expense_dialog import ExpenseDialog
from ..dialogs.settings_dialogs import BudgetDialog
from ..ime_widgets import CompositionLineEdit
from .base import ScrollPage


class MonthNav(QWidget):
    changed = pyqtSignal(int, int)

    def __init__(self, year: int, month: int, parent=None):
        super().__init__(parent)
        self._year = year
        self._month = month
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.prev_btn = make_icon_button("chevron-left", tr("上个月"))
        self.next_btn = make_icon_button("chevron-right", tr("下个月"))
        self.label = make_label("", "H3")
        self.label.setFixedWidth(108)
        self.label.setAlignment(Qt.AlignCenter)
        self.today_btn = make_button(tr("本月"), "Ghost")
        self.today_btn.setFixedHeight(32)
        layout.addWidget(self.prev_btn)
        layout.addWidget(self.label)
        layout.addWidget(self.next_btn)
        layout.addWidget(self.today_btn)
        self.prev_btn.clicked.connect(lambda: self._shift(-1))
        self.next_btn.clicked.connect(lambda: self._shift(1))
        self.today_btn.clicked.connect(self._go_today)
        self._sync_label()

    def _sync_label(self) -> None:
        self.label.setText(tr("{0} 年 {1} 月", self._year, self._month))

    def _shift(self, delta: int) -> None:
        month = self._month + delta
        year = self._year
        if month < 1:
            month = 12
            year -= 1
        elif month > 12:
            month = 1
            year += 1
        self.set_month(year, month, emit=True)

    def _go_today(self) -> None:
        now = date.today()
        self.set_month(now.year, now.month, emit=True)

    def set_month(self, year: int, month: int, emit: bool = False) -> None:
        self._year, self._month = year, month
        self._sync_label()
        if emit:
            self.changed.emit(year, month)

    def year(self) -> int:
        return self._year

    def month(self) -> int:
        return self._month


class ExpensePage(ScrollPage):
    def __init__(self, services, context):
        now = date.today()
        self.year, self.month = now.year, now.month
        self._cache: list[Expense] = []
        super().__init__(services, context)

    def build_content(self) -> None:
        self.header = PageHeader(tr("花销管理"), tr("金额以「分」精确存储；每月预算与分类占比都由真实记录计算。"))
        self.month_nav = MonthNav(self.year, self.month)
        self.month_nav.changed.connect(self._on_month_changed)
        self.header.actions.addWidget(self.month_nav)
        import_btn = make_button(tr("导入账单"), "Secondary", "upload")
        import_btn.clicked.connect(self._import_bills)
        self.header.actions.addWidget(import_btn)
        budget_btn = make_button(tr("设置预算"), "Secondary", "target")
        budget_btn.clicked.connect(self._edit_budget)
        self.header.actions.addWidget(budget_btn)
        add_btn = make_button(tr("记一笔"), "Primary", "plus", "#FFFFFF")
        add_btn.clicked.connect(self._add_expense)
        self.header.actions.addWidget(add_btn)
        self.content.addWidget(self.header)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.month_card = StatCard(tr("本月支出"), "wallet", "#F5A623", clickable=True)
        self.budget_card = StatCard(tr("预算剩余"), "target", theme.PRIMARY, clickable=True)
        self.today_card = StatCard(tr("今日支出"), "sun", "#2FA8A0", clickable=True)
        self.year_card = StatCard(tr("本年支出"), "chart", "#7C5CFC", clickable=True)
        for card in (self.month_card, self.budget_card, self.today_card, self.year_card):
            stats.addWidget(card, 1)
        # clicked 会带一个 checked: bool，直接连过去会被当成 mode=False
        self.month_card.clicked.connect(lambda: self.context.open_stats())
        self.budget_card.clicked.connect(self._edit_budget)
        self.today_card.clicked.connect(
            lambda: self.context.open_dashboard(self.context.current_date)
        )
        # 从年卡进入统计页时直接切到「本年」，不要求用户再点一次周期
        self.year_card.clicked.connect(lambda: self.context.open_stats("year"))
        self.content.addLayout(stats)

        # 快捷记账
        self.quick_card = Card(padding=(18, 14, 18, 14), spacing=8)
        quick_head = QHBoxLayout()
        quick_head.addWidget(make_label(tr("快捷记一笔"), "H3"))
        quick_head.addStretch(1)
        quick_head.addWidget(make_label(tr("回车即可保存"), "Muted"))
        self.quick_card.body.addLayout(quick_head)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.quick_date = DateEdit()
        self.quick_date.setCalendarPopup(True)
        self.quick_date.setDisplayFormat(tr("M 月 d 日"))
        self.quick_date.setFixedWidth(110)
        self.quick_date.setDate(QDate.currentDate())
        row.addWidget(self.quick_date)
        self.quick_amount = QLineEdit()
        self.quick_amount.setPlaceholderText(tr("金额 ¥"))
        self.quick_amount.setFixedWidth(130)
        row.addWidget(self.quick_amount)
        self.quick_category = ComboBox()
        self._fill_expense_categories(self.quick_category)
        self.quick_category.setFixedWidth(130)
        row.addWidget(self.quick_category)
        self.quick_note = QLineEdit()
        self.quick_note.setPlaceholderText(tr("备注（可选）"))
        row.addWidget(self.quick_note, 1)
        self.quick_add_btn = make_button(tr("添加"), "Primary", "plus", "#FFFFFF")
        self.quick_add_btn.clicked.connect(self._quick_add)
        row.addWidget(self.quick_add_btn)
        self.quick_card.body.addLayout(row)
        self.quick_amount.returnPressed.connect(self._quick_add)
        self.quick_note.returnPressed.connect(self._quick_add)
        self.content.addWidget(self.quick_card)

        charts = QHBoxLayout()
        charts.setSpacing(10)
        self.trend_card = Card()
        self.trend_card.body.addWidget(SectionHeader(tr("每日支出趋势"), tr("本月每天的支出金额")))
        self.trend_chart = BarChart(color="#F5A623", value_formatter=lambda value: format_money_short(int(value)))
        self.trend_card.body.addWidget(self.trend_chart, 1)
        charts.addWidget(self.trend_card, 5)

        self.category_card = Card()
        self.category_card.body.addWidget(SectionHeader(tr("消费结构"), tr("按类别统计本月占比")))
        donut_row = QHBoxLayout()
        donut_row.setSpacing(6)
        self.category_donut = DonutChart()
        self.category_donut.setMinimumWidth(170)
        self.category_donut.setMaximumWidth(195)
        donut_row.addWidget(self.category_donut)
        self.category_legend = QHBoxLayout()
        self.category_legend.setSpacing(8)
        donut_row.addLayout(self.category_legend, 1)
        self.category_card.body.addLayout(donut_row)
        charts.addWidget(self.category_card, 4)
        self.content.addLayout(charts)

        # 明细
        self.table_card = Card()
        head = SectionHeader(tr("本月账单"), "")
        self.table_summary = make_label("", "Muted")
        head.actions.addWidget(self.table_summary)
        self.table_card.body.addWidget(head)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.filter_category = ComboBox()
        self.filter_category.addItem(tr("全部分类"), None)
        for category in self.services.categories.list("expense"):
            self.filter_category.addItem(category_icon(category.color), cat_label(category.name), category.id)
        self.filter_category.currentIndexChanged.connect(self._apply_filter)
        filters.addWidget(self.filter_category)
        self.search_edit = CompositionLineEdit(self._apply_filter)
        self.search_edit.setPlaceholderText(tr("搜索备注或分类…"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filter)
        filters.addWidget(self.search_edit, 1)
        self.edit_btn = make_button(tr("编辑"), "Secondary", "edit")
        self.delete_btn = make_button(tr("删除"), "Secondary", "trash")
        self.edit_btn.clicked.connect(self._edit_selected)
        self.delete_btn.clicked.connect(self._delete_selected)
        filters.addWidget(self.edit_btn)
        filters.addWidget(self.delete_btn)
        self.table_card.body.addLayout(filters)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr("日期"), tr("分类"), tr("金额"), tr("备注")])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 88)
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 110)
        self.table.doubleClicked.connect(self._edit_selected)
        self.table.itemSelectionChanged.connect(self._sync_actions)
        self.table_card.body.addWidget(self.table)
        self.empty = EmptyState(
            tr("本月还没有花销"), tr("把第一笔支出记下来，统计会自动生成"), "wallet",
            action_text=tr("记一笔"), on_action=self._add_expense,
        )
        self.table_card.body.addWidget(self.empty)
        self.content.addWidget(self.table_card)
        self.content.addStretch(1)

    # ------------------------------------------------------------ 工具
    def _fill_expense_categories(self, combo: ComboBox) -> None:
        current = combo.currentData()
        combo.clear()
        for category in self.services.categories.list("expense"):
            combo.addItem(category_icon(category.color), cat_label(category.name), category.id)
        index = combo.findData(current)
        if index >= 0:
            combo.setCurrentIndex(index)

    def focus_keyword(self, day: date, keyword: str) -> None:
        """供全局搜索跳转使用：切到对应月份并带上关键词过滤。"""
        self.year, self.month = day.year, day.month
        self.month_nav.set_month(day.year, day.month)
        self.search_edit.setText(keyword or "")

    def _on_month_changed(self, year: int, month: int) -> None:
        self.year, self.month = year, month
        selected = self.quick_date.date().toPyDate()
        if (selected.year, selected.month) != (year, month):
            self.quick_date.setDate(QDate(year, month, 1))
        self.refresh()

    def _quick_date_value(self) -> date:
        selected = self.quick_date.date().toPyDate()
        if selected.year == self.year and selected.month == self.month:
            return selected
        return date(self.year, self.month, 1)

    # ------------------------------------------------------------ 操作
    def _quick_add(self) -> None:
        try:
            day = self.quick_date.date().toPyDate()
            self.services.expense.add(
                day,
                self.quick_amount.text(),
                self.quick_category.currentData(),
                self.quick_note.text(),
            )
        except ValueError as exc:
            self.context.toast(str(exc), "error")
            self.quick_amount.setFocus()
            self.quick_amount.selectAll()
            return
        except Exception as exc:
            self.context.toast(tr("添加花销失败：{0}", exc), "error")
            return
        self.quick_amount.clear()
        self.quick_note.clear()
        self.quick_amount.setFocus()
        if (day.year, day.month) != (self.year, self.month):
            self.month_nav.set_month(day.year, day.month, emit=True)
        self.context.notify(tr("已记录一笔花销"))
        self.refresh()

    def _add_expense(self) -> None:
        initial = date(self.year, self.month, min(date.today().day, 28))
        dialog = ExpenseDialog(self.services, self, initial_date=initial)
        if dialog.exec_():
            self.context.notify(tr("已记录一笔花销"))
            self.refresh()

    def _import_bills(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            tr("选择账单文件（微信 / 支付宝 / 银行）"),
            str(Path.home()),
            tr("账单文件 (*.csv *.txt *.xlsx *.xlsm)"),
        )
        if not paths:
            return
        results = []
        failures: list[str] = []
        for path in paths:
            try:
                results.append(parse_bill_file(path))
            except BillFormatError as exc:
                failures.append(f"{Path(path).name}：{exc}")
            except Exception as exc:  # noqa: BLE001 - 文件 IO 异常需展示给用户
                failures.append(tr("{0}：读取失败（{1}）", Path(path).name, exc))
        if failures:
            self.context.toast("；".join(failures[:3]), "error")
        if not results:
            return
        dialog = BillImportDialog(results, self.services.bill_import, self)
        if dialog.exec_() != dialog.Accepted:
            return
        items = dialog.selected_items()
        if not items:
            return
        try:
            outcome = self.services.bill_import.import_rows(items)
        except Exception as exc:  # noqa: BLE001 - 导入失败需回滚并提示
            self.context.toast(tr("导入失败，已回滚：{0}", exc), "error")
            return
        self.context.notify(
            tr("已导入 {0} 笔，跳过 {1} 笔重复", outcome.imported, outcome.skipped),
            refresh_current=False,
        )
        self.refresh()
        if outcome.imported:
            first_date = min(item[0].date for item in items)
            year, month = int(first_date[:4]), int(first_date[5:7])
            if (year, month) != (self.year, self.month):
                self.month_nav.set_month(year, month, emit=True)

    def _selected_expense(self) -> Expense | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        expense_id = item.data(Qt.UserRole)
        return next((expense for expense in self._cache if expense.id == expense_id), None)

    def _edit_selected(self, *args) -> None:
        expense = self._selected_expense()
        if expense:
            self._edit_expense(expense)

    def _edit_expense(self, expense: Expense) -> None:
        dialog = ExpenseDialog(self.services, self, expense=expense)
        if dialog.exec_():
            self.context.notify(tr("花销已更新"))
            self.refresh()

    def _delete_selected(self) -> None:
        expense = self._selected_expense()
        if not expense:
            return
        if ConfirmDialog.ask(
            self,
            tr("删除这笔花销？"),
            tr("{0} · {1} · {2}", expense.date, cat_label(expense.category_name), format_money(expense.amount_fen)),
            tr("删除"),
        ):
            trash_id = self.services.expense.delete(expense.id)
            self.context.notify_deleted(tr("花销已删除"), trash_id)
            self.refresh()

    def _edit_budget(self) -> None:
        dialog = BudgetDialog(self.services, self.year, self.month, self)
        if dialog.exec_():
            self.context.notify(tr("预算已更新"))
            self.refresh()

    def _sync_actions(self) -> None:
        enabled = self.table.currentRow() >= 0
        self.edit_btn.setEnabled(enabled)
        self.delete_btn.setEnabled(enabled)

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        self.month_nav.set_month(self.year, self.month)
        self._fill_expense_categories(self.quick_category)
        selected_filter = self.filter_category.currentData()
        self.filter_category.blockSignals(True)
        self.filter_category.clear()
        self.filter_category.addItem(tr("全部分类"), None)
        for category in self.services.categories.list("expense"):
            self.filter_category.addItem(category_icon(category.color), cat_label(category.name), category.id)
        index = self.filter_category.findData(selected_filter)
        self.filter_category.setCurrentIndex(max(index, 0))
        self.filter_category.blockSignals(False)
        summary = self.services.expense.month_summary(self.year, self.month)
        budget = self.services.expense.budget_status(
            self.year, self.month, summary["total_fen"]
        )
        day_summary = self.services.expense.day_summary(date.today())
        self.header.subtitle_label.setText(
            tr("{0} 年 {1} 月 · 共 {2} 个消费类别", self.year, self.month, len(summary['by_category']))
        )

        # 统计卡
        self.month_card.set_value(format_money(summary["total_fen"]))
        self.month_card.set_sub(tr("日均 {0}", format_money(int(summary['total_fen'] / summary['days']))))
        start, _end = month_bounds(self.year, self.month)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        prev_total = self.services.expense_repo.total_for_range(prev_start, prev_end)
        if prev_total:
            diff = summary["total_fen"] - prev_total
            tone = "down" if diff > 0 else "up" if diff < 0 else "muted"
            sign = "+" if diff > 0 else "−" if diff < 0 else ""
            self.month_card.set_delta(tr("较上月 {0}{1}", sign, format_money_short(abs(diff))), tone)
        else:
            self.month_card.set_delta("", "muted")

        if budget.has_budget:
            if budget.remaining_fen >= 0:
                self.budget_card.set_value(format_money(budget.remaining_fen))
                self.budget_card.set_sub(tr("预算 {0} · 已用 {1}%", format_money_short(budget.budget_fen), f"{budget.percent:.0f}"))
                self.budget_card.set_delta(tr("剩余"), "primary")
            else:
                self.budget_card.set_value(format_money(-budget.remaining_fen))
                self.budget_card.set_sub(tr("已超出预算（预算 {0}）", format_money_short(budget.budget_fen)))
                self.budget_card.set_delta(tr("超支"), "down")
        else:
            self.budget_card.set_value(tr("未设置"))
            self.budget_card.set_sub(tr("点击右上角「设置预算」"))
            self.budget_card.set_delta("", "muted")

        self.today_card.set_value(format_money(day_summary.total_fen))
        self.today_card.set_sub(tr("{0} 月 {1} 日 · {2} 笔", date.today().month, date.today().day, day_summary.count))
        self.today_card.set_delta(tr("今天"), "muted")

        expenses = summary["entries"]
        year = self.services.expense.year_summary(self.year)
        if year.is_current_year:
            self.year_card.title_label.setText(tr("本年支出"))
            compare_label = tr("较去年")
        else:
            self.year_card.title_label.setText(tr("{0} 年支出", year.year))
            compare_label = tr("较上年")
        self.year_card.set_value(format_money(year.total_fen))
        # 卡片在 1080 宽时只有约 250px，副标题和同比各占一行，必须短
        self.year_card.set_sub(tr("月均 {0}", format_money(year.average_fen)))
        self.year_card.setToolTip(
            tr("共 {0} 笔，月均 {1}；点击查看年度统计", year.count, format_money(year.average_fen))
        )
        if year.delta_percent is None:
            self.year_card.set_delta(tr("去年无记录") if year.prev_total_fen == 0 else "", "muted")
        else:
            diff = year.delta_percent
            tone = "down" if diff > 0 else "up" if diff < 0 else "muted"
            sign = "+" if diff > 0 else "−" if diff < 0 else ""
            self.year_card.set_delta(f"{compare_label} {sign}{abs(diff):.0f}%", tone)

        # 趋势
        daily = summary["daily"]
        values = [
            (str(day), daily.get(f"{self.year:04d}-{self.month:02d}-{day:02d}", 0))
            for day in range(1, summary["days"] + 1)
        ]
        self.trend_chart.set_data(values, color="#F5A623")

        # 结构
        self.category_donut.set_data(
            [(name, amount, color) for name, amount, color in summary["by_category"]],
            center_title=format_money_short(summary["total_fen"]) if summary["total_fen"] else "¥0",
            center_sub=tr("本月支出"),
        )
        clear_layout(self.category_legend)
        legend_box = QWidget()
        box = QVBoxLayout(legend_box)
        box.setContentsMargins(0, 6, 0, 6)
        box.setSpacing(8)
        if not summary["by_category"]:
            box.addWidget(make_label(tr("暂无消费结构。"), "Muted", wrap=True))
            box.addStretch(1)
        else:
            for name, amount, color in summary["by_category"][:6]:
                row = QHBoxLayout()
                row.setSpacing(7)
                row.addWidget(Dot(color, 8))
                row.addWidget(make_label(cat_label(name), "Secondary"))
                row.addStretch(1)
                row.addWidget(make_label(format_money(amount), "Secondary", weight=600))
                box.addLayout(row)
            box.addStretch(1)
        self.category_legend.addWidget(legend_box)

        self._cache = expenses
        self._populate_table()

    def _populate_table(self) -> None:
        self.table.setRowCount(0)
        category_id = self.filter_category.currentData()
        keyword = self.search_edit.text().strip().lower()
        rows = [
            expense
            for expense in self._cache
            if (category_id is None or expense.category_id == category_id)
            and (
                not keyword
                or keyword in expense.note.lower()
                or keyword in expense.category_name.lower() or (is_english() and keyword.lower() in cat_label(expense.category_name).lower())
            )
        ]
        self.table.setRowCount(len(rows))
        for index, expense in enumerate(rows):
            date_item = QTableWidgetItem(expense.date[5:])
            date_item.setData(Qt.UserRole, expense.id)
            date_item.setForeground(Qt.gray)
            self.table.setItem(index, 0, date_item)

            pill = QLabel(cat_label(expense.category_name))
            pill.setTextFormat(Qt.PlainText)
            pill.setStyleSheet(
                f"background: {rgba(expense.category_color, 0.12)}; color: {expense.category_color};"
                "border-radius: 8px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
            )
            wrapper = QWidget()
            wrapper_layout = QHBoxLayout(wrapper)
            wrapper_layout.setContentsMargins(4, 0, 4, 0)
            wrapper_layout.addWidget(pill)
            wrapper_layout.addStretch(1)
            self.table.setCellWidget(index, 1, wrapper)

            amount_item = QTableWidgetItem(format_money(expense.amount_fen))
            amount_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            font = amount_item.font()
            font.setBold(True)
            amount_item.setFont(font)
            self.table.setItem(index, 2, amount_item)

            self.table.setItem(index, 3, QTableWidgetItem(expense.note or "—"))

        self.empty.setVisible(not rows)
        self.table.setVisible(bool(rows))
        self.table.setFixedHeight(min(430, max(120, len(rows) * 42 + 44)))
        total = sum(expense.amount_fen for expense in rows)
        self.table_summary.setText(tr("共 {0} 笔 · 合计 {1}", len(rows), format_money(total)))
        self._sync_actions()

    def _apply_filter(self) -> None:
        # 输入法组合期间 text() 里是拼音串，跳过筛选；组合结束回调会再触发一次
        if self.search_edit.is_composing():
            return
        self._populate_table()
