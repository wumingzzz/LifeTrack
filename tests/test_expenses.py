"""花销模块测试：金额精度、增删改、预算、筛选。"""
from datetime import date
import unittest

from lifetrack.services.expense_service import ExpenseValidationError
from tests.base import ServiceTestCase


class ExpenseTest(ServiceTestCase):
    def test_day_total_35_50(self):
        self.make_expense("2026-11-05", "20")
        self.make_expense("2026-11-05", "15.50", category=self.expense_category("交通"))
        summary = self.svc.expense.day_summary(date(2026, 11, 5))
        self.assertEqual(summary.total_fen, 3550)
        self.assertEqual(len(summary.entries), 2)

    def test_invalid_amount_keeps_data(self):
        with self.assertRaises(ExpenseValidationError):
            self.make_expense("2026-11-05", "abc")
        self.assertEqual(self.svc.expense.day_summary(date(2026, 11, 5)).total_fen, 0)

    def test_category_breakdown(self):
        self.make_expense("2026-11-05", "20", category=self.expense_category("餐饮"))
        self.make_expense("2026-11-05", "30", category=self.expense_category("餐饮"))
        self.make_expense("2026-11-05", "15.50", category=self.expense_category("交通"))
        summary = self.svc.expense.day_summary(date(2026, 11, 5))
        values = {name: fen for name, fen, _ in summary.by_category}
        self.assertEqual(values["餐饮"], 5000)
        self.assertEqual(values["交通"], 1550)

    def test_update_and_delete_refresh_stats(self):
        expense_id = self.make_expense("2026-11-05", "20")
        self.svc.expense.update(expense_id, date(2026, 11, 5), "25.5", self.expense_category("购物"))
        self.assertEqual(self.svc.expense.day_summary(date(2026, 11, 5)).total_fen, 2550)
        self.svc.expense.delete(expense_id)
        self.assertEqual(self.svc.expense.day_summary(date(2026, 11, 5)).total_fen, 0)

    def test_month_summary_and_filter(self):
        self.make_expense("2026-10-31", "100")
        self.make_expense("2026-11-01", "20")
        self.make_expense("2026-11-30", "30.5")
        self.make_expense("2026-12-01", "40")
        summary = self.svc.expense.month_summary(2026, 11)
        self.assertEqual(summary["total_fen"], 5050)
        self.assertEqual(summary["days"], 30)
        food = self.expense_category("餐饮")
        rows = self.svc.expense_repo.list_range(
            date(2026, 11, 1), date(2026, 11, 30), category_id=food
        )
        self.assertEqual(len(rows), 2)

    def test_month_summary_derived_views_match_repo(self):
        self.make_expense("2026-11-01", "20")
        self.make_expense("2026-11-30", "30.5")
        start, end = date(2026, 11, 1), date(2026, 11, 30)
        summary = self.svc.expense.month_summary(2026, 11)
        self.assertEqual(
            [row.id for row in summary["entries"]],
            [row.id for row in self.svc.expense_repo.list_range(start, end)],
        )
        self.assertEqual(
            summary["by_category"],
            [
                (name, amount, color)
                for _cid, name, color, amount in self.svc.expense_repo.by_category(start, end)
            ],
        )
        self.assertEqual(summary["daily"], self.svc.expense_repo.daily_totals(start, end))

    def test_budget_status_reuses_spent(self):
        self.svc.expense.set_budget(2026, 11, "1000")
        self.make_expense("2026-11-05", "350.50")
        status = self.svc.expense.budget_status(2026, 11, 35050)
        self.assertEqual(status.spent_fen, 35050)
        self.assertEqual(status.remaining_fen, 64950)
        self.assertAlmostEqual(status.percent, 35.05, places=2)

    def test_budget_status(self):
        self.svc.expense.set_budget(2026, 11, "1000")
        self.make_expense("2026-11-05", "350.50")
        status = self.svc.expense.budget_status(2026, 11)
        self.assertTrue(status.has_budget)
        self.assertEqual(status.spent_fen, 35050)
        self.assertEqual(status.remaining_fen, 64950)
        self.assertAlmostEqual(status.percent, 35.05, places=2)

    def test_month_trend_fills_missing_months(self):
        self.make_expense("2026-08-31", "99")
        self.make_expense("2026-10-05", "10")
        trend = self.svc.expense.month_trend(3, until=date(2026, 11, 15))
        self.assertEqual([key for key, _ in trend], ["2026-09", "2026-10", "2026-11"])
        self.assertEqual(trend[0][1], 0)
        self.assertEqual(trend[1][1], 1000)
        self.assertEqual(trend[2][1], 0)

    def test_budget_clear(self):
        self.svc.expense.set_budget(2026, 11, "1000")
        self.svc.expense.set_budget(2026, 11, "")
        self.assertIsNone(self.svc.expense.budget_status(2026, 11).budget_fen)


class ExpenseYearSummaryTest(ServiceTestCase):
    def test_past_year_groups_by_month(self):
        self.make_expense("2025-01-05", "100")
        self.make_expense("2025-01-20", "50")
        self.make_expense("2025-07-01", "200")
        year = self.svc.expense.year_summary(2025)
        self.assertEqual(year.total_fen, 35000)
        self.assertEqual(year.count, 3)
        self.assertEqual(year.months[0], 15000)
        self.assertEqual(year.months[6], 20000)
        self.assertEqual(sum(year.months), 35000)
        self.assertEqual(year.elapsed_months, 12)
        self.assertEqual(year.average_fen, 35000 // 12)
        self.assertEqual(year.end, date(2025, 12, 31))

    def test_current_year_stops_today(self):
        today = date.today()
        # 1 月 1 日当天两条记录会同属 1 月，因此月累计需要按实际日期动态期望
        self.make_expense(date(today.year, 1, 1).isoformat(), "120")
        self.make_expense(today.isoformat(), "30")
        year = self.svc.expense.year_summary(today.year)
        self.assertEqual(year.end, today)
        self.assertEqual(year.elapsed_months, today.month)
        self.assertEqual(year.total_fen, 15000)
        self.assertEqual(year.average_fen, 15000 // today.month)
        self.assertEqual(len(year.month_series()), today.month)
        self.assertEqual(year.month_series()[-1][0], f"{today.month} 月")
        self.assertEqual(year.month_series()[-1][1], 15000 if today.month == 1 else 3000)

    def test_compares_same_period_last_year(self):
        today = date.today()
        prev_year = today.year - 1
        self.make_expense(date(prev_year, 1, 1).isoformat(), "100")
        self.make_expense(today.isoformat(), "150")
        year = self.svc.expense.year_summary(today.year)
        self.assertEqual(year.prev_total_fen, 10000)
        self.assertAlmostEqual(year.delta_percent, 50.0, places=2)
        self.assertEqual(year.prev_start, date(prev_year, 1, 1))

    def test_past_year_compares_full_previous_year(self):
        self.make_expense("2024-12-31", "80")
        self.make_expense("2025-12-31", "100")
        year = self.svc.expense.year_summary(2025)
        self.assertEqual(year.prev_total_fen, 8000)
        self.assertAlmostEqual(year.delta_percent, 25.0, places=2)
        self.assertEqual(year.prev_end, date(2024, 12, 31))

    def test_empty_year(self):
        year = self.svc.expense.year_summary(2023)
        self.assertEqual(year.total_fen, 0)
        self.assertEqual(year.count, 0)
        self.assertEqual(year.average_fen, 0)
        self.assertIsNone(year.delta_percent)
        self.assertEqual(year.months, [0] * 12)
        self.assertFalse(year.is_current_year)

    def test_year_boundary_excludes_neighbour_years(self):
        self.make_expense("2024-12-31", "10")
        self.make_expense("2025-01-01", "20")
        self.make_expense("2025-12-31", "30")
        self.make_expense("2026-01-01", "40")
        self.assertEqual(self.svc.expense.year_summary(2025).total_fen, 5000)
        self.assertEqual(self.svc.expense.year_summary(2025).count, 2)


if __name__ == "__main__":
    unittest.main()
