"""SQLite 连接、表结构初始化与版本升级。

数据库版本通过 PRAGMA user_version 记录，后续版本只需在 MIGRATIONS 末尾追加脚本，
已有用户的数据会在启动时自动升级，不会被清空。
"""
from __future__ import annotations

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
        if current < len(MIGRATIONS):
            pass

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
        if not source.exists():
            raise FileNotFoundError(f"备份文件不存在：{source}")
        check = sqlite3.connect(str(source))
        try:
            tables = {
                row[0]
                for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        finally:
            check.close()
        required = {"categories", "time_entries", "expenses", "schedules", "diaries", "habits"}
        if not required.issubset(tables):
            raise ValueError("所选文件不是有效的 LifeTrack 备份")

        self.close()
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.path) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        src = sqlite3.connect(str(source))
        dst = sqlite3.connect(str(self.path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        self.connect()

    def schema_version(self) -> int:
        return int(self._db.execute("PRAGMA user_version").fetchone()[0])
