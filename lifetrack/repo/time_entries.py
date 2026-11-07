"""时间记录数据访问。"""
from __future__ import annotations

from datetime import date, datetime

from ..db import Database
from ..models import TimeEntry
from ..utils import DATE_FMT, DATETIME_FMT, day_end, day_start, now_iso

_SELECT = """
SELECT t.*, c.name AS category_name, c.color AS category_color
FROM time_entries t
LEFT JOIN categories c ON c.id = t.category_id
"""


class TimeEntryRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def _to_entry(self, row) -> TimeEntry:
        return TimeEntry.from_row(row)

    def list_for_day(self, day: date) -> list[TimeEntry]:
        rows = self.db.query(
            _SELECT + " WHERE t.start_at < ? AND t.end_at > ? ORDER BY t.start_at",
            (day_end(day).strftime(DATETIME_FMT), day_start(day).strftime(DATETIME_FMT)),
        )
        return [self._to_entry(r) for r in rows]

    def list_range(self, start: date, end: date) -> list[TimeEntry]:
        rows = self.db.query(
            _SELECT + " WHERE t.start_at < ? AND t.end_at > ? ORDER BY t.start_at",
            (
                day_end(end).strftime(DATETIME_FMT),
                day_start(start).strftime(DATETIME_FMT),
            ),
        )
        return [self._to_entry(r) for r in rows]

    def list_recent(self, limit: int = 100) -> list[TimeEntry]:
        rows = self.db.query(_SELECT + " ORDER BY t.start_at DESC LIMIT ?", (limit,))
        return [self._to_entry(r) for r in rows]

    def get(self, entry_id: int) -> TimeEntry | None:
        row = self.db.query_one(_SELECT + " WHERE t.id = ?", (entry_id,))
        return self._to_entry(row) if row else None

    def create(
        self,
        start: datetime,
        end: datetime,
        title: str,
        category_id: int | None,
        note: str = "",
        schedule_id: int | None = None,
        occurrence_date: str | None = None,
    ) -> int:
        return self.db.execute(
            """INSERT INTO time_entries(date, start_at, end_at, title, category_id, note,
                                       schedule_id, occurrence_date, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                start.strftime(DATE_FMT),
                start.strftime(DATETIME_FMT),
                end.strftime(DATETIME_FMT),
                title.strip(),
                category_id,
                note.strip(),
                schedule_id,
                occurrence_date,
                now_iso(),
                now_iso(),
            ),
        )

    def create_timer_entries(
        self,
        segments: list[tuple[datetime, datetime]],
        title: str,
        category_id: int | None,
        note: str = "",
        schedule_id: int | None = None,
        occurrence_date: str | None = None,
    ) -> list[int]:
        """一次性写入计时拆分段并清空计时器，保证原子性。"""
        ids: list[int] = []
        with self.db.transaction() as conn:
            for start, end in segments:
                cursor = conn.execute(
                    """INSERT INTO time_entries(date, start_at, end_at, title, category_id, note,
                                               schedule_id, occurrence_date, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        start.strftime(DATE_FMT),
                        start.strftime(DATETIME_FMT),
                        end.strftime(DATETIME_FMT),
                        title.strip(),
                        category_id,
                        note.strip(),
                        schedule_id,
                        occurrence_date,
                        now_iso(),
                        now_iso(),
                    ),
                )
                ids.append(int(cursor.lastrowid or 0))
            conn.execute(
                """UPDATE timer_state
                   SET title = '', category_id = NULL, note = '', started_at = NULL,
                       accumulated_seconds = 0, is_paused = 1,
                       schedule_id = NULL, occurrence_date = NULL, updated_at = ?
                   WHERE id = 1""",
                (now_iso(),),
            )
        return ids

    def update(
        self,
        entry_id: int,
        start: datetime,
        end: datetime,
        title: str,
        category_id: int | None,
        note: str = "",
    ) -> None:
        self.db.execute(
            """UPDATE time_entries
               SET date = ?, start_at = ?, end_at = ?, title = ?, category_id = ?, note = ?, updated_at = ?
               WHERE id = ?""",
            (
                start.strftime(DATE_FMT),
                start.strftime(DATETIME_FMT),
                end.strftime(DATETIME_FMT),
                title.strip(),
                category_id,
                note.strip(),
                now_iso(),
                entry_id,
            ),
        )

    def set_schedule_link(
        self, entry_id: int, schedule_id: int | None, occurrence_date: str | None
    ) -> None:
        self.db.execute(
            """UPDATE time_entries SET schedule_id = ?, occurrence_date = ?, updated_at = ?
               WHERE id = ?""",
            (schedule_id, occurrence_date, now_iso(), entry_id),
        )

    def linked_entries(self, schedule_id: int, occurrence_date: str) -> list[TimeEntry]:
        rows = self.db.query(
            _SELECT + " WHERE t.schedule_id = ? AND t.occurrence_date = ? ORDER BY t.start_at",
            (schedule_id, occurrence_date),
        )
        return [self._to_entry(r) for r in rows]

    def link_summary(
        self, schedule_id: int, occurrence_date: str
    ) -> tuple[int, int, datetime | None, datetime | None]:
        """返回 (总分钟, 条数, 最早开始, 最晚结束)。只统计关联到这一次日程的记录。"""
        entries = self.linked_entries(schedule_id, occurrence_date)
        if not entries:
            return 0, 0, None, None
        total = sum(entry.minutes for entry in entries)
        return total, len(entries), min(e.start_dt for e in entries), max(e.end_dt for e in entries)

    def delete(self, entry_id: int) -> None:
        self.db.execute("DELETE FROM time_entries WHERE id = ?", (entry_id,))

    def find_overlaps(
        self, start: datetime, end: datetime, exclude_id: int | None = None
    ) -> list[TimeEntry]:
        sql = _SELECT + " WHERE t.start_at < ? AND t.end_at > ?"
        params: list = [end.strftime(DATETIME_FMT), start.strftime(DATETIME_FMT)]
        if exclude_id is not None:
            sql += " AND t.id <> ?"
            params.append(exclude_id)
        sql += " ORDER BY t.start_at"
        return [self._to_entry(r) for r in self.db.query(sql, params)]

    def count_for_category(self, category_id: int) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM time_entries WHERE category_id = ?", (category_id,), 0))

    def schedule_exists(self, schedule_id: int) -> bool:
        return self.db.query_one("SELECT 1 FROM schedules WHERE id = ?", (schedule_id,)) is not None

    def minutes_on_day(self, day: date) -> int:
        """当天被占用的分钟数（跨天记录按自然日裁剪）。"""
        total = 0
        lo = day_start(day)
        hi = day_end(day)
        for entry in self.list_for_day(day):
            seg_start = max(entry.start_dt, lo)
            seg_end = min(entry.end_dt, hi)
            if seg_end > seg_start:
                total += int(round((seg_end - seg_start).total_seconds() / 60))
        return total

    def earliest_date(self) -> str | None:
        return self.db.scalar("SELECT MIN(date) FROM time_entries")

    # ------------------------------------------------------------ 计时器
    def get_timer(self):
        from ..models import TimerState

        row = self.db.query_one("SELECT * FROM timer_state WHERE id = 1")
        if row is None:
            self.db.execute("INSERT INTO timer_state(id, is_paused) VALUES (1, 1)")
            row = self.db.query_one("SELECT * FROM timer_state WHERE id = 1")
        return TimerState.from_row(row)

    def save_timer(self, state) -> None:
        self.db.execute(
            """UPDATE timer_state
               SET title = ?, category_id = ?, note = ?, started_at = ?, accumulated_seconds = ?,
                   is_paused = ?, schedule_id = ?, occurrence_date = ?, updated_at = ?
               WHERE id = 1""",
            (
                state.title,
                state.category_id,
                state.note,
                state.started_at,
                int(state.accumulated_seconds),
                int(state.is_paused),
                getattr(state, "schedule_id", None),
                getattr(state, "occurrence_date", None),
                now_iso(),
            ),
        )
