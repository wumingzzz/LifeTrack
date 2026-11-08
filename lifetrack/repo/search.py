"""跨模块搜索：一次查询覆盖时间、花销、日程、日记与习惯。

只做只读查询，不引入 FTS：在当前数据量级（万级）下 LIKE 扫描约 1–2 ms，
比维护触发器或外部索引更简单可靠。所有关键词统一转义 `%`、`_`、`\\`，
避免用户输入被当成通配符。
"""
from __future__ import annotations

from ..db import Database

# 每类默认返回条数：够用又不至于让面板一次渲染上百行
DEFAULT_LIMIT = 6


def like_pattern(keyword: str) -> str:
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class SearchRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def time_entries(self, keyword: str, limit: int = DEFAULT_LIMIT) -> list:
        pattern = like_pattern(keyword)
        return self.db.query(
            """SELECT t.id, t.date, t.start_at, t.end_at, t.title, t.note,
                      c.name AS category_name
               FROM time_entries t
               LEFT JOIN categories c ON c.id = t.category_id
               WHERE t.title LIKE ? ESCAPE '\\'
                  OR t.note LIKE ? ESCAPE '\\'
                  OR c.name LIKE ? ESCAPE '\\'
               ORDER BY t.date DESC, t.start_at DESC
               LIMIT ?""",
            (pattern, pattern, pattern, limit),
        )

    def expenses(self, keyword: str, limit: int = DEFAULT_LIMIT) -> list:
        pattern = like_pattern(keyword)
        return self.db.query(
            """SELECT e.id, e.date, e.amount_fen, e.note,
                      c.name AS category_name
               FROM expenses e
               LEFT JOIN categories c ON c.id = e.category_id
               WHERE e.note LIKE ? ESCAPE '\\'
                  OR c.name LIKE ? ESCAPE '\\'
               ORDER BY e.date DESC, e.id DESC
               LIMIT ?""",
            (pattern, pattern, limit),
        )

    def schedules(self, keyword: str, limit: int = DEFAULT_LIMIT) -> list:
        pattern = like_pattern(keyword)
        return self.db.query(
            """SELECT id, date, start_time, end_time, title, note, status, recurrence
               FROM schedules
               WHERE title LIKE ? ESCAPE '\\' OR note LIKE ? ESCAPE '\\'
               ORDER BY date DESC, start_time DESC
               LIMIT ?""",
            (pattern, pattern, limit),
        )

    def diaries(self, keyword: str, limit: int = DEFAULT_LIMIT) -> list:
        pattern = like_pattern(keyword)
        return self.db.query(
            """SELECT id, date, title, content, mood
               FROM diaries
               WHERE title LIKE ? ESCAPE '\\'
                  OR content LIKE ? ESCAPE '\\'
                  OR mood LIKE ? ESCAPE '\\'
               ORDER BY date DESC
               LIMIT ?""",
            (pattern, pattern, pattern, limit),
        )

    def habits(self, keyword: str, limit: int = DEFAULT_LIMIT) -> list:
        pattern = like_pattern(keyword)
        return self.db.query(
            """SELECT id, name, note, icon, color, is_active
               FROM habits
               WHERE name LIKE ? ESCAPE '\\' OR note LIKE ? ESCAPE '\\'
               ORDER BY is_active DESC, sort_order, id
               LIMIT ?""",
            (pattern, pattern, limit),
        )
