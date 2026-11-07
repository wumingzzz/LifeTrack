"""时间记录模块测试：统计、跨午夜、重叠、未记录时间、持久化。"""
from datetime import date, datetime, timedelta
import unittest

from lifetrack.services.time_service import ValidationError
from tests.base import ServiceTestCase


class TimeEntryTest(ServiceTestCase):
    def test_total_3_5_hours(self):
        self.make_time("2026-11-05", "09:00", "11:00", "学习")
        self.make_time("2026-11-05", "14:00", "15:30", "科研", self.time_category("科研"))
        summary = self.svc.time.day_summary(date(2026, 11, 5))
        self.assertEqual(summary.total_minutes, 210)
        self.assertEqual(len(summary.timeline), 2)

    def test_category_totals(self):
        self.make_time("2026-11-05", "09:00", "11:00", "学习")
        self.make_time("2026-11-05", "14:00", "15:30", "科研", self.time_category("科研"))
        self.make_time("2026-11-05", "16:00", "17:00", "学习")
        summary = self.svc.time.day_summary(date(2026, 11, 5))
        values = {name: minutes for name, minutes, _ in summary.by_category}
        self.assertEqual(values["学习"], 180)
        self.assertEqual(values["科研"], 90)

    def test_midnight_split(self):
        entry_id = self.make_time("2026-11-07", "23:30", "00:30", "夜间工作")
        entry = self.svc.time_repo.get(entry_id)
        self.assertEqual(entry.minutes, 60)
        day1 = self.svc.time.day_summary(date(2026, 11, 7))
        day2 = self.svc.time.day_summary(date(2026, 11, 8))
        self.assertEqual(day1.total_minutes, 30)
        self.assertEqual(day2.total_minutes, 30)
        total, _, daily = self.svc.time.range_summary(date(2026, 11, 7), date(2026, 11, 8))
        self.assertEqual(total, 60)
        self.assertEqual(daily["2026-11-07"], 30)
        self.assertEqual(daily["2026-11-08"], 30)

    def test_overlap_rejected(self):
        self.make_time("2026-11-05", "09:00", "11:00")
        with self.assertRaises(ValidationError):
            self.make_time("2026-11-05", "10:00", "12:00")

    def test_adjacent_allowed(self):
        self.make_time("2026-11-05", "09:00", "11:00")
        self.make_time("2026-11-05", "11:00", "12:00")
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 180)

    def test_invalid_interval(self):
        with self.assertRaises(ValidationError):
            self.svc.time.save_entry(
                datetime(2026, 11, 5, 12, 0), datetime(2026, 11, 5, 11, 0), "倒序", None
            )

    def test_rejects_expense_category_as_time(self):
        expense_category = self.expense_category("餐饮")
        with self.assertRaises(ValidationError):
            self.svc.time.save_entry(
                datetime(2026, 11, 5, 9, 0),
                datetime(2026, 11, 5, 10, 0),
                "分类错误",
                expense_category,
            )
        with self.assertRaises(ValidationError):
            self.svc.time.start_timer("分类错误", expense_category)

    def test_update_entry(self):
        entry_id = self.make_time("2026-11-05", "09:00", "11:00")
        self.svc.time.save_entry(
            datetime(2026, 11, 5, 9, 0),
            datetime(2026, 11, 5, 12, 0),
            "学习（延长）",
            self.time_category("学习"),
            entry_id=entry_id,
        )
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 180)
        self.assertEqual(len(self.svc.time.day_summary(date(2026, 11, 5)).entries), 1)

    def test_delete_updates_stats(self):
        entry_id = self.make_time("2026-11-05", "09:00", "11:00")
        self.svc.time.delete_entry(entry_id)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 0)

    def test_unrecorded_minutes_not_full_day(self):
        self.make_time("2026-11-05", "09:00", "11:00")
        summary = self.svc.time.day_summary(date(2026, 11, 5))
        self.assertEqual(summary.elapsed_minutes, 1440)
        self.assertEqual(summary.unrecorded_minutes, 1440 - 120)
        future = self.svc.time.day_summary(date(2099, 1, 1))
        self.assertEqual(future.unrecorded_minutes, 0)

    def test_unrecorded_today_uses_elapsed(self):
        now = datetime(2026, 11, 5, 15, 0)
        summary = self.svc.time.day_summary(date(2026, 11, 5), now=now)
        self.assertEqual(summary.elapsed_minutes, 900)
        self.make_time("2026-11-05", "09:00", "11:00")
        summary = self.svc.time.day_summary(date(2026, 11, 5), now=now)
        self.assertEqual(summary.unrecorded_minutes, 780)

    def test_persistence(self):
        self.make_time("2026-11-05", "09:00", "11:00")
        path = self.db_path
        self.svc.close()
        from lifetrack.services import Services

        self.svc = Services.create(path)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 120)

    def test_timer_flow(self):
        category = self.time_category("学习")
        self.svc.time.start_timer("写论文", category)
        state = self.svc.time.timer_state()
        self.assertTrue(state.running)
        self.svc.time.pause_timer()
        state = self.svc.time.timer_state()
        self.assertFalse(state.running)
        self.svc.time.resume_timer()
        self.assertTrue(self.svc.time.timer_state().running)
        created, trimmed, capped = self.svc.time.stop_timer()
        self.assertEqual(len(created), 1)
        self.assertEqual(trimmed, 0)
        self.assertFalse(capped)
        self.assertFalse(self.svc.time.timer_state().running)
        self.assertEqual(len(self.svc.time_repo.list_for_day(date.today())), 1)

    def test_timer_persists_after_restart(self):
        category = self.time_category("学习")
        self.svc.time.start_timer("断点续计", category)
        path = self.db_path
        self.svc.close()
        from lifetrack.services import Services

        self.svc = Services.create(path)
        state = self.svc.time.timer_state()
        self.assertTrue(state.running)
        self.assertEqual(state.title, "断点续计")

    def test_timer_stop_trims_overlap(self):
        category = self.time_category("学习")
        now = datetime.now().replace(second=0, microsecond=0)
        self.svc.time.save_entry(
            now - timedelta(minutes=15), now - timedelta(minutes=5), "已有记录", category
        )
        state = self.svc.time_repo.get_timer()
        state.title = "冲突计时"
        state.category_id = category
        state.accumulated_seconds = 20 * 60
        state.started_at = None
        state.is_paused = True
        self.svc.time_repo.save_timer(state)

        created, trimmed, capped = self.svc.time.stop_timer()
        self.assertEqual(trimmed, 10)
        self.assertFalse(capped)
        self.assertEqual(len(created), 2)
        total = sum(self.svc.time_repo.get(entry_id).minutes for entry_id in created)
        self.assertEqual(total, 10)
        titles = {self.svc.time_repo.get(entry_id).title for entry_id in created}
        self.assertEqual(titles, {"冲突计时"})

    def test_timer_trimmed_minutes_only_counts_real_overlap(self):
        category = self.time_category("学习")
        now = datetime.now().replace(second=0, microsecond=0)
        # 已有一条 60 分钟记录，只与 30 分钟计时重叠 20 分钟
        self.svc.time.save_entry(
            now - timedelta(minutes=20), now + timedelta(minutes=40), "长记录", category
        )
        state = self.svc.time_repo.get_timer()
        state.title = "短计时"
        state.category_id = category
        state.accumulated_seconds = 30 * 60
        state.started_at = None
        state.is_paused = True
        self.svc.time_repo.save_timer(state)

        created, trimmed, capped = self.svc.time.stop_timer()
        self.assertEqual(trimmed, 20)
        self.assertFalse(capped)
        self.assertEqual(len(created), 1)
        self.assertEqual(self.svc.time_repo.get(created[0]).minutes, 10)

    def test_timer_stop_splits_over_24_hours(self):
        """超过 24 小时的计时必须完整保留，按自然日拆分而不是丢弃超出的部分。"""
        category = self.time_category("学习")
        state = self.svc.time_repo.get_timer()
        state.title = "忘记关闭的计时"
        state.category_id = category
        state.accumulated_seconds = 25 * 3600
        state.started_at = None
        state.is_paused = True
        self.svc.time_repo.save_timer(state)

        created, trimmed, split = self.svc.time.stop_timer()
        self.assertTrue(split)
        self.assertEqual(trimmed, 0)
        # stop_timer 按「现在」倒推，午夜附近会跨 3 个自然日；只要求确实拆分且时长守恒
        self.assertGreaterEqual(len(created), 2)
        total = sum(self.svc.time_repo.get(entry_id).minutes for entry_id in created)
        self.assertEqual(total, 25 * 60)
        self.assertEqual(self.svc.time.timer_state().title, "")

    def test_timer_keeps_schedule_link(self):
        category = self.time_category("学习")
        schedule_id = self.svc.schedule.save(
            date.today(), "写论文", "09:00", "11:00", category
        )
        self.svc.time.start_timer(
            "写论文", category, schedule_id=schedule_id, occurrence_date=str(date.today())
        )
        self.svc.time.pause_timer()
        state = self.svc.time_repo.get_timer()
        state.accumulated_seconds = 30 * 60
        self.svc.time_repo.save_timer(state)
        created, _, _ = self.svc.time.stop_timer()
        entry = self.svc.time_repo.get(created[0])
        self.assertEqual(entry.schedule_id, schedule_id)
        self.assertEqual(entry.occurrence_date, str(date.today()))


if __name__ == "__main__":
    unittest.main()
