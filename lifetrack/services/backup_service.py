"""备份、恢复与 CSV 导出。"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime
from pathlib import Path

from .. import config
from ..db import Database
from ..repo.expenses import ExpenseRepo
from ..repo.time_entries import TimeEntryRepo
from ..utils import csv_safe, ds

# 只清理本软件生成的备份，避免误删用户手工放进目录的文件
_MANAGED_BACKUP = re.compile(
    r"^(auto|manual|before_restore|lifetrack|demo|acceptance|pre_migrate_v\d+_to_v\d+)"
    r"_\d{8}_\d{6}(_\d+)?\.db$"
)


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
    def backup_now(self, prefix: str = "lifetrack", prune: bool = True) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = config.BACKUP_DIR / f"{prefix}_{stamp}.db"
        counter = 1
        while target.exists():
            target = config.BACKUP_DIR / f"{prefix}_{stamp}_{counter}.db"
            counter += 1
        self.db.backup_to(target)
        if prune:
            self._prune(keep=20)
        return target

    def maybe_auto_backup(self, interval_hours: int = 72) -> Path | None:
        backups = self.managed_backups()
        if backups:
            newest = backups[0]
            age = datetime.now().timestamp() - newest.stat().st_mtime
            if age < interval_hours * 3600:
                return None
        return self.backup_now(prefix="auto")

    def list_backups(self) -> list[Path]:
        files = sorted(config.BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        return files

    def managed_backups(self) -> list[Path]:
        return [path for path in self.list_backups() if _MANAGED_BACKUP.match(path.name)]

    def restore(self, source: str | Path) -> Path:
        """恢复前先把当前数据库再备份一次，避免误操作不可挽回。"""
        source = Path(source)
        if not source.exists() or not source.is_file():
            raise FileNotFoundError(f"备份文件不存在：{source}")
        # 安全备份不立即清理，避免用户选择的是较旧的备份、在恢复前被 prune 删除
        safety = self.backup_now(prefix="before_restore", prune=False)
        self.db.restore_from(source)
        self._prune(keep=20, protect=source)
        return safety

    def _prune(self, keep: int, protect: Path | None = None) -> None:
        files = sorted(config.BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        protected = protect.resolve() if protect is not None else None
        managed = [
            path
            for path in files
            if _MANAGED_BACKUP.match(path.name)
            and (protected is None or path.resolve() != protected)
        ]
        for old in managed[keep:]:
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
                        csv_safe(entry.date),
                        csv_safe(entry.start_at),
                        csv_safe(entry.end_at),
                        csv_safe(entry.title),
                        csv_safe(entry.category_name),
                        entry.minutes,
                        csv_safe(entry.note),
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
                    [
                        csv_safe(expense.date),
                        f"{expense.amount_fen / 100:.2f}",
                        csv_safe(expense.category_name),
                        csv_safe(expense.note),
                    ]
                )
        return target, len(rows)
