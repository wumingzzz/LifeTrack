"""回收站：统一的软删除与恢复。

删除时先把整条记录（以及它的关联数据：日程的完成状态、习惯的打卡日志、
日程关联的时间记录 id）序列化进 `trash` 表，再删除原记录。恢复时按快照
重新插入，并处理主键冲突与外键失效，避免产生孤儿数据。

这份快照同时充当「删除墓碑」，未来做设备同步时可以直接复用。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from ..db import Database
from ..models import TrashItem
from ..utils import now_iso

ENTITY_TABLES = {
    "time_entry": "time_entries",
    "expense": "expenses",
    "schedule": "schedules",
    "diary": "diaries",
    "habit": "habits",
    "activity_template": "activity_templates",
}


class TrashRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    # ------------------------------------------------------------ 删除
    def move(self, entity: str, entity_id: int) -> int:
        payload = self._snapshot(entity, entity_id)
        if payload is None:
            raise ValueError("记录不存在，可能已经被删除")
        with self.db.transaction() as conn:
            cursor = conn.execute(
                """INSERT INTO trash(entity, entity_id, label, summary, payload, deleted_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    entity,
                    entity_id,
                    payload.get("label", ""),
                    payload.get("summary", ""),
                    json.dumps(payload, ensure_ascii=False),
                    now_iso(),
                ),
            )
            trash_id = int(cursor.lastrowid or 0)
            self._delete_original(conn, entity, entity_id)
        return trash_id

    def _snapshot(self, entity: str, entity_id: int) -> dict[str, Any] | None:
        table = ENTITY_TABLES.get(entity)
        if table is None:
            raise ValueError("不支持删除的数据类型")
        row = self.db.query_one(f'SELECT * FROM "{table}" WHERE id = ?', (entity_id,))
        if row is None:
            return None
        data = dict(row)
        payload: dict[str, Any] = {"table": table, "row": data, "label": "", "summary": ""}

        if entity == "time_entry":
            payload["label"] = f"{data['title']}（{data['start_at'][5:16]}）"
            payload["summary"] = f"{data['date']} · {data['start_at'][11:]}–{data['end_at'][11:]}"
        elif entity == "expense":
            name = self.db.scalar(
                "SELECT name FROM categories WHERE id = ?", (data["category_id"],), "未分类"
            )
            payload["label"] = data["note"] or name
            payload["summary"] = f"{data['date']} · {name} · ¥{data['amount_fen'] / 100:.2f}"
        elif entity == "schedule":
            payload["statuses"] = [
                dict(r)
                for r in self.db.query(
                    "SELECT * FROM schedule_status WHERE schedule_id = ?", (entity_id,)
                )
            ]
            payload["linked_entry_ids"] = [
                int(r["id"])
                for r in self.db.query(
                    "SELECT id FROM time_entries WHERE schedule_id = ?", (entity_id,)
                )
            ]
            payload["label"] = data["title"]
            payload["summary"] = (
                f"{data['date']} · {data['start_time'] or '全天'}"
                + (f"–{data['end_time']}" if data["end_time"] else "")
            )
        elif entity == "diary":
            payload["label"] = data["title"] or f"{data['date']} 的日记"
            snippet = (data["content"] or "").replace("\n", " ").strip()
            payload["summary"] = snippet[:50] + ("…" if len(snippet) > 50 else "")
        elif entity == "habit":
            payload["logs"] = [
                dict(r)
                for r in self.db.query(
                    "SELECT * FROM habit_logs WHERE habit_id = ?", (entity_id,)
                )
            ]
            payload["label"] = data["name"]
            done = sum(1 for log in payload["logs"] if log.get("done"))
            payload["summary"] = f"累计打卡 {done} 天"
        elif entity == "activity_template":
            payload["label"] = data["name"]
            payload["summary"] = f"活动：{data['title']}"
        return payload

    @staticmethod
    def _delete_original(conn, entity: str, entity_id: int) -> None:
        if entity == "schedule":
            # 计时器可能正挂在被删除的日程上，先解除关联，避免结束计时时外键失败
            conn.execute(
                "UPDATE timer_state SET schedule_id = NULL, occurrence_date = NULL "
                "WHERE schedule_id = ?",
                (entity_id,),
            )
        conn.execute(f'DELETE FROM "{ENTITY_TABLES[entity]}" WHERE id = ?', (entity_id,))

    # ------------------------------------------------------------ 恢复
    def restore(self, trash_id: int) -> str:
        row = self.db.query_one("SELECT * FROM trash WHERE id = ?", (trash_id,))
        if row is None:
            raise ValueError("回收站记录不存在")
        if row["restored_at"]:
            raise ValueError("这条记录已经恢复过了")
        payload = json.loads(row["payload"])
        entity = row["entity"]

        with self.db.transaction() as conn:
            if entity == "diary":
                existing = conn.execute(
                    "SELECT id FROM diaries WHERE date = ?", (payload["row"]["date"],)
                ).fetchone()
                if existing is not None and int(existing["id"]) != int(payload["row"]["id"]):
                    raise ValueError(
                        "该日期已经有新的日记，无法直接恢复旧版本。请先备份当前日记再重试。"
                    )
            new_id = self._insert(conn, payload)
            if entity == "schedule":
                for status in payload.get("statuses", []):
                    conn.execute(
                        """INSERT OR REPLACE INTO schedule_status
                           (schedule_id, occurrence_date, status, updated_at)
                           VALUES (?, ?, ?, ?)""",
                        (
                            new_id,
                            status["occurrence_date"],
                            status["status"],
                            status.get("updated_at") or now_iso(),
                        ),
                    )
                for entry_id in payload.get("linked_entry_ids", []):
                    conn.execute(
                        "UPDATE time_entries SET schedule_id = ? "
                        "WHERE id = ? AND schedule_id IS NULL",
                        (new_id, entry_id),
                    )
            elif entity == "habit":
                for log in payload.get("logs", []):
                    conn.execute(
                        """INSERT OR REPLACE INTO habit_logs(habit_id, date, done, created_at)
                           VALUES (?, ?, ?, ?)""",
                        (
                            new_id,
                            log["date"],
                            int(log.get("done", 1)),
                            log.get("created_at") or now_iso(),
                        ),
                    )
            conn.execute("UPDATE trash SET restored_at = ? WHERE id = ?", (now_iso(), trash_id))
        return entity

    def _insert(self, conn, payload: dict[str, Any]) -> int:
        table = payload["table"]
        columns = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}
        data = {key: value for key, value in payload["row"].items() if key in columns}
        original_id = data.get("id")
        if original_id is not None:
            taken = conn.execute(
                f'SELECT 1 FROM "{table}" WHERE id = ?', (original_id,)
            ).fetchone()
            if taken is not None:
                data.pop("id", None)
        # 关联对象已不存在时降级为未关联，避免外键失败或留下孤儿引用
        if table == "time_entries" and data.get("schedule_id") is not None:
            exists = conn.execute(
                "SELECT 1 FROM schedules WHERE id = ?", (data["schedule_id"],)
            ).fetchone()
            if exists is None:
                data["schedule_id"] = None
                data["occurrence_date"] = None
        if table in ("time_entries", "expenses", "activity_templates") and data.get("category_id"):
            exists = conn.execute(
                "SELECT 1 FROM categories WHERE id = ?", (data["category_id"],)
            ).fetchone()
            if exists is None:
                data["category_id"] = None
        names = ", ".join(f'"{name}"' for name in data)
        marks = ", ".join("?" for _ in data)
        cursor = conn.execute(
            f'INSERT INTO "{table}" ({names}) VALUES ({marks})', tuple(data.values())
        )
        return int(cursor.lastrowid or original_id or 0)

    # ------------------------------------------------------------ 查询与清理
    def list(self, limit: int = 200, include_restored: bool = False) -> list[TrashItem]:
        sql = "SELECT * FROM trash"
        if not include_restored:
            sql += " WHERE restored_at IS NULL"
        sql += " ORDER BY deleted_at DESC, id DESC LIMIT ?"
        return [TrashItem.from_row(r) for r in self.db.query(sql, (limit,))]

    def count(self) -> int:
        return int(
            self.db.scalar("SELECT COUNT(*) FROM trash WHERE restored_at IS NULL", default=0)
        )

    def payload_of(self, trash_id: int) -> dict[str, Any]:
        raw = self.db.scalar("SELECT payload FROM trash WHERE id = ?", (trash_id,))
        if raw is None:
            raise ValueError("回收站记录不存在")
        return json.loads(raw)

    def purge(self, trash_id: int) -> None:
        self.db.execute("DELETE FROM trash WHERE id = ?", (trash_id,))

    def purge_restored(self) -> int:
        """清理已经恢复过的墓碑记录（保留未恢复的）。"""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM trash WHERE restored_at IS NOT NULL")
            return int(cursor.rowcount or 0)

    def purge_expired(self, days: int) -> int:
        """删除超过保留期的回收站条目；只动已删除数据的墓碑，不碰在用记录。"""
        days = max(1, int(days))
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM trash WHERE restored_at IS NULL AND deleted_at < ?",
                (cutoff,),
            )
            return int(cursor.rowcount or 0)
