"""统计与数据可靠性测试：周期统计、备份恢复、CSV 导出。"""
from datetime import date
import csv
import shutil
import sqlite3
import unittest
from pathlib import Path

from lifetrack.utils import format_money
from tests.base import ServiceTestCase


class StatsTest(ServiceTestCase):
    def test_week_stats_and_insights(self):
        self.make_time("2026-11-02", "09:00", "12:00", "学习")
        self.make_time("2026-11-03", "14:00", "16:00", "科研", self.time_category("科研"))
        self.make_expense("2026-11-02", "25", category=self.expense_category("餐饮"))
        self.make_expense("2026-11-03", "75", category=self.expense_category("餐饮"))
        self.make_habit(created_at="2026-11-01")
        start, end = date(2026, 11, 2), date(2026, 11, 8)
        stats = self.svc.stats.build(start, end, "本周")
        self.assertEqual(stats.time_minutes, 300)
        self.assertEqual(stats.expense_fen, 10000)
        self.assertEqual(stats.expense_by_category[0][0], "餐饮")
        lines = self.svc.stats.insights(start, end, "本周", "上周")
        joined = "\n".join(lines)
        self.assertIn("5 小时", joined)
        self.assertIn("¥100.00", joined)
        self.assertIn("餐饮", joined)

    def test_empty_insights(self):
        lines = self.svc.stats.insights(date(2026, 1, 1), date(2026, 1, 7), "本周", "上周")
        self.assertEqual(len(lines), 1)
        self.assertIn("还没有足够的数据", lines[0])

    def test_expense_share_is_real(self):
        self.make_expense("2026-11-02", "42", category=self.expense_category("餐饮"))
        self.make_expense("2026-11-03", "58", category=self.expense_category("交通"))
        stats = self.svc.stats.build(date(2026, 11, 1), date(2026, 11, 30), "本月")
        food = [item for item in stats.expense_by_category if item[0] == "餐饮"][0]
        self.assertAlmostEqual(food[1] / stats.expense_fen * 100, 42.0)
        self.assertEqual(format_money(food[1]), "¥42.00")

    def test_build_detail_false_keeps_comparison_totals(self):
        start, end = date(2026, 11, 1), date(2026, 11, 7)
        self.make_expense("2026-11-03", "12.5")
        full = self.svc.stats.build(start, end, "本周")
        lite = self.svc.stats.build(start, end, "本周", detail=False)
        self.assertEqual(lite.time_minutes, full.time_minutes)
        self.assertEqual(lite.expense_fen, full.expense_fen)
        self.assertEqual(lite.schedule_total, full.schedule_total)
        self.assertEqual(lite.schedule_rate, full.schedule_rate)
        self.assertEqual(lite.expense_by_category, [])
        self.assertEqual(lite.habit_rates, [])

    def test_stats_include_disabled_habit_history(self):
        habit_id = self.make_habit("已停用习惯", created_at="2026-10-01")
        self.svc.habit_repo.set_done(habit_id, date(2026, 11, 2), True)
        self.svc.habit_repo.set_done(habit_id, date(2026, 11, 3), True)
        self.svc.habit.set_active(habit_id, False)
        stats = self.svc.stats.build(date(2026, 11, 1), date(2026, 11, 7), "本周")
        done_by_name = {name: done for name, _rate, done in stats.habit_rates}
        self.assertEqual(done_by_name.get("已停用习惯"), 2)

    def test_batch_habit_rates_match_single_queries(self):
        specs = [
            ("习惯A", "2026-11-01", [1, 2, 3]),
            ("习惯B", "2026-11-05", [5, 7]),
            ("习惯C", "2026-11-01", []),
        ]
        habits = []
        for name, created, days in specs:
            habit_id = self.make_habit(name, created_at=created)
            for day in days:
                self.svc.habit_repo.set_done(habit_id, date(2026, 11, day), True)
            habits.append((habit_id, name))
        start, end = date(2026, 11, 1), date(2026, 11, 10)
        stats = self.svc.stats.build(start, end, "测试")
        rates = {name: rate for name, rate, _done in stats.habit_rates}
        for habit_id, name in habits:
            self.assertAlmostEqual(
                rates[name], self.svc.habit.rate(habit_id, start, end), places=6
            )
        self.assertAlmostEqual(rates["习惯A"], 30.0)
        self.assertAlmostEqual(rates["习惯B"], 2 / 6 * 100)
        self.assertEqual(rates["习惯C"], 0.0)


class BackupTest(ServiceTestCase):
    def test_backup_and_restore(self):
        self.make_time("2026-11-05", "09:00", "11:00", "备份前")
        backup_path = self.svc.backup.backup_now("manual_test")
        self.assertTrue(backup_path.exists())
        self.assertGreater(backup_path.stat().st_size, 0)

        self.make_time("2026-11-05", "14:00", "15:00", "备份后")
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 180)

        safety = self.svc.backup.restore(backup_path)
        self.assertTrue(safety.exists())
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 120)
        titles = [entry.title for entry in self.svc.time_repo.list_for_day(date(2026, 11, 5))]
        self.assertEqual(titles, ["备份前"])

    def test_pre_migrate_backup_goes_next_to_custom_db(self):
        """自定义路径的副本升级时，备份要留在副本旁，而不是全局数据目录。"""
        from lifetrack.services import Services

        custom = self.db_path.parent / "copy" / "lifetrack.db"
        custom.parent.mkdir()
        self.svc.db.backup_to(custom)
        copy_services = Services.create(custom)
        self.addCleanup(copy_services.close)
        backup = copy_services.db._backup_before_migration(4, 5)
        self.assertIsNotNone(backup)
        self.assertEqual(backup.parent, custom.parent / "backups")
        self.assertTrue(backup.is_file())

    def test_restore_rejects_invalid_file(self):
        bad = self.db_path.parent / "not_a_backup.db"
        bad.write_text("hello", encoding="utf-8")
        with self.assertRaises(Exception):
            self.svc.backup.restore(bad)
        # 原数据库仍然可用
        self.assertIsNotNone(self.svc.time.day_summary(date(2026, 11, 5)))

    def test_csv_export(self):
        self.make_time("2026-11-05", "09:00", "11:00", "学习")
        self.make_expense("2026-11-05", "15.50")
        time_path, count = self.svc.backup.export_time_csv(date(2026, 11, 1), date(2026, 11, 30))
        self.assertEqual(count, 1)
        with time_path.open(encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0][0], "日期")
        self.assertEqual(rows[1][3], "学习")
        self.assertEqual(rows[1][5], "120")

        expense_path, count = self.svc.backup.export_expense_csv(date(2026, 11, 1), date(2026, 11, 30))
        self.assertEqual(count, 1)
        with expense_path.open(encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[1][1], "15.50")

    def test_csv_export_escapes_formula_injection(self):
        hostile = self.svc.categories.create("=SUM(A1:A2)", "#4B7BF0", "expense")
        self.make_expense(
            "2026-11-05",
            "20",
            note='=HYPERLINK("http://example.com")',
            category=hostile,
        )
        path, _count = self.svc.backup.export_expense_csv(
            date(2026, 11, 1), date(2026, 11, 30)
        )
        with path.open(encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertTrue(rows[1][2].startswith("'="))
        self.assertTrue(rows[1][3].startswith("'="))

        self.make_time("2026-11-05", "09:00", "10:00", "+1+1", self.time_category("学习"))
        time_path, _count = self.svc.backup.export_time_csv(
            date(2026, 11, 1), date(2026, 11, 30)
        )
        with time_path.open(encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertTrue(rows[1][3].startswith("'+"))

    def _copy_backup(self) -> Path:
        backup = self.svc.backup.backup_now("test_copy")
        target = self.db_path.parent / "copy_for_restore.db"
        shutil.copy2(backup, target)
        return target

    def test_restore_rejects_current_database(self):
        with self.assertRaises(ValueError):
            self.svc.backup.restore(self.db_path)

    def test_restore_rejects_newer_schema(self):
        target = self._copy_backup()
        conn = sqlite3.connect(str(target))
        conn.execute("PRAGMA user_version = 99")
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self.svc.backup.restore(target)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 0)

    def test_restore_rejects_missing_column(self):
        self.make_time("2026-11-05", "09:00", "10:00")
        target = self._copy_backup()
        conn = sqlite3.connect(str(target))
        conn.execute("ALTER TABLE time_entries DROP COLUMN title")
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self.svc.backup.restore(target)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 60)

    def test_restore_rejects_trigger(self):
        target = self._copy_backup()
        conn = sqlite3.connect(str(target))
        conn.execute(
            "CREATE TRIGGER evil AFTER INSERT ON expenses BEGIN DELETE FROM categories; END"
        )
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self.svc.backup.restore(target)

    def test_restore_rejects_invalid_datetime(self):
        target = self._copy_backup()
        conn = sqlite3.connect(str(target))
        conn.execute(
            """INSERT INTO time_entries(date, start_at, end_at, title)
               VALUES ('2026-11-07', '2026-11-07 25:00', '2026-11-07 26:00', 'bad')"""
        )
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self.svc.backup.restore(target)

    def test_restore_rejects_invalid_date(self):
        target = self._copy_backup()
        conn = sqlite3.connect(str(target))
        conn.execute(
            "INSERT INTO diaries(date, title, content) VALUES ('not-a-date', 'x', 'y')"
        )
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self.svc.backup.restore(target)

    def test_restore_rejects_invalid_color(self):
        target = self._copy_backup()
        conn = sqlite3.connect(str(target))
        conn.execute(
            "INSERT INTO categories(name, color, kind) VALUES ('bad', 'red; } QWidget { }', 'time')"
        )
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            self.svc.backup.restore(target)

    def test_restore_keeps_old_selected_backup(self):
        from lifetrack import config

        source = self.svc.backup.backup_now("manual", prune=False)
        old = config.BACKUP_DIR / "manual_20200101_000000.db"
        source.rename(old)
        old_time = 1_600_000_000
        import os

        os.utime(old, (old_time, old_time))
        for index in range(21):
            dummy = config.BACKUP_DIR / f"manual_20260101_0000{index:02d}.db"
            dummy.write_bytes(b"not a real db")
        self.svc.backup.restore(old)
        self.assertTrue(old.exists())
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 0)

    def test_prune_preserves_unmanaged_files(self):
        from lifetrack import config

        custom = config.BACKUP_DIR / "my_manual_copy.db"
        custom.write_bytes(b"keep me")
        for index in range(3):
            (config.BACKUP_DIR / f"manual_20260101_00000{index}.db").write_bytes(b"x")
        self.svc.backup._prune(keep=1)
        self.assertTrue(custom.exists())
        managed = list(config.BACKUP_DIR.glob("manual_20260101_*.db"))
        self.assertEqual(len(managed), 1)

    def test_restart_keeps_all_modules(self):
        self.make_time("2026-11-05", "09:00", "11:00")
        self.make_expense("2026-11-05", "20")
        self.svc.diary.save(date(2026, 11, 5), "标题", "内容")
        self.svc.habit.toggle(self.make_habit("阅读"), date(2026, 11, 5))
        self.svc.schedule.save(date(2026, 11, 10), "组会", "14:00", "16:00", None)

        path = self.db_path
        self.svc.close()
        from lifetrack.services import Services

        self.svc = Services.create(path)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 5)).total_minutes, 120)
        self.assertEqual(self.svc.expense.day_summary(date(2026, 11, 5)).total_fen, 2000)
        self.assertEqual(self.svc.diary.load(date(2026, 11, 5)).content, "内容")
        self.assertEqual(self.svc.habit.today_progress(date(2026, 11, 5)), (1, 1))
        self.assertEqual(len(self.svc.schedule.day_occurrences(date(2026, 11, 10))), 1)


if __name__ == "__main__":
    unittest.main()
