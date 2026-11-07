"""提醒记录：防止同一日程的同一次发生重复弹出提醒。"""
from __future__ import annotations

from ..db import Database
from ..utils import now_iso


class ReminderRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def already_fired(self, schedule_id: int, occurrence_date: str, lead_minutes: int) -> bool:
        row = self.db.query_one(
            """SELECT 1 FROM reminder_log
               WHERE schedule_id = ? AND occurrence_date = ? AND lead_minutes = ?""",
            (schedule_id, occurrence_date, lead_minutes),
        )
        return row is not None

    def mark_fired(self, schedule_id: int, occurrence_date: str, lead_minutes: int) -> None:
        self.db.execute(
            """INSERT OR REPLACE INTO reminder_log(schedule_id, occurrence_date, lead_minutes, fired_at)
               VALUES (?, ?, ?, ?)""",
            (schedule_id, occurrence_date, lead_minutes, now_iso()),
        )

    def clear_schedule(self, schedule_id: int) -> None:
        self.db.execute("DELETE FROM reminder_log WHERE schedule_id = ?", (schedule_id,))

    def clear_all(self) -> None:
        self.db.execute("DELETE FROM reminder_log")
