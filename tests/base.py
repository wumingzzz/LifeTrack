"""测试辅助：每个用例使用独立的临时数据库。"""
from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from lifetrack import config
from lifetrack.services import Services


class ServiceTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.db_path = root / "test.db"

        # 测试一律使用临时备份/导出目录，避免写入真实的 %APPDATA%\LifeTrack
        self._backup_dir = config.BACKUP_DIR
        self._export_dir = config.EXPORT_DIR
        config.BACKUP_DIR = root / "backups"
        config.EXPORT_DIR = root / "exports"
        self.addCleanup(self._restore_config_dirs)

        self.svc = Services.create(self.db_path)
        self.addCleanup(lambda: self.svc.close())

    def _restore_config_dirs(self) -> None:
        config.BACKUP_DIR = self._backup_dir
        config.EXPORT_DIR = self._export_dir

    # 便捷构造
    def make_time(self, day: str, start: str, end: str, title="学习", category=None):
        start_dt = datetime.strptime(f"{day} {start}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{day} {end}", "%Y-%m-%d %H:%M")
        if end_dt <= start_dt:
            from datetime import timedelta

            end_dt += timedelta(days=1)
        if category is None:
            category = self.time_category("学习")
        return self.svc.time.save_entry(start_dt, end_dt, title, category)

    def time_category(self, name: str) -> int:
        for category in self.svc.categories.list("time"):
            if category.name == name:
                return category.id
        raise AssertionError(f"缺少时间分类 {name}")

    def expense_category(self, name="餐饮") -> int:
        for category in self.svc.categories.list("expense"):
            if category.name == name:
                return category.id
        raise AssertionError(f"缺少消费分类 {name}")

    def make_expense(self, day: str, amount: str, note="", category=None):
        return self.svc.expense.add(
            date.fromisoformat(day), amount, category or self.expense_category(), note
        )

    def make_habit(self, name="阅读", created_at: str | None = None) -> int:
        habit_id = self.svc.habit.create(name)
        if created_at:
            self.svc.db.execute(
                "UPDATE habits SET created_at = ? WHERE id = ?", (created_at, habit_id)
            )
        return habit_id
