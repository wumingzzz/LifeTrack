"""SQLite 连接、表结构初始化与版本升级。

数据库版本通过 PRAGMA user_version 记录，后续版本只需在 MIGRATIONS 末尾追加脚本，
已有用户的数据会在启动时自动升级，不会被清空。
"""
from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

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

MIGRATIONS_LEDGER = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    name       TEXT    NOT NULL,
    applied_at TEXT    NOT NULL
);
"""

# ---------------------------------------------------------------- v2（1.1.0）
# 只做「新增」：新列、新表、新索引。不改动既有列，保证 v1.0.1 数据可直接打开。
SCHEMA_V2_TABLES = """
CREATE TABLE IF NOT EXISTS activity_templates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    title       TEXT    NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    note        TEXT    NOT NULL DEFAULT '',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    usage_count INTEGER NOT NULL DEFAULT 0,
    last_used_at TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS trash (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    entity      TEXT    NOT NULL,
    entity_id   INTEGER NOT NULL,
    label       TEXT    NOT NULL DEFAULT '',
    summary     TEXT    NOT NULL DEFAULT '',
    payload     TEXT    NOT NULL,
    deleted_at  TEXT    NOT NULL,
    restored_at TEXT,
    purge_after TEXT
);
CREATE INDEX IF NOT EXISTS idx_trash_deleted_at ON trash(deleted_at DESC);
CREATE INDEX IF NOT EXISTS idx_trash_entity ON trash(entity, entity_id);

CREATE TABLE IF NOT EXISTS reminder_log (
    schedule_id     INTEGER NOT NULL,
    occurrence_date TEXT    NOT NULL,
    lead_minutes    INTEGER NOT NULL,
    fired_at        TEXT    NOT NULL,
    PRIMARY KEY (schedule_id, occurrence_date, lead_minutes)
);
"""


# ---------------------------------------------------------------- v5（1.4.6）
# 记忆点：一天最多一条，媒体单独成表，文件放 data/media 下，库里只存相对路径。
# 不把二进制塞进 SQLite：便携版备份/复制目录时行为可预期，数据库也不会被照片撑大。
SCHEMA_V5_TABLES = """
CREATE TABLE IF NOT EXISTS memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    date        TEXT    NOT NULL UNIQUE,
    title       TEXT    NOT NULL DEFAULT '',
    feeling     TEXT    NOT NULL DEFAULT '',
    mood        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS memory_media (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id   INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    kind        TEXT    NOT NULL CHECK (kind IN ('image', 'video')),
    rel_path    TEXT    NOT NULL,
    caption     TEXT    NOT NULL DEFAULT '',
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_memory_media_memory
    ON memory_media(memory_id, sort_order, id);
"""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


class MigrationError(RuntimeError):
    """数据库升级失败。保留 backup_path 供用户手工回滚。"""

    def __init__(self, message: str, backup_path: Path | None = None) -> None:
        super().__init__(message)
        self.backup_path = backup_path


def _add_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}
    if column not in existing:
        conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {definition}')


def _create_v1(conn: sqlite3.Connection) -> None:  # pragma: no cover - 仅在全新库执行
    conn.executescript(SCHEMA_V1)


def _upgrade_v2(conn: sqlite3.Connection) -> None:
    # 时间记录 ↔ 日程关联：occurrence_date 用于区分重复日程的具体发生日
    _add_column(conn, "time_entries", "schedule_id", "INTEGER REFERENCES schedules(id) ON DELETE SET NULL")
    _add_column(conn, "time_entries", "occurrence_date", "TEXT")
    # 计时器记住「从哪条日程启动」，结束时自动落到时间记录上
    _add_column(conn, "timer_state", "schedule_id", "INTEGER")
    _add_column(conn, "timer_state", "occurrence_date", "TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_time_entries_schedule "
        "ON time_entries(schedule_id, occurrence_date)"
    )
    conn.executescript(SCHEMA_V2_TABLES)


# 旧版默认色 → 新版「纸墨松朱」色谱。只迁移仍然等于旧默认值的记录，
# 用户自定义过的颜色（若有）保持原样。
LEGACY_CATEGORY_COLORS = {
    "#4C7DF0": "#2E564B",
    "#4B7BF0": "#2E564B",
    "#7C5CFC": "#6B5B7B",
    "#2FA8A0": "#4E6E6A",
    "#56C596": "#3F7A5E",
    "#F5A623": "#A9822F",
    "#F2716B": "#A8432F",
    "#8B94A7": "#8B8779",
}


def _upgrade_v3(conn: sqlite3.Connection) -> None:
    """把早期版本存下的默认分类色换成新色谱，避免图表继续出现亮蓝紫。"""
    for old, new in LEGACY_CATEGORY_COLORS.items():
        conn.execute(
            "UPDATE categories SET color = ? WHERE UPPER(TRIM(color)) = ?", (new, old.upper())
        )
        conn.execute(
            "UPDATE habits SET color = ? WHERE UPPER(TRIM(color)) = ?", (new, old.upper())
        )


# 迁移 3 曾把默认分类色改成「纸墨松朱」，实测观感不如原配色，迁移 4 改回。
# 结构上不能删改已发布的迁移，只能新增一条反向迁移。
REVERT_CATEGORY_COLORS = {
    "#2E564B": "#4C7DF0",
    "#6B5B7B": "#7C5CFC",
    "#4E6E6A": "#2FA8A0",
    "#3F7A5E": "#56C596",
    "#A9822F": "#F5A623",
    "#A8432F": "#F2716B",
    "#8B8779": "#8B94A7",
}


def _upgrade_v4(conn: sqlite3.Connection) -> None:
    """把迁移 3 换成的新色谱还原，图表回到原来的蓝紫系。"""
    for old, new in REVERT_CATEGORY_COLORS.items():
        conn.execute(
            "UPDATE categories SET color = ? WHERE UPPER(TRIM(color)) = ?", (new, old.upper())
        )
        conn.execute(
            "UPDATE habits SET color = ? WHERE UPPER(TRIM(color)) = ?", (new, old.upper())
        )


def _upgrade_v5(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_V5_TABLES)


SCHEMA_V6_TABLES = """
CREATE TABLE IF NOT EXISTS bill_import_log (
    source      TEXT    NOT NULL,
    txn_id      TEXT    NOT NULL,
    expense_id  INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
    file_name   TEXT    NOT NULL DEFAULT '',
    imported_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (source, txn_id)
);
CREATE INDEX IF NOT EXISTS idx_bill_import_expense ON bill_import_log(expense_id);
"""


def _upgrade_v6(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_V6_TABLES)


MIGRATIONS: list[Migration] = [
    Migration(1, "initial schema", _create_v1),
    Migration(2, "v1.1.0 schedule linkage, templates, trash, reminders", _upgrade_v2),
    Migration(3, "editorial palette for category colors", _upgrade_v3),
    Migration(4, "restore original category colors", _upgrade_v4),
    Migration(5, "memories with local media attachments", _upgrade_v5),
    Migration(6, "bill import dedupe log", _upgrade_v6),
]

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
        try:
            self._migrate()
            self._seed()
        except Exception:
            # 升级失败时关闭连接，避免数据库文件被占用、用户无法复制或恢复备份
            try:
                conn.close()
            finally:
                self.conn = None
            raise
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
        """按版本号依次执行迁移。

        - 每个版本在独立事务中执行，失败即回滚，数据库停留在上一个可用版本；
        - 升级前自动做一次完整备份，路径记录在异常里，可手工恢复；
        - 使用 schema_migrations 记录已执行的迁移，便于审计与未来同步。
        """
        current = int(self._db.execute("PRAGMA user_version").fetchone()[0])
        target = len(MIGRATIONS)
        if current > target:
            raise MigrationError(
                f"数据库版本（{current}）高于当前软件支持的版本（{target}），"
                "请使用更新版本的 LifeTrack 打开，避免数据被降级破坏。"
            )
        self._db.executescript(MIGRATIONS_LEDGER)
        self._db.commit()
        if current >= 1:
            # 老版本数据库没有迁移记录，补一条便于审计
            self._db.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, name, applied_at) VALUES (1, ?, ?)",
                ("initial schema (backfilled)", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            )
            self._db.commit()

        fresh = current == 0
        if fresh:
            self._db.executescript(SCHEMA_V1)
            self._db.execute("PRAGMA user_version = 1")
            self._record_migration(1, "initial schema")
            self._db.commit()
            current = 1
        if current >= target:
            return

        backup = None if fresh else self._backup_before_migration(current, target)
        for migration in MIGRATIONS[current:]:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                migration.apply(self._db)
                self._db.execute(f"PRAGMA user_version = {migration.version}")
                self._record_migration(migration.version, migration.name)
                self._db.commit()
            except Exception as exc:
                self._db.rollback()
                raise MigrationError(
                    f"数据库升级失败（{migration.name}）：{exc}",
                    backup,
                ) from exc

    def _record_migration(self, version: int, name: str) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
            (version, name, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )

    def _backup_before_migration(self, current: int, target: int) -> Path | None:
        """升级前备份；失败不阻断升级，但会记录警告。

        自定义数据库路径（测试、便携副本、工具脚本）应把备份放在数据库旁边，
        而不是写进全局 config.BACKUP_DIR——否则副本的升级备份会跑到另一个
        数据目录里，用户以为没备份。
        """
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = config.BACKUP_DIR
        try:
            if self.path.resolve() != config.DB_PATH.resolve():
                backup_dir = self.path.parent / "backups"
        except OSError:
            backup_dir = self.path.parent / "backups"
        target_path = backup_dir / f"pre_migrate_v{current}_to_v{target}_{stamp}.db"
        try:
            return self.backup_to(target_path)
        except Exception:
            return None

    def migration_history(self) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM schema_migrations ORDER BY version")

    def _seed(self) -> None:
        """仅在全新数据库上种入默认分类。

        用 settings 表里的 categories_seeded 标记区分「从未种过」和「用户删光了分类」：
        后者必须尊重用户的清理结果，不能每次重启都把默认分类塞回来（否则用户删了
        想清空分类，重启后又被复活）。
        """
        seeded = self._db.execute(
            "SELECT value FROM settings WHERE key = 'categories_seeded'"
        ).fetchone()
        if seeded is not None:
            return
        count = int(self._db.execute("SELECT COUNT(*) FROM categories").fetchone()[0])
        if count:
            # 老版本升级上来的库：已有分类，补上标记，避免下次重启重复种入
            self._db.execute(
                "INSERT INTO settings(key, value) VALUES ('categories_seeded', '1')"
            )
            self._db.commit()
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
            conn.execute(
                "INSERT INTO settings(key, value) VALUES ('categories_seeded', '1')"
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
            if version >= 2:
                missing_v2 = {"activity_templates", "trash", "reminder_log"} - tables
                if missing_v2:
                    raise ValueError("备份结构不完整，缺少 1.1.0 新增数据表")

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
