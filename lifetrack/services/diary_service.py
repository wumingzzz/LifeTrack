"""日记业务逻辑：按日期唯一保存、空内容清理、搜索。"""
from __future__ import annotations

from datetime import date

from ..models import DiaryEntry
from ..repo.diary import DiaryRepo


class DiaryService:
    def __init__(self, repo: DiaryRepo) -> None:
        self.repo = repo
        self.trash = None  # 由 Services 注入

    def load(self, day: date) -> DiaryEntry | None:
        return self.repo.get(day)

    def save(self, day: date, title: str, content: str, mood: str = "") -> bool:
        """保存日记。全部为空时删除该日期条目，返回是否仍有内容。

        清空后删除走回收站：自动保存会在停止输入约 1 秒后触发，用户误按
        Ctrl+A 再删除时内容会立即变空，若直接删除原记录就再也找不回来。
        """
        title = title.strip()
        content = content.rstrip()
        if not title and not content and not mood:
            entry = self.repo.get(day)
            if entry is None:
                return False
            if self.trash is not None:
                self.trash.delete("diary", entry.id)
            else:
                self.repo.delete(day)
            return False
        self.repo.save(day, title, content, mood)
        return True

    def delete(self, day: date) -> int | None:
        """删除当天的日记（进回收站）。清空内容导致的自动清理不走这里。"""
        entry = self.repo.get(day)
        if entry is None:
            return None
        if self.trash is not None:
            return self.trash.delete("diary", entry.id)
        self.repo.delete(day)
        return None

    def search(self, keyword: str) -> list[DiaryEntry]:
        return self.repo.search(keyword)

    def recent(self, limit: int = 30) -> list[DiaryEntry]:
        return self.repo.recent(limit)

    def has_entry(self, day: date) -> bool:
        entry = self.repo.get(day)
        return bool(entry and (entry.title or entry.content or entry.mood))

    def count(self) -> int:
        return self.repo.count()

    def dates_in_month(self, year: int, month: int) -> set[str]:
        """这个月里真正写过内容的日子，供日记页月历标记。"""
        from ..utils import month_bounds

        start, end = month_bounds(year, month)
        return self.repo.dates_with_content(start, end)

    def streak(self, as_of: date) -> int:
        return self.repo.streak_days(as_of)
