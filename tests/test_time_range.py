"""时间页拖选条的单元级验证：纯 Qt 控件，不落库、不依赖主窗口。"""
from __future__ import annotations

import unittest

from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from lifetrack.ui.time_range import TimeRangeBar, clock_text

# 控件必须在 QApplication 之后创建；整个测试进程共用一个实例。
_app = QApplication.instance() or QApplication([])


class TimeRangeBarTest(unittest.TestCase):
    def setUp(self) -> None:
        self.bar = TimeRangeBar()
        self.bar.resize(960, 84)
        self.changes: list[tuple[int, int]] = []
        self.user_changes: list[tuple[int, int]] = []
        self.bar.rangeChanged.connect(lambda a, b: self.changes.append((a, b)))
        self.bar.userChanged.connect(lambda a, b: self.user_changes.append((a, b)))

    def tearDown(self) -> None:
        self.bar.close()

    # 直接派发事件：离屏窗口下 QTest.mouseMove 不会把移动送到自绘控件。
    def _x(self, minute: int) -> int:
        return int(self.bar._x_of(minute))

    def _y(self) -> int:
        return int(self.bar._track_rect().center().y())

    def _press(self, minute: int) -> None:
        QTest.mousePress(self.bar, Qt.LeftButton, Qt.NoModifier, QPoint(self._x(minute), self._y()))

    def _move(self, minute: int) -> None:
        point = QPointF(self._x(minute), self._y())
        QApplication.sendEvent(
            self.bar,
            QMouseEvent(
                QEvent.MouseMove, point, point, point, Qt.NoButton, Qt.LeftButton, Qt.NoModifier
            ),
        )

    def _release(self, minute: int) -> None:
        QTest.mouseRelease(self.bar, Qt.LeftButton, Qt.NoModifier, QPoint(self._x(minute), self._y()))

    # ------------------------------------------------------------ 基础
    def test_clock_text(self) -> None:
        self.assertEqual(clock_text(0), "00:00")
        self.assertEqual(clock_text(9 * 60 + 5), "09:05")
        self.assertEqual(clock_text(1439), "23:59")
        self.assertEqual(clock_text(1440), "24:00")
        self.assertEqual(clock_text(2000), "24:00")

    def test_set_range_clamps_and_keeps_minimum_span(self) -> None:
        self.bar.set_range(-60, 30)
        self.assertEqual(self.bar.range(), (0, 30))
        self.bar.set_range(23 * 60 + 50, 26 * 60)
        self.assertEqual(self.bar.range(), (1425, 1440))
        self.bar.set_range(600, 602)
        self.assertEqual(self.bar.range(), (600, 615))

    def test_set_range_keeps_programmatic_minutes(self) -> None:
        """带入日程计划时间（如 13:15）不应被 15 分钟吸附改写。"""
        self.bar.set_range(13 * 60 + 15, 14 * 60 + 45)
        self.assertEqual(self.bar.range(), (795, 885))

    def test_snap_15_minutes(self) -> None:
        self.assertEqual(self.bar._minute_at(self.bar._x_of(9 * 60 + 7)), 540)
        self.assertEqual(self.bar._minute_at(self.bar._x_of(9 * 60 + 8)), 555)
        self.assertAlmostEqual(
            self.bar._minute_at(self.bar._x_of(9 * 60 + 7), snap=False), 547, delta=1
        )
        self.assertEqual(self.bar._minute_at(-500), 0)
        self.assertEqual(self.bar._minute_at(99999), 1440)

    def test_signals_distinguish_user_changes(self) -> None:
        self.bar.set_range(600, 660)
        self.assertEqual(self.changes[-1], (600, 660))
        self.assertEqual(self.user_changes, [])
        self.bar.set_range(600, 675, user=True)
        self.assertEqual(self.user_changes[-1], (600, 675))

    # ------------------------------------------------------------ 鼠标
    def test_drag_creates_range(self) -> None:
        self._press(8 * 60)
        self.assertEqual(self.bar.range(), (480, 540))  # 单击空槽先给 1 小时
        self._move(10 * 60 + 30)
        self._release(10 * 60 + 30)
        self.assertEqual(self.bar.range(), (480, 630))
        self.assertTrue(self.user_changes)

    def test_drag_backwards_is_normalised(self) -> None:
        self._press(11 * 60)
        self._move(9 * 60)
        self._release(9 * 60)
        self.assertEqual(self.bar.range(), (540, 660))

    def test_resize_end_handle(self) -> None:
        self.bar.set_range(480, 630)
        self._press(630)
        self._move(720)
        self._release(720)
        self.assertEqual(self.bar.range(), (480, 720))

    def test_resize_start_handle(self) -> None:
        self.bar.set_range(480, 630)
        self._press(480)
        self._move(420)
        self._release(420)
        self.assertEqual(self.bar.range(), (420, 630))

    def test_drag_middle_moves_whole_range(self) -> None:
        self.bar.set_range(480, 630)
        self._press(540)
        self._move(570)
        self._release(570)
        self.assertEqual(self.bar.range(), (510, 660))

    def test_minimum_span_while_dragging(self) -> None:
        self.bar.set_range(480, 630)
        self._press(630)
        self._move(300)  # 越过起点，仍要保留 15 分钟
        self._release(300)
        start, end = self.bar.range()
        self.assertGreaterEqual(end - start, self.bar.MIN_SPAN)
        self.assertEqual(end, 495)

    # ------------------------------------------------------------ 键盘
    def test_keyboard_pan_and_adjust(self) -> None:
        self.bar.set_range(480, 630)
        self.bar.setFocus()
        QTest.keyClick(self.bar, Qt.Key_Right)
        self.assertEqual(self.bar.range(), (495, 645))
        QTest.keyClick(self.bar, Qt.Key_Left)
        self.assertEqual(self.bar.range(), (480, 630))
        QTest.keyClick(self.bar, Qt.Key_Right, Qt.ShiftModifier)
        self.assertEqual(self.bar.range(), (480, 645))
        QTest.keyClick(self.bar, Qt.Key_Home)
        self.assertEqual(self.bar.range(), (0, 165))
        QTest.keyClick(self.bar, Qt.Key_End)
        self.assertEqual(self.bar.range(), (1440 - 165, 1440))

    # ------------------------------------------------------------ 状态与绘制
    def test_busy_and_conflict_state_render(self) -> None:
        self.bar.set_busy([(600, 660, "#4B7BF0", "写论文 · 1 小时")])
        self.bar.set_now(9 * 60 + 30)
        self.bar.set_conflict(True)
        self.bar.set_range(600, 660)
        self.bar.grab()  # 触发 paintEvent，任何绘制异常都会在这里暴露
        self.assertEqual(len(self.bar._busy), 1)
        self.assertTrue(self.bar._conflict)
        self.assertEqual(self.bar._now, 570)

    def test_24_hour_endpoint(self) -> None:
        self.bar.set_range(23 * 60, 1440)
        self.assertEqual(self.bar.range(), (1380, 1440))
        self.assertEqual(clock_text(self.bar.range()[1]), "24:00")


if __name__ == "__main__":
    unittest.main()
