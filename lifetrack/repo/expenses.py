"""花销与预算数据访问。"""
from __future__ import annotations

from datetime import date

from ..db import Database
from ..models import Expense
from ..utils import month_bounds, now_iso, ds

_SELECT = """
SELECT e.*, c.name AS category_name, c.color AS category_color
FROM expenses e
LEFT JOIN categories c ON c.id = e.category_id
"""


class ExpenseRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list_for_day(self, day: date) -> list[Expense]:
        rows = self.db.query(_SELECT + " WHERE e.date = ? ORDER BY e.id DESC", (ds(day),))
        return [Expense.from_row(r) for r in rows]

    def list_range(
        self, start: date, end: date, category_id: int | None = None
    ) -> list[Expense]:
        sql = _SELECT + " WHERE e.date BETWEEN ? AND ?"
        params: list = [ds(start), ds(end)]
        if category_id:
            sql += " AND e.category_id = ?"
            params.append(category_id)
        sql += " ORDER BY e.date DESC, e.id DESC"
        return [Expense.from_row(r) for r in self.db.query(sql, params)]

    def get(self, expense_id: int) -> Expense | None:
        row = self.db.query_one(_SELECT + " WHERE e.id = ?", (expense_id,))
        return Expense.from_row(row) if row else None

    def create(self, day: date, amount_fen: int, category_id: int | None, note: str = "") -> int:
        return self.db.execute(
            """INSERT INTO expenses(date, amount_fen, category_id, note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (ds(day), int(amount_fen), category_id, note.strip(), now_iso(), now_iso()),
        )

    def update(
        self, expense_id: int, day: date, amount_fen: int, category_id: int | None, note: str = ""
    ) -> None:
        self.db.execute(
            """UPDATE expenses SET date = ?, amount_fen = ?, category_id = ?, note = ?, updated_at = ?
               WHERE id = ?""",
            (ds(day), int(amount_fen), category_id, note.strip(), now_iso(), expense_id),
        )

    def delete(self, expense_id: int) -> None:
        self.db.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))

    # ------------------------------------------------------------- 统计
    def total_for_day(self, day: date) -> int:
        return int(self.db.scalar("SELECT COALESCE(SUM(amount_fen), 0) FROM expenses WHERE date = ?", (ds(day),), 0))

    def total_for_range(self, start: date, end: date) -> int:
        return int(
            self.db.scalar(
                "SELECT COALESCE(SUM(amount_fen), 0) FROM expenses WHERE date BETWEEN ? AND ?",
                (ds(start), ds(end)),
                0,
            )
        )

    def total_for_month(self, key: str) -> int:
        return int(
            self.db.scalar(
                "SELECT COALESCE(SUM(amount_fen), 0) FROM expenses WHERE substr(date, 1, 7) = ?",
                (key,),
                0,
            )
        )

    def by_category(self, start: date, end: date) -> list[tuple[int | None, str, str, int]]:
        rows = self.db.query(
            """SELECT e.category_id, COALESCE(c.name, '未分类') AS name,
                      COALESCE(c.color, '#8B94A7') AS color, SUM(e.amount_fen) AS total
               FROM expenses e LEFT JOIN categories c ON c.id = e.category_id
               WHERE e.date BETWEEN ? AND ?
               GROUP BY e.category_id ORDER BY total DESC""",
            (ds(start), ds(end)),
        )
        return [(r["category_id"], r["name"], r["color"], int(r["total"])) for r in rows]

    def daily_totals(self, start: date, end: date) -> dict[str, int]:
        rows = self.db.query(
            """SELECT date, SUM(amount_fen) AS total FROM expenses
               WHERE date BETWEEN ? AND ? GROUP BY date""",
            (ds(start), ds(end)),
        )
        return {r["date"]: int(r["total"]) for r in rows}

    def monthly_totals(self, months: int = 6, until: date | None = None) -> list[tuple[str, int]]:
        """返回最近 N 个月的支出，缺失月份补 0，便于画连续趋势。"""
        until = until or date.today()
        year, month = until.year, until.month
        keys: list[str] = []
        for _ in range(months):
            keys.append(f"{year:04d}-{month:02d}")
            month -= 1
            if month < 1:
                month = 12
                year -= 1
        start = date(year, month, 1)
        end = month_bounds(until.year, until.month)[1]
        # 用日期区间而不是 substr(date) 比较，才能走 idx_expenses_date
        rows = self.db.query(
            """SELECT substr(date, 1, 7) AS m, SUM(amount_fen) AS total FROM expenses
               WHERE date BETWEEN ? AND ? GROUP BY m""",
            (ds(start), ds(end)),
        )
        totals = {r["m"]: int(r["total"]) for r in rows}
        return [(key, totals.get(key, 0)) for key in reversed(keys)]

    def year_totals(self, start: date, end: date) -> tuple[int, int, list[int]]:
        """按自然年聚合：总额、笔数、12 个月分桶，避免把整年账单读成对象。"""
        rows = self.db.query(
            """SELECT CAST(substr(date, 6, 2) AS INTEGER) AS month,
                      SUM(amount_fen) AS total, COUNT(*) AS entries
               FROM expenses WHERE date BETWEEN ? AND ?
               GROUP BY month""",
            (ds(start), ds(end)),
        )
        months = [0] * 12
        total = 0
        count = 0
        for row in rows:
            index = int(row["month"]) - 1
            if 0 <= index < 12:
                amount = int(row["total"] or 0)
                months[index] = amount
                total += amount
                count += int(row["entries"] or 0)
        return total, count, months

    def count_for_category(self, category_id: int) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM expenses WHERE category_id = ?", (category_id,), 0))

    def earliest_date(self) -> str | None:
        return self.db.scalar("SELECT MIN(date) FROM expenses")


class BudgetRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, key: str) -> int | None:
        value = self.db.scalar("SELECT amount_fen FROM budgets WHERE month = ?", (key,))
        return int(value) if value is not None else None

    def set(self, key: str, amount_fen: int) -> None:
        self.db.execute(
            """INSERT INTO budgets(month, amount_fen, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(month) DO UPDATE SET amount_fen = excluded.amount_fen, updated_at = excluded.updated_at""",
            (key, int(amount_fen), now_iso()),
        )

    def clear(self, key: str) -> None:
        self.db.execute("DELETE FROM budgets WHERE month = ?", (key,))
