"""数据模型（与数据库表一一对应的轻量 dataclass）。"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date as Date, datetime


def _get(row: sqlite3.Row, key: str, default=None):
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return default if value is None else value


@dataclass
class Category:
    id: int
    name: str
    color: str
    kind: str
    sort_order: int = 0
    is_active: bool = True

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Category":
        return cls(
            id=int(row["id"]),
            name=row["name"],
            color=row["color"],
            kind=row["kind"],
            sort_order=int(_get(row, "sort_order", 0)),
            is_active=bool(_get(row, "is_active", 1)),
        )


@dataclass
class TimeEntry:
    id: int
    date: str
    start_at: str
    end_at: str
    title: str
    category_id: int | None
    note: str = ""
    category_name: str = ""
    category_color: str = "#4C7DF0"
    schedule_id: int | None = None
    occurrence_date: str | None = None

    @property
    def start_dt(self) -> datetime:
        return datetime.strptime(self.start_at, "%Y-%m-%d %H:%M")

    @property
    def end_dt(self) -> datetime:
        return datetime.strptime(self.end_at, "%Y-%m-%d %H:%M")

    @property
    def minutes(self) -> int:
        return max(0, int(round((self.end_dt - self.start_dt).total_seconds() / 60)))

    @property
    def is_linked(self) -> bool:
        return self.schedule_id is not None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "TimeEntry":
        return cls(
            id=int(row["id"]),
            date=row["date"],
            start_at=row["start_at"],
            end_at=row["end_at"],
            title=row["title"],
            category_id=_get(row, "category_id"),
            note=_get(row, "note", ""),
            category_name=_get(row, "category_name", "") or "未分类",
            category_color=_get(row, "category_color", "#8B94A7"),
            schedule_id=_get(row, "schedule_id"),
            occurrence_date=_get(row, "occurrence_date"),
        )


@dataclass
class Expense:
    id: int
    date: str
    amount_fen: int
    category_id: int | None
    note: str = ""
    category_name: str = ""
    category_color: str = "#F5A623"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Expense":
        return cls(
            id=int(row["id"]),
            date=row["date"],
            amount_fen=int(row["amount_fen"]),
            category_id=_get(row, "category_id"),
            note=_get(row, "note", ""),
            category_name=_get(row, "category_name", "") or "未分类",
            category_color=_get(row, "category_color", "#8B94A7"),
        )


@dataclass
class Schedule:
    id: int
    date: str
    title: str
    start_time: str | None
    end_time: str | None
    category_id: int | None
    note: str = ""
    status: str = "pending"
    recurrence: str = "none"
    recurrence_end: str | None = None
    category_name: str = "日程"
    category_color: str = "#4C7DF0"

    @property
    def is_all_day(self) -> bool:
        return not self.start_time

    @property
    def time_text(self) -> str:
        if self.is_all_day:
            return "全天"
        if self.end_time:
            return f"{self.start_time} – {self.end_time}"
        return str(self.start_time)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Schedule":
        return cls(
            id=int(row["id"]),
            date=row["date"],
            title=row["title"],
            start_time=_get(row, "start_time"),
            end_time=_get(row, "end_time"),
            category_id=_get(row, "category_id"),
            note=_get(row, "note", ""),
            status=_get(row, "status", "pending"),
            recurrence=_get(row, "recurrence", "none"),
            recurrence_end=_get(row, "recurrence_end"),
            category_name=_get(row, "category_name", "") or "日程",
            category_color=_get(row, "category_color", "#4C7DF0"),
        )


@dataclass
class Occurrence:
    """日程在某个具体日期的一次出现（重复日程会展开成多条）。"""

    schedule: Schedule
    date: str
    status: str = "pending"

    @property
    def is_recurring(self) -> bool:
        return self.schedule.recurrence != "none"

    @property
    def date_obj(self) -> Date:
        return Date.fromisoformat(self.date)


@dataclass
class PlanActual:
    """一条日程的计划与实际执行对比（只统计真正关联到该次日程的时间记录）。"""

    occurrence: Occurrence
    planned_minutes: int = 0
    actual_minutes: int = 0
    entry_count: int = 0
    first_start: datetime | None = None
    last_end: datetime | None = None

    @property
    def ratio(self) -> float:
        if self.planned_minutes <= 0:
            return 0.0
        return self.actual_minutes / self.planned_minutes * 100

    @property
    def planned_start(self) -> datetime | None:
        schedule = self.occurrence.schedule
        if schedule.is_all_day or not schedule.start_time:
            return None
        return datetime.strptime(f"{self.occurrence.date} {schedule.start_time}", "%Y-%m-%d %H:%M")

    @property
    def planned_end(self) -> datetime | None:
        schedule = self.occurrence.schedule
        if schedule.is_all_day or not schedule.end_time:
            return None
        return datetime.strptime(f"{self.occurrence.date} {schedule.end_time}", "%Y-%m-%d %H:%M")

    @property
    def start_delay(self) -> int | None:
        """正数表示比计划晚开始，负数表示提前开始。"""
        planned, actual = self.planned_start, self.first_start
        if planned is None or actual is None:
            return None
        return int(round((actual - planned).total_seconds() / 60))

    @property
    def end_delta(self) -> int | None:
        """正数表示比计划晚结束，负数表示提前结束。"""
        planned, actual = self.planned_end, self.last_end
        if planned is None or actual is None:
            return None
        return int(round((actual - planned).total_seconds() / 60))

    @property
    def has_actual(self) -> bool:
        return self.actual_minutes > 0


@dataclass
class ActivityTemplate:
    id: int
    name: str
    title: str
    category_id: int | None
    note: str = ""
    sort_order: int = 0
    usage_count: int = 0
    last_used_at: str | None = None
    category_name: str = ""
    category_color: str = "#4C7DF0"


@dataclass
class TrashItem:
    id: int
    entity: str
    entity_id: int
    label: str
    summary: str
    deleted_at: str
    restored_at: str | None = None

    ENTITY_NAMES = {
        "time_entry": "时间记录",
        "expense": "花销",
        "schedule": "日程",
        "diary": "日记",
        "habit": "习惯",
        "activity_template": "活动模板",
    }

    @property
    def entity_name(self) -> str:
        return self.ENTITY_NAMES.get(self.entity, self.entity)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "TrashItem":
        return cls(
            id=int(row["id"]),
            entity=row["entity"],
            entity_id=int(row["entity_id"]),
            label=_get(row, "label", ""),
            summary=_get(row, "summary", ""),
            deleted_at=_get(row, "deleted_at", ""),
            restored_at=_get(row, "restored_at"),
        )


@dataclass
class DiaryEntry:
    id: int
    date: str
    title: str
    content: str
    mood: str
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "DiaryEntry":
        return cls(
            id=int(row["id"]),
            date=row["date"],
            title=_get(row, "title", ""),
            content=_get(row, "content", ""),
            mood=_get(row, "mood", ""),
            created_at=_get(row, "created_at", ""),
            updated_at=_get(row, "updated_at", ""),
        )


@dataclass
class MemoryMedia:
    """记忆点里的一项媒体：图片或视频，只存 data/media 下的相对路径。"""

    id: int
    memory_id: int
    kind: str
    rel_path: str
    caption: str = ""
    sort_order: int = 0
    created_at: str = ""

    @property
    def is_video(self) -> bool:
        return self.kind == "video"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "MemoryMedia":
        return cls(
            id=int(row["id"]),
            memory_id=int(row["memory_id"]),
            kind=row["kind"],
            rel_path=row["rel_path"],
            caption=_get(row, "caption", ""),
            sort_order=int(_get(row, "sort_order", 0)),
            created_at=_get(row, "created_at", ""),
        )


@dataclass
class Memory:
    """一天一条的「记忆点」：值得记住的日子，带照片/视频与感受。"""

    id: int
    date: str
    title: str = ""
    feeling: str = ""
    mood: str = ""
    created_at: str = ""
    updated_at: str = ""
    media: list[MemoryMedia] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (self.title.strip() or self.feeling.strip() or self.mood or self.media)

    @property
    def image_count(self) -> int:
        return sum(1 for item in self.media if not item.is_video)

    @property
    def video_count(self) -> int:
        return sum(1 for item in self.media if item.is_video)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Memory":
        return cls(
            id=int(row["id"]),
            date=row["date"],
            title=_get(row, "title", ""),
            feeling=_get(row, "feeling", ""),
            mood=_get(row, "mood", ""),
            created_at=_get(row, "created_at", ""),
            updated_at=_get(row, "updated_at", ""),
        )


@dataclass
class Habit:
    id: int
    name: str
    icon: str = "✅"
    color: str = "#4C7DF0"
    note: str = ""
    sort_order: int = 0
    is_active: bool = True
    created_at: str = ""
    done_today: bool = False
    streak: int = 0
    total_done: int = 0

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Habit":
        return cls(
            id=int(row["id"]),
            name=row["name"],
            icon=_get(row, "icon", "✅"),
            color=_get(row, "color", "#4C7DF0"),
            note=_get(row, "note", ""),
            sort_order=int(_get(row, "sort_order", 0)),
            is_active=bool(_get(row, "is_active", 1)),
            created_at=_get(row, "created_at", ""),
        )


@dataclass
class TimerState:
    title: str = ""
    category_id: int | None = None
    note: str = ""
    started_at: str | None = None
    accumulated_seconds: int = 0
    is_paused: bool = True
    schedule_id: int | None = None
    occurrence_date: str | None = None

    @property
    def running(self) -> bool:
        return self.started_at is not None and not self.is_paused

    def elapsed_seconds(self, now: datetime | None = None) -> int:
        total = self.accumulated_seconds
        if self.started_at and not self.is_paused:
            now = now or datetime.now()
            started = datetime.strptime(self.started_at, "%Y-%m-%d %H:%M:%S")
            total += max(0, int((now - started).total_seconds()))
        return total

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "TimerState":
        return cls(
            title=_get(row, "title", ""),
            category_id=_get(row, "category_id"),
            note=_get(row, "note", ""),
            started_at=_get(row, "started_at"),
            accumulated_seconds=int(_get(row, "accumulated_seconds", 0)),
            is_paused=bool(_get(row, "is_paused", 1)),
            schedule_id=_get(row, "schedule_id"),
            occurrence_date=_get(row, "occurrence_date"),
        )


@dataclass
class PeriodStats:
    label: str
    start: Date
    end: Date
    time_minutes: int = 0
    time_by_category: list[tuple[str, int, str]] = field(default_factory=list)
    expense_fen: int = 0
    expense_by_category: list[tuple[str, int, str]] = field(default_factory=list)
    schedule_total: int = 0
    schedule_done: int = 0
    schedule_pending: int = 0
    schedule_cancelled: int = 0
    habit_rates: list[tuple[str, float, int]] = field(default_factory=list)

    @property
    def schedule_rate(self) -> float:
        if not self.schedule_total:
            return 0.0
        return self.schedule_done / self.schedule_total * 100
