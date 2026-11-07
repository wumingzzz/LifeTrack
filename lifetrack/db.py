"""SQLite 连接、表结构初始化与版本升级。

数据库版本通过 PRAGMA user_version 记录，后续版本只需在 MIGRATIONS 末尾追加脚本，
已有用户的数据会在启动时自动升级，不会被清空。
"""
from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Sequence

from . import config

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    color       TEXT    NOT NULL DEFAULT '#4C7DF0',
    kind        TEXT    NOT NULL CHECK (kind IN ('time', 'expense')),
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (name, kind)
);

CREATE TABLE IF NOT EXISTS time_entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT    NOT NULL,                 -- 开始日期 YYYY-MM-DD
    start_at    TEXT    NOT NULL,                 -- YYYY-MM-DD HH:MM
    end_at      TEXT    NOT NULL,                 -- YYYY-MM-DD HH:MM
    title       TEXT    NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_time_entries_date ON time_entries(date);
CREATE INDEX IF NOT EXISTS idx_time_entries_range ON time_entries(start_at, end_at);

CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT    NOT NULL,
    amount_fen  INTEGER NOT NULL CHECK (amount_fen > 0),
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);

CREATE TABLE IF NOT EXISTS budgets (
    month       TEXT    PRIMARY KEY,               -- YYYY-MM
    amount_fen  INTEGER NOT NULL CHECK (amount_fen >= 0),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS schedules (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    date           TEXT    NOT NULL,
    start_time     TEXT,                             -- HH:MM，NULL 表示全天
    end_time       TEXT,
    title          TEXT    NOT NULL,
    category_id    INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note           TEXT    NOT NULL DEFAULT '',
    status         TEXT    NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'done', 'cancelled')),
    recurrence     TEXT    NOT NULL DEFAULT 'none'
                   CHECK (recurrence IN ('none', 'daily', 'weekly', 'monthly')),
    recurrence_end TEXT,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at     TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_schedules_date ON schedules(date);

CREATE TABLE IF NOT EXISTS schedule_status (
    schedule_id     INTEGER NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
    occurrence_date TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('pending', 'done', 'cancelled')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (schedule_id, occurrence_date)
);

CREATE TABLE IF NOT EXISTS diaries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT    NOT NULL UNIQUE,
    title       TEXT    NOT NULL DEFAULT '',
    content     TEXT    NOT NULL DEFAULT '',
    mood        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS habits (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    icon        TEXT    NOT NULL DEFAULT '✅',
    color       TEXT    NOT NULL DEFAULT '#4C7DF0',
    note        TEXT    NOT NULL DEFAULT '',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    is_active   INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL DEFAULT (date('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS habit_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    habit_id    INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
    date        TEXT    NOT NULL,
    done        INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (habit_id, date)
);
CREATE INDEX IF NOT EXISTS idx_habit_logs_date ON habit_logs(date);

CREATE TABLE IF NOT EXISTS timer_state (
    id                 INTEGER PRIMARY KEY CHECK (id = 1),
    title              TEXT    NOT NULL DEFAULT '',
    category_id        INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note               TEXT    NOT NULL DEFAULT '',
    started_at         TEXT,                        -- 当前计时段开始时间，暂停时为 NULL
    accumulated_seconds INTEGER NOT NULL DEFAULT 0,
    is_paused          INTEGER NOT NULL DEFAULT 1,
    updated_at         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL DEFAULT ''
);
"""

MIGRATIONS: list[str] = [SCHEMA_V1]

REQUIRED_BACKUP_COLUMNS: dict[str, set[str]] = {    "categories": {"id", "name", "color", "kind", "sort_order", "is_active"},
    "time_entries": {"id", "date", "start_at", "end_at", "title", "category_id", "note"},
    "expenses": {"id", "date", "amount_fen", "category_id", "note"},
    "budgets": {"month", "amount_fen"},
    "schedules": {
        "id",
        "date",
        "start_time",
        "end_time",
        "title",
        "category_id",
        "note",
        "status",
        "recurrence",
        "recurrence_end",
    },
    "schedule_status": {"schedule_id", "occurrence_date", "status"},
    "diaries": {"id", "date", "title", "content", "mood", "updated_at"},
    "habits": {"id", "name", "icon", "color", "note", "sort_order", "is_active", "created_at"},
    "habit_logs": {"habit_id", "date", "done"},
    "timer_state": {
        "id",
        "title",
        "category_id",
        "note",
        "started_at",
        "accumulated_seconds",
        "is_paused",
    },
    "settings": {"key", "value"},
}

DEFAULT_TIME_CATEGORIES = [
    ("学习", "#4C7DF0"),
    ("科研", "#7C5CFC"),
    ("工作", "#2FA8A0"),
    ("运动", "#56C596"),
    ("休息", "#F5A623"),
    ("娱乐", "#F2716B"),
    ("生活", "#8B94A7"),
]

DEFAULT_EXPENSE_CATEGORIES = [
    ("餐饮", "#F5A623"),
    ("交通", "#4C7DF0"),
    ("购物", "#F2716B"),
    ("学习", "#7C5CFC"),
    ("娱乐", "#2FA8A0"),
    ("生活用品", "#56C596"),
    ("其他", "#8B94A7"),
]


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else config.DB_PATH
        self.conn: sqlite3.Connection | None = None

    # ---------------------------------------------------------- 基础操作
    def connect(self) -> "Database":
        if self.conn is not None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA foreign_keys = ON")
        self.conn = conn
        self._migrate()
        self._seed()
        return self

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.commit()
            except sqlite3.Error:
                pass
            self.conn.close()
            self.conn = None

    @property
    def _db(self) -> sqlite3.Connection:
        if self.conn is None:
            raise RuntimeError("数据库尚未连接")
        return self.conn

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        return list(self._db.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
        return self._db.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: Sequence[Any] = (), default: Any = None) -> Any:
        row = self.query_one(sql, params)
        if row is None:
            return default
        value = row[0]
        return default if value is None else value

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        cur = self._db.execute(sql, params)
        self._db.commit()
        return int(cur.lastrowid or 0)

    def execute_many(self, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        self._db.executemany(sql, rows)
        self._db.commit()

    @contextmanager
    def transaction(self):
        try:
            yield self._db
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise

    # ---------------------------------------------------------- 版本与初始化
    def _migrate(self) -> None:
        current = int(self._db.execute("PRAGMA user_version").fetchone()[0])
        for index in range(current, len(MIGRATIONS)):
            self._db.executescript(MIGRATIONS[index])
            self._db.execute(f"PRAGMA user_version = {index + 1}")
            self._db.commit()

    def _seed(self) -> None:
        count = int(self._db.execute("SELECT COUNT(*) FROM categories").fetchone()[0])
        if count:
            return
        with self.transaction() as conn:
            for order, (name, color) in enumerate(DEFAULT_TIME_CATEGORIES):
                conn.execute(
                    "INSERT INTO categories(name, color, kind, sort_order) VALUES (?, ?, 'time', ?)",
                    (name, color, order),
                )
            for order, (name, color) in enumerate(DEFAULT_EXPENSE_CATEGORIES):
                conn.execute(
                    "INSERT INTO categories(name, color, kind, sort_order) VALUES (?, ?, 'expense', ?)",
                    (name, color, order),
                )

    # ---------------------------------------------------------- 备份
    def backup_to(self, target: str | Path) -> Path:
        """使用 SQLite 在线备份 API，保证复制出的文件是一致的。"""
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        dest = sqlite3.connect(str(target))
        try:
            self._db.backup(dest)
        finally:
            dest.close()
        return target

    def restore_from(self, source: str | Path) -> None:
        """用备份文件覆盖当前数据库（先关闭连接，恢复后重新连接）。

        调用方需要保证在此之前已经做过一次安全备份。
        """
        source = Path(source)
        if not source.exists() or not source.is_file():
            raise FileNotFoundError(f"备份文件不存在：{source}")
        if source.resolve() == self.path.resolve():
            raise ValueError("不能使用当前正在使用的数据库文件作为备份")
        self._validate_backup(source)

        # 先完整复制到同目录临时文件，成功后再替换，避免复制失败损坏当前数据库
        temp = self.path.with_name(self.path.name + ".restore_tmp")
        if temp.exists():
            temp.unlink()
        try:
            src = sqlite3.connect(str(source))
            dst = sqlite3.connect(str(temp))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()

            self.close()
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(self.path) + suffix)
                if sidecar.exists():
                    sidecar.unlink()
            os.replace(temp, self.path)
        except Exception:
            try:
                if temp.exists():
                    temp.unlink()
            except OSError:
                pass
            if self.conn is None:
                try:
                    self.connect()
                except Exception:
                    pass
            raise
        self.connect()

    def _validate_backup(self, source: Path) -> None:
        """只读校验备份：完整性、版本、表结构，拒绝未知触发器和过期结构。"""
        check = sqlite3.connect(str(source))
        try:
            integrity = check.execute("PRAGMA integrity_check").fetchone()
            if not integrity or str(integrity[0]).lower() != "ok":
                raise ValueError("备份文件完整性检查失败，可能已损坏")

            version = int(check.execute("PRAGMA user_version").fetchone()[0])
            if not (1 <= version <= len(MIGRATIONS)):
                raise ValueError(
                    f"备份版本不兼容（文件版本 {version}，当前支持 1-{len(MIGRATIONS)}）"
                )

            tables = {
                row[0]
                for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            missing = set(REQUIRED_BACKUP_COLUMNS) - tables
            if missing:
                raise ValueError("所选文件不是有效的 LifeTrack 备份（缺少数据表）")

            triggers = int(
                check.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger'"
                ).fetchone()[0]
            )
            if triggers:
                raise ValueError("备份中包含未知触发器，为避免执行未知逻辑已拒绝恢复")

            for table, expected in REQUIRED_BACKUP_COLUMNS.items():
                actual = {
                    row[1]
                    for row in check.execute(f'PRAGMA table_info("{table}")').fetchall()
                }
                absent = expected - actual
                if absent:
                    raise ValueError(
                        f"备份结构不完整：{table} 缺少字段 {', '.join(sorted(absent))}"
                    )

            date_columns = (
                ("time_entries", "date"),
                ("expenses", "date"),
                ("schedules", "date"),
                ("schedules", "recurrence_end"),
                ("schedule_status", "occurrence_date"),
                ("diaries", "date"),
                ("habit_logs", "date"),
                ("habits", "created_at"),
            )
            for table, column in date_columns:
                invalid = int(
                    check.execute(
                        f"SELECT COUNT(*) FROM {table} "
                        f"WHERE {column} IS NOT NULL AND date({column}) IS NULL"
                    ).fetchone()[0]
                )
                if invalid:
                    raise ValueError(f"备份包含无效日期：{table}.{column}")

            datetime_columns = (
                ("time_entries", "start_at"),
                ("time_entries", "end_at"),
                ("timer_state", "started_at"),
            )
            for table, column in datetime_columns:
                invalid = int(
                    check.execute(
                        f"SELECT COUNT(*) FROM {table} "
                        f"WHERE {column} IS NOT NULL AND datetime({column}) IS NULL"
                    ).fetchone()[0]
                )
                if invalid:
                    raise ValueError(f"备份包含无效时间：{table}.{column}")

            for table, column in (("schedules", "start_time"), ("schedules", "end_time")):
                invalid = int(
                    check.execute(
                        f"SELECT COUNT(*) FROM {table} "
                        f"WHERE {column} IS NOT NULL AND time({column}) IS NULL"
                    ).fetchone()[0]
                )
                if invalid:
                    raise ValueError(f"备份包含无效时刻：{table}.{column}")

            if int(check.execute("SELECT COUNT(*) FROM expenses WHERE amount_fen <= 0").fetchone()[0]):
                raise ValueError("备份包含无效金额，已拒绝恢复")
            if int(check.execute("SELECT COUNT(*) FROM budgets WHERE amount_fen < 0").fetchone()[0]):
                raise ValueError("备份包含无效预算，已拒绝恢复")

            color_pattern = re.compile(r"^#[0-9A-Fa-f]{6}$")
            colors = [
                row[0]
                for row in check.execute(
                    "SELECT color FROM categories UNION ALL SELECT color FROM habits"
                ).fetchall()
            ]
            if any(not color_pattern.match(str(color or "")) for color in colors):
                raise ValueError("备份包含无效颜色值，已拒绝恢复")
        finally:
            check.close()

    def schema_version(self) -> int:
        return int(self._db.execute("PRAGMA user_version").fetchone()[0])
