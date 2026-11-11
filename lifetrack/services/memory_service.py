"""记忆点业务逻辑：文本保存、媒体文件落盘、移除与路径安全。

媒体文件放在 ``data/media/YYYY/MM/``，数据库只存相对路径。这样做的三个理由：
1. 便携版整个 data 目录拷走就能完整迁移，不需要额外导出；
2. SQLite 文件不会被几十兆的照片撑大，备份速度可控；
3. 原始照片仍在用户自己的目录里，软件只保留一份副本，删掉源文件也不影响回看。
"""
from __future__ import annotations

import shutil
import uuid
from datetime import date, datetime
from pathlib import Path

from .. import config
from ..models import Memory, MemoryMedia
from ..repo.memories import MemoryRepo

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".wmv", ".webm"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS


class MemoryService:
    def __init__(self, repo: MemoryRepo, media_dir: str | Path | None = None) -> None:
        self.repo = repo
        self.media_dir = Path(media_dir) if media_dir else config.MEDIA_DIR

    # ------------------------------------------------------------ 文本
    def load(self, day: date) -> Memory | None:
        return self.repo.get(day)

    def has(self, day: date) -> bool:
        memory = self.repo.get(day)
        return bool(memory and not memory.is_empty)

    def save(self, day: date, title: str, feeling: str, mood: str = "") -> bool:
        """保存当天记忆点；全空且没有媒体时删除该行，返回是否仍有内容。"""
        title = title.strip()
        feeling = feeling.rstrip()
        if not title and not feeling.strip() and not mood and not self.repo.has_media(day):
            self.delete(day)
            return False
        self.repo.update(day, title, feeling, mood)
        return True

    def delete(self, day: date) -> bool:
        """删除当天记忆点。媒体文件不永久删除，移到 media/_removed 便于找回。"""
        paths = self.repo.delete(day)
        self._retire(paths)
        return bool(paths)

    # ------------------------------------------------------------ 媒体
    def add_files(
        self, day: date, paths: list[str] | list[Path]
    ) -> tuple[list[MemoryMedia], list[tuple[str, str]]]:
        """复制文件进 data/media 并登记。返回 (成功的媒体, [(文件名, 原因)])。"""
        added: list[MemoryMedia] = []
        errors: list[tuple[str, str]] = []
        memory_id = 0
        for raw in paths:
            source = Path(raw)
            if not source.is_file():
                errors.append((source.name, "文件不存在"))
                continue
            ext = source.suffix.lower()
            if ext not in MEDIA_EXTS:
                errors.append((source.name, "不支持的格式"))
                continue
            kind = "video" if ext in VIDEO_EXTS else "image"
            try:
                rel_path = self._store(day, source, ext)
            except OSError as exc:
                errors.append((source.name, f"复制失败：{exc}"))
                continue
            if not memory_id:
                memory_id = self.repo.ensure(day)
            media_id = self.repo.add_media(memory_id, kind, rel_path)
            item = self.repo.media(media_id)
            if item is not None:
                added.append(item)
        return added, errors

    def remove_media(self, media_id: int) -> bool:
        day = self.repo.day_of_media(media_id)
        rel_path = self.repo.remove_media(media_id)
        if rel_path is None:
            return False
        self._retire([rel_path])
        if day is not None:
            memory = self.repo.get(day)
            if memory is not None and memory.is_empty:
                # 最后一项媒体被移除且没有文字，留着一个空壳只会让日历多点一下
                self.repo.delete(day)
        return True

    def set_caption(self, media_id: int, caption: str) -> None:
        self.repo.set_caption(media_id, caption)

    def path_for(self, media: MemoryMedia) -> Path | None:
        """把相对路径解析成真实文件；越界或文件缺失都返回 None。"""
        try:
            root = self.media_dir.resolve()
            target = (self.media_dir / media.rel_path).resolve()
        except (OSError, ValueError):
            return None
        if target != root and root not in target.parents:
            return None
        return target if target.is_file() else None

    def total_media_size(self) -> int:
        total = 0
        for item in self.repo.all_media():
            path = self.path_for(item)
            if path is not None:
                try:
                    total += path.stat().st_size
                except OSError:
                    pass
        return total

    # ------------------------------------------------------------ 查询
    def dates_with_memory(self, start: date, end: date) -> set[str]:
        return self.repo.dates_with_memory(start, end)

    def recent(self, limit: int = 30) -> list[Memory]:
        return self.repo.recent(limit)

    def count(self) -> int:
        return self.repo.count()

    def media_count(self) -> int:
        return self.repo.media_count()

    # ------------------------------------------------------------ 内部
    def _store(self, day: date, source: Path, ext: str) -> str:
        folder = self.media_dir / f"{day:%Y}" / f"{day:%m}"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S")
        name = f"{day:%Y%m%d}_{stamp}_{uuid.uuid4().hex[:8]}{ext}"
        target = folder / name
        shutil.copy2(source, target)
        return target.relative_to(self.media_dir).as_posix()

    def _retire(self, rel_paths: list[str]) -> None:
        """把被移除的媒体挪进 _removed，而不是直接删除。"""
        if not rel_paths:
            return
        trash = self.media_dir / "_removed"
        for rel in rel_paths:
            source = self._safe_path(rel)
            if source is None or not source.is_file():
                continue
            try:
                trash.mkdir(parents=True, exist_ok=True)
                target = trash / f"{datetime.now():%Y%m%d_%H%M%S}_{source.name}"
                counter = 1
                while target.exists():
                    target = trash / f"{datetime.now():%Y%m%d_%H%M%S}_{counter}_{source.name}"
                    counter += 1
                shutil.move(str(source), str(target))
            except OSError:
                # 文件被占用/只读时保留原文件，宁可留孤儿也不能让用户丢照片
                pass

    def _safe_path(self, rel_path: str) -> Path | None:
        try:
            root = self.media_dir.resolve()
            target = (self.media_dir / rel_path).resolve()
        except (OSError, ValueError):
            return None
        if target == root or root not in target.parents:
            return None
        return target
