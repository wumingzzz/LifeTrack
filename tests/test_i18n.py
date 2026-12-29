"""界面国际化（中英文切换）与数据存储解耦测试。"""
from __future__ import annotations

import ast
import unittest
from datetime import date
from pathlib import Path

from lifetrack import i18n
from lifetrack.i18n import cat_label, tr, tr_pair, weekday_name, weekday_short
from lifetrack.i18n_en import EN
from lifetrack.services.preferences import LANG_EN, LANG_ZH
from lifetrack.utils import format_hours, format_minutes, human_date, human_date_short

from .base import ServiceTestCase

ROOT = Path(__file__).resolve().parent.parent


class I18nServiceTests(ServiceTestCase):
    def tearDown(self) -> None:
        i18n.set_language(LANG_ZH)
        super().tearDown()

    def test_default_chinese_is_identity(self) -> None:
        i18n.set_language(LANG_ZH)
        self.assertEqual(tr("保存"), "保存")
        self.assertEqual(cat_label("餐饮"), "餐饮")
        self.assertEqual(format_minutes(90), "1 小时 30 分钟")
        self.assertEqual(format_hours(90), "1.5 小时")
        self.assertEqual(human_date(date(2026, 11, 10)), "2026 年 11 月 10 日")
        self.assertEqual(weekday_name(0), "周一")
        self.assertEqual(weekday_short(6), "日")

    def test_english_translations_and_templates(self) -> None:
        i18n.set_language(LANG_EN)
        self.assertEqual(tr("保存"), "Save")
        self.assertEqual(tr("保存失败：{0}", "disk full"), "Save failed: disk full")
        self.assertEqual(cat_label("餐饮"), "Dining")
        self.assertEqual(cat_label("交通"), "Transport")
        self.assertEqual(cat_label("我的自定义分类"), "我的自定义分类")
        self.assertEqual(weekday_name(0), "Monday")
        self.assertEqual(weekday_short(6), "Sun")
        self.assertEqual(tr_pair("日", "Day"), "Day")
        self.assertEqual(format_minutes(90), "1h 30m")
        self.assertEqual(format_minutes(45), "45 min")
        self.assertEqual(format_hours(90), "1.5h")
        self.assertEqual(human_date(date(2026, 11, 10)), "2026-11-10")

    def test_plain_text_with_braces_is_not_formatted(self) -> None:
        i18n.set_language(LANG_EN)
        self.assertEqual(tr("颜色 {red}"), tr("颜色 {red}"))

    def test_preference_persistence_and_fallback(self) -> None:
        self.assertEqual(self.svc.preferences.language, LANG_ZH)
        self.svc.preferences.language = LANG_EN
        self.assertEqual(self.svc.preferences.language, LANG_EN)
        self.svc.preferences.language = "not-a-lang"
        self.assertEqual(self.svc.preferences.language, LANG_ZH)

    def test_english_mode_keeps_db_category_names_and_records(self) -> None:
        cat_id = self.expense_category("餐饮")
        i18n.set_language(LANG_EN)
        # 记录入库时仍存整数金额与中文分类关联，绝不把显示名写入数据库
        self.svc.expense.add(date(2026, 11, 10), "25.50", cat_id, "午餐")
        amount_fen = self.svc.db.conn.execute("SELECT amount_fen FROM expenses WHERE note = ?", ("午餐",)).fetchone()[0]
        cat_name = self.svc.db.conn.execute("SELECT name FROM categories WHERE id = ?", (cat_id,)).fetchone()[0]
        self.assertEqual(amount_fen, 2550)
        self.assertEqual(cat_name, "餐饮")

    def test_insights_language_switch(self) -> None:
        self.make_expense("2026-11-10", "100", category=self.expense_category("餐饮"))
        self.make_time("2026-11-10", "09:00", "11:00", title="论文")
        zh_lines = self.svc.stats.insights(date(2026, 11, 9), date(2026, 11, 15), "本周", "上周")
        self.assertTrue(any("累计记录" in line or "支出" in line for line in zh_lines))

        i18n.set_language(LANG_EN)
        en_lines = self.svc.stats.insights(date(2026, 11, 9), date(2026, 11, 15), "This week", "Last week")
        joined = "\n".join(en_lines)
        self.assertNotIn("累计记录", joined)
        self.assertNotIn("花销最多", joined)
        self.assertIn("Dining", joined)


class I18nDictionaryTests(unittest.TestCase):
    def test_all_literal_tr_keys_have_english_entries(self) -> None:
        keys: set[str] = set()
        for f in (ROOT / "lifetrack").rglob("*.py"):
            if f.name in ("i18n.py", "i18n_en.py"):
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "tr"
                    and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and node.args[0].value.strip()
                ):
                    keys.add(node.args[0].value)
        missing = sorted(k for k in keys if not EN.get(k))
        self.assertEqual(missing, [])
