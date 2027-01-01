"""分类数据访问。"""
from __future__ import annotations

from ..db import Database
from ..models import Category
from ..utils import is_hex_color


class CategoryRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self, kind: str | None = None, include_inactive: bool = False) -> list[Category]:
        sql = "SELECT * FROM categories WHERE 1=1"
        params: list = []
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if not include_inactive:
            sql += " AND is_active = 1"
        sql += " ORDER BY sort_order, id"
        return [Category.from_row(row) for row in self.db.query(sql, params)]

    def get(self, category_id: int) -> Category | None:
        row = self.db.query_one("SELECT * FROM categories WHERE id = ?", (category_id,))
        return Category.from_row(row) if row else None

    def find_by_name(self, name: str, kind: str) -> Category | None:
        row = self.db.query_one(
            "SELECT * FROM categories WHERE name = ? AND kind = ?", (name.strip(), kind)
        )
        return Category.from_row(row) if row else None

    def create(self, name: str, color: str, kind: str) -> int:
        name = name.strip()
        if not name:
            raise ValueError("分类名称不能为空")
        if kind not in ("time", "expense"):
            raise ValueError("分类类型不合法")
        if not is_hex_color(color):
            raise ValueError("颜色格式不正确")
        if self.find_by_name(name, kind):
            raise ValueError(f"已存在同名分类：{name}")
        order = int(self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM categories", default=1))
        return self.db.execute(
            "INSERT INTO categories(name, color, kind, sort_order) VALUES (?, ?, ?, ?)",
            (name, color, kind, order),
        )

    def update(self, category_id: int, name: str, color: str, is_active: bool | None = None) -> None:
        name = name.strip()
        if not name:
            raise ValueError("分类名称不能为空")
        if not is_hex_color(color):
            raise ValueError("颜色格式不正确")
        current = self.get(category_id)
        if not current:
            raise ValueError("分类不存在")
        duplicate = self.db.query_one(
            "SELECT id FROM categories WHERE name = ? AND kind = ? AND id <> ?",
            (name, current.kind, category_id),
        )
        if duplicate:
            raise ValueError(f"已存在同名分类：{name}")
        self.db.execute(
            "UPDATE categories SET name = ?, color = ?, is_active = ? WHERE id = ?",
            (name, color, int(current.is_active if is_active is None else is_active), category_id),
        )

    def set_active(self, category_id: int, active: bool) -> None:
        self.db.execute("UPDATE categories SET is_active = ? WHERE id = ?", (int(active), category_id))

    def usage_counts(self, kind: str) -> dict[int, int]:
        """一次聚合取该类全部分类的使用次数（设置页列表用，避免逐分类 COUNT）。"""
        table = "time_entries" if kind == "time" else "expenses"
        rows = self.db.query(f"SELECT category_id, COUNT(*) AS n FROM {table} GROUP BY category_id")
        return {int(row["category_id"]): int(row["n"]) for row in rows if row["category_id"] is not None}

    def usage_count(self, category_id: int) -> int:
        time_used = int(
            self.db.scalar("SELECT COUNT(*) FROM time_entries WHERE category_id = ?", (category_id,), 0)
        )
        expense_used = int(
            self.db.scalar("SELECT COUNT(*) FROM expenses WHERE category_id = ?", (category_id,), 0)
        )
        return time_used + expense_used

    def delete(self, category_id: int) -> None:
        """删除分类：历史记录保留，但会变成“未分类”。"""
        self.db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
