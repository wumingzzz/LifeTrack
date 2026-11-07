"""日程业务逻辑：时间校验、重复展开、完成率统计。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from ..models import Occurrence
from ..repo.categories import CategoryRepo
from ..repo.diary import DiaryRepo
from ..repo.habits import HabitRepo
from ..repo.schedules import ScheduleRepo
from ..utils import month_bounds, parse_hhmm, today


class ScheduleValidationError(ValueError):
    pass


@dataclass
class DayMarkers:
    schedules: int = 0
    diary: bool = False
    habits_done: int = 0
    habits_total: int = 0


class ScheduleService:
    def __init__(
        self,
        repo: ScheduleRepo,
        categories: CategoryRepo,
        diary: DiaryRepo | None = None,
        habits: HabitRepo | None = None,
    ) -> None:
        self.repo = repo
        self.categories = categories
        self.diary = diary
        self.habits = habits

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

    def delete(self, schedule_id: int) -> None:
        self.repo.delete(schedule_id)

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
