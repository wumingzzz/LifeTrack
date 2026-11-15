"""记忆点数据访问：一天一条，媒体单独成表。

「存在」的判定不只看向导表：只有标题、感受、心情或媒体任一非空，这条记忆点
才应该出现在日历标记和最近列表里。否则用户点进某天、什么都没写就离开，日历
会留下一个空点。
"""
from __future__ import annotations

from datetime import date

from ..db import Database
from ..models import Memory, MemoryMedia
from ..utils import ds, now_iso

# 这条 SQL 片段保证「空壳」记忆点不会被当成有效记录
_MEANINGFUL = """(
    TRIM(m.title) <> '' OR TRIM(m.feeling) <> '' OR m.mood <> ''
    OR EXISTS (SELECT 1 FROM memory_media mm WHERE mm.memory_id = m.id)
)"""


class MemoryRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------ 读写
    def get(self, day: date) -> Memory | None:
        row = self.db.query_one("SELECT * FROM memories WHERE date = ?", (ds(day),))
        if row is None:
            return None
        memory = Memory.from_row(row)
        self._attach_media([memory])
        return memory

    def _attach_media(self, memories: list[Memory]) -> None:
        """一次查完所有媒体再分组，避免列表页 30 条记忆点打 30 次库。"""
        ids = [memory.id for memory in memories if memory.id]
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        rows = self.db.query(
            f"""SELECT * FROM memory_media WHERE memory_id IN ({placeholders})
                ORDER BY memory_id, sort_order, id""",
            ids,
        )
        grouped: dict[int, list[MemoryMedia]] = {}
        for row in rows:
            grouped.setdefault(int(row["memory_id"]), []).append(MemoryMedia.from_row(row))
        for memory in memories:
            memory.media = grouped.get(memory.id, [])

    def ensure(self, day: date) -> int:
        """取当天记忆点的 id，没有就建一条空壳（供媒体挂靠）。"""
        self.db.execute(
            "INSERT INTO memories(date) VALUES (?) ON CONFLICT(date) DO NOTHING",
            (ds(day),),
        )
        row = self.db.query_one("SELECT id FROM memories WHERE date = ?", (ds(day),))
        return int(row["id"]) if row else 0

    def update(self, day: date, title: str, feeling: str, mood: str = "") -> int:
        self.db.execute(
            """INSERT INTO memories(date, title, feeling, mood, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(date) DO UPDATE SET
                   title = excluded.title,
                   feeling = excluded.feeling,
                   mood = excluded.mood,
                   updated_at = excluded.updated_at""",
            (ds(day), title, feeling, mood, now_iso(), now_iso()),
        )
        row = self.db.query_one("SELECT id FROM memories WHERE date = ?", (ds(day),))
        return int(row["id"]) if row else 0

    def delete(self, day: date) -> list[str]:
        """删除当天记忆点，返回需要一并处理的媒体相对路径。"""
        rows = self.db.query(
            """SELECT mm.rel_path FROM memory_media mm
               JOIN memories m ON m.id = mm.memory_id
               WHERE m.date = ?""",
            (ds(day),),
        )
        self.db.execute("DELETE FROM memories WHERE date = ?", (ds(day),))
        return [row["rel_path"] for row in rows]

    # ------------------------------------------------------------ 媒体
    def has_media(self, day: date) -> bool:
        row = self.db.query_one(
            """SELECT 1 FROM memory_media mm
               JOIN memories m ON m.id = mm.memory_id
               WHERE m.date = ? LIMIT 1""",
            (ds(day),),
        )
        return row is not None

    def add_media(
        self, memory_id: int, kind: str, rel_path: str, caption: str = ""
    ) -> int:
        order = int(
            self.db.scalar(
                "SELECT COALESCE(MAX(sort_order), -1) + 1 FROM memory_media WHERE memory_id = ?",
                (memory_id,),
                default=0,
            )
        )
        return self.db.execute(
            """INSERT INTO memory_media(memory_id, kind, rel_path, caption, sort_order)
               VALUES (?, ?, ?, ?, ?)""",
            (memory_id, kind, rel_path, caption, order),
        )

    def media(self, media_id: int) -> MemoryMedia | None:
        row = self.db.query_one("SELECT * FROM memory_media WHERE id = ?", (media_id,))
        return MemoryMedia.from_row(row) if row else None

    def remove_media(self, media_id: int) -> str | None:
        """删掉一条媒体记录，返回它的相对路径（文件由上层决定怎么处理）。"""
        item = self.media(media_id)
        if item is None:
            return None
        self.db.execute("DELETE FROM memory_media WHERE id = ?", (media_id,))
        return item.rel_path

    def set_caption(self, media_id: int, caption: str) -> None:
        self.db.execute(
            "UPDATE memory_media SET caption = ? WHERE id = ?", (caption.strip(), media_id)
        )

    def day_of_media(self, media_id: int) -> date | None:
        row = self.db.query_one(
            """SELECT m.date FROM memory_media mm
               JOIN memories m ON m.id = mm.memory_id
               WHERE mm.id = ?""",
            (media_id,),
        )
        return date.fromisoformat(row["date"]) if row else None

    # ------------------------------------------------------------ 查询
    def dates_with_memory(self, start: date, end: date) -> set[str]:
        rows = self.db.query(
            f"""SELECT m.date FROM memories m
                WHERE m.date BETWEEN ? AND ? AND {_MEANINGFUL}""",
            (ds(start), ds(end)),
        )
        return {row["date"] for row in rows}

    def recent(self, limit: int = 30) -> list[Memory]:
        rows = self.db.query(
            f"""SELECT m.* FROM memories m
                WHERE {_MEANINGFUL}
                ORDER BY m.date DESC LIMIT ?""",
            (limit,),
        )
        result = [Memory.from_row(row) for row in rows]
        self._attach_media(result)
        return result

    def count(self) -> int:
        return int(
            self.db.scalar(
                f"SELECT COUNT(*) FROM memories m WHERE {_MEANINGFUL}", default=0
            )
        )

    def media_count(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM memory_media", default=0))

    def all_media(self) -> list[MemoryMedia]:
        return [
            MemoryMedia.from_row(row)
            for row in self.db.query("SELECT * FROM memory_media ORDER BY id")
        ]
