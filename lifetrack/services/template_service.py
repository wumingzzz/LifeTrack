"""常用活动模板业务逻辑。"""
from __future__ import annotations

from ..models import ActivityTemplate
from ..repo.categories import CategoryRepo
from ..repo.templates import TemplateRepo


class TemplateValidationError(ValueError):
    pass


class TemplateService:
    def __init__(self, repo: TemplateRepo, categories: CategoryRepo) -> None:
        self.repo = repo
        self.categories = categories
        self.trash = None

    def list(self) -> list[ActivityTemplate]:
        return self.repo.list()

    def _validate_category(self, category_id: int | None) -> None:
        if category_id is None:
            return
        category = self.categories.get(category_id)
        if category is None or category.kind != "time":
            raise TemplateValidationError("请选择一个有效的时间分类")

    def create(self, name: str, title: str, category_id: int | None, note: str = "") -> int:
        self._validate_category(category_id)
        try:
            return self.repo.create(name, title, category_id, note)
        except ValueError as exc:
            raise TemplateValidationError(str(exc)) from exc

    def update(
        self, template_id: int, name: str, title: str, category_id: int | None, note: str = ""
    ) -> None:
        self._validate_category(category_id)
        try:
            self.repo.update(template_id, name, title, category_id, note)
        except ValueError as exc:
            raise TemplateValidationError(str(exc)) from exc

    def delete(self, template_id: int) -> int | None:
        if self.trash is not None:
            return self.trash.delete("activity_template", template_id)
        self.repo.delete(template_id)
        return None

    def touch(self, template_id: int) -> None:
        self.repo.touch(template_id)

    def start(self, template: ActivityTemplate, time_service, note: str | None = None) -> None:
        """用模板一键开始计时，并累计使用次数（用于排序）。"""
        self._validate_category(template.category_id)
        time_service.start_timer(
            template.title,
            template.category_id,
            template.note if note is None else note,
        )
        self.repo.touch(template.id)
