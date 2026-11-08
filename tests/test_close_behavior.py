"""关闭窗口行为（close_behavior）三态与老数据迁移的回归测试。"""
from __future__ import annotations

from lifetrack.services.preferences import CLOSE_ASK, CLOSE_QUIT, CLOSE_TRAY

from .base import ServiceTestCase


class CloseBehaviorTest(ServiceTestCase):
    def test_default_is_ask(self) -> None:
        # 新用户没设置过 close_behavior，minimize_to_tray 默认 True → 首次询问
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_ASK)

    def test_legacy_tray_disabled_migrates_to_quit(self) -> None:
        # 老版本用户主动关闭了「最小化到托盘」→ 等价「直接退出」
        self.svc.preferences.minimize_to_tray = False
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_QUIT)

    def test_legacy_tray_enabled_migrates_to_ask(self) -> None:
        # 老版本默认（托盘开）→ 升级后首次询问，让用户明确选一次
        self.svc.preferences.minimize_to_tray = True
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_ASK)

    def test_set_quit(self) -> None:
        self.svc.preferences.close_behavior = CLOSE_QUIT
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_QUIT)

    def test_set_tray(self) -> None:
        self.svc.preferences.close_behavior = CLOSE_TRAY
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_TRAY)

    def test_invalid_value_falls_back_to_ask(self) -> None:
        self.svc.preferences.close_behavior = "bogus"
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_ASK)

    def test_explicit_behavior_overrides_legacy_flag(self) -> None:
        # 一旦用户明确选过 close_behavior，就不再受 minimize_to_tray 影响
        self.svc.preferences.close_behavior = CLOSE_TRAY
        self.svc.preferences.minimize_to_tray = False
        self.assertEqual(self.svc.preferences.close_behavior, CLOSE_TRAY)
