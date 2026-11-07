"""日记数据访问。"""
from __future__ import annotations

from datetime import date, timedelta

from ..db import Database
from ..models import DiaryEntry
from ..utils import ds, now_iso


class DiaryRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, day: date) -> DiaryEntry | None:
        row = self.db.query_one("SELECT * FROM diaries WHERE date = ?", (ds(day),))
        return DiaryEntry.from_row(row) if row else None

    def save(self, day: date, title: str, content: str, mood: str = "") -> int:
        """按日期唯一保存：已有则更新，不产生重复条目。"""
        existing = self.get(day)
        if existing is None:
            return self.db.execute(
                """INSERT INTO diaries(date, title, content, mood, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (ds(day), title, content, mood, now_iso(), now_iso()),
            )
        self.db.execute(
            "UPDATE diaries SET title = ?, content = ?, mood = ?, updated_at = ? WHERE date = ?",
            (title, content, mood, now_iso(), ds(day)),
        )
        return existing.id

    def delete(self, day: date) -> None:
        self.db.execute("DELETE FROM diaries WHERE date = ?", (ds(day),))

    def dates_with_content(self, start: date, end: date) -> set[str]:
        rows = self.db.query(
            "SELECT date FROM diaries WHERE date BETWEEN ? AND ? AND (content <> '' OR title <> '' OR mood <> '')",
            (ds(start), ds(end)),
        )
        return {r["date"] for r in rows}

    def search(self, keyword: str, limit: int = 50) -> list[DiaryEntry]:
        keyword = keyword.strip()
        if not keyword:
            return []
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        rows = self.db.query(
            """SELECT * FROM diaries
               WHERE title LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\'
               ORDER BY date DESC LIMIT ?""",
            (pattern, pattern, limit),
        )
        return [DiaryEntry.from_row(r) for r in rows]

    def recent(self, limit: int = 20) -> list[DiaryEntry]:
        rows = self.db.query(
            "SELECT * FROM diaries WHERE content <> '' OR title <> '' OR mood <> '' ORDER BY date DESC LIMIT ?",
            (limit,),
        )
        return [DiaryEntry.from_row(r) for r in rows]

    def count(self) -> int:
        return int(
            self.db.scalar(
                "SELECT COUNT(*) FROM diaries WHERE content <> '' OR title <> '' OR mood <> ''", default=0
            )
        )

    def streak_days(self, as_of: date) -> int:
        """连续写日记的天数（今天没写则从昨天开始算，避免白天尚未记录就归零）。"""
        dates = {
            r["date"]
            for r in self.db.query(
                "SELECT date FROM diaries WHERE content <> '' OR title <> '' OR mood <> '' ORDER BY date DESC LIMIT 400"
            )
        }
        cur = as_of
        if ds(cur) not in dates:
            cur = cur - timedelta(days=1)
        streak = 0
        while ds(cur) in dates:
            streak += 1
            cur = cur - timedelta(days=1)
        return streak
