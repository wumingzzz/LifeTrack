"""输入法（IME）感知的输入控件。

Qt 在中文预编辑阶段会把拼音串作为临时文本插入控件并发出 textChanged。
依赖 textChanged 做自动保存或实时筛选的页面，必须在组合期间跳过处理，
否则会把未上屏的拼音写进数据库／用拼音去筛选，同时控件刷新还会打断组合。
"""
from __future__ import annotations

from PyQt5.QtWidgets import QLineEdit, QTextEdit


class CompositionMixin:
    """通过 QInputMethodEvent.preeditString() 维护组合状态。"""

    def _init_composition(self, on_finished=None) -> None:
        self._composing = False
        self._composition_finished = on_finished

    def is_composing(self) -> bool:
        return self._composing

    def inputMethodEvent(self, event) -> None:
        # 先更新状态：super() 内部发出的 textChanged 需要看到最新的组合状态
        was = self._composing
        self._composing = bool(event.preeditString())
        super().inputMethodEvent(event)
        if was and not self._composing and self._composition_finished is not None:
            self._composition_finished()


class CompositionLineEdit(CompositionMixin, QLineEdit):
    def __init__(self, on_finished=None, parent=None):
        super().__init__(parent)
        self._init_composition(on_finished)


class CompositionTextEdit(CompositionMixin, QTextEdit):
    def __init__(self, on_finished=None, parent=None):
        super().__init__(parent)
        self._init_composition(on_finished)
