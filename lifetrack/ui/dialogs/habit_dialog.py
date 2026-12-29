"""习惯编辑弹窗。"""
from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget

from ...models import Habit
from .. import theme
from ..components import ColorButton, FormDialog
from ...i18n import tr

ICON_PRESETS = ["📚", "🏃", "🧘", "💤", "💧", "🥗", "✍️", "🎯"]
COLOR_PRESETS = ["#4B7BF0", "#7C5CFC", "#2FA8A0", "#56C596", "#F5A623", "#F2716B"]


class HabitDialog(FormDialog):
    def __init__(self, services, parent=None, habit: Habit | None = None):
        super().__init__(
            tr("编辑习惯") if habit else tr("新建习惯"),
            tr("为想长期坚持的事情建立打卡项目，停用后历史记录仍会保留。"),
            parent,
            width=500,
        )
        self.services = services
        self.habit = habit

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("例如：阅读 30 分钟、跑步、23 点前睡觉"))
        self.add_field(tr("习惯名称"), self.name_edit)

        self.icon_edit = QLineEdit()
        self.icon_edit.setFixedWidth(70)
        self.icon_edit.setAlignment(Qt.AlignCenter)
        self.icon_edit.setStyleSheet("font-size: 20px; padding: 4px;")
        preset_row = QWidget()
        row = QHBoxLayout(preset_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for emoji in ICON_PRESETS:
            button = QPushButton(emoji)
            button.setObjectName("Ghost")
            button.setFixedSize(34, 32)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet("font-size: 17px;")
            button.clicked.connect(lambda _checked=False, value=emoji: self.icon_edit.setText(value))
            row.addWidget(button)
        row.addStretch(1)
        icon_row = QWidget()
        icon_layout = QHBoxLayout(icon_row)
        icon_layout.setContentsMargins(0, 0, 0, 0)
        icon_layout.setSpacing(10)
        icon_layout.addWidget(self.icon_edit)
        icon_layout.addWidget(preset_row, 1)
        self.add_field(tr("图标"), icon_row, tr("可以直接输入任意 emoji。"))

        self.color_button = ColorButton(theme.PRIMARY)
        self.add_field(tr("主题色"), self.color_button)

        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText(tr("可选：为什么想坚持它"))
        self.add_field(tr("备注"), self.note_edit)

        if habit:
            self.name_edit.setText(habit.name)
            self.icon_edit.setText(habit.icon)
            self.color_button.set_color(habit.color)
            self.note_edit.setText(habit.note)
        else:
            self.icon_edit.setText("📚")
            self.name_edit.setFocus()

    def perform_save(self) -> None:
        name = self.name_edit.text()
        icon = self.icon_edit.text().strip() or "✅"
        color = self.color_button.color()
        note = self.note_edit.text()
        if self.habit:
            self.services.habit.update(self.habit.id, name, icon, color, note)
        else:
            self.services.habit.create(name, icon, color, note)
