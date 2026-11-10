"""稳定性测试：进程被强制终止、数据库不可用时写入失败。"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from lifetrack.services import Services

from .base import ServiceTestCase

ROOT = Path(__file__).resolve().parents[1]


class CrashSafetyTest(unittest.TestCase):
    def test_killed_process_keeps_committed_data(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data_dir = Path(tmp.name) / "data"
        data_dir.mkdir()
        script = f"""
import os, sys
sys.path.insert(0, r"{ROOT}")
os.environ["LIFETRACK_DATA_DIR"] = r"{data_dir}"
os.environ["LIFETRACK_NO_TRAY"] = "1"
from datetime import date
from lifetrack.services import Services
s = Services.create()
s.expense.add(date.today(), "20", None, "崩溃前写入")
s.time.save_entry(__import__("datetime").datetime(2026, 11, 1, 9, 0),
                  __import__("datetime").datetime(2026, 11, 1, 10, 0), "崩溃前记录", None)
os._exit(7)
"""
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 7, result.stderr)

        services = Services.create(data_dir / "lifetrack.db")
        self.addCleanup(services.close)
        self.assertEqual(services.expense_repo.total_for_day(date.today()), 2000)
        self.assertEqual(services.time.day_summary(date(2026, 11, 1)).total_minutes, 60)
        integrity = services.db.scalar("PRAGMA integrity_check")
        self.assertEqual(str(integrity).lower(), "ok")

    def test_migration_can_rerun_after_version_rollback(self):
        """升级前自动备份存在，即使升级中断也能恢复。"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data_dir = Path(tmp.name)

        from lifetrack import config

        original = config.BACKUP_DIR
        config.BACKUP_DIR = data_dir / "backups"
        self.addCleanup(lambda: setattr(config, "BACKUP_DIR", original))

        services = Services.create(data_dir / "lifetrack.db")
        services.close()
        backups = list((data_dir / "backups").glob("pre_migrate_*.db"))
        self.assertEqual(backups, [])

        # 手工把版本号降回 1，模拟旧库升级
        import sqlite3

        conn = sqlite3.connect(str(data_dir / "lifetrack.db"))
        conn.execute("PRAGMA user_version = 1")
        conn.execute("DROP TABLE trash")
        conn.execute("DROP TABLE activity_templates")
        conn.execute("DROP TABLE reminder_log")
        conn.commit()
        conn.close()

        services = Services.create(data_dir / "lifetrack.db")
        self.addCleanup(services.close)
        from lifetrack import db as db_module

        target = len(db_module.MIGRATIONS)
        self.assertEqual(services.db.schema_version(), target)
        self.assertTrue(list((data_dir / "backups").glob(f"pre_migrate_v1_to_v{target}_*.db")))


class WriteFailureTest(ServiceTestCase):
    def test_write_failure_does_not_corrupt_or_partially_write(self):
        before = self.svc.expense_repo.total_for_day(date(2026, 11, 6))
        self.svc.db.close()  # 模拟磁盘/连接异常
        with self.assertRaises(Exception):
            self.svc.expense.add(date(2026, 11, 6), "30", None, "不应写入")

        self.svc.db.connect()
        after = self.svc.expense_repo.total_for_day(date(2026, 11, 6))
        self.assertEqual(before, after)
        self.assertEqual(self.svc.expense.day_summary(date(2026, 11, 6)).count, 0)

    def test_delete_failure_keeps_record(self):
        expense_id = self.make_expense("2026-11-06", "12")
        self.svc.db.close()
        with self.assertRaises(Exception):
            self.svc.expense.delete(expense_id)
        self.svc.db.connect()
        self.assertIsNotNone(self.svc.expense_repo.get(expense_id))
        self.assertEqual(self.svc.trash.count(), 0)
