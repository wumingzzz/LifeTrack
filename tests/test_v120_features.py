"""v1.2.0 新增能力：全局搜索、回收站保留策略、窗口状态、开机自启命令。"""
from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timedelta

from lifetrack.repo.search import like_pattern
from lifetrack.services.autostart import AutostartService, build_command
from lifetrack.ui.window_state import decode_geometry, encode_geometry

from .base import ServiceTestCase


class SearchPatternTest(unittest.TestCase):
    def test_escapes_wildcards(self) -> None:
        self.assertEqual(like_pattern("100%"), "%100\\%%")
        self.assertEqual(like_pattern("a_b"), "%a\\_b%")
        self.assertEqual(like_pattern("c\\d"), "%c\\\\d%")


class SearchServiceTest(ServiceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.search = self.svc.search
        self.make_time("2026-11-01", "09:00", "10:30", "论文写作", self.time_category("学习"))
        self.svc.db.execute(
            "UPDATE time_entries SET note = '整理参考文献' WHERE title = '论文写作'"
        )
        self.make_expense("2026-11-02", "32.50", "手冲咖啡豆")
        self.svc.schedule_repo.create(
            date(2026, 11, 3), "项目组会", "14:00", "15:00", None, "讨论下阶段安排"
        )
        self.svc.diary.save(date(2026, 11, 4), "周记", "傍晚沿着江边慢跑五公里", "平静")
        self.make_habit("晨间阅读")
        # 100% 与 a_b 用于验证通配符转义
        self.make_expense("2026-11-05", "9.90", "进度 100% 完成")

    def _kinds(self, keyword: str, limit: int = 6) -> list[str]:
        return [group.kind for group in self.search.search(keyword, limit)]

    def test_searches_each_module(self) -> None:
        self.assertEqual(self._kinds("论文"), ["time"])
        self.assertEqual(self._kinds("咖啡"), ["expense"])
        self.assertEqual(self._kinds("组会"), ["schedule"])
        self.assertEqual(self._kinds("慢跑"), ["diary"])
        self.assertEqual(self._kinds("晨间"), ["habit"])

    def test_matches_note_and_category(self) -> None:
        self.assertEqual(self._kinds("参考文献"), ["time"])
        self.assertEqual(self._kinds("学习"), ["time"])
        self.assertEqual(self._kinds("餐饮"), ["expense"])

    def test_wildcards_are_literal(self) -> None:
        # 如果 % 被当成通配符，这个查询会命中所有记录
        groups = self.search.search("%")
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].hits[0].title, "进度 100% 完成")

    def test_limit_per_group(self) -> None:
        for index in range(4):
            self.make_time(f"2026-10-0{index + 1}", "08:00", "09:00", f"晨读{index}")
        groups = self.search.search("晨读", per_group=2)
        self.assertEqual(len(groups[0].hits), 2)

    def test_empty_keyword_returns_nothing(self) -> None:
        self.assertEqual(self.search.search("   "), [])
        self.assertEqual(self.search.count(""), 0)

    def test_hit_carries_jump_target(self) -> None:
        group = self.search.search("咖啡")[0]
        hit = group.hits[0]
        self.assertEqual(hit.day, "2026-11-02")
        self.assertEqual(hit.keyword, "咖啡")
        self.assertGreater(hit.ref_id, 0)

    def test_excerpt_keeps_keyword_visible(self) -> None:
        long_text = "前言" * 60 + "关键线索" + "后记" * 60
        self.svc.diary.save(date(2026, 11, 6), "长文", long_text)
        group = self.search.search("关键线索")[0]
        self.assertIn("关键线索", group.hits[0].subtitle)
        self.assertIn("…", group.hits[0].subtitle)


class AutoBackupTest(ServiceTestCase):
    def test_daily_interval_skips_second_backup(self) -> None:
        first = self.svc.backup.maybe_auto_backup()
        self.assertIsNotNone(first)
        self.assertTrue(first.exists())
        self.assertIsNone(self.svc.backup.maybe_auto_backup())


class TrashRetentionTest(ServiceTestCase):
    def _delete_expense(self) -> int:
        expense_id = self.make_expense("2026-11-01", "12.00", "待清理")
        return self.svc.trash.delete("expense", expense_id)

    def test_purges_only_expired_items(self) -> None:
        old_id = self._delete_expense()
        new_id = self._delete_expense()
        old_stamp = (datetime.now() - timedelta(days=40)).strftime("%Y-%m-%d %H:%M:%S")
        self.svc.db.execute("UPDATE trash SET deleted_at = ? WHERE id = ?", (old_stamp, old_id))

        removed = self.svc.trash.purge_expired(30)

        self.assertEqual(removed, 1)
        remaining = [item.id for item in self.svc.trash.list()]
        self.assertEqual(remaining, [new_id])

    def test_restored_tombstones_are_cleaned(self) -> None:
        trash_id = self._delete_expense()
        self.svc.trash.restore(trash_id)
        self.assertEqual(self.svc.trash.count(), 0)
        self.svc.trash.purge_expired(30)
        self.assertIsNone(self.svc.db.scalar("SELECT id FROM trash WHERE id = ?", (trash_id,)))


class WindowStateTest(ServiceTestCase):
    def test_preferences_roundtrip(self) -> None:
        self.svc.preferences.window_geometry = "QUJD"
        self.svc.preferences.window_maximized = True
        self.svc.preferences.last_page = "stats"

        self.assertEqual(self.svc.preferences.window_geometry, "QUJD")
        self.assertTrue(self.svc.preferences.window_maximized)
        self.assertEqual(self.svc.preferences.last_page, "stats")


class GeometryCodecTest(unittest.TestCase):
    def test_encode_decode_bytes(self) -> None:
        encoded = encode_geometry(b"\x00\x01\x02binary")
        self.assertIsInstance(encoded, str)
        self.assertEqual(decode_geometry(encoded), b"\x00\x01\x02binary")

    def test_bad_input_returns_none(self) -> None:
        self.assertIsNone(decode_geometry(""))
        self.assertIsNone(decode_geometry("not base64!!"))
        self.assertIsNone(decode_geometry("QUJD", expected_size=99))


class AutostartCommandTest(unittest.TestCase):
    def test_quotes_paths_with_spaces(self) -> None:
        command = build_command(r"C:\Program Files\LifeTrack\LifeTrack.exe")
        self.assertEqual(command, '"C:\\Program Files\\LifeTrack\\LifeTrack.exe" --minimized')

    def test_source_mode_includes_script(self) -> None:
        command = build_command(r"C:\Python\pythonw.exe", r"D:\My App\run.py")
        self.assertEqual(
            command, '"C:\\Python\\pythonw.exe" "D:\\My App\\run.py" --minimized'
        )

    @unittest.skipUnless(sys.platform == "win32", "仅 Windows 有注册表")
    def test_registry_toggle(self) -> None:
        import winreg

        key_path = r"Software\LifeTrackTests\v120"
        service = AutostartService(app_name="LifeTrackTest", key_path=key_path)
        self.addCleanup(lambda: self._cleanup(key_path))
        service.disable()
        self.assertFalse(service.is_enabled())
        service.enable()
        self.assertTrue(service.is_enabled())
        service.disable()
        self.assertFalse(service.is_enabled())

    @staticmethod
    def _cleanup(key_path: str) -> None:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, "LifeTrackTest")
        except OSError:
            pass
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
        except OSError:
            pass
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\LifeTrackTests")
        except OSError:
            pass
