"""日程数据访问与重复规则展开。"""
from __future__ import annotations

from datetime import date

from ..db import Database
from ..models import Occurrence, Schedule
from ..utils import daterange, ds, now_iso, pd

_SELECT = """
SELECT s.*, COALESCE(c.name, '日程') AS category_name, COALESCE(c.color, '#4C7DF0') AS category_color
FROM schedules s
LEFT JOIN categories c ON c.id = s.category_id
"""


class ScheduleRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------- 基础 CRUD
    def get(self, schedule_id: int) -> Schedule | None:
        row = self.db.query_one(_SELECT + " WHERE s.id = ?", (schedule_id,))
        return Schedule.from_row(row) if row else None

    def create(
        self,
        day: date,
        title: str,
        start_time: str | None,
        end_time: str | None,
        category_id: int | None,
        note: str = "",
        recurrence: str = "none",
        recurrence_end: date | None = None,
    ) -> int:
        return self.db.execute(
            """INSERT INTO schedules(date, start_time, end_time, title, category_id, note,
                                     recurrence, recurrence_end, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
            (
                ds(day),
                start_time,
                end_time,
                title.strip(),
                category_id,
                note.strip(),
                recurrence,
                ds(recurrence_end) if recurrence_end else None,
                now_iso(),
                now_iso(),
            ),
        )

    def update(
        self,
        schedule_id: int,
        day: date,
        title: str,
        start_time: str | None,
        end_time: str | None,
        category_id: int | None,
        note: str = "",
        recurrence: str = "none",
        recurrence_end: date | None = None,
        status: str = "pending",
    ) -> None:
        self.db.execute(
            """UPDATE schedules
               SET date = ?, start_time = ?, end_time = ?, title = ?, category_id = ?, note = ?,
                   recurrence = ?, recurrence_end = ?, status = ?, updated_at = ?
               WHERE id = ?""",
            (
                ds(day),
                start_time,
                end_time,
                title.strip(),
                category_id,
                note.strip(),
                recurrence,
                ds(recurrence_end) if recurrence_end else None,
                status,
                now_iso(),
                schedule_id,
            ),
        )

    def delete(self, schedule_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM reminder_log WHERE schedule_id = ?", (schedule_id,))
            conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))

    def detach_links(self, schedule_id: int, occurrence_date: str) -> None:
        """日程改期后解除关联：时间记录保留在真实发生的那一天，不篡改历史。"""
        self.db.execute(
            """UPDATE time_entries SET schedule_id = NULL, occurrence_date = NULL
               WHERE schedule_id = ? AND occurrence_date = ?""",
            (schedule_id, occurrence_date),
        )

    def clear_reminders(self, schedule_id: int) -> None:
        """日程被修改或删除后，让它已经发出的提醒记录失效。"""
        self.db.execute("DELETE FROM reminder_log WHERE schedule_id = ?", (schedule_id,))

    # ------------------------------------------------------------- 展开
    def _candidates(self, start: date, end: date) -> list[Schedule]:
        rows = self.db.query(
            _SELECT
            + """ WHERE s.date <= ?
                  AND (s.recurrence <> 'none' OR s.date >= ?)
                  AND (s.recurrence_end IS NULL OR s.recurrence_end >= ?)""",
            (ds(end), ds(start), ds(start)),
        )
        return [Schedule.from_row(r) for r in rows]

    @staticmethod
    def _occurs_on(schedule: Schedule, day: date) -> bool:
        base = pd(schedule.date)
        if day < base:
            return False
        if schedule.recurrence_end and day > pd(schedule.recurrence_end):
            return False
        rule = schedule.recurrence
        if rule == "none":
            return day == base
        if rule == "daily":
            return True
        if rule == "weekly":
            return day.weekday() == base.weekday()
        if rule == "monthly":
            return day.day == base.day
        return day == base

    def _status_overrides(self, start: date, end: date) -> dict[tuple[int, str], str]:
        rows = self.db.query(
            "SELECT schedule_id, occurrence_date, status FROM schedule_status WHERE occurrence_date BETWEEN ? AND ?",
            (ds(start), ds(end)),
        )
        return {(int(r["schedule_id"]), r["occurrence_date"]): r["status"] for r in rows}

    def occurrences(self, start: date, end: date) -> list[Occurrence]:
        overrides = self._status_overrides(start, end)
        result: list[Occurrence] = []
        for schedule in self._candidates(start, end):
            for day in daterange(max(start, pd(schedule.date)), end):
                if not self._occurs_on(schedule, day):
                    continue
                key = (schedule.id, ds(day))
                if key in overrides:
                    status = overrides[key]
                elif ds(day) == schedule.date:
                    status = schedule.status
                else:
                    status = "pending"
                result.append(Occurrence(schedule=schedule, date=ds(day), status=status))
        result.sort(key=lambda o: (o.date, o.schedule.is_all_day is False, o.schedule.start_time or ""))
        return result

    def occurrences_for_day(self, day: date) -> list[Occurrence]:
        return self.occurrences(day, day)

    def set_status(self, schedule_id: int, occurrence_date: str, status: str) -> None:
        if status not in ("pending", "done", "cancelled"):
            raise ValueError("状态不合法")
        self.db.execute(
            """INSERT INTO schedule_status(schedule_id, occurrence_date, status, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(schedule_id, occurrence_date)
               DO UPDATE SET status = excluded.status, updated_at = excluded.updated_at""",
            (schedule_id, occurrence_date, status, now_iso()),
        )

    def delete_single_occurrence(self, schedule_id: int, occurrence_date: str) -> None:
        """把重复日程中的某一次标记为取消（不删除整个重复规则）。"""
        self.set_status(schedule_id, occurrence_date, "cancelled")
