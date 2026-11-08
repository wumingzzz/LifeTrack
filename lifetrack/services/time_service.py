"""时间记录业务逻辑：校验、重叠处理、按天统计、计时器状态机。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from ..models import TimeEntry, TimerState
from ..repo.categories import CategoryRepo
from ..repo.time_entries import TimeEntryRepo
from ..utils import (
    day_end,
    day_start,
    ds,
    format_minutes,
    split_interval_by_day,
)


class ValidationError(ValueError):
    """用户输入不合法（可以在界面直接提示）。"""


@dataclass
class TimelineSegment:
    entry: TimeEntry
    start_minute: int  # 相对当天 00:00 的分钟
    end_minute: int
    minutes: int


@dataclass
class TimeDaySummary:
    day: date
    total_minutes: int
    by_category: list[tuple[str, int, str]]
    timeline: list[TimelineSegment]
    entries: list[TimeEntry]
    unrecorded_minutes: int
    elapsed_minutes: int
    overlap_minutes: int = 0


class TimeService:
    MAX_TIMER_SECONDS = 24 * 3600

    def __init__(self, repo: TimeEntryRepo, categories: CategoryRepo) -> None:
        self.repo = repo
        self.categories = categories
        self.trash = None  # 由 Services 注入，删除时进回收站

    # ------------------------------------------------------------ 校验
    def _validate(self, start: datetime, end: datetime, title: str) -> None:
        if not title.strip():
            raise ValidationError("请输入活动名称")
        if end <= start:
            raise ValidationError("结束时间必须晚于开始时间")
        if (end - start) > timedelta(hours=24):
            raise ValidationError("单条时间记录不能超过 24 小时")
        if end.date() > start.date() + timedelta(days=1):
            raise ValidationError("记录跨天过多，请拆分为多条记录")

    def _validate_category(self, category_id: int | None) -> None:
        if category_id is None:
            return
        category = self.categories.get(category_id)
        if category is None or category.kind != "time":
            raise ValidationError("请选择一个有效的时间分类")

    def check_conflicts(
        self, start: datetime, end: datetime, exclude_id: int | None = None
    ) -> list[TimeEntry]:
        return self.repo.find_overlaps(start, end, exclude_id)

    def save_entry(
        self,
        start: datetime,
        end: datetime,
        title: str,
        category_id: int | None,
        note: str = "",
        entry_id: int | None = None,
        allow_conflict: bool = False,
        schedule_id: int | None = None,
        occurrence_date: str | None = None,
    ) -> int:
        self._validate(start, end, title)
        self._validate_category(category_id)
        self._validate_schedule_link(schedule_id, occurrence_date)
        conflicts = self.check_conflicts(start, end, entry_id)
        if conflicts and not allow_conflict:
            first = conflicts[0]
            raise ValidationError(
                f"该时间段与「{first.title}（{first.start_at[11:]}–{first.end_at[11:]}）」重叠，请调整后再保存"
            )
        if entry_id:
            self.repo.update(entry_id, start, end, title, category_id, note)
            if schedule_id is not None:
                self.repo.set_schedule_link(entry_id, schedule_id, occurrence_date)
            return entry_id
        return self.repo.create(
            start, end, title, category_id, note, schedule_id, occurrence_date
        )

    def _validate_schedule_link(
        self, schedule_id: int | None, occurrence_date: str | None
    ) -> None:
        if schedule_id is None:
            return
        # 只做存在性校验：日程可能在事后被删除，此时历史记录保持未关联即可
        if not self.repo.schedule_exists(schedule_id):
            raise ValidationError("要关联的日程不存在，可能已被删除")

    def link_entry(
        self, entry_id: int, schedule_id: int | None, occurrence_date: str | None
    ) -> None:
        """把已有时间记录关联到某次日程；传 None 表示解除关联。"""
        entry = self.repo.get(entry_id)
        if entry is None:
            raise ValidationError("时间记录不存在")
        if schedule_id is None:
            self.repo.set_schedule_link(entry_id, None, None)
            return
        self._validate_schedule_link(schedule_id, occurrence_date)
        if not occurrence_date:
            raise ValidationError("请选择要关联的日程日期")
        self.repo.set_schedule_link(entry_id, schedule_id, occurrence_date)

    def delete_entry(self, entry_id: int) -> int | None:
        """删除时间记录：默认进入回收站，返回回收站条目 id。"""
        if self.trash is not None:
            return self.trash.delete("time_entry", entry_id)
        self.repo.delete(entry_id)
        return None

    # ------------------------------------------------------------ 统计
    @staticmethod
    def elapsed_minutes_of_day(day: date, now: datetime | None = None) -> int:
        """一天已经过去的分钟数；未来日期为 0。"""
        now = now or datetime.now()
        today_date = now.date()
        if day < today_date:
            return 24 * 60
        if day == today_date:
            return now.hour * 60 + now.minute
        return 0

    def day_summary(self, day: date, now: datetime | None = None) -> TimeDaySummary:
        entries = self.repo.list_for_day(day)
        lo, hi = day_start(day), day_end(day)
        total = 0
        by_category: dict[tuple[str, str], int] = {}
        timeline: list[TimelineSegment] = []
        for entry in entries:
            seg_start = max(entry.start_dt, lo)
            seg_end = min(entry.end_dt, hi)
            if seg_end <= seg_start:
                continue
            minutes = int(round((seg_end - seg_start).total_seconds() / 60))
            if minutes <= 0:
                continue
            total += minutes
            key = (entry.category_name, entry.category_color)
            by_category[key] = by_category.get(key, 0) + minutes
            timeline.append(
                TimelineSegment(
                    entry=entry,
                    start_minute=int((seg_start - lo).total_seconds() // 60),
                    end_minute=int((seg_end - lo).total_seconds() // 60),
                    minutes=minutes,
                )
            )
        ordered = sorted(
            ((name, mins, color) for (name, color), mins in by_category.items()),
            key=lambda item: item[1],
            reverse=True,
        )
        elapsed = self.elapsed_minutes_of_day(day, now)
        unrecorded = max(0, elapsed - total)

        # 顺带检测历史数据中是否存在重叠（例如直接改库或允许冲突保存的情况）。
        # 用扫描线维护「已见过的最大结束点」，而不是只比较相邻两条：
        # A[0,100] B[10,20] C[30,40] 里 A 与 C 也重叠，相邻比较会漏掉。
        timeline_sorted = sorted(timeline, key=lambda t: t.start_minute)
        overlap = 0
        max_end = -1
        for seg in timeline_sorted:
            if seg.start_minute < max_end:
                overlap += min(max_end, seg.end_minute) - seg.start_minute
            max_end = max(max_end, seg.end_minute)
        return TimeDaySummary(
            day=day,
            total_minutes=total,
            by_category=ordered,
            timeline=timeline_sorted,
            entries=entries,
            unrecorded_minutes=unrecorded,
            elapsed_minutes=elapsed,
            overlap_minutes=max(0, overlap),
        )

    def range_summary(self, start: date, end: date) -> tuple[int, list[tuple[str, int, str]], dict[str, int]]:
        """返回 (总分钟, [(分类, 分钟, 颜色)], {日期: 分钟})，跨天记录按自然日拆分。"""
        entries = self.repo.list_range(start, end)
        by_category: dict[tuple[str, str], int] = {}
        daily: dict[str, int] = {}
        total = 0
        for entry in entries:
            for day_text, minutes in split_interval_by_day(entry.start_dt, entry.end_dt):
                if not (ds(start) <= day_text <= ds(end)):
                    continue
                total += minutes
                daily[day_text] = daily.get(day_text, 0) + minutes
                key = (entry.category_name, entry.category_color)
                by_category[key] = by_category.get(key, 0) + minutes
        ordered = sorted(
            ((name, mins, color) for (name, color), mins in by_category.items()),
            key=lambda item: item[1],
            reverse=True,
        )
        return total, ordered, daily

    def minutes_by_category(self, start: date, end: date) -> dict[int | None, int]:
        entries = self.repo.list_range(start, end)
        result: dict[int | None, int] = {}
        for entry in entries:
            for day_text, minutes in split_interval_by_day(entry.start_dt, entry.end_dt):
                if ds(start) <= day_text <= ds(end):
                    result[entry.category_id] = result.get(entry.category_id, 0) + minutes
        return result

    # ------------------------------------------------------------ 计时器
    def timer_state(self) -> TimerState:
        return self.repo.get_timer()

    def start_timer(
        self,
        title: str,
        category_id: int | None,
        note: str = "",
        schedule_id: int | None = None,
        occurrence_date: str | None = None,
    ) -> TimerState:
        if not title.strip():
            raise ValidationError("请先填写正在进行的活动名称")
        self._validate_category(category_id)
        if schedule_id is not None:
            self._validate_schedule_link(schedule_id, occurrence_date)
        state = self.repo.get_timer()
        if state.title or state.accumulated_seconds > 0:
            raise ValidationError("已有未结束的计时，请先结束或放弃当前计时")
        state.title = title.strip()
        state.category_id = category_id
        state.note = note.strip()
        state.started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        state.accumulated_seconds = 0
        state.is_paused = False
        state.schedule_id = schedule_id
        state.occurrence_date = occurrence_date
        self.repo.save_timer(state)
        return state

    def pause_timer(self) -> TimerState:
        state = self.repo.get_timer()
        if not state.running:
            return state
        state.accumulated_seconds = state.elapsed_seconds()
        state.started_at = None
        state.is_paused = True
        self.repo.save_timer(state)
        return state

    def resume_timer(self) -> TimerState:
        state = self.repo.get_timer()
        if state.running:
            return state
        if state.accumulated_seconds <= 0 and not state.title:
            raise ValidationError("没有可以继续的计时")
        state.started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        state.is_paused = False
        self.repo.save_timer(state)
        return state

    def reset_timer(self) -> None:
        state = TimerState()
        self.repo.save_timer(state)

    @staticmethod
    def _subtract(start: datetime, end: datetime, blocks: list[tuple[datetime, datetime]]):
        free = [(start, end)]
        for block_start, block_end in blocks:
            nxt: list[tuple[datetime, datetime]] = []
            for f_start, f_end in free:
                if block_end <= f_start or block_start >= f_end:
                    nxt.append((f_start, f_end))
                    continue
                if block_start > f_start:
                    nxt.append((f_start, block_start))
                if block_end < f_end:
                    nxt.append((block_end, f_end))
            free = nxt
        return free

    def stop_timer(self) -> tuple[list[int], int, bool]:
        """结束计时并落库。

        与已有记录重叠时会自动裁剪（避免重复计时）；单次计时超过 24 小时时，
        会按自然日拆成多条记录，**完整保留**所有时长，不会静默丢弃。

        返回 (新建记录 id 列表, 被裁剪掉的分钟数, 是否因超过 24 小时被拆分)。
        """
        state = self.repo.get_timer()
        elapsed = state.elapsed_seconds()
        if elapsed <= 0 and not state.title:
            raise ValidationError("当前没有计时中的活动")
        end = datetime.now().replace(second=0, microsecond=0)
        start = end - timedelta(seconds=max(elapsed, 60))
        start = start.replace(second=0, microsecond=0)

        day_segments = self._split_by_midnight(start, end)
        split = len(day_segments) > 1

        blocks: list[tuple[datetime, datetime]] = []
        segments: list[tuple[datetime, datetime]] = []
        for seg_start, seg_end in day_segments:
            conflicts = self.repo.find_overlaps(seg_start, seg_end)
            blocks.extend((c.start_dt, c.end_dt) for c in conflicts)
            segments.extend(
                self._subtract(seg_start, seg_end, [(c.start_dt, c.end_dt) for c in conflicts])
                if conflicts
                else [(seg_start, seg_end)]
            )

        overlap_seconds = 0.0
        for block_start, block_end in blocks:
            overlap_start = max(block_start, start)
            overlap_end = min(block_end, end)
            if overlap_end > overlap_start:
                overlap_seconds += (overlap_end - overlap_start).total_seconds()
        trimmed = int(round(overlap_seconds / 60))

        category_id = state.category_id
        if category_id is not None:
            category = self.categories.get(category_id)
            if category is None or category.kind != "time":
                category_id = None
        valid_segments = [
            (seg_start, seg_end)
            for seg_start, seg_end in segments
            if (seg_end - seg_start).total_seconds() >= 60
        ]
        created: list[int] = []
        if valid_segments:
            created = self.repo.create_timer_entries(
                valid_segments,
                state.title or "未命名活动",
                category_id,
                state.note,
                state.schedule_id,
                state.occurrence_date,
            )
        else:
            self.reset_timer()
        return created, trimmed, split

    @staticmethod
    def _split_by_midnight(
        start: datetime, end: datetime
    ) -> list[tuple[datetime, datetime]]:
        """按自然日切分，保证每条记录都不超过 24 小时，且日期字段正确。"""
        segments: list[tuple[datetime, datetime]] = []
        cursor = start
        while cursor < end:
            boundary = datetime.combine(cursor.date() + timedelta(days=1), time.min)
            segment_end = min(boundary, end)
            if segment_end > cursor:
                segments.append((cursor, segment_end))
            cursor = segment_end
        return segments

    def cancel_timer(self) -> None:
        self.reset_timer()

    # ------------------------------------------------------------ 展示辅助
    @staticmethod
    def describe_day(summary: TimeDaySummary) -> str:
        if summary.total_minutes <= 0:
            return "今天还没有时间记录"
        return f"已记录 {format_minutes(summary.total_minutes)}"
