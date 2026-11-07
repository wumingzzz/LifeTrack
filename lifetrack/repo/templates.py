"""常用活动模板：一键开始计时，减少重复填写。"""
from __future__ import annotations

from ..db import Database
from ..models import ActivityTemplate
from ..utils import now_iso

_SELECT = """
SELECT t.*, COALESCE(c.name, '未分类') AS category_name,
       COALESCE(c.color, '#8B94A7') AS category_color
FROM activity_templates t
LEFT JOIN categories c ON c.id = t.category_id
"""


class TemplateRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self) -> list[ActivityTemplate]:
        rows = self.db.query(_SELECT + " ORDER BY t.sort_order, t.usage_count DESC, t.id")
        return [self._row(r) for r in rows]

    def get(self, template_id: int) -> ActivityTemplate | None:
        row = self.db.query_one(_SELECT + " WHERE t.id = ?", (template_id,))
        return self._row(row) if row else None

    @staticmethod
    def _row(row) -> ActivityTemplate:
        return ActivityTemplate(
            id=int(row["id"]),
            name=row["name"],
            title=row["title"],
            category_id=row["category_id"],
            note=row["note"],
            sort_order=int(row["sort_order"]),
            usage_count=int(row["usage_count"]),
            last_used_at=row["last_used_at"],
            category_name=row["category_name"],
            category_color=row["category_color"],
        )

    def create(
        self,
        name: str,
        title: str,
        category_id: int | None,
        note: str = "",
    ) -> int:
        name = name.strip()
        title = title.strip() or name
        if not name:
            raise ValueError("模板名称不能为空")
        if not title:
            raise ValueError("活动名称不能为空")
        order = int(
            self.db.scalar(
                "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM activity_templates", default=1
            )
        )
        return self.db.execute(
            """INSERT INTO activity_templates(name, title, category_id, note, sort_order, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (name, title, category_id, note.strip(), order, now_iso(), now_iso()),
        )

    def update(
        self, template_id: int, name: str, title: str, category_id: int | None, note: str = ""
    ) -> None:
        name = name.strip()
        title = title.strip() or name
        if not name:
            raise ValueError("模板名称不能为空")
        self.db.execute(
            """UPDATE activity_templates
               SET name = ?, title = ?, category_id = ?, note = ?, updated_at = ?
               WHERE id = ?""",
            (name, title, category_id, note.strip(), now_iso(), template_id),
        )

    def delete(self, template_id: int) -> None:
        self.db.execute("DELETE FROM activity_templates WHERE id = ?", (template_id,))

    def touch(self, template_id: int) -> None:
        self.db.execute(
            """UPDATE activity_templates
               SET usage_count = usage_count + 1, last_used_at = ?, updated_at = ?
               WHERE id = ?""",
            (now_iso(), now_iso(), template_id),
        )

    def count_for_category(self, category_id: int) -> int:
        return int(
            self.db.scalar(
                "SELECT COUNT(*) FROM activity_templates WHERE category_id = ?",
                (category_id,),
                0,
            )
        )
