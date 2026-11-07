"""金额与日期工具测试。"""
from datetime import date, datetime
import unittest

from lifetrack.utils import (
    format_money,
    format_minutes,
    month_bounds,
    parse_amount_to_fen,
    split_interval_by_day,
    week_bounds,
)


class MoneyTest(unittest.TestCase):
    def test_parse_integer_and_decimal(self):
        self.assertEqual(parse_amount_to_fen("20"), 2000)
        self.assertEqual(parse_amount_to_fen("15.5"), 1550)
        self.assertEqual(parse_amount_to_fen("15.50"), 1550)
        self.assertEqual(parse_amount_to_fen("¥ 12.34"), 1234)
        self.assertEqual(parse_amount_to_fen("0.01"), 1)

    def test_sum_is_exact(self):
        total = parse_amount_to_fen("20") + parse_amount_to_fen("15.50")
        self.assertEqual(total, 3550)
        self.assertEqual(format_money(total), "¥35.50")

    def test_no_float_drift(self):
        total = sum(parse_amount_to_fen("0.1") for _ in range(10))
        self.assertEqual(total, 100)
        self.assertEqual(format_money(total), "¥1.00")

    def test_invalid_amounts(self):
        for text in ("", "abc", "-5", "1.234", "0", "1e3"):
            with self.assertRaises(ValueError, msg=text):
                parse_amount_to_fen(text)


class DateUtilTest(unittest.TestCase):
    def test_split_midnight(self):
        start = datetime(2026, 11, 7, 23, 30)
        end = datetime(2026, 11, 8, 0, 30)
        self.assertEqual(
            split_interval_by_day(start, end), [("2026-11-07", 30), ("2026-11-08", 30)]
        )

    def test_month_bounds_leap_year(self):
        self.assertEqual(month_bounds(2024, 2), (date(2024, 2, 1), date(2024, 2, 29)))
        self.assertEqual(month_bounds(2026, 2), (date(2026, 2, 1), date(2026, 2, 28)))

    def test_week_bounds(self):
        start, end = week_bounds(date(2026, 11, 7))  # 周六
        self.assertEqual(start, date(2026, 11, 2))
        self.assertEqual(end, date(2026, 11, 8))

    def test_format_minutes(self):
        self.assertEqual(format_minutes(210), "3 小时 30 分钟")
        self.assertEqual(format_minutes(120), "2 小时")
        self.assertEqual(format_minutes(45), "45 分钟")
        self.assertEqual(format_minutes(0), "0 分钟")


if __name__ == "__main__":
    unittest.main()
