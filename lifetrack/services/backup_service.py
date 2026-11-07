"""备份、恢复与 CSV 导出。"""
from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path

from .. import config
from ..db import Database
from ..repo.expenses import ExpenseRepo
from ..repo.time_entries import TimeEntryRepo
from ..utils import ds


class BackupService:
    def __init__(
        self, db: Database, time_repo: TimeEntryRepo, expense_repo: ExpenseRepo
    ) -> None:
        self.db = db
        self.time_repo = time_repo
        self.expense_repo = expense_repo
        config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        config.EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ 备份
    def backup_now(self, prefix: str = "lifetrack") -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = config.BACKUP_DIR / f"{prefix}_{stamp}.db"
        self.db.backup_to(target)
        self._prune(keep=20)
        return target

    def maybe_auto_backup(self, interval_hours: int = 72) -> Path | None:
        backups = self.list_backups()
        if backups:
            newest = backups[0]
            age = datetime.now().timestamp() - newest.stat().st_mtime
            if age < interval_hours * 3600:
                return None
        return self.backup_now(prefix="auto")

    def list_backups(self) -> list[Path]:
        files = sorted(config.BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        return files

    def restore(self, source: str | Path) -> Path:
        """恢复前先把当前数据库再备份一次，避免误操作不可挽回。"""
        safety = self.backup_now(prefix="before_restore")
        self.db.restore_from(source)
        return safety

    def _prune(self, keep: int) -> None:
        files = sorted(config.BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            try:
                old.unlink()
            except OSError:
                pass

    # ------------------------------------------------------------ 导出
    def export_time_csv(self, start: date, end: date, target: str | Path | None = None) -> tuple[Path, int]:
        rows = self.time_repo.list_range(start, end)
        target = Path(target) if target else (
            config.EXPORT_DIR / f"时间记录_{ds(start)}_{ds(end)}.csv"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["日期", "开始时间", "结束时间", "活动名称", "分类", "时长(分钟)", "备注"])
            for entry in rows:
                writer.writerow(
                    [
                        entry.date,
                        entry.start_at,
                        entry.end_at,
                        entry.title,
                        entry.category_name,
                        entry.minutes,
                        entry.note,
                    ]
                )
        return target, len(rows)

    def export_expense_csv(self, start: date, end: date, target: str | Path | None = None) -> tuple[Path, int]:
        rows = self.expense_repo.list_range(start, end)
        target = Path(target) if target else (
            config.EXPORT_DIR / f"花销记录_{ds(start)}_{ds(end)}.csv"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(["日期", "金额(元)", "分类", "备注"])
            for expense in rows:
                writer.writerow(
                    [expense.date, f"{expense.amount_fen / 100:.2f}", expense.category_name, expense.note]
                )
        return target, len(rows)
