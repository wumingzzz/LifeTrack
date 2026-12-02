"""记忆点：一天一条、媒体文件落盘、移除不误删、月历只标记有内容的日子。"""
from __future__ import annotations

import base64
import unittest
from datetime import date
from pathlib import Path

from lifetrack import db as db_module
from tests.base import ServiceTestCase

# 1×1 的合法 PNG，用来验证「文件真的被复制过去」而不引入解码依赖
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class MemoryServiceTest(ServiceTestCase):
    def setUp(self) -> None:
        super().setUp()
        root = Path(self.tmp.name)
        self.media_dir = root / "media"
        self.svc.memory.media_dir = self.media_dir
        self.source = root / "source.png"
        self.source.write_bytes(PNG_BYTES)

    def test_save_and_load(self):
        day = date(2026, 11, 8)
        self.assertTrue(self.svc.memory.save(day, "搬家第一天", "累但很踏实。", "great"))
        memory = self.svc.memory.load(day)
        self.assertEqual(memory.title, "搬家第一天")
        self.assertEqual(memory.feeling, "累但很踏实。")
        self.assertEqual(memory.mood, "great")
        self.assertTrue(self.svc.memory.has(day))

    def test_empty_save_removes_entry(self):
        day = date(2026, 11, 8)
        self.svc.memory.save(day, "标题", "感受")
        self.assertFalse(self.svc.memory.save(day, "", "", ""))
        self.assertIsNone(self.svc.memory.load(day))

    def test_one_memory_per_day(self):
        day = date(2026, 11, 8)
        self.svc.memory.save(day, "第一版", "a")
        self.svc.memory.save(day, "第二版", "b")
        count = self.svc.db.scalar("SELECT COUNT(*) FROM memories")
        self.assertEqual(count, 1)
        self.assertEqual(self.svc.memory.load(day).title, "第二版")

    def test_add_image_copies_into_media_dir(self):
        day = date(2026, 11, 8)
        added, errors = self.svc.memory.add_files(day, [self.source])
        self.assertEqual(errors, [])
        self.assertEqual(len(added), 1)
        item = added[0]
        self.assertEqual(item.kind, "image")
        self.assertTrue(item.rel_path.startswith("2026/11/"))
        stored = self.media_dir / item.rel_path
        self.assertTrue(stored.is_file())
        self.assertEqual(stored.read_bytes(), PNG_BYTES)
        # 源文件仍在原位，软件只保留副本
        self.assertTrue(self.source.is_file())
        # 有媒体就算有记忆点，即便一个字都没写
        self.assertTrue(self.svc.memory.has(day))
        self.assertEqual(self.svc.memory.dates_with_memory(date(2026, 11, 1), date(2026, 11, 30)),
                         {"2026-11-08"})

    def test_unsupported_extension_rejected(self):
        bad = Path(self.tmp.name) / "note.txt"
        bad.write_text("hello", encoding="utf-8")
        added, errors = self.svc.memory.add_files(date(2026, 11, 8), [bad])
        self.assertEqual(added, [])
        self.assertEqual(errors[0][1], "不支持的格式")
        self.assertIsNone(self.svc.memory.load(date(2026, 11, 8)))

    def test_remove_media_moves_file_instead_of_deleting(self):
        day = date(2026, 11, 8)
        added, _ = self.svc.memory.add_files(day, [self.source])
        item = added[0]
        stored = self.media_dir / item.rel_path
        self.assertTrue(self.svc.memory.remove_media(item.id))
        self.assertFalse(stored.exists())
        removed = list((self.media_dir / "_removed").glob("*"))
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0].read_bytes(), PNG_BYTES)
        self.assertIsNone(self.svc.memory.load(day))

    def test_removing_last_media_keeps_text(self):
        day = date(2026, 11, 8)
        self.svc.memory.save(day, "", "这段话还在", "")
        added, _ = self.svc.memory.add_files(day, [self.source])
        self.svc.memory.remove_media(added[0].id)
        memory = self.svc.memory.load(day)
        self.assertIsNotNone(memory)
        self.assertEqual(memory.feeling, "这段话还在")

    def test_caption_roundtrip(self):
        day = date(2026, 11, 8)
        added, _ = self.svc.memory.add_files(day, [self.source])
        self.svc.memory.set_caption(added[0].id, "路边的树")
        self.assertEqual(self.svc.memory.load(day).media[0].caption, "路边的树")

    def test_path_for_rejects_traversal(self):
        from lifetrack.models import MemoryMedia

        rogue = MemoryMedia(id=1, memory_id=1, kind="image", rel_path="../../secret.png")
        self.assertIsNone(self.svc.memory.path_for(rogue))
        missing = MemoryMedia(id=2, memory_id=1, kind="image", rel_path="2026/11/none.png")
        self.assertIsNone(self.svc.memory.path_for(missing))

    def test_delete_memory_retires_files(self):
        day = date(2026, 11, 8)
        added, _ = self.svc.memory.add_files(day, [self.source])
        stored = self.media_dir / added[0].rel_path
        self.assertTrue(self.svc.memory.delete(day))
        self.assertFalse(stored.exists())
        self.assertIsNone(self.svc.memory.load(day))

    def test_empty_shell_is_not_listed(self):
        day = date(2026, 11, 8)
        self.svc.memory.repo.ensure(day)  # 只建行、不写内容
        self.assertEqual(self.svc.memory.dates_with_memory(day, day), set())
        self.assertEqual(self.svc.memory.recent(), [])
        self.assertEqual(self.svc.memory.count(), 0)

    def test_month_bounds_and_counts(self):
        self.svc.memory.save(date(2026, 11, 8), "这天", "")
        self.svc.memory.add_files(date(2026, 11, 9), [self.source])
        self.svc.memory.save(date(2026, 12, 1), "下个月", "")
        marked = self.svc.memory.dates_with_memory(date(2026, 11, 1), date(2026, 11, 30))
        self.assertEqual(marked, {"2026-11-08", "2026-11-09"})
        self.assertEqual(self.svc.memory.count(), 3)
        self.assertEqual(self.svc.memory.media_count(), 1)
        self.assertGreater(self.svc.memory.total_media_size(), 0)

    def test_schema_version(self):
        version = self.svc.db.scalar("PRAGMA user_version")
        self.assertEqual(int(version), len(db_module.MIGRATIONS))
        tables = {
            row["name"]
            for row in self.svc.db.query("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        self.assertIn("memories", tables)
        self.assertIn("memory_media", tables)

    def test_recent_attaches_media_per_day(self):
        first, second = date(2026, 11, 1), date(2026, 11, 2)
        self.svc.memory.add_files(first, [self.source])
        self.svc.memory.add_files(second, [self.source, self.source])
        self.svc.memory.save(date(2026, 11, 3), "只有文字", "", "")
        recent = {item.date: len(item.media) for item in self.svc.memory.recent(10)}
        self.assertEqual(recent, {"2026-11-01": 1, "2026-11-02": 2, "2026-11-03": 0})


class DiaryMonthMarksTest(ServiceTestCase):
    def test_only_days_with_content_are_marked(self):
        self.svc.diary.save(date(2026, 11, 2), "", "写了几句")
        self.svc.diary.save(date(2026, 11, 5), "", "", "happy")
        marks = self.svc.diary.dates_in_month(2026, 11)
        self.assertEqual(marks, {"2026-11-02", "2026-11-05"})

    def test_other_month_not_included(self):
        self.svc.diary.save(date(2026, 10, 31), "", "十月")
        self.svc.diary.save(date(2026, 11, 1), "", "十一月")
        self.assertEqual(self.svc.diary.dates_in_month(2026, 11), {"2026-11-01"})

    def test_cleared_day_disappears(self):
        day = date(2026, 11, 2)
        self.svc.diary.save(day, "", "临时")
        self.svc.diary.save(day, "", "")
        self.assertEqual(self.svc.diary.dates_in_month(2026, 11), set())


if __name__ == "__main__":
    unittest.main()
