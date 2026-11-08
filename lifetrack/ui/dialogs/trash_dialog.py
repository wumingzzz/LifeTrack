"""回收站：查看、恢复、彻底删除。"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from .. import theme
from ..components import (
    Card,
    ConfirmDialog,
    EmptyState,
    PageHeader,
    Pill,
    clear_layout,
    divider,
    make_button,
    make_icon_button,
    make_label,
)


class TrashDialog(QDialog):
    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.services = services
        self.restored = False
        self.setWindowTitle("回收站")
        self.setModal(True)
        self.setMinimumSize(720, 520)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(12)

        header = PageHeader(
            "回收站",
            f"删除的记录先放在这里，保留 {services.preferences.trash_retention_days} 天后自动清理；"
            "恢复后统计会立即重新计算。",
        )
        self.count_label = make_label("", "Muted")
        header.actions.addWidget(self.count_label)
        outer.addWidget(header)

        self.card = Card(padding=(16, 12, 16, 12), spacing=0)
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(0)
        self.card.body.addLayout(self.list_box)
        outer.addWidget(self.card, 1)

        self.status = make_label("", "Muted", wrap=True)
        outer.addWidget(self.status)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.purge_all_btn = make_button("清空回收站", "Danger", "trash")
        self.purge_all_btn.clicked.connect(self._purge_all)
        footer.addWidget(self.purge_all_btn)
        footer.addStretch(1)
        close_btn = make_button("关闭", "Secondary")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        outer.addLayout(footer)
        self._refresh()

    def _refresh(self) -> None:
        clear_layout(self.list_box)
        items = self.services.trash.list()
        self.count_label.setText(f"{len(items)} 条记录")
        self.purge_all_btn.setEnabled(bool(items))
        if not items:
            self.list_box.addWidget(
                EmptyState("回收站是空的", "删除的时间、花销、日程、日记会先来到这里", "inbox")
            )
            self.list_box.addStretch(1)
            return
        for index, item in enumerate(items):
            if index:
                self.list_box.addWidget(divider())
            self.list_box.addWidget(self._row(item))
        self.list_box.addStretch(1)

    def _row(self, item) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(2, 9, 2, 9)
        layout.setSpacing(10)

        pill = Pill(item.entity_name, theme.PRIMARY)
        layout.addWidget(pill, 0, Qt.AlignTop)

        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        text_box.addWidget(make_label(item.label or "（无标题）", "Secondary", weight=600))
        if item.summary:
            text_box.addWidget(make_label(item.summary, "Muted"))
        layout.addLayout(text_box, 1)
        layout.addWidget(make_label(item.deleted_at[5:16], "Muted"), 0, Qt.AlignTop)

        restore_btn = make_button("恢复", "Secondary", "undo")
        restore_btn.setFixedHeight(30)
        restore_btn.clicked.connect(lambda _checked=False, i=item: self._restore(i))
        purge_btn = make_icon_button("trash", "彻底删除")
        purge_btn.clicked.connect(lambda _checked=False, i=item: self._purge(i))
        layout.addWidget(restore_btn, 0, Qt.AlignTop)
        layout.addWidget(purge_btn, 0, Qt.AlignTop)
        return row

    def _restore(self, item) -> None:
        try:
            self.services.trash.restore(item.id)
        except ValueError as exc:
            self.status.setText(str(exc))
            self.status.setStyleSheet(f"color: {theme.DANGER_TEXT}; font-size: 12px;")
            self.status.setWordWrap(True)
            return
        self.restored = True
        self.status.setText(f"已恢复「{item.label or item.entity_name}」，相关统计已更新。")
        self.status.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px;")
        self._refresh()

    def _purge(self, item) -> None:
        if ConfirmDialog.ask(
            self,
            "彻底删除？",
            f"「{item.label or item.entity_name}」将被永久删除，无法再恢复。",
            "彻底删除",
        ):
            self.services.trash.purge(item.id)
            self.status.setText("已彻底删除。")
            self.status.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
            self._refresh()

    def _purge_all(self) -> None:
        count = len(self.services.trash.list())
        if not count:
            return
        if ConfirmDialog.ask(
            self,
            "清空回收站？",
            f"将永久删除 {count} 条记录，无法撤销。建议先做一次备份。",
            "清空",
        ):
            self.services.trash.purge_all()
            self.status.setText("回收站已清空。")
            self._refresh()
