"""分类管理测试：新增、重名、删除后记录保留。"""
import unittest

from tests.base import ServiceTestCase


class CategoryTest(ServiceTestCase):
    def test_create_and_list(self):
        category_id = self.svc.categories.create("冥想", "#8B94A7", "time")
        names = [category.name for category in self.svc.categories.list("time")]
        self.assertIn("冥想", names)
        expense_names = [category.name for category in self.svc.categories.list("expense")]
        self.assertNotIn("冥想", expense_names)
        self.assertEqual(self.svc.categories.get(category_id).color, "#8B94A7")

    def test_duplicate_name_rejected(self):
        with self.assertRaises(ValueError):
            self.svc.categories.create("学习", "#000000", "time")

    def test_invalid_color_rejected(self):
        with self.assertRaises(ValueError):
            self.svc.categories.create("坏颜色", "red; } QWidget { }", "time")
        category_id = self.svc.categories.create("好颜色", "#4B7BF0", "time")
        with self.assertRaises(ValueError):
            self.svc.categories.update(category_id, "好颜色", "not-a-color")

    def test_same_name_across_kinds_allowed(self):
        first = self.svc.categories.create("旅行", "#4B7BF0", "time")
        second = self.svc.categories.create("旅行", "#F5A623", "expense")
        self.assertNotEqual(first, second)

    def test_delete_keeps_records_as_uncategorized(self):
        category_id = self.svc.categories.create("临时", "#4B7BF0", "time")
        entry_id = self.make_time("2026-11-05", "09:00", "10:00", "测试", category_id)
        self.svc.categories.delete(category_id)
        entry = self.svc.time_repo.get(entry_id)
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.category_id)
        self.assertEqual(entry.category_name, "未分类")

    def test_usage_count(self):
        category_id = self.time_category("学习")
        self.make_time("2026-11-05", "09:00", "10:00", "学习", category_id)
        self.make_expense("2026-11-05", "20", category=self.expense_category("餐饮"))
        self.assertEqual(self.svc.categories.usage_count(category_id), 1)


if __name__ == "__main__":
    unittest.main()
