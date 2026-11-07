"""日记模块测试：保存读取、修改不重复、搜索、持久化。"""
from datetime import date
import unittest

from tests.base import ServiceTestCase


class DiaryTest(ServiceTestCase):
    def test_save_and_load(self):
        day = date(2026, 11, 5)
        self.svc.diary.save(day, "忙碌的一天", "今天完成了项目初稿。", "happy")
        entry = self.svc.diary.load(day)
        self.assertEqual(entry.title, "忙碌的一天")
        self.assertEqual(entry.content, "今天完成了项目初稿。")
        self.assertEqual(entry.mood, "happy")

    def test_update_does_not_duplicate(self):
        day = date(2026, 11, 5)
        self.svc.diary.save(day, "标题", "第一版")
        self.svc.diary.save(day, "标题", "第二版")
        self.svc.diary.save(day, "新标题", "第三版")
        count = self.svc.db.scalar("SELECT COUNT(*) FROM diaries")
        self.assertEqual(count, 1)
        self.assertEqual(self.svc.diary.load(day).content, "第三版")

    def test_empty_content_removes_entry(self):
        day = date(2026, 11, 5)
        self.svc.diary.save(day, "标题", "内容")
        self.assertFalse(self.svc.diary.save(day, "", "", ""))
        self.assertIsNone(self.svc.diary.load(day))

    def test_mood_only_entry_is_kept(self):
        day = date(2026, 11, 5)
        self.assertTrue(self.svc.diary.save(day, "", "", "happy"))
        entry = self.svc.diary.load(day)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.mood, "happy")
        self.assertTrue(self.svc.diary.has_entry(day))
        self.assertEqual([item.date for item in self.svc.diary.recent()], ["2026-11-05"])
        self.assertEqual(self.svc.diary.count(), 1)

    def test_search(self):
        self.svc.diary.save(date(2026, 11, 1), "读书笔记", "读完了《深度工作》，收获很大。")
        self.svc.diary.save(date(2026, 11, 2), "运动", "跑步 5 公里。")
        results = self.svc.diary.search("深度工作")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].date, "2026-11-01")
        self.assertEqual(len(self.svc.diary.search("跑步")), 1)
        self.assertEqual(len(self.svc.diary.search("不存在的关键词")), 0)

    def test_search_special_characters(self):
        self.svc.diary.save(date(2026, 11, 1), "100% 完成", "进度 100%")
        self.assertEqual(len(self.svc.diary.search("100%")), 1)
        self.assertEqual(len(self.svc.diary.search("_")), 0)

    def test_persistence(self):
        self.svc.diary.save(date(2026, 11, 5), "标题", "关机也不会丢")
        path = self.db_path
        self.svc.close()
        from lifetrack.services import Services

        self.svc = Services.create(path)
        self.assertEqual(self.svc.diary.load(date(2026, 11, 5)).content, "关机也不会丢")

    def test_diary_streak(self):
        for day in ("2026-11-05", "2026-11-06", "2026-11-07"):
            self.svc.diary.save(date.fromisoformat(day), "", "记录")
        self.assertEqual(self.svc.diary.streak(date(2026, 11, 7)), 3)


if __name__ == "__main__":
    unittest.main()
