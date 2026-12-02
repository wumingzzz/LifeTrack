"""账单导入服务测试：精确去重、疑似重复、分类映射、事务回滚。"""
from __future__ import annotations

import unittest
from datetime import date

from lifetrack.services.bill_import import BillRow
from tests.base import ServiceTestCase


def _row(
    source: str = "wechat",
    txn: str = "txn-1",
    day: str = "2026-01-05",
    fen: int = 3500,
    party: str = "星巴克",
    product: str = "拿铁",
    category: str = "餐饮",
) -> BillRow:
    return BillRow(
        source=source,
        date=day,
        amount_fen=fen,
        counterparty=party,
        product=product,
        direction="expense",
        txn_id=txn,
        status="支付成功",
        suggest_category=category,
    )


class BillImportServiceTest(ServiceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.service = self.svc.bill_import

    def test_log_table_exists_and_version_is_6(self):
        self.assertEqual(self.svc.db.schema_version(), 6)
        self.assertTrue(
            any(
                row[0] == "bill_import_log"
                for row in self.svc.db.query("SELECT name FROM sqlite_master WHERE type='table'")
            )
        )

    def test_first_import_creates_expenses(self):
        result = self.service.import_rows([(_row(), self.expense_category("餐饮"))])
        self.assertEqual(result.imported, 1)
        self.assertEqual(result.skipped, 0)
        self.assertEqual(len(self.svc.expense.repo.list_for_day(date(2026, 1, 5))), 1)

    def test_duplicate_import_is_noop(self):
        category = self.expense_category("餐饮")
        self.service.import_rows([(_row(), category)])
        result = self.service.import_rows([(_row(), category)])
        self.assertEqual(result.imported, 0)
        self.assertEqual(result.skipped, 1)
        self.assertEqual(len(self.svc.expense.repo.list_for_day(date(2026, 1, 5))), 1)

    def test_different_sources_same_txn_id_do_not_conflict(self):
        category = self.expense_category("餐饮")
        self.service.import_rows([(_row(source="wechat", txn="same"), category)])
        result = self.service.import_rows([(_row(source="alipay", txn="same"), category)])
        self.assertEqual(result.imported, 1)

    def test_mark_duplicates_imported_and_suspected(self):
        category = self.expense_category("餐饮")
        self.service.import_rows([(_row(), category)])
        # 同交易单号：imported
        marked = self.service.mark_duplicates([_row()])
        self.assertEqual(marked[0].duplicate, "imported")
        # 新单号但同日同额同商户：suspected
        suspected = self.service.mark_duplicates([_row(txn="new-txn")])
        self.assertEqual(suspected[0].duplicate, "suspected")
        # 完全不同的交易：空
        clean = self.service.mark_duplicates([_row(txn="clean", day="2026-02-02", fen=9900)])
        self.assertEqual(clean[0].duplicate, "")

    def test_suspected_requires_similar_note(self):
        self.make_expense("2026-01-05", "35", note="完全无关的备注")
        marked = self.service.mark_duplicates([_row()])
        self.assertEqual(marked[0].duplicate, "")

    def test_import_rows_respects_category_and_amount(self):
        category = self.expense_category("交通")
        self.service.import_rows([(_row(txn="t2", category="交通"), category)])
        entries = self.svc.expense.repo.list_for_day(date(2026, 1, 5))
        self.assertEqual(entries[0].amount_fen, 3500)
        self.assertEqual(entries[0].category_name, "交通")

    def test_import_rows_skips_none_category(self):
        result = self.service.import_rows([(_row(txn="t3"), None)])
        self.assertEqual(result.imported, 1)
        entries = self.svc.expense.repo.list_for_day(date(2026, 1, 5))
        self.assertIsNone(entries[0].category_id)

    def test_transaction_rolls_back_on_failure(self):
        import sqlite3

        category = self.expense_category("餐饮")
        with self.assertRaises(sqlite3.IntegrityError):
            self.service.import_rows(
                [(_row(txn="ok-1"), category), (_row(txn="bad-2"), 99999)]
            )
        self.assertEqual(len(self.svc.expense.repo.list_for_day(date(2026, 1, 5))), 0)
        self.assertEqual(self.svc.db.scalar("SELECT COUNT(*) FROM bill_import_log", (), 0), 0)

    def test_restore_old_backup_gets_new_table(self):
        """老备份恢复后应能自动补建 bill_import_log（迁移幂等）。"""
        import sqlite3
        from pathlib import Path

        old_path = Path(self.tmp.name) / "old.db"
        src = sqlite3.connect(str(self.db_path))
        dst = sqlite3.connect(str(old_path))
        src.backup(dst)
        dst.execute("DROP TABLE IF EXISTS bill_import_log")
        dst.execute("PRAGMA user_version = 5")
        dst.commit()
        dst.close()
        src.close()

        self.svc.db.execute("DROP TABLE IF EXISTS bill_import_log")
        self.svc.db.execute("PRAGMA user_version = 5")
        self.svc.db.restore_from(old_path)
        self.assertEqual(self.svc.db.schema_version(), 6)
        self.assertEqual(self.svc.db.scalar("SELECT COUNT(*) FROM bill_import_log", (), 0), 0)


if __name__ == "__main__":
    unittest.main()
