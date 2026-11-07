"""日程模块测试：重复规则、跨年、状态、完成率。"""
from datetime import date
import unittest

from lifetrack.services.schedule_service import ScheduleValidationError
from tests.base import ServiceTestCase


class ScheduleTest(ServiceTestCase):
    def create(self, day="2026-11-10", title="组会", start="14:00", end="16:00", **kwargs):
        return self.svc.schedule.save(
            date.fromisoformat(day), title, start, end, kwargs.pop("category_id", None), **kwargs
        )

    def test_create_and_query(self):
        sid = self.create()
        occ = self.svc.schedule.day_occurrences(date(2026, 11, 10))
        self.assertEqual(len(occ), 1)
        self.assertEqual(occ[0].schedule.id, sid)
        self.assertEqual(occ[0].schedule.time_text, "14:00 – 16:00")
        self.assertEqual(self.svc.schedule.day_occurrences(date(2026, 11, 11)), [])

    def test_all_day(self):
        self.create(start=None, end=None, title="生日")
        occ = self.svc.schedule.day_occurrences(date(2026, 11, 10))[0]
        self.assertTrue(occ.schedule.is_all_day)
        self.assertEqual(occ.schedule.time_text, "全天")

    def test_update_time(self):
        sid = self.create()
        self.svc.schedule.save(
            date(2026, 11, 10), "组会（改）", "15:00", "17:30", None, schedule_id=sid
        )
        occ = self.svc.schedule.day_occurrences(date(2026, 11, 10))[0]
        self.assertEqual(occ.schedule.start_time, "15:00")
        self.assertEqual(occ.schedule.title, "组会（改）")

    def test_invalid_time(self):
        with self.assertRaises(ScheduleValidationError):
            self.create(start="16:00", end="14:00")

    def test_status_done_keeps_schedule(self):
        self.create()
        occ = self.svc.schedule.day_occurrences(date(2026, 11, 10))[0]
        self.svc.schedule.set_status(occ.schedule.id, occ.date, "done")
        occ2 = self.svc.schedule.day_occurrences(date(2026, 11, 10))[0]
        self.assertEqual(occ2.status, "done")
        self.assertEqual(len(self.svc.schedule.day_occurrences(date(2026, 11, 10))), 1)

    def test_daily_recurrence(self):
        self.create(day="2026-11-10", recurrence="daily", recurrence_end=date(2026, 11, 13))
        days = {d: len(v) for d, v in self.svc.schedule.month_occurrences(2026, 11).items()}
        self.assertEqual(days.get("2026-11-10"), 1)
        self.assertEqual(days.get("2026-11-13"), 1)
        self.assertIsNone(days.get("2026-11-14"))

    def test_weekly_recurrence_cross_month(self):
        self.create(day="2026-10-28", recurrence="weekly", recurrence_end=date(2026, 11, 30))
        october = self.svc.schedule.month_occurrences(2026, 10)
        november = self.svc.schedule.month_occurrences(2026, 11)
        self.assertEqual(len(october.get("2026-10-28", [])), 1)
        self.assertEqual(len(november.get("2026-11-04", [])), 1)
        self.assertEqual(len(november.get("2026-11-25", [])), 1)
        self.assertNotIn("2026-11-26", november)

    def test_monthly_recurrence_skips_missing_day(self):
        self.create(day="2026-01-31", recurrence="monthly", recurrence_end=date(2026, 5, 31))
        self.assertTrue(self.svc.schedule.day_occurrences(date(2026, 2, 28)) == [])
        self.assertEqual(len(self.svc.schedule.day_occurrences(date(2026, 3, 31))), 1)

    def test_cross_year_navigation(self):
        self.create(day="2026-12-31", title="跨年")
        self.assertEqual(len(self.svc.schedule.month_occurrences(2026, 12).get("2026-12-31", [])), 1)
        self.assertEqual(self.svc.schedule.month_occurrences(2027, 1), {})

    def test_cancel_occurrence_not_counted(self):
        self.create(day="2026-11-10", recurrence="daily", recurrence_end=date(2026, 11, 12))
        occs = self.svc.schedule.range_occurrences(date(2026, 11, 10), date(2026, 11, 12))
        self.assertEqual(len(occs), 3)
        self.svc.schedule.set_status(occs[0].schedule.id, occs[0].date, "done")
        self.svc.schedule.set_status(occs[1].schedule.id, occs[1].date, "cancelled")
        stats = self.svc.schedule.stats(date(2026, 11, 10), date(2026, 11, 12))
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["done"], 1)
        self.assertEqual(stats["cancelled"], 1)
        self.assertAlmostEqual(stats["rate"], 50.0)

    def test_delete(self):
        sid = self.create()
        self.svc.schedule.delete(sid)
        self.assertEqual(self.svc.schedule.day_occurrences(date(2026, 11, 10)), [])


if __name__ == "__main__":
    unittest.main()
