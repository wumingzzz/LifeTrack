"""1.1.0 新增能力：数据库迁移、回收站、模板、日程联动、提醒。"""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from lifetrack import config, db as db_module
from lifetrack.db import SCHEMA_V1, Database, MigrationError
from lifetrack.services import Services
from lifetrack.services.schedule_service import ScheduleValidationError
from lifetrack.services.time_service import ValidationError

from .base import ServiceTestCase


class MigrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self._backup_dir = config.BACKUP_DIR
        config.BACKUP_DIR = self.root / "backups"
        self.addCleanup(lambda: setattr(config, "BACKUP_DIR", self._backup_dir))

    def _make_v1_database(self) -> Path:
        path = self.root / "v1.db"
        conn = sqlite3.connect(str(path))
        conn.executescript(SCHEMA_V1)
        conn.execute("PRAGMA user_version = 1")
        conn.execute(
            "INSERT INTO categories(name, color, kind, sort_order) VALUES ('学习', '#4C7DF0', 'time', 0)"
        )
        conn.execute(
            """INSERT INTO time_entries(date, start_at, end_at, title, category_id, note)
               VALUES ('2026-11-01', '2026-11-01 09:00', '2026-11-01 11:00', '旧数据', 1, '')"""
        )
        conn.commit()
        conn.close()
        return path

    def test_upgrade_from_v1_keeps_data_and_backs_up(self):
        path = self._make_v1_database()
        services = Services.create(path)
        self.addCleanup(services.close)
        self.assertEqual(services.db.schema_version(), len(db_module.MIGRATIONS))
        entries = services.time_repo.list_for_day(date(2026, 11, 1))
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].title, "旧数据")
        backups = list(
            config.BACKUP_DIR.glob(f"pre_migrate_v1_to_v{len(db_module.MIGRATIONS)}_*.db")
        )
        self.assertEqual(len(backups), 1)
        # 迁移记录可追踪
        versions = [int(row["version"]) for row in services.db.migration_history()]
        self.assertEqual(versions, [m.version for m in db_module.MIGRATIONS])
        # 新表已经可用
        self.assertEqual(services.trash.count(), 0)
        self.assertEqual(services.templates.list(), [])

    def test_failed_migration_rolls_back_to_previous_version(self):
        path = self._make_v1_database()

        def broken(conn):
            conn.execute("ALTER TABLE time_entries ADD COLUMN half_done TEXT")
            raise sqlite3.OperationalError("模拟升级失败")

        original = db_module.MIGRATIONS
        db_module.MIGRATIONS = [
            original[0],
            db_module.Migration(2, "broken", broken),
        ]
        try:
            with self.assertRaises(MigrationError) as ctx:
                Services.create(path)
        finally:
            db_module.MIGRATIONS = original

        conn = sqlite3.connect(str(path))
        try:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 1)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(time_entries)")}
            self.assertNotIn("half_done", columns)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM time_entries").fetchone()[0], 1
            )
        finally:
            conn.close()
        self.assertIsNotNone(ctx.exception.backup_path)
        self.assertTrue(Path(ctx.exception.backup_path).exists())

    def test_restoring_v1_backup_reupgrades(self):
        path = self._make_v1_database()
        backup = self.root / "old_backup.db"
        shutil.copy(path, backup)
        services = Services.create(path)
        self.addCleanup(services.close)
        services.expense.add(date(2026, 11, 2), "20", None)
        services.backup.restore(backup)
        self.assertEqual(services.db.schema_version(), len(db_module.MIGRATIONS))
        self.assertEqual(services.expense.month_summary(2026, 11)["total_fen"], 0)
        self.assertEqual(len(services.time_repo.list_for_day(date(2026, 11, 1))), 1)


class TrashTest(ServiceTestCase):
    def test_expense_trash_restore_updates_totals(self):
        expense_id = self.make_expense("2026-11-01", "20")
        self.assertEqual(self.svc.expense.month_summary(2026, 11)["total_fen"], 2000)
        trash_id = self.svc.expense.delete(expense_id)
        self.assertIsNotNone(trash_id)
        self.assertEqual(self.svc.expense.month_summary(2026, 11)["total_fen"], 0)
        self.assertEqual(self.svc.trash.count(), 1)

        self.assertEqual(self.svc.trash.restore(trash_id), "expense")
        self.assertEqual(self.svc.expense.month_summary(2026, 11)["total_fen"], 2000)
        self.assertEqual(self.svc.trash.count(), 0)

    def test_trash_survives_restart(self):
        expense_id = self.make_expense("2026-11-01", "20")
        self.svc.expense.delete(expense_id)
        path = self.db_path
        self.svc.close()
        self.svc = Services.create(path)
        self.assertEqual(self.svc.trash.count(), 1)
        item = self.svc.trash.list()[0]
        self.assertEqual(item.entity, "expense")
        self.svc.trash.restore(item.id)
        self.assertEqual(self.svc.expense.month_summary(2026, 11)["total_fen"], 2000)

    def test_time_entry_trash_restore(self):
        entry_id = self.make_time("2026-11-03", "09:00", "11:00")
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 3)).total_minutes, 120)
        trash_id = self.svc.time.delete_entry(entry_id)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 3)).total_minutes, 0)
        self.svc.trash.restore(trash_id)
        self.assertEqual(self.svc.time.day_summary(date(2026, 11, 3)).total_minutes, 120)

    def test_diary_restore_conflict_is_rejected(self):
        day = date(2026, 11, 4)
        self.svc.diary.save(day, "旧标题", "旧内容")
        trash_id = self.svc.diary.delete(day)
        self.svc.diary.save(day, "新标题", "新内容")
        with self.assertRaises(ValueError):
            self.svc.trash.restore(trash_id)
        self.assertEqual(self.svc.diary.load(day).title, "新标题")

    def test_habit_restore_brings_back_logs(self):
        habit_id = self.make_habit("阅读")
        for offset in range(3):
            self.svc.habit.toggle(habit_id, date(2026, 11, 1) + timedelta(days=offset))
        self.assertEqual(self.svc.habit.total_done(habit_id), 3)
        trash_id = self.svc.habit.delete(habit_id)
        self.assertEqual(self.svc.habit_repo.list(include_inactive=True), [])
        self.svc.trash.restore(trash_id)
        habits = self.svc.habit_repo.list(include_inactive=True)
        self.assertEqual(len(habits), 1)
        self.assertEqual(self.svc.habit.total_done(habits[0].id), 3)

    def test_schedule_restore_keeps_status_and_relinks_entries(self):
        day = date(2026, 11, 5)
        category = self.time_category("学习")
        schedule_id = self.svc.schedule.save(day, "写论文", "09:00", "11:00", category)
        self.svc.schedule.set_status(schedule_id, "2026-11-05", "done")
        start = datetime(2026, 11, 5, 9, 20)
        entry_id = self.svc.time.save_entry(
            start, start + timedelta(minutes=90), "写论文", category,
            schedule_id=schedule_id, occurrence_date="2026-11-05",
        )
        trash_id = self.svc.schedule.delete(schedule_id)
        self.assertIsNone(self.svc.time_repo.get(entry_id).schedule_id)

        self.svc.trash.restore(trash_id)
        restored = self.svc.schedule.day_occurrences(day)[0]
        self.assertEqual(restored.status, "done")
        self.assertEqual(self.svc.time_repo.get(entry_id).schedule_id, restored.schedule.id)

    def test_purge_removes_permanently(self):
        expense_id = self.make_expense("2026-11-01", "20")
        trash_id = self.svc.expense.delete(expense_id)
        self.svc.trash.purge(trash_id)
        self.assertEqual(self.svc.trash.count(), 0)
        with self.assertRaises(ValueError):
            self.svc.trash.restore(trash_id)


class TemplateTest(ServiceTestCase):
    def test_create_and_start_template(self):
        category = self.time_category("学习")
        template_id = self.svc.templates.create("写论文", "写论文", category, "上午专注")
        template = self.svc.templates.list()[0]
        self.svc.templates.start(template, self.svc.time)
        state = self.svc.time.timer_state()
        self.assertTrue(state.running)
        self.assertEqual(state.title, "写论文")
        self.assertEqual(state.category_id, category)
        self.assertEqual(state.note, "上午专注")
        self.assertEqual(self.svc.template_repo.get(template_id).usage_count, 1)

    def test_template_rejects_expense_category(self):
        with self.assertRaises(ValueError):
            self.svc.templates.create("午餐", "午餐", self.expense_category())

    def test_template_delete_goes_to_trash(self):
        template_id = self.svc.templates.create("阅读", "阅读", self.time_category("学习"))
        trash_id = self.svc.templates.delete(template_id)
        self.assertEqual(self.svc.templates.list(), [])
        self.assertIsNotNone(trash_id)
        self.svc.trash.restore(trash_id)
        self.assertEqual(len(self.svc.templates.list()), 1)


class ScheduleExecutionTest(ServiceTestCase):
    def _make_occurrence(self, day: date, start="09:00", end="11:00"):
        category = self.time_category("学习")
        self.svc.schedule.save(day, "学习计划", start, end, category)
        return self.svc.schedule.day_occurrences(day)[0]

    def test_plan_actual_matches_acceptance_numbers(self):
        day = date(2026, 11, 10)
        occurrence = self._make_occurrence(day)
        self.svc.schedule.start_execution(occurrence, self.svc.time)
        # 模拟实际 09:20 – 10:50
        state = self.svc.time_repo.get_timer()
        self.svc.time.pause_timer()
        state = self.svc.time_repo.get_timer()
        state.accumulated_seconds = 90 * 60
        state.started_at = None
        state.is_paused = True
        self.svc.time_repo.save_timer(state)
        created, _, _ = self.svc.time.stop_timer()
        # 午夜附近 stop_timer 会按自然日拆成多条；本例只验证计划/实际计算，保留一条
        for extra in created[1:]:
            self.svc.time_repo.delete(extra)
        entry_id = created[0]
        # stop_timer 用「现在」倒推，这里直接把时间改写成验收场景
        self.svc.db.execute(
            "UPDATE time_entries SET start_at = ?, end_at = ? WHERE id = ?",
            ("2026-11-10 09:20", "2026-11-10 10:50", entry_id),
        )
        result = self.svc.schedule.plan_actual(occurrence)
        self.assertEqual(result.planned_minutes, 120)
        self.assertEqual(result.actual_minutes, 90)
        self.assertAlmostEqual(result.ratio, 75.0)
        self.assertEqual(result.start_delay, 20)
        self.assertEqual(result.end_delta, -10)

    def test_plan_actual_ignores_unlinked_time(self):
        day = date(2026, 11, 11)
        occurrence = self._make_occurrence(day)
        self.make_time("2026-11-11", "14:00", "15:00")
        result = self.svc.schedule.plan_actual(occurrence)
        self.assertEqual(result.planned_minutes, 120)
        self.assertEqual(result.actual_minutes, 0)

    def test_recurring_occurrences_have_independent_actuals(self):
        category = self.time_category("学习")
        start_day = date(2026, 11, 9)
        self.svc.schedule.save(
            start_day, "每日阅读", "20:00", "21:00", category, recurrence="daily",
            recurrence_end=date(2026, 11, 15),
        )
        occurrences = self.svc.schedule.range_occurrences(start_day, start_day + timedelta(days=2))
        self.assertEqual(len(occurrences), 3)
        target = occurrences[1]
        self.svc.schedule.start_execution(target, self.svc.time)
        self.svc.time.pause_timer()
        state = self.svc.time_repo.get_timer()
        state.accumulated_seconds = 30 * 60
        state.is_paused = True
        state.started_at = None
        self.svc.time_repo.save_timer(state)
        created, _, _ = self.svc.time.stop_timer()
        self.svc.db.execute(
            "UPDATE time_entries SET start_at = ?, end_at = ? WHERE id = ?",
            (f"{target.date} 20:10", f"{target.date} 20:40", created[0]),
        )
        first = self.svc.schedule.plan_actual(occurrences[0])
        second = self.svc.schedule.plan_actual(target)
        self.assertEqual(first.actual_minutes, 0)
        self.assertEqual(second.actual_minutes, 30)

    def test_start_timer_refused_when_unfinished_record_exists(self):
        """存在未结束的暂停记录时，不允许直接开始新计时（避免静默覆盖）。"""
        category = self.time_category("学习")
        self.svc.time.start_timer("旧活动", category)
        self.svc.time.pause_timer()

        with self.assertRaises(ValidationError):
            self.svc.time.start_timer("新活动", category)

        state = self.svc.time.timer_state()
        self.assertEqual(state.title, "旧活动")
        self.assertTrue(state.is_paused)

    def test_cannot_start_execution_while_timer_active(self):
        day = date(2026, 11, 12)
        occurrence = self._make_occurrence(day)
        self.svc.schedule.start_execution(occurrence, self.svc.time)
        with self.assertRaises(ScheduleValidationError):
            self.svc.schedule.start_execution(occurrence, self.svc.time)

    def test_rescheduling_detaches_linked_entry_without_losing_it(self):
        day = date(2026, 11, 14)
        category = self.time_category("学习")
        schedule_id = self.svc.schedule.save(day, "可改期", "09:00", "10:00", category)
        entry_id = self.svc.time.save_entry(
            datetime(2026, 11, 14, 9, 10),
            datetime(2026, 11, 14, 9, 50),
            "可改期",
            category,
            schedule_id=schedule_id,
            occurrence_date="2026-11-14",
        )
        new_day = date(2026, 11, 15)
        self.svc.schedule.save(
            new_day, "可改期", "09:00", "10:00", category, schedule_id=schedule_id
        )
        entry = self.svc.time_repo.get(entry_id)
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.schedule_id)
        self.assertEqual(entry.date, "2026-11-14")
        # 实际记录仍保留在原来的日期，统计不受影响
        self.assertEqual(self.svc.time.day_summary(day).total_minutes, 40)
        result = self.svc.schedule.plan_actual(self.svc.schedule.day_occurrences(new_day)[0])
        self.assertEqual(result.actual_minutes, 0)

    def test_deleting_schedule_keeps_time_entry(self):
        day = date(2026, 11, 16)
        category = self.time_category("学习")
        schedule_id = self.svc.schedule.save(day, "会被删除", "09:00", "10:00", category)
        entry_id = self.svc.time.save_entry(
            datetime(2026, 11, 16, 9, 0),
            datetime(2026, 11, 16, 9, 30),
            "会被删除",
            category,
            schedule_id=schedule_id,
            occurrence_date="2026-11-16",
        )
        self.svc.schedule.delete(schedule_id)
        entry = self.svc.time_repo.get(entry_id)
        self.assertIsNotNone(entry)
        self.assertIsNone(entry.schedule_id)
        self.assertEqual(self.svc.time.day_summary(day).total_minutes, 30)

    def test_plan_actual_summary_for_week(self):
        day = date(2026, 11, 9)  # 周一
        category = self.time_category("学习")
        self.svc.schedule.save(day, "计划一", "09:00", "11:00", category)
        self.svc.schedule.save(day + timedelta(days=1), "计划二", "14:00", "15:00", category)
        summary = self.svc.schedule.plan_actual_summary(day, day + timedelta(days=6))
        self.assertEqual(summary.schedule_count, 2)
        self.assertEqual(summary.planned_minutes, 180)
        self.assertEqual(summary.actual_minutes, 0)


class ReminderTest(ServiceTestCase):
    def _schedule_at(self, start: datetime):
        category = self.time_category("学习")
        day = start.date()
        self.svc.schedule.save(day, "提醒测试", start.strftime("%H:%M"), None, category)
        return self.svc.schedule.day_occurrences(day)[0]

    def test_due_fires_once_and_respects_lead(self):
        now = datetime(2026, 11, 7, 9, 0)
        start = now + timedelta(minutes=5)
        self._schedule_at(start)
        self.svc.preferences.reminder_lead_minutes = 2

        self.assertEqual(self.svc.reminders.due(now), [])
        due = self.svc.reminders.due(now + timedelta(minutes=3))
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0].schedule.title, "提醒测试")
        self.svc.reminders.mark_fired(due[0])
        self.assertEqual(self.svc.reminders.due(now + timedelta(minutes=4)), [])

    def test_cancelled_schedule_does_not_remind(self):
        now = datetime(2026, 11, 7, 9, 0)
        occurrence = self._schedule_at(now + timedelta(minutes=5))
        self.svc.schedule.set_status(occurrence.schedule.id, occurrence.date, "cancelled")
        self.svc.preferences.reminder_lead_minutes = 2
        self.assertEqual(self.svc.reminders.due(now + timedelta(minutes=3)), [])

    def test_editing_schedule_clears_old_fire_record(self):
        now = datetime(2026, 11, 7, 9, 0)
        occurrence = self._schedule_at(now + timedelta(minutes=5))
        self.svc.preferences.reminder_lead_minutes = 2
        due = self.svc.reminders.due(now + timedelta(minutes=3))
        self.svc.reminders.mark_fired(due[0])
        self.svc.schedule.save(
            now.date(), "提醒测试（改到更晚）", "23:00", None,
            occurrence.schedule.category_id, schedule_id=occurrence.schedule.id,
        )
        self.assertEqual(
            self.svc.db.scalar("SELECT COUNT(*) FROM reminder_log WHERE schedule_id = ?",
                               (occurrence.schedule.id,), 0),
            0,
        )

    def test_reminder_switched_off(self):
        now = datetime(2026, 11, 7, 9, 0)
        self._schedule_at(now + timedelta(minutes=2))
        self.svc.preferences.reminder_lead_minutes = 5
        self.svc.preferences.reminders_enabled = False
        self.assertEqual(self.svc.reminders.due(now), [])


class PreferencesTest(ServiceTestCase):
    def test_last_category_is_remembered(self):
        category = self.expense_category("餐饮")
        self.svc.preferences.remember_category("expense", category)
        self.assertEqual(self.svc.preferences.last_category("expense"), category)
        self.svc.preferences.remember_category("expense", None)
        self.assertIsNone(self.svc.preferences.last_category("expense"))

    def test_reminder_lead_is_clamped(self):
        self.svc.preferences.reminder_lead_minutes = -5
        self.assertEqual(self.svc.preferences.reminder_lead_minutes, 0)
        self.svc.preferences.reminder_lead_minutes = 99999
        self.assertEqual(self.svc.preferences.reminder_lead_minutes, 24 * 60)
