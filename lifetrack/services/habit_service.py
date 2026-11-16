"""习惯业务逻辑：打卡、连续天数、完成率、热力图数据。"""
from __future__ import annotations

from datetime import date, timedelta

from ..models import Habit
from ..repo.habits import HabitRepo
from ..utils import daterange, ds, today


class HabitValidationError(ValueError):
    pass


class HabitService:
    def __init__(self, repo: HabitRepo) -> None:
        self.repo = repo
        self.trash = None  # 由 Services 注入

    def create(self, name: str, icon: str = "✅", color: str = "#4C7DF0", note: str = "") -> int:
        try:
            return self.repo.create(name, icon, color, note)
        except ValueError as exc:
            raise HabitValidationError(str(exc)) from exc

    def update(
        self, habit_id: int, name: str, icon: str, color: str, note: str = ""
    ) -> None:
        try:
            self.repo.update(habit_id, name, icon, color, note)
        except ValueError as exc:
            raise HabitValidationError(str(exc)) from exc

    def set_active(self, habit_id: int, active: bool) -> None:
        self.repo.set_active(habit_id, active)

    def delete(self, habit_id: int) -> int | None:
        """删除习惯会把打卡历史一起放进回收站，可连同历史一起恢复。"""
        if self.trash is not None:
            return self.trash.delete("habit", habit_id)
        self.repo.delete(habit_id)
        return None

    def toggle(self, habit_id: int, day: date) -> bool:
        return self.repo.toggle(habit_id, day)

    def summaries(self, day: date, include_inactive: bool = False) -> list[Habit]:
        habits = self.repo.list(include_inactive=include_inactive)
        # 一次把所有打卡日期取回来，连续天数/累计都在内存里算，避免 2N 次查询
        done_dates = self.repo.done_dates_map()
        for habit in habits:
            dates = done_dates.get(habit.id, set())
            habit.done_today = ds(day) in dates
            habit.streak = _streak_from_dates(dates, day)
            habit.total_done = len(dates)
        return habits

    def today_progress(self, day: date) -> tuple[int, int]:
        habits = self.repo.list()
        if not habits:
            return 0, 0
        logs = self.repo.logs_in_range(day, day)
        done = sum(1 for habit in habits if logs.get((habit.id, ds(day)), False))
        return done, len(habits)

    def rate(self, habit_id: int, start: date, end: date) -> float:
        habit = self.repo.get(habit_id)
        if habit is None:
            return 0.0
        return self.repo.rate(habit_id, start, end, habit.created_at)

    def streak(self, habit_id: int, as_of: date | None = None) -> int:
        return self.repo.streak(habit_id, as_of or today())

    def longest_streak(self, habit_id: int) -> int:
        return self.repo.longest_streak(habit_id)

    def total_done(self, habit_id: int) -> int:
        return self.repo.done_count(habit_id)

    def heatmap(
        self, habit_id: int, weeks: int = 18, end: date | None = None
    ) -> list[tuple[date, bool]]:
        """返回按周对齐的 ``weeks × 7`` 天，每列一周、每行固定一个星期几。

        列表按日期从早到晚排列，界面用 ``index // 7`` 取列、``index % 7`` 取行，
        就是 GitHub / flomo 那种贡献图的排法：越靠右越新，最右一列是本周。
        窗口终点补到本周周日，因此未来几天也会返回（界面画成浅色格子）。
        """
        total = max(1, weeks) * 7
        end = end or today()
        week_end = end + timedelta(days=6 - end.weekday())
        start = week_end - timedelta(days=total - 1)
        done = self.repo.done_dates(habit_id)
        return [(day, ds(day) in done) for day in daterange(start, week_end)]

    def any_data(self) -> bool:
        return bool(self.repo.list(include_inactive=True))


def _streak_from_dates(dates: set[str], as_of: date) -> int:
    """与 HabitRepo.streak 同口径：今天没打卡就从昨天开始数。"""
    cur = as_of
    if ds(cur) not in dates:
        cur -= timedelta(days=1)
    streak = 0
    while ds(cur) in dates:
        streak += 1
        cur -= timedelta(days=1)
    return streak
