"""月历网格与标记：固定 6 行、周一开始、只有带标记的日期才被强调。"""
from __future__ import annotations

import unittest
from datetime import date

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication

from lifetrack.ui.month_calendar import HEADER_H, ROWS, MonthCalendar, month_weeks

_app = QApplication.instance() or QApplication([])


class MonthWeeksTest(unittest.TestCase):
    def test_grid_is_six_full_weeks_starting_monday(self):
        weeks = month_weeks(2026, 11)
        self.assertEqual(len(weeks), ROWS)
        self.assertTrue(all(len(week) == 7 for week in weeks))
        flat = [day for week in weeks for day in week]
        self.assertEqual(len(flat), 42)
        self.assertEqual(flat[0], date(2026, 10, 26))  # 2026-11-01 是周日，回退到周一
        self.assertEqual(flat[0].weekday(), 0)
        self.assertEqual(flat[-1], date(2026, 12, 6))
        # 连续、不跳日
        for before, after in zip(flat, flat[1:]):
            self.assertEqual((after - before).days, 1)

    def test_leap_february(self):
        flat = [day for week in month_weeks(2028, 2) for day in week]
        self.assertIn(date(2028, 2, 29), flat)
        self.assertEqual(flat[0].weekday(), 0)


class MonthCalendarWidgetTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cal = MonthCalendar()
        self.cal.resize(280, HEADER_H + ROWS * 26 + 4)
        self.cal.set_month(2026, 11)
        self.clicked: list[date] = []
        self.cal.clicked.connect(self.clicked.append)

    def tearDown(self) -> None:
        self.cal.close()

    def _point(self, day: date) -> QPointF:
        weeks = month_weeks(2026, 11)
        for row, week in enumerate(weeks):
            for col, cell in enumerate(week):
                if cell == day:
                    width = self.cal.width() / 7
                    return QPointF(col * width + width / 2, HEADER_H + row * 26 + 13)
        raise AssertionError("日期不在网格里")

    def test_click_emits_date(self):
        point = self._point(date(2026, 11, 11))
        event = QMouseEvent(
            QMouseEvent.MouseButtonRelease,
            point,
            point,
            point,
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(self.cal, event)
        self.assertEqual(self.clicked, [date(2026, 11, 11)])

    def test_marks_accept_dates_and_strings(self):
        self.cal.set_marks([date(2026, 11, 11), "2026-11-12"])
        self.assertEqual(self.cal.marks(), {"2026-11-11", "2026-11-12"})

    def test_keyboard_moves_by_day_and_week(self):
        self.cal.set_selected(date(2026, 11, 11))
        self.cal.keyPressEvent(self._key(Qt.Key_Right))
        self.cal.keyPressEvent(self._key(Qt.Key_Down))
        self.assertEqual(self.clicked, [date(2026, 11, 12), date(2026, 11, 19)])

    def _key(self, key):
        from PyQt5.QtGui import QKeyEvent

        return QKeyEvent(QKeyEvent.KeyPress, key, Qt.NoModifier)


if __name__ == "__main__":
    unittest.main()
