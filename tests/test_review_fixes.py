"""代码审查修复的回归测试。

覆盖本次审查发现并修复的缺陷，防止回退：
- 日记清空不再硬删除，而是进回收站
- 日记/习惯连续天数不再有隐性条数上限
- 时间统计重叠检测用扫描线，嵌套重叠不漏算
- 上一对比周期对自然月返回上一个完整自然月
- 按天裁剪取整与按天拆分口径一致
- 删光分类后重启不再复活默认分类
"""
from datetime import date, datetime, timedelta
import unittest

from lifetrack.services.stats_service import StatsService
from lifetrack.utils import clip_minutes_to_day, split_interval_by_day
from tests.base import ServiceTestCase


class DiaryClearToTrashTest(ServiceTestCase):
    def test_clear_goes_to_trash_not_hard_delete(self):
        day = date(2026, 11, 5)
        self.svc.diary.save(day, "标题", "一段会被误删的内容")
        # 清空（模拟误按 Ctrl+A 后删除，触发自动保存）应当进回收站
        self.assertFalse(self.svc.diary.save(day, "", "", ""))
        self.assertIsNone(self.svc.diary.load(day))
        trash_items = self.svc.trash.list()
        self.assertEqual(len(trash_items), 1)
        self.assertEqual(trash_items[0].entity, "diary")
        # 能从回收站恢复
        restored = self.svc.trash.restore(trash_items[0].id)
        self.assertEqual(restored, "diary")
        self.assertEqual(self.svc.diary.load(day).content, "一段会被误删的内容")

    def test_clear_nonexistent_is_noop(self):
        day = date(2026, 11, 5)
        self.assertFalse(self.svc.diary.save(day, "", "", ""))
        self.assertEqual(self.svc.trash.count(), 0)


class StreakNoHardLimitTest(ServiceTestCase):
    def test_diary_streak_beyond_400(self):
        start = date(2025, 9, 1)
        for i in range(405):
            self.svc.diary.save(start + timedelta(days=i), "", "记录")
        as_of = start + timedelta(days=404)
        self.assertEqual(self.svc.diary.streak(as_of), 405)

    def test_habit_streak_beyond_800(self):
        habit_id = self.make_habit(created_at="2024-01-01")
        start = date(2025, 1, 1)
        for i in range(805):
            self.svc.habit_repo.set_done(habit_id, start + timedelta(days=i), True)
        as_of = start + timedelta(days=804)
        self.assertEqual(self.svc.habit.streak(habit_id, as_of), 805)


class OverlapScanlineTest(ServiceTestCase):
    def test_nested_overlap_is_counted(self):
        category = self.time_category("学习")
        # A[0,100] 包裹 B[10,20] 与 C[30,40]；B、C 互不重叠。
        # 旧的「只比相邻两条」会漏算 A 与 C 的重叠，只得到 10。
        self.svc.time.save_entry(
            datetime(2026, 11, 5, 0, 0), datetime(2026, 11, 5, 1, 40), "A", category, allow_conflict=True
        )
        self.svc.time.save_entry(
            datetime(2026, 11, 5, 0, 10), datetime(2026, 11, 5, 0, 20), "B", category, allow_conflict=True
        )
        self.svc.time.save_entry(
            datetime(2026, 11, 5, 0, 30), datetime(2026, 11, 5, 0, 40), "C", category, allow_conflict=True
        )
        summary = self.svc.time.day_summary(date(2026, 11, 5))
        self.assertEqual(summary.overlap_minutes, 20)


class PreviousPeriodTest(unittest.TestCase):
    def test_natural_month_returns_previous_month(self):
        self.assertEqual(
            StatsService.previous_period(date(2026, 11, 1), date(2026, 11, 30)),
            (date(2026, 10, 1), date(2026, 10, 31)),
        )

    def test_natural_month_crosses_year(self):
        self.assertEqual(
            StatsService.previous_period(date(2026, 1, 1), date(2026, 1, 31)),
            (date(2025, 12, 1), date(2025, 12, 31)),
        )

    def test_week_uses_sliding_window(self):
        self.assertEqual(
            StatsService.previous_period(date(2026, 11, 2), date(2026, 11, 8)),
            (date(2026, 10, 26), date(2026, 11, 1)),
        )


class ClipMinutesConsistencyTest(unittest.TestCase):
    def test_clip_matches_split_by_day(self):
        start = datetime(2026, 11, 5, 23, 0, 30)
        end = datetime(2026, 11, 6, 0, 30, 30)
        by_day = {d: m for d, m in split_interval_by_day(start, end)}
        self.assertEqual(
            clip_minutes_to_day(start, end, date(2026, 11, 5)), by_day["2026-11-05"]
        )
        self.assertEqual(
            clip_minutes_to_day(start, end, date(2026, 11, 6)), by_day["2026-11-06"]
        )


class CategorySeedTest(ServiceTestCase):
    def test_clearing_all_categories_does_not_reseed(self):
        for category in list(self.svc.categories.list("time")) + list(
            self.svc.categories.list("expense")
        ):
            self.svc.categories.delete(category.id)
        self.assertEqual(self.svc.db.scalar("SELECT COUNT(*) FROM categories"), 0)

        path = self.db_path
        self.svc.close()
        from lifetrack.services import Services

        self.svc = Services.create(path)
        self.assertEqual(self.svc.db.scalar("SELECT COUNT(*) FROM categories"), 0)

    def test_existing_categories_get_marker_without_reseed(self):
        # 模拟老库：删除标记但分类还在；重启只补标记，不重复种入
        self.svc.db.execute("DELETE FROM settings WHERE key = 'categories_seeded'")
        before = {c.name for c in self.svc.categories.list("time")}

        path = self.db_path
        self.svc.close()
        from lifetrack.services import Services

        self.svc = Services.create(path)

        after = {c.name for c in self.svc.categories.list("time")}
        self.assertEqual(before, after)
        self.assertIsNotNone(
            self.svc.db.scalar("SELECT value FROM settings WHERE key = 'categories_seeded'")
        )


if __name__ == "__main__":
    unittest.main()
