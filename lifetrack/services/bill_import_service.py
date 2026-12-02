"""账单导入服务：精确去重、疑似重复检测、事务化批量入库。"""
from __future__ import annotations

from dataclasses import dataclass, replace

from ..db import Database
from ..repo.expenses import ExpenseRepo
from .bill_import import BillRow


@dataclass
class ImportOutcome:
    imported: int = 0
    skipped: int = 0
    total_fen: int = 0


class BillImportService:
    def __init__(self, db: Database, expenses: ExpenseRepo) -> None:
        self.db = db
        self.expenses = expenses

    @staticmethod
    def _similar(row_note: str, existing_note: str) -> bool:
        """商户名包含关系判定疑似重复（纯函数）。"""
        left = (row_note or "").strip().lower()
        right = (existing_note or "").strip().lower()
        if not left or not right:
            return False
        head = left.split()[0] if left.split() else left
        return len(head) >= 2 and (head in right or right in left)

    def mark_duplicates(self, rows: list[BillRow]) -> list[BillRow]:
        """给每行标注 duplicate：imported / suspected / 空。"""
        if not rows:
            return []
        imported_keys: set[tuple[str, str]] = set()
        for start in range(0, len(rows), 400):
            chunk = rows[start : start + 400]
            placeholders = ",".join(["(?, ?)"] * len(chunk))
            params: list[str] = []
            for row in chunk:
                params.extend((row.source, row.txn_id))
            found = self.db.query(
                f"SELECT source, txn_id FROM bill_import_log "
                f"WHERE (source, txn_id) IN ({placeholders})",
                params,
            )
            imported_keys.update((item["source"], item["txn_id"]) for item in found)

        first_day, last_day = min(r.date for r in rows), max(r.date for r in rows)
        existing = self.db.query(
            "SELECT date, amount_fen, note FROM expenses WHERE date BETWEEN ? AND ?",
            (first_day, last_day),
        )
        by_key: dict[tuple[str, int], list[str]] = {}
        for item in existing:
            by_key.setdefault((item["date"], int(item["amount_fen"])), []).append(item["note"])

        marked: list[BillRow] = []
        for row in rows:
            if (row.source, row.txn_id) in imported_keys:
                status = "imported"
            elif any(self._similar(row.note, note) for note in by_key.get((row.date, row.amount_fen), [])):
                status = "suspected"
            else:
                status = ""
            marked.append(replace(row, duplicate=status))
        return marked

    def import_rows(self, items: list[tuple[BillRow, int | None]]) -> ImportOutcome:
        """事务化批量入库。任何一行失败则整批回滚。"""
        if not items:
            return ImportOutcome()
        outcome = ImportOutcome()
        with self.db.transaction() as conn:
            seen: set[tuple[str, str]] = set()
            stored = conn.execute("SELECT source, txn_id FROM bill_import_log").fetchall()
            seen.update((item["source"], item["txn_id"]) for item in stored)
            for row, category_id in items:
                key = (row.source, row.txn_id)
                if key in seen:
                    outcome.skipped += 1
                    continue
                cur = conn.execute(
                    "INSERT INTO expenses(date, amount_fen, category_id, note) VALUES (?, ?, ?, ?)",
                    (row.date, row.amount_fen, category_id, row.note),
                )
                conn.execute(
                    "INSERT INTO bill_import_log(source, txn_id, expense_id, file_name) "
                    "VALUES (?, ?, ?, ?)",
                    (row.source, row.txn_id, int(cur.lastrowid), ""),
                )
                seen.add(key)
                outcome.imported += 1
                outcome.total_fen += row.amount_fen
        return outcome

    def category_id_for(self, name: str) -> int | None:
        """按分类名找 expense 分类 id，找不到返回 None（未分类）。"""
        category = self.expenses.db.query_one(
            "SELECT id FROM categories WHERE name = ? AND kind = 'expense'", (name.strip(),)
        )
        return int(category["id"]) if category else None
