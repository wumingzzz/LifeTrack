"""习惯模块测试：连续天数、完成率、取消打卡、跨月、停用。"""
from datetime import date, timedelta
import unittest

from tests.base import ServiceTestCase


class HabitTest(ServiceTestCase):
    def test_streak_three_days(self):
        habit_id = self.make_habit(created_at="2026-11-01")
        for day in ("2026-11-05", "2026-11-06", "2026-11-07"):
            self.svc.habit.toggle(habit_id, date.fromisoformat(day))
        self.assertEqual(self.svc.habit.streak(habit_id, date(2026, 11, 7)), 3)
        self.assertEqual(self.svc.habit.longest_streak(habit_id), 3)

    def test_rate_five_of_seven(self):
        habit_id = self.make_habit(created_at="2026-10-01")
        for day in ("2026-11-01", "2026-11-02", "2026-11-03", "2026-11-05", "2026-11-07"):
            self.svc.habit.toggle(habit_id, date.fromisoformat(day))
        rate = self.svc.habit.rate(habit_id, date(2026, 11, 1), date(2026, 11, 7))
        self.assertAlmostEqual(rate, 5 / 7 * 100, places=1)
        self.assertAlmostEqual(rate, 71.428, places=2)

    def test_cancel_updates_counts(self):
        habit_id = self.make_habit(created_at="2026-11-01")
        for day in ("2026-11-05", "2026-11-06", "2026-11-07"):
            self.svc.habit.toggle(habit_id, date.fromisoformat(day))
        self.svc.habit.toggle(habit_id, date(2026, 11, 6))  # 取消中间一天
        self.assertFalse(self.svc.habit_repo.get_log(habit_id, date(2026, 11, 6)))
        self.assertEqual(self.svc.habit.total_done(habit_id), 2)
        self.assertEqual(self.svc.habit.streak(habit_id, date(2026, 11, 7)), 1)

    def test_cross_month_streak(self):
        habit_id = self.make_habit(created_at="2026-10-01")
        for day in ("2026-10-30", "2026-10-31", "2026-11-01", "2026-11-02"):
            self.svc.habit.toggle(habit_id, date.fromisoformat(day))
        self.assertEqual(self.svc.habit.streak(habit_id, date(2026, 11, 2)), 4)

    def test_streak_grace_today(self):
        habit_id = self.make_habit(created_at="2026-11-01")
        for day in ("2026-11-05", "2026-11-06"):
            self.svc.habit.toggle(habit_id, date.fromisoformat(day))
        # 11-07 尚未打卡，连续天数仍显示 2
        self.assertEqual(self.svc.habit.streak(habit_id, date(2026, 11, 7)), 2)

    def test_deactivate_keeps_history(self):
        habit_id = self.make_habit(created_at="2026-11-01")
        self.svc.habit.toggle(habit_id, date(2026, 11, 5))
        self.svc.habit.set_active(habit_id, False)
        self.assertEqual(self.svc.habit.total_done(habit_id), 1)
        self.assertEqual(self.svc.habit.summaries(date(2026, 11, 7)), [])
        self.assertEqual(len(self.svc.habit.summaries(date(2026, 11, 7), include_inactive=True)), 1)

    def test_independent_habits(self):
        read = self.make_habit("阅读", created_at="2026-11-01")
        run = self.make_habit("运动", created_at="2026-11-01")
        self.svc.habit.toggle(read, date(2026, 11, 5))
        self.svc.habit.toggle(run, date(2026, 11, 6))
        self.assertEqual(self.svc.habit.total_done(read), 1)
        self.assertEqual(self.svc.habit.total_done(run), 1)
        # 阅读在 11-06 没有打卡，截至 11-07 的连续天数为 0；运动为 1，两者互不影响
        self.assertEqual(self.svc.habit.streak(read, date(2026, 11, 7)), 0)
        self.assertEqual(self.svc.habit.streak(run, date(2026, 11, 7)), 1)

    def test_today_progress(self):
        a = self.make_habit("阅读")
        self.make_habit("运动")
        self.svc.habit.toggle(a, date.today())
        self.assertEqual(self.svc.habit.today_progress(date.today()), (1, 2))

    def test_delete_habit_removes_logs(self):
        habit_id = self.make_habit()
        self.svc.habit.toggle(habit_id, date.today())
        self.svc.habit.delete(habit_id)
        self.assertEqual(
            self.svc.db.scalar("SELECT COUNT(*) FROM habit_logs WHERE habit_id = ?", (habit_id,), 0), 0
        )

    def test_invalid_habit_color_rejected(self):
        with self.assertRaises(ValueError):
            self.svc.habit.create("坏颜色", "✅", "red")

    def test_heatmap_is_week_aligned(self):
        """热力图按周列排：98 格、周一开头、本周周日结尾、中间不断档。"""
        habit_id = self.make_habit(created_at="2026-08-01")
        end = date(2026, 11, 10)  # 周二
        days = self.svc.habit.heatmap(habit_id, weeks=14, end=end)
        self.assertEqual(len(days), 98)
        self.assertEqual(days[0][0].weekday(), 0)  # 周一
        self.assertEqual(days[-1][0].weekday(), 6)  # 周日
        self.assertEqual(days[0][0], date(2026, 8, 10))
        self.assertEqual(days[-1][0], date(2026, 11, 15))
        self.assertIn(end, [day[0] for day in days])  # 今天在窗口内
        self.assertTrue(
            all(day[0] - prev[0] == timedelta(days=1) for prev, day in zip(days, days[1:]))
        )

    def test_heatmap_marks_done_days(self):
        habit_id = self.make_habit(created_at="2026-08-01")
        self.svc.habit.toggle(habit_id, date(2026, 11, 9))
        days = dict(self.svc.habit.heatmap(habit_id, weeks=2, end=date(2026, 11, 10)))
        self.assertEqual(len(days), 14)
        self.assertTrue(days[date(2026, 11, 9)])
        self.assertFalse(days[date(2026, 11, 10)])

    def test_summaries_match_individual_queries(self):
        first = self.make_habit("习惯一")
        second = self.make_habit("习惯二")
        for day in (1, 2, 3):
            self.svc.habit.toggle(first, date(2026, 11, day))
        self.svc.habit.toggle(second, date(2026, 11, 5))
        snapshot = date(2026, 11, 6)
        summaries = {
            habit.name: habit
            for habit in self.svc.habit.summaries(snapshot, include_inactive=True)
        }
        for habit_id, name in ((first, "习惯一"), (second, "习惯二")):
            habit = summaries[name]
            self.assertEqual(habit.streak, self.svc.habit_repo.streak(habit_id, snapshot))
            self.assertEqual(habit.total_done, self.svc.habit_repo.done_count(habit_id))
            self.assertEqual(
                habit.done_today,
                snapshot.isoformat() in self.svc.habit_repo.done_dates(habit_id),
            )


if __name__ == "__main__":
    unittest.main()
