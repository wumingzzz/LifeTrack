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
from ...i18n import tr


class TrashDialog(QDialog):
    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.services = services
        self.restored = False
        self.setWindowTitle(tr("回收站"))
        self.setModal(True)
        self.setMinimumSize(720, 520)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(12)

        header = PageHeader(
            tr("回收站"),
            tr("删除的记录先放在这里，保留 {0} 天后自动清理；恢复后统计会立即重新计算。", services.preferences.trash_retention_days),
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
        self.purge_all_btn = make_button(tr("清空回收站"), "Danger", "trash")
        self.purge_all_btn.clicked.connect(self._purge_all)
        footer.addWidget(self.purge_all_btn)
        footer.addStretch(1)
        close_btn = make_button(tr("关闭"), "Secondary")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        outer.addLayout(footer)
        self._refresh()

    def _refresh(self) -> None:
        clear_layout(self.list_box)
        items = self.services.trash.list()
        self.count_label.setText(tr("{0} 条记录", len(items)))
        self.purge_all_btn.setEnabled(bool(items))
        if not items:
            self.list_box.addWidget(
                EmptyState(tr("回收站是空的"), tr("删除的时间、花销、日程、日记会先来到这里"), "inbox")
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
        text_box.addWidget(make_label(item.label or tr("（无标题）"), "Secondary", weight=600))
        if item.summary:
            text_box.addWidget(make_label(item.summary, "Muted"))
        layout.addLayout(text_box, 1)
        layout.addWidget(make_label(item.deleted_at[5:16], "Muted"), 0, Qt.AlignTop)

        restore_btn = make_button(tr("恢复"), "Secondary", "undo")
        restore_btn.setFixedHeight(30)
        restore_btn.clicked.connect(lambda _checked=False, i=item: self._restore(i))
        purge_btn = make_icon_button("trash", tr("彻底删除"))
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
        self.status.setText(tr("已恢复「{0}」，相关统计已更新。", item.label or item.entity_name))
        self.status.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px;")
        self._refresh()

    def _purge(self, item) -> None:
        if ConfirmDialog.ask(
            self,
            tr("彻底删除？"),
            tr("「{0}」将被永久删除，无法再恢复。", item.label or item.entity_name),
            tr("彻底删除"),
        ):
            self.services.trash.purge(item.id)
            self.status.setText(tr("已彻底删除。"))
            self.status.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
            self._refresh()

    def _purge_all(self) -> None:
        count = len(self.services.trash.list())
        if not count:
            return
        if ConfirmDialog.ask(
            self,
            tr("清空回收站？"),
            tr("将永久删除 {0} 条记录，无法撤销。建议先做一次备份。", count),
            tr("清空"),
        ):
            self.services.trash.purge_all()
            self.status.setText(tr("回收站已清空。"))
            self._refresh()
