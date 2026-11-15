"""页面懒刷新：只有标记过期或首次显示才重新取数。

历史上 BasePage 和日记/记忆点共用同一个 ``_dirty``，后两者把它当「正文未保存」，
导致页面切换时要么永远刷新、要么把未保存文本误判成已保存。现在拆成
``_needs_refresh`` 后，这里锁住行为。
"""
from __future__ import annotations

import unittest

from PyQt5.QtWidgets import QApplication

from lifetrack.ui.pages.base import BasePage

_app = QApplication.instance() or QApplication([])


class DummyPage(BasePage):
    def __init__(self):
        self.refreshes = 0
        super().__init__(None, None)

    def _build(self) -> None:
        pass

    def refresh(self) -> None:
        self.refreshes += 1


class FailingPage(BasePage):
    def __init__(self):
        self.attempts = 0
        super().__init__(None, None)

    def _build(self) -> None:
        pass

    def refresh(self) -> None:
        self.attempts += 1
        raise RuntimeError("数据库暂时不可用")


class BasePageRefreshTest(unittest.TestCase):
    def test_refreshes_once_until_marked_dirty(self):
        page = DummyPage()
        page.on_show()
        self.assertEqual(page.refreshes, 1)
        page.on_show()
        self.assertEqual(page.refreshes, 1, "未标记过期时不应重复取数")
        page.mark_dirty()
        page.on_show()
        self.assertEqual(page.refreshes, 2)
        page.on_show()
        self.assertEqual(page.refreshes, 2, "刷新后应清除过期标记")

    def test_editor_dirty_flag_is_independent(self):
        page = DummyPage()
        page._dirty = True  # 模拟编辑页「正文未保存」
        page.on_show()
        self.assertEqual(page.refreshes, 1)
        page.on_show()
        self.assertEqual(page.refreshes, 1, "正文未保存不应让页面每次切换都重算")
        self.assertTrue(page._dirty, "页面刷新不能把未保存状态清掉")

    def test_failed_refresh_keeps_page_dirty_for_retry(self):
        page = FailingPage()
        page.on_show()  # 不应抛异常
        self.assertEqual(page.attempts, 1)
        self.assertTrue(page._needs_refresh, "失败后应保留过期标记，下次进入再试")


if __name__ == "__main__":
    unittest.main()
