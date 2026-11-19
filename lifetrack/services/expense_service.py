"""花销业务逻辑：金额校验、日/月汇总、预算执行情况。"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date

from ..models import Expense
from ..repo.categories import CategoryRepo
from ..repo.expenses import BudgetRepo, ExpenseRepo
from ..utils import days_between, format_money, parse_amount_to_fen, month_bounds


class ExpenseValidationError(ValueError):
    pass


@dataclass
class ExpenseDaySummary:
    day: date
    total_fen: int
    count: int
    entries: list[Expense] = field(default_factory=list)
    by_category: list[tuple[str, int, str]] = field(default_factory=list)


@dataclass
class BudgetStatus:
    month: str
    budget_fen: int | None
    spent_fen: int
    remaining_fen: int | None
    percent: float

    @property
    def has_budget(self) -> bool:
        return self.budget_fen is not None and self.budget_fen > 0


@dataclass
class YearSummary:
    """一个自然年的花销概览。当前年份只统计到今天，不把未来月份算成 0。"""

    year: int
    start: date
    end: date
    total_fen: int
    count: int
    months: list[int]
    elapsed_months: int
    average_fen: int
    prev_start: date
    prev_end: date
    prev_total_fen: int
    delta_percent: float | None

    @property
    def is_current_year(self) -> bool:
        return self.year == date.today().year

    def month_series(self) -> list[tuple[str, int]]:
        return [(f"{index + 1} 月", self.months[index]) for index in range(self.elapsed_months)]


class ExpenseService:
    def __init__(
        self, repo: ExpenseRepo, budgets: BudgetRepo, categories: CategoryRepo
    ) -> None:
        self.repo = repo
        self.budgets = budgets
        self.categories = categories
        self.trash = None  # 由 Services 注入

    def _validate_category(self, category_id: int | None) -> None:
        if category_id is None:
            return
        category = self.categories.get(category_id)
        if category is None or category.kind != "expense":
            raise ExpenseValidationError("请选择一个有效的消费分类")

    def add(
        self, day: date, amount_text: str, category_id: int | None, note: str = ""
    ) -> int:
        try:
            fen = parse_amount_to_fen(amount_text)
        except ValueError as exc:
            raise ExpenseValidationError(str(exc)) from exc
        self._validate_category(category_id)
        return self.repo.create(day, fen, category_id, note)

    def update(
        self, expense_id: int, day: date, amount_text: str, category_id: int | None, note: str = ""
    ) -> None:
        try:
            fen = parse_amount_to_fen(amount_text)
        except ValueError as exc:
            raise ExpenseValidationError(str(exc)) from exc
        self._validate_category(category_id)
        self.repo.update(expense_id, day, fen, category_id, note)

    def delete(self, expense_id: int) -> int | None:
        if self.trash is not None:
            return self.trash.delete("expense", expense_id)
        self.repo.delete(expense_id)
        return None

    # ------------------------------------------------------------ 汇总
    def day_summary(self, day: date) -> ExpenseDaySummary:
        entries = self.repo.list_for_day(day)
        total = sum(e.amount_fen for e in entries)
        buckets: dict[tuple[str, str], int] = {}
        for entry in entries:
            key = (entry.category_name, entry.category_color)
            buckets[key] = buckets.get(key, 0) + entry.amount_fen
        by_category = sorted(
            ((name, fen, color) for (name, color), fen in buckets.items()),
            key=lambda item: item[1],
            reverse=True,
        )
        return ExpenseDaySummary(
            day=day, total_fen=total, count=len(entries), entries=entries, by_category=by_category
        )

    def month_summary(self, year: int, month: int):
        """一次取回当月账单，总额/分类/日汇总都在内存派生。

        页面原本还要为表格和预算各查一次同一区间，这里把 entries 一起返回，
        避免同一个月被重复查询三遍。
        """
        start, end = month_bounds(year, month)
        key = f"{year:04d}-{month:02d}"
        entries = self.repo.list_range(start, end)
        total = sum(item.amount_fen for item in entries)
        buckets: dict[int | None, tuple[str, str, int]] = {}
        daily: dict[str, int] = {}
        for item in entries:
            bucket = buckets.get(item.category_id)
            if bucket is None:
                buckets[item.category_id] = (
                    item.category_name,
                    item.category_color,
                    item.amount_fen,
                )
            else:
                buckets[item.category_id] = (
                    bucket[0],
                    bucket[1],
                    bucket[2] + item.amount_fen,
                )
            daily[item.date] = daily.get(item.date, 0) + item.amount_fen
        by_category = sorted(
            ((name, fen, color) for name, color, fen in buckets.values()),
            key=lambda item: item[1],
            reverse=True,
        )
        return {
            "month": key,
            "start": start,
            "end": end,
            "total_fen": total,
            "by_category": by_category,
            "daily": daily,
            "days": days_between(start, end),
            "entries": entries,
        }

    def budget_status(
        self, year: int, month: int, spent_fen: int | None = None
    ) -> BudgetStatus:
        """spent_fen 由调用方复用月汇总结果，避免重复查询同一区间。"""
        key = f"{year:04d}-{month:02d}"
        start, end = month_bounds(year, month)
        budget = self.budgets.get(key)
        spent = self.repo.total_for_range(start, end) if spent_fen is None else spent_fen
        remaining = None if budget is None else budget - spent
        percent = 0.0 if not budget else spent / budget * 100
        return BudgetStatus(key, budget, spent, remaining, percent)

    def set_budget(self, year: int, month: int, amount_text: str) -> None:
        key = f"{year:04d}-{month:02d}"
        text = (amount_text or "").strip()
        if not text:
            self.budgets.clear(key)
            return
        try:
            fen = parse_amount_to_fen(text)
        except ValueError as exc:
            raise ExpenseValidationError(str(exc)) from exc
        self.budgets.set(key, fen)

    def month_trend(self, months: int = 6, until: date | None = None) -> list[tuple[str, int]]:
        return self.repo.monthly_totals(months, until)

    def year_summary(self, year: int) -> YearSummary:
        """年度累计、月均与去年同期对比。

        当前年份的 end 是今天而不是 12 月 31 日：否则「月均」会被未来月份稀释，
        图表也会在右侧拖出一排没有意义的 0。
        """
        current = date.today()
        start = date(year, 1, 1)
        if year == current.year:
            end = current
        elif year < current.year:
            end = date(year, 12, 31)
        else:
            end = start  # 未来年份：空区间，避免把未来算进统计
        total, count, months = self.repo.year_totals(start, end)
        elapsed = end.month if year == current.year else 12
        average = total // elapsed if elapsed else 0

        prev_year = year - 1
        prev_start = date(prev_year, 1, 1)
        if year == current.year:
            last_day = calendar.monthrange(prev_year, end.month)[1]
            prev_end = date(prev_year, end.month, min(end.day, last_day))
        else:
            prev_end = date(prev_year, 12, 31)
        prev_total = self.repo.total_for_range(prev_start, prev_end)
        delta = ((total - prev_total) / prev_total * 100) if prev_total else None
        return YearSummary(
            year=year,
            start=start,
            end=end,
            total_fen=total,
            count=count,
            months=months,
            elapsed_months=elapsed,
            average_fen=average,
            prev_start=prev_start,
            prev_end=prev_end,
            prev_total_fen=prev_total,
            delta_percent=delta,
        )

    def describe_day(self, day: date) -> str:
        total = self.repo.total_for_day(day)
        if total <= 0:
            return "今天还没有花销记录"
        return f"今日支出 {format_money(total)}"
