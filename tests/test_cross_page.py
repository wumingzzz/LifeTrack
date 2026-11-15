"""跨页联动的轻量单测：全局日期锚点、跳转 API、日期同步偏好。

不创建 Qt 窗口，可在无显示环境下运行；界面级行为由 tools/ui_acceptance.py 覆盖。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from lifetrack.services import Services
from lifetrack.ui.context import AppContext
from lifetrack.utils import today
from tests.base import ServiceTestCase


class FakeMain:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def navigate(self, key):
        self.calls.append(("navigate", key))

    def go_to(self, key, day=None, keyword=""):
        self.calls.append(("go_to", key, day, keyword))

    def go_today(self):
        self.calls.append(("go_today",))

    def open_stats(self, mode=None):
        self.calls.append(("open_stats", mode))


class GlobalDateTests(ServiceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.ctx = AppContext(self.svc)
        self.ctx.main = FakeMain()

    def test_default_date_is_today(self) -> None:
        self.assertEqual(self.ctx.current_date, today())
        self.assertTrue(self.ctx.sync_dates)

    def test_set_date_emits_only_on_change(self) -> None:
        seen: list = []
        self.ctx.dateChanged.connect(seen.append)
        # 不能写死日期：正好等于「今天」时 set_date 会按「未变化」跳过
        day = today() + timedelta(days=5)
        self.ctx.set_date(day)
        self.ctx.set_date(day)
        self.assertEqual(seen, [day])
        self.assertEqual(self.ctx.current_date, day)

    def test_datetime_is_not_accepted_as_date(self) -> None:
        self.ctx.set_date(datetime(2026, 11, 10, 9, 0))
        self.assertEqual(self.ctx.current_date, today())

    def test_data_changed_carries_refresh_flag(self) -> None:
        seen: list[bool] = []
        self.ctx.dataChanged.connect(seen.append)
        self.ctx.notify()
        self.ctx.notify(refresh_current=False)
        self.ctx.notify_deleted("测试删除", None, refresh_current=False)
        self.assertEqual(seen, [True, False, False])

    def test_navigation_helpers_delegate_to_main(self) -> None:
        day = date(2026, 11, 10)
        self.ctx.open_dashboard(day)
        self.ctx.open_time(day)
        self.ctx.open_expense(day, "午饭")
        self.ctx.open_calendar(day)
        self.ctx.open_diary(day)
        self.ctx.open_habit(day)
        self.ctx.open_stats()
        self.ctx.open_stats("year")
        self.ctx.go_today()
        self.assertEqual(
            self.ctx.main.calls,
            [
                ("go_to", "dashboard", day, ""),
                ("go_to", "time", day, ""),
                ("go_to", "expense", day, "午饭"),
                ("go_to", "calendar", day, ""),
                ("go_to", "diary", day, ""),
                ("go_to", "habit", day, ""),
                ("open_stats", None),
                ("open_stats", "year"),
                ("go_today",),
            ],
        )

    def test_sync_preference_defaults_on_and_persists(self) -> None:
        self.assertTrue(self.svc.preferences.sync_page_dates)
        self.svc.preferences.sync_page_dates = False
        reopened = Services.create(self.db_path)
        self.addCleanup(reopened.close)
        self.assertFalse(reopened.preferences.sync_page_dates)
