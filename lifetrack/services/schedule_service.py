"""日程业务逻辑：时间校验、重复展开、完成率统计。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from ..models import Occurrence, PlanActual
from ..repo.categories import CategoryRepo
from ..repo.diary import DiaryRepo
from ..repo.habits import HabitRepo
from ..repo.schedules import ScheduleRepo
from ..utils import clip_minutes_to_day, ds, month_bounds, parse_hhmm, today


class ScheduleValidationError(ValueError):
    pass


@dataclass
class DayMarkers:
    schedules: int = 0
    diary: bool = False
    habits_done: int = 0
    habits_total: int = 0


@dataclass
class PlanActualSummary:
    start: date
    end: date
    planned_minutes: int = 0
    actual_minutes: int = 0
    schedule_count: int = 0
    executed_count: int = 0

    @property
    def ratio(self) -> float:
        if self.planned_minutes <= 0:
            return 0.0
        return self.actual_minutes / self.planned_minutes * 100


class ScheduleService:
    def __init__(
        self,
        repo: ScheduleRepo,
        categories: CategoryRepo,
        diary: DiaryRepo | None = None,
        habits: HabitRepo | None = None,
        time_repo=None,
    ) -> None:
        self.repo = repo
        self.categories = categories
        self.diary = diary
        self.habits = habits
        self.time_repo = time_repo
        self.trash = None  # 由 Services 注入

    # ------------------------------------------------------------ 校验与保存
    def _validate(
        self,
        day: date,
        title: str,
        start_time: str | None,
        end_time: str | None,
        recurrence: str,
        recurrence_end: date | None,
    ) -> None:
        if not title.strip():
            raise ScheduleValidationError("请输入日程名称")
        if recurrence not in ("none", "daily", "weekly", "monthly"):
            raise ScheduleValidationError("重复规则不合法")
        if start_time:
            try:
                start = parse_hhmm(start_time)
            except ValueError as exc:
                raise ScheduleValidationError(str(exc)) from exc
            if end_time:
                try:
                    end = parse_hhmm(end_time)
                except ValueError as exc:
                    raise ScheduleValidationError(str(exc)) from exc
                if end <= start:
                    raise ScheduleValidationError("结束时间必须晚于开始时间")
        if recurrence_end and recurrence_end < day:
            raise ScheduleValidationError("重复结束日期不能早于日程日期")
        if recurrence == "none" and recurrence_end and recurrence_end != day:
            raise ScheduleValidationError("单次日程不需要设置重复结束日期")

    def save(
        self,
        day: date,
        title: str,
        start_time: str | None,
        end_time: str | None,
        category_id: int | None,
        note: str = "",
        recurrence: str = "none",
        recurrence_end: date | None = None,
        schedule_id: int | None = None,
        status: str = "pending",
    ) -> int:
        start_text = start_time.strip() if start_time else None
        end_text = end_time.strip() if end_time else None
        if start_text and not end_text:
            end_text = None
        self._validate(day, title, start_text, end_text, recurrence, recurrence_end)
        if category_id is not None:
            category = self.categories.get(category_id)
            if category is None or category.kind != "time":
                category_id = None
        if schedule_id:
            previous = self.repo.get(schedule_id)
            self.repo.update(
                schedule_id,
                day,
                title,
                start_text,
                end_text,
                category_id,
                note,
                recurrence,
                recurrence_end,
                status,
            )
            # 时间/日期变化后，旧的提醒记录必须失效，否则改到更晚的时间也不会再提醒
            self.clear_reminders(schedule_id)
            # 日程改期后，旧的关联会失去意义：解除关联但完整保留时间记录，
            # 不把「实际发生的时间」挪到新日期，避免篡改历史。
            if previous and previous.date != ds(day) and recurrence == "none":
                self.repo.detach_links(schedule_id, previous.date)
            return schedule_id
        return self.repo.create(
            day,
            title,
            start_text,
            end_text,
            category_id,
            note,
            recurrence,
            recurrence_end,
        )

    def delete(self, schedule_id: int) -> int | None:
        if self.trash is not None:
            return self.trash.delete("schedule", schedule_id)
        self.repo.delete(schedule_id)
        return None

    def clear_reminders(self, schedule_id: int) -> None:
        self.repo.clear_reminders(schedule_id)

    def set_status(self, schedule_id: int, occurrence_date: str, status: str) -> None:
        self.repo.set_status(schedule_id, occurrence_date, status)

    def toggle_done(self, occurrence: Occurrence) -> str:
        new_status = "pending" if occurrence.status == "done" else "done"
        self.repo.set_status(occurrence.schedule.id, occurrence.date, new_status)
        return new_status

    # ------------------------------------------------------------ 查询
    def day_occurrences(self, day: date) -> list[Occurrence]:
        occurrences = self.repo.occurrences_for_day(day)
        return sorted(
            occurrences,
            key=lambda o: (o.status == "cancelled", o.schedule.is_all_day is False, o.schedule.start_time or ""),
        )

    def range_occurrences(self, start: date, end: date) -> list[Occurrence]:
        return self.repo.occurrences(start, end)

    def month_occurrences(self, year: int, month: int) -> dict[str, list[Occurrence]]:
        start, end = month_bounds(year, month)
        result: dict[str, list[Occurrence]] = {}
        for occ in self.repo.occurrences(start, end):
            if occ.status == "cancelled":
                continue
            result.setdefault(occ.date, []).append(occ)
        return result

    def month_markers(self, year: int, month: int) -> dict[str, DayMarkers]:
        start, end = month_bounds(year, month)
        markers: dict[str, DayMarkers] = {}
        for occ in self.repo.occurrences(start, end):
            if occ.status == "cancelled":
                continue
            markers.setdefault(occ.date, DayMarkers()).schedules += 1
        if self.diary:
            for day_text in self.diary.dates_with_content(start, end):
                markers.setdefault(day_text, DayMarkers()).diary = True
        if self.habits:
            counts: dict[str, int] = {}
            for (_, date_text), done in self.habits.logs_in_range(start, end).items():
                if done:
                    counts[date_text] = counts.get(date_text, 0) + 1
            for day_text, count in counts.items():
                markers.setdefault(day_text, DayMarkers()).habits_done = count
        return markers

    # ------------------------------------------------------------ 计划 vs 实际
    @staticmethod
    def planned_minutes(occurrence: Occurrence) -> int:
        schedule = occurrence.schedule
        if schedule.is_all_day or not schedule.start_time or not schedule.end_time:
            return 0
        try:
            start = parse_hhmm(schedule.start_time)
            end = parse_hhmm(schedule.end_time)
        except ValueError:
            return 0
        return max(0, (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute))

    def plan_actual(self, occurrence: Occurrence) -> PlanActual:
        planned = self.planned_minutes(occurrence)
        result = PlanActual(occurrence=occurrence, planned_minutes=planned)
        if self.time_repo is None:
            return result
        entries = self.time_repo.linked_entries(
            occurrence.schedule.id, occurrence.date
        )
        if not entries:
            return result
        day = occurrence.date_obj
        total = sum(clip_minutes_to_day(entry.start_dt, entry.end_dt, day) for entry in entries)
        result.actual_minutes = total
        result.entry_count = len(entries)
        result.first_start = min(entry.start_dt for entry in entries)
        result.last_end = max(entry.end_dt for entry in entries)
        return result

    def plan_actual_range(self, start: date, end: date) -> list[PlanActual]:
        results = []
        for occurrence in self.repo.occurrences(start, end):
            if occurrence.status == "cancelled":
                continue
            result = self.plan_actual(occurrence)
            if result.planned_minutes or result.actual_minutes:
                results.append(result)
        return results

    def plan_actual_summary(self, start: date, end: date) -> PlanActualSummary:
        results = self.plan_actual_range(start, end)
        summary = PlanActualSummary(start=start, end=end)
        for item in results:
            summary.schedule_count += 1
            summary.planned_minutes += item.planned_minutes
            summary.actual_minutes += item.actual_minutes
            if item.has_actual:
                summary.executed_count += 1
        return summary

    def start_execution(self, occurrence: Occurrence, time_service, note: str = "") -> None:
        """从日程启动计时：标题、分类、备注都取自日程，并记住关联关系。"""
        if occurrence.status == "cancelled":
            raise ScheduleValidationError("已取消的日程不能开始执行")
        state = time_service.timer_state()
        if state.title or state.accumulated_seconds > 0:
            raise ScheduleValidationError("已有计时在进行，请先结束或放弃当前计时")
        time_service.start_timer(
            occurrence.schedule.title,
            occurrence.schedule.category_id,
            note or occurrence.schedule.note,
            schedule_id=occurrence.schedule.id,
            occurrence_date=occurrence.date,
        )

    def upcoming(self, days: int = 7, reference: date | None = None) -> list[Occurrence]:
        reference = reference or today()
        end = reference + timedelta(days=days - 1)
        result = [
            occ
            for occ in self.repo.occurrences(reference, end)
            if occ.status == "pending"
        ]
        return result

    # ------------------------------------------------------------ 统计
    def stats(self, start: date, end: date) -> dict:
        occurrences = self.repo.occurrences(start, end)
        total = 0
        done = 0
        cancelled = 0
        pending = 0
        for occ in occurrences:
            if occ.status == "cancelled":
                cancelled += 1
                continue
            total += 1
            if occ.status == "done":
                done += 1
            else:
                pending += 1
        rate = (done / total * 100) if total else 0.0
        return {
            "total": total,
            "done": done,
            "pending": pending,
            "cancelled": cancelled,
            "rate": rate,
        }
