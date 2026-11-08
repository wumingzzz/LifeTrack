"""回收站业务逻辑：删除、恢复、彻底删除。"""
from __future__ import annotations

from ..models import TrashItem
from ..repo.trash import TrashRepo


class TrashService:
    def __init__(self, repo: TrashRepo) -> None:
        self.repo = repo

    def delete(self, entity: str, entity_id: int) -> int:
        """把记录移入回收站，返回回收站条目 id（可用于「撤销」）。"""
        return self.repo.move(entity, entity_id)

    def restore(self, trash_id: int) -> str:
        return self.repo.restore(trash_id)

    def purge(self, trash_id: int) -> None:
        self.repo.purge(trash_id)

    def purge_all(self) -> int:
        items = self.repo.list(limit=10000)
        for item in items:
            self.repo.purge(item.id)
        return len(items)

    def list(self, limit: int = 200) -> list[TrashItem]:
        return self.repo.list(limit)

    def count(self) -> int:
        return self.repo.count()

    def purge_restored(self) -> int:
        return self.repo.purge_restored()

    def purge_expired(self, days: int) -> int:
        """启动时清理过期条目；已恢复的墓碑也一并清掉。"""
        self.repo.purge_restored()
        return self.repo.purge_expired(days)
