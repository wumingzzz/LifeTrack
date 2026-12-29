"""常用活动模板：创建、编辑与列表管理。"""
from __future__ import annotations

from ...i18n import cat_label, tr

from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..components import (
    Card,
    ComboBox,
    ConfirmDialog,
    FormDialog,
    SoftCard,
    clear_layout,
    fill_category_combo,
    make_button,
    make_icon_button,
    make_label,
    select_combo_data,
)


class TemplateEditDialog(FormDialog):
    def __init__(self, services, parent=None, template=None):
        super().__init__(
            tr("编辑常用活动") if template else tr("新建常用活动"),
            tr("模板会出现在时间页顶部，点一下即可开始计时。"),
            parent,
            width=520,
        )
        self.services = services
        self.template = template

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("模板名称，例如：写论文"))
        self.add_field(tr("模板名称"), self.name_edit)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(tr("计时记录里显示的活动名称；留空则与模板名称相同"))
        self.add_field(tr("活动名称"), self.title_edit)

        self.category_combo = ComboBox()
        fill_category_combo(self.category_combo, services.categories.list("time"), tr("未分类"))
        self.add_field(tr("分类"), self.category_combo)

        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText(tr("可选：默认备注"))
        self.add_field(tr("备注"), self.note_edit)

        if template:
            self.name_edit.setText(template.name)
            self.title_edit.setText(template.title)
            select_combo_data(self.category_combo, template.category_id)
            self.note_edit.setText(template.note)
        else:
            select_combo_data(
                self.category_combo, services.preferences.last_category("time")
            )
        self.name_edit.setFocus()

    def perform_save(self) -> None:
        category_id = self.category_combo.currentData()
        if self.template:
            self.services.templates.update(
                self.template.id,
                self.name_edit.text(),
                self.title_edit.text(),
                category_id,
                self.note_edit.text(),
            )
        else:
            self.services.templates.create(
                self.name_edit.text(),
                self.title_edit.text(),
                category_id,
                self.note_edit.text(),
            )
        self.services.preferences.remember_category("time", category_id)


class TemplateManagerDialog(QDialog):
    def __init__(self, services, parent=None):
        super().__init__(parent)
        self.services = services
        self.setWindowTitle(tr("常用活动模板"))
        self.setModal(True)
        self.setMinimumWidth(520)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(12)

        head = QHBoxLayout()
        head.addWidget(make_label(tr("常用活动模板"), "H1"))
        head.addStretch(1)
        add_btn = make_button(tr("新建模板"), "Primary", "plus", "#FFFFFF")
        add_btn.clicked.connect(self._add)
        head.addWidget(add_btn)
        outer.addLayout(head)
        outer.addWidget(make_label(tr("点模板即可开始计时；使用次数多的会排在前面。"), "Muted"))

        self.card = Card(padding=(12, 12, 12, 12), spacing=6)
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(6)
        self.card.body.addLayout(self.list_box)
        outer.addWidget(self.card)

        footer = QHBoxLayout()
        footer.addStretch(1)
        close_btn = make_button(tr("关闭"), "Secondary")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        outer.addLayout(footer)
        self._refresh()

    def _refresh(self) -> None:
        clear_layout(self.list_box)
        templates = self.services.templates.list()
        if not templates:
            self.list_box.addWidget(
                make_label(tr("还没有模板。新建一个「写论文」试试，之后一键就能开始计时。"), "Muted", wrap=True)
            )
            return
        for template in templates:
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(2, 2, 2, 2)
            layout.setSpacing(8)
            card = SoftCard(padding=(10, 8, 10, 8), spacing=2)
            card.body.addWidget(make_label(template.name, "Secondary", weight=600))
            meta = tr("{0} · 使用 {1} 次", cat_label(template.category_name), template.usage_count)
            if template.title and template.title != template.name:
                meta += tr(" · 记录为「{0}」", template.title)
            card.body.addWidget(make_label(meta, "Muted"))
            layout.addWidget(card, 1)
            edit_btn = make_icon_button("edit", tr("编辑"))
            edit_btn.clicked.connect(lambda _checked=False, t=template: self._edit(t))
            delete_btn = make_icon_button("trash", tr("删除"))
            delete_btn.clicked.connect(lambda _checked=False, t=template: self._delete(t))
            layout.addWidget(edit_btn)
            layout.addWidget(delete_btn)
            self.list_box.addWidget(row)
        self.list_box.addStretch(1)

    def _add(self) -> None:
        if TemplateEditDialog(self.services, self).exec_():
            self._refresh()

    def _edit(self, template) -> None:
        if TemplateEditDialog(self.services, self, template).exec_():
            self._refresh()

    def _delete(self, template) -> None:
        if ConfirmDialog.ask(
            self,
            tr("删除这个模板？"),
            tr("「{0}」会进入回收站，已有时间记录不受影响。", template.name),
            tr("删除"),
        ):
            self.services.templates.delete(template.id)
            self._refresh()
