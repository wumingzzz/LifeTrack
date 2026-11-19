"""跨模块统计与周期回顾：所有结论均由真实数据计算。"""
from __future__ import annotations

from datetime import date, timedelta

from ..models import PeriodStats
from ..repo.diary import DiaryRepo
from ..repo.expenses import ExpenseRepo
from ..repo.habits import HabitRepo
from ..services.habit_service import HabitService
from ..services.schedule_service import ScheduleService
from ..services.time_service import TimeService
from ..utils import days_between, ds, format_hours, format_money, month_bounds, today, week_bounds


class StatsService:
    def __init__(
        self,
        time_service: TimeService,
        schedule_service: ScheduleService,
        habit_service: HabitService,
        expenses: ExpenseRepo,
        habits: HabitRepo,
        diary: DiaryRepo,
    ) -> None:
        self.time = time_service
        self.schedules = schedule_service
        self.habit_service = habit_service
        self.expenses_repo = expenses
        self.habits_repo = habits
        self.diary = diary

    # ------------------------------------------------------------ 周期
    @staticmethod
    def week_period(reference: date | None = None) -> tuple[date, date]:
        return week_bounds(reference or today())

    @staticmethod
    def month_period(reference: date | None = None) -> tuple[date, date]:
        ref = reference or today()
        start = ref.replace(day=1)
        if ref.month == 12:
            end = ref.replace(year=ref.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end = ref.replace(month=ref.month + 1, day=1) - timedelta(days=1)
        return start, end

    @staticmethod
    def previous_period(start: date, end: date) -> tuple[date, date]:
        """上一对比周期。

        自然月（start 为当月 1 号、end 为当月最后一天）返回上一个完整自然月；
        其它周期（周、近 30 天、自定义区间）返回紧邻的等长窗口。
        """
        if start.day == 1 and end == month_bounds(start.year, start.month)[1]:
            if start.month == 1:
                return date(start.year - 1, 12, 1), date(start.year - 1, 12, 31)
            return date(start.year, start.month - 1, 1), start - timedelta(days=1)
        length = days_between(start, end)
        prev_end = start - timedelta(days=1)
        return prev_end - timedelta(days=length - 1), prev_end

    def build(
        self, start: date, end: date, label: str, *, detail: bool = True
    ) -> PeriodStats:
        """汇总一个周期。对比期传 detail=False，只算同比必需的三个总量。"""
        total_minutes, by_category, _ = self.time.range_summary(start, end)
        expense_total = self.expenses_repo.total_for_range(start, end)
        expense_categories = []
        if detail:
            expense_categories = [
                (name, amount, color)
                for _cid, name, color, amount in self.expenses_repo.by_category(start, end)
            ]
        schedule_stats = self.schedules.stats(start, end)
        habit_rates = []
        if detail:
            habits = self.habits_repo.list(include_inactive=True)
            done_counts = self.habits_repo.done_counts(start, end)
            for habit in habits:
                done_days = done_counts.get(habit.id, 0)
                rate = self._habit_rate(habit.created_at, start, end, done_days)
                if done_days or habit.is_active:
                    habit_rates.append((habit.name, rate, done_days))
            habit_rates.sort(key=lambda item: item[1], reverse=True)
        return PeriodStats(
            label=label,
            start=start,
            end=end,
            time_minutes=total_minutes,
            time_by_category=by_category,
            expense_fen=expense_total,
            expense_by_category=expense_categories,
            schedule_total=schedule_stats["total"],
            schedule_done=schedule_stats["done"],
            schedule_pending=schedule_stats["pending"],
            schedule_cancelled=schedule_stats["cancelled"],
            habit_rates=habit_rates,
        )

    @staticmethod
    def _habit_rate(created_at: str | None, start: date, end: date, done_days: int) -> float:
        """与 HabitRepo.rate 同口径，但完成天数由批量查询提供，不再逐个习惯查库。"""
        effective = start
        if created_at:
            try:
                effective = max(start, date.fromisoformat(created_at))
            except ValueError:
                effective = start
        if effective > end:
            return 0.0
        total_days = (end - effective).days + 1
        if total_days <= 0:
            return 0.0
        return min(100.0, done_days / total_days * 100)

    def insights(
        self,
        start: date,
        end: date,
        label: str = "本期",
        prev_label: str = "上期",
    ) -> list[str]:
        current = self.build(start, end, label)
        prev_start, prev_end = self.previous_period(start, end)
        previous = self.build(prev_start, prev_end, prev_label, detail=False)
        return self.insights_from(current, previous, label, prev_label)

    def insights_from(
        self,
        current: PeriodStats,
        previous: PeriodStats,
        label: str = "本期",
        prev_label: str = "上期",
    ) -> list[str]:
        lines: list[str] = []

        if (
            current.time_minutes == 0
            and current.expense_fen == 0
            and current.schedule_total == 0
            and not any(done for _, _, done in current.habit_rates)
        ):
            return [f"{label}还没有足够的数据，先记录几笔时间、花销或打卡，就能看到属于你的趋势分析。"]

        # 时间
        if current.time_minutes > 0:
            text = f"{label}累计记录 {format_hours(current.time_minutes)}"
            if previous.time_minutes > 0:
                diff_hours = round((current.time_minutes - previous.time_minutes) / 60, 1)
                if abs(diff_hours) < 0.05:
                    text += f"，与{prev_label}持平。"
                elif diff_hours > 0:
                    text += f"，比{prev_label}增加 {format_hours(current.time_minutes - previous.time_minutes)}。"
                else:
                    text += f"，比{prev_label}减少 {format_hours(previous.time_minutes - current.time_minutes)}。"
            else:
                text += "。"
            lines.append(text)
            if current.time_by_category:
                top_name, top_minutes, _ = current.time_by_category[0]
                share = top_minutes / current.time_minutes * 100
                lines.append(
                    f"时间主要投入在「{top_name}」，占已记录时间的 {share:.0f}%（{format_hours(top_minutes)}）。"
                )

        # 花销
        if current.expense_fen > 0:
            text = f"{label}支出 {format_money(current.expense_fen)}"
            if previous.expense_fen > 0:
                diff = current.expense_fen - previous.expense_fen
                if diff == 0:
                    text += f"，与{prev_label}持平。"
                elif diff > 0:
                    text += f"，比{prev_label}多花 {format_money(diff)}。"
                else:
                    text += f"，比{prev_label}少花 {format_money(-diff)}。"
            else:
                text += "。"
            lines.append(text)
            if current.expense_by_category:
                name, amount, _ = current.expense_by_category[0]
                share = amount / current.expense_fen * 100
                lines.append(f"{label}{name}花销最多，占总消费的 {share:.0f}%（{format_money(amount)}）。")

        # 日程
        if current.schedule_total:
            lines.append(
                f"{label}日程完成 {current.schedule_done}/{current.schedule_total}，完成率 {current.schedule_rate:.0f}%。"
            )

        # 习惯
        habits_with_data = [item for item in current.habit_rates if item[2] > 0]
        if habits_with_data:
            name, rate, done_days = habits_with_data[0]
            lines.append(f"习惯「{name}」{label}完成率 {rate:.0f}%，共打卡 {done_days} 天。")

        # 日记
        diary_days = len(self.diary.dates_with_content(current.start, current.end))
        if diary_days:
            lines.append(f"{label}共写了 {diary_days} 篇日记。")

        if not lines:
            lines.append(f"{label}还没有产生可统计的记录。")
        return lines

    def daily_time_series(self, start: date, end: date) -> list[tuple[date, int]]:
        _, _, daily = self.time.range_summary(start, end)
        return [(day, daily.get(ds(day), 0)) for day in _days(start, end)]

    def daily_expense_series(self, start: date, end: date) -> list[tuple[date, int]]:
        totals = self.expenses_repo.daily_totals(start, end)
        return [(day, totals.get(ds(day), 0)) for day in _days(start, end)]


def _days(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)
