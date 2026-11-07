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

    def test_budget_status(self):
        self.svc.expense.set_budget(2026, 11, "1000")
        self.make_expense("2026-11-05", "350.50")
        status = self.svc.expense.budget_status(2026, 11)
        self.assertTrue(status.has_budget)
        self.assertEqual(status.spent_fen, 35050)
        self.assertEqual(status.remaining_fen, 64950)
        self.assertAlmostEqual(status.percent, 35.05, places=2)

    def test_month_trend_fills_missing_months(self):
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


if __name__ == "__main__":
    unittest.main()
