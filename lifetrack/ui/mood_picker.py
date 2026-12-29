"""心情选择：日记页与记忆点页共用同一套按钮与切换规则。

两页原本各写一份 6 个按钮的构建与互斥逻辑，高度还不一致（34 / 32）。
收到这里以后只保留一份：点同一个再点一次取消，换一个就替换，页面只监听
``changed`` 信号去决定是否脏、是否自动保存。
"""
from __future__ import annotations

from ..i18n import tr

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QWidget

from .. import config
from .components import make_label


class MoodPicker(QWidget):
    changed = pyqtSignal(str)  # 空字符串表示取消选择

    def __init__(self, parent=None, height: int = 32):
        super().__init__(parent)
        self._mood = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(make_label(tr("心情"), "Muted"))

        self._group = QButtonGroup(self)
        self._group.setExclusive(False)
        self._buttons: dict[str, QPushButton] = {}
        for key, label, emoji, _color in config.MOODS:
            button = QPushButton(f"{emoji} {tr(label)}")
            button.setObjectName("MoodButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedHeight(height)
            button.setStyleSheet('font-family: "Segoe UI Emoji", "Microsoft YaHei UI";')
            button.clicked.connect(lambda _checked=False, k=key: self._toggle(k))
            self._group.addButton(button)
            self._buttons[key] = button
            layout.addWidget(button)
        layout.addStretch(1)

    def _toggle(self, key: str) -> None:
        self._mood = "" if self._mood == key else key
        self._sync()
        self.changed.emit(self._mood)

    def set_mood(self, key: str | None) -> None:
        """加载历史数据时静默设置，不触发 changed、不把页面标脏。"""
        self._mood = key or ""
        self._sync()

    def mood(self) -> str:
        return self._mood

    def _sync(self) -> None:
        for key, button in self._buttons.items():
            button.setChecked(key == self._mood)
