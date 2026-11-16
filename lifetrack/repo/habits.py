"""习惯与打卡记录数据访问。"""
from __future__ import annotations

from datetime import date, timedelta

from ..db import Database
from ..models import Habit
from ..utils import ds, is_hex_color


class HabitRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self, include_inactive: bool = False) -> list[Habit]:
        sql = "SELECT * FROM habits"
        if not include_inactive:
            sql += " WHERE is_active = 1"
        sql += " ORDER BY sort_order, id"
        return [Habit.from_row(r) for r in self.db.query(sql)]

    def get(self, habit_id: int) -> Habit | None:
        row = self.db.query_one("SELECT * FROM habits WHERE id = ?", (habit_id,))
        return Habit.from_row(row) if row else None

    def create(self, name: str, icon: str = "✅", color: str = "#4C7DF0", note: str = "") -> int:
        name = name.strip()
        if not name:
            raise ValueError("习惯名称不能为空")
        if not is_hex_color(color):
            raise ValueError("颜色格式不正确")
        order = int(self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM habits", default=1))
        return self.db.execute(
            "INSERT INTO habits(name, icon, color, note, sort_order, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (name, icon, color, note.strip(), order, ds(date.today())),
        )

    def update(self, habit_id: int, name: str, icon: str, color: str, note: str = "") -> None:
        name = name.strip()
        if not name:
            raise ValueError("习惯名称不能为空")
        if not is_hex_color(color):
            raise ValueError("颜色格式不正确")
        self.db.execute(
            "UPDATE habits SET name = ?, icon = ?, color = ?, note = ? WHERE id = ?",
            (name, icon, color, note.strip(), habit_id),
        )

    def set_active(self, habit_id: int, active: bool) -> None:
        self.db.execute("UPDATE habits SET is_active = ? WHERE id = ?", (int(active), habit_id))

    def delete(self, habit_id: int) -> None:
        self.db.execute("DELETE FROM habits WHERE id = ?", (habit_id,))

    # ------------------------------------------------------------- 打卡
    def get_log(self, habit_id: int, day: date) -> bool | None:
        row = self.db.query_one(
            "SELECT done FROM habit_logs WHERE habit_id = ? AND date = ?", (habit_id, ds(day))
        )
        return None if row is None else bool(row["done"])

    def set_done(self, habit_id: int, day: date, done: bool) -> None:
        self.db.execute(
            """INSERT INTO habit_logs(habit_id, date, done) VALUES (?, ?, ?)
               ON CONFLICT(habit_id, date) DO UPDATE SET done = excluded.done""",
            (habit_id, ds(day), int(done)),
        )

    def toggle(self, habit_id: int, day: date) -> bool:
        current = self.get_log(habit_id, day)
        new_value = not bool(current)
        self.set_done(habit_id, day, new_value)
        return new_value

    def done_dates(self, habit_id: int, limit_days: int | None = None) -> set[str]:
        """打卡过的日期集合。

        默认不限条数：连续打卡数是从今天往回数的，加了上限会让超过上限的
        连续天数停在上限值（一天最多一条，十年也才三千多行）。
        """
        sql = "SELECT date FROM habit_logs WHERE habit_id = ? AND done = 1 ORDER BY date DESC"
        params: list = [habit_id]
        if limit_days:
            sql += " LIMIT ?"
            params.append(int(limit_days))
        rows = self.db.query(sql, params)
        return {r["date"] for r in rows}

    def logs_in_range(self, start: date, end: date) -> dict[tuple[int, str], bool]:
        rows = self.db.query(
            "SELECT habit_id, date, done FROM habit_logs WHERE date BETWEEN ? AND ?",
            (ds(start), ds(end)),
        )
        return {(int(r["habit_id"]), r["date"]): bool(r["done"]) for r in rows}

    def done_count(self, habit_id: int, start: date | None = None, end: date | None = None) -> int:
        sql = "SELECT COUNT(*) FROM habit_logs WHERE habit_id = ? AND done = 1"
        params: list = [habit_id]
        if start is not None:
            sql += " AND date >= ?"
            params.append(ds(start))
        if end is not None:
            sql += " AND date <= ?"
            params.append(ds(end))
        return int(self.db.scalar(sql, params, 0))

    def done_counts(self, start: date, end: date) -> dict[int, int]:
        """一次取回区间内所有习惯的完成天数，供统计页批量算完成率。"""
        rows = self.db.query(
            """SELECT habit_id, COUNT(*) AS done_days FROM habit_logs
               WHERE done = 1 AND date BETWEEN ? AND ?
               GROUP BY habit_id""",
            (ds(start), ds(end)),
        )
        return {int(row["habit_id"]): int(row["done_days"]) for row in rows}

    def done_dates_map(self) -> dict[int, set[str]]:
        """一次取回所有习惯的完成日期，供列表页批量算连续天数与累计。"""
        rows = self.db.query("SELECT habit_id, date FROM habit_logs WHERE done = 1")
        result: dict[int, set[str]] = {}
        for row in rows:
            result.setdefault(int(row["habit_id"]), set()).add(row["date"])
        return result

    def streak(self, habit_id: int, as_of: date) -> int:
        """从 as_of 向过去数连续完成天数；今天还没打卡时从昨天开始数。"""
        dates = self.done_dates(habit_id)
        cur = as_of
        if ds(cur) not in dates:
            cur = cur - timedelta(days=1)
        streak = 0
        while ds(cur) in dates:
            streak += 1
            cur = cur - timedelta(days=1)
        return streak

    def longest_streak(self, habit_id: int) -> int:
        rows = self.db.query(
            "SELECT date FROM habit_logs WHERE habit_id = ? AND done = 1", (habit_id,)
        )
        days = sorted(r["date"] for r in rows)
        best = 0
        run = 0
        prev = None
        for text in days:
            current = date.fromisoformat(text)
            if prev is not None and (current - prev).days == 1:
                run += 1
            else:
                run = 1
            best = max(best, run)
            prev = current
        return best

    def rate(self, habit_id: int, start: date, end: date, created_at: str | None = None) -> float:
        """区间完成率：完成天数 / 区间内应打卡天数（不早于习惯创建日）。"""
        if end < start:
            return 0.0
        effective_start = start
        if created_at:
            created = date.fromisoformat(created_at)
            effective_start = max(start, created)
        if effective_start > end:
            return 0.0
        total_days = (end - effective_start).days + 1
        if total_days <= 0:
            return 0.0
        done = self.done_count(habit_id, effective_start, end)
        return min(100.0, done / total_days * 100)

    def active_habits_count(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM habits WHERE is_active = 1", default=0))
