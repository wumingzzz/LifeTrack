"""账单导入预览对话框：勾选、改分类、显示重复提示。"""
from __future__ import annotations

from ...i18n import cat_label, tr

from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QMenu,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ...services.bill_import import BillParseResult, BillRow
from ...services.bill_import_service import BillImportService
from ...utils import format_money
from ..components import make_button, make_label


class BillImportDialog(QDialog):
    """解析结果的预览与确认。选中项通过 selected_items() 取回。"""

    def __init__(
        self,
        results: list[BillParseResult],
        service: BillImportService,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("导入账单 · 预览"))
        self.setModal(True)
        self.resize(940, 560)

        all_rows: list[BillRow] = []
        for result in results:
            all_rows.extend(result.rows)
        self._rows = service.mark_duplicates(all_rows)
        self._category_ids: dict[int, int | None] = {}
        self._categories = service.db.query(
            "SELECT id, name FROM categories WHERE kind = 'expense' AND is_active = 1 ORDER BY sort_order, id"
        )

        total_skipped = sum(sum(r.skipped.values()) for r in results)
        reason_names = {"收入": tr("收入"), "中性交易": tr("中性交易"), "退款/关闭": tr("退款/关闭"), "无效行": tr("无效")}
        reason_parts = []
        for result in results:
            for reason, count in result.skipped.items():
                reason_parts.append(f"{reason_names.get(reason, reason)} {count}")
        summary = tr("解析 {0} 笔支出", len(all_rows)) + (tr("，跳过 {0} 笔", total_skipped) if total_skipped else "")
        if reason_parts:
            summary += "（" + "、".join(dict.fromkeys(reason_parts)) + "）"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(make_label(summary, "H3"))
        layout.addWidget(
            make_label(
                tr("勾选要导入的记录；双击「分类」单元格可修改。灰行＝已导入过，橙行＝疑似重复。"),
                "Muted",
            )
        )

        self.table = QTableWidget(len(self._rows), 7)
        self.table.setHorizontalHeaderLabels(["", tr("日期"), tr("金额"), tr("交易对方"), tr("商品"), tr("分类"), tr("状态")])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 34)
        self.table.setColumnWidth(1, 96)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 150)
        self.table.setColumnWidth(5, 100)
        self.table.setColumnWidth(6, 96)
        layout.addWidget(self.table, 1)

        footer = QVBoxLayout()
        footer.setSpacing(8)
        self.count_label = make_label("", "Muted")
        footer.addWidget(self.count_label)
        from PyQt5.QtWidgets import QHBoxLayout

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = make_button(tr("取消"), "Secondary")
        cancel.clicked.connect(self.reject)
        self.confirm = make_button(tr("确认导入"), "Primary", "check", "#FFFFFF")
        self.confirm.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.confirm)
        footer.addLayout(buttons)
        layout.addLayout(footer)
        # 信号槽必须在 confirm / count_label 就绪后再接：populate 的 setItem 会触发 itemChanged
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemDoubleClicked.connect(self._on_double_click)
        self._populate()
        self._update_count()

    def _populate(self) -> None:
        self.table.blockSignals(True)
        try:
            self._fill_rows()
        finally:
            self.table.blockSignals(False)

    def _fill_rows(self) -> None:
        for index, row in enumerate(self._rows):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            check.setCheckState(Qt.Unchecked if row.duplicate == "imported" else Qt.Checked)
            self.table.setItem(index, 0, check)

            cells = [
                row.date,
                format_money(row.amount_fen),
                row.counterparty,
                row.product,
                cat_label(row.suggest_category),
                {"imported": tr("已导入"), "suspected": tr("疑似重复")}.get(row.duplicate, tr("新记录")),
            ]
            for column, text in enumerate(cells, start=1):
                item = QTableWidgetItem(text)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if row.duplicate == "imported":
                    item.setForeground(QColor("#9AA3B2"))
                elif row.duplicate == "suspected":
                    background = QColor("#F5A623")
                    background.setAlpha(36)
                    item.setBackground(background)
                self.table.setItem(index, column, item)
            category_id = None
            for category in self._categories:
                if category["name"] == row.suggest_category:
                    category_id = int(category["id"])
                    break
            self._category_ids[index] = category_id

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            self._update_count()

    def _on_double_click(self, item: QTableWidgetItem) -> None:
        if item.column() != 5:
            return
        menu = QMenu(self)
        for category in self._categories:
            action = menu.addAction(cat_label(category["name"]))
            action.setData(int(category["id"]))
        action = menu.addAction(tr("未分类"))
        action.setData(None)
        rect = self.table.visualItemRect(item)
        chosen = menu.exec_(self.table.viewport().mapToGlobal(rect.center()))
        if chosen is None:
            return
        item.setText(chosen.text())
        self._category_ids[item.row()] = chosen.data()

    def _update_count(self) -> None:
        count = sum(
            1
            for index in range(self.table.rowCount())
            if self.table.item(index, 0) is not None
            and self.table.item(index, 0).checkState() == Qt.Checked
        )
        self.count_label.setText(tr("已选 {0} 笔", count))
        self.confirm.setEnabled(count > 0)
        self.confirm.setText(tr("确认导入 {0} 笔", count))

    def selected_items(self) -> list[tuple[BillRow, int | None]]:
        items: list[tuple[BillRow, int | None]] = []
        for index, row in enumerate(self._rows):
            if self.table.item(index, 0).checkState() == Qt.Checked:
                items.append((row, self._category_ids.get(index)))
        return items


def describe_results(results: list[BillParseResult]) -> str:
    """给 toast 用的简短摘要。"""
    files = ", ".join(Path(r.file_name).name for r in results if r.file_name)
    return tr("已解析 {0}", files)
