"""可重复运行的性能测试：构造大体量真实数据，测量启动、切换与统计耗时。

用法：
    python tools/perf_test.py [--keep]

默认写入系统临时目录，结束即删除；--keep 保留数据目录便于手工打开检查。
不会读写用户的真实数据目录。
"""
from __future__ import annotations

import os
import platform
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

KEEP = "--keep" in sys.argv
TEMP_DIR = Path(tempfile.mkdtemp(prefix="lifetrack_perf_"))
os.environ["LIFETRACK_DATA_DIR"] = str(TEMP_DIR)
os.environ["LIFETRACK_NO_TRAY"] = "1"

from lifetrack.services import Services  # noqa: E402
from lifetrack.ui import theme  # noqa: E402
from lifetrack.utils import ds  # noqa: E402

TIME_ENTRIES = 10_000
EXPENSES = 10_000
SCHEDULES = 2_000
DIARIES = 1_000
HABITS = 8
HABIT_LOGS = 900

TITLES = ["论文写作", "文献阅读", "实验分析", "课程学习", "组会", "健身", "复盘", "英语听力"]
NOTES = ["", "", "", "保持了专注", "中途被打断", "状态不错"]


def seed(services: Services) -> None:
    db = services.db
    rng = random.Random(20261107)
    time_cats = [c.id for c in services.categories.list("time")]
    expense_cats = [c.id for c in services.categories.list("expense")]
    today = date.today()
    start_day = today - timedelta(days=1095)

    with db.transaction() as conn:
        rows = []
        for index in range(TIME_ENTRIES):
            day = start_day + timedelta(days=index * 1095 // TIME_ENTRIES)
            start = datetime.combine(day, datetime.min.time()) + timedelta(
                minutes=8 * 60 + (index % 20) * 45
            )
            end = start + timedelta(minutes=40)
            rows.append(
                (
                    ds(day),
                    start.strftime("%Y-%m-%d %H:%M"),
                    end.strftime("%Y-%m-%d %H:%M"),
                    rng.choice(TITLES),
                    rng.choice(time_cats),
                    rng.choice(NOTES),
                    "2026-01-01 00:00:00",
                    "2026-01-01 00:00:00",
                )
            )
        conn.executemany(
            """INSERT INTO time_entries(date, start_at, end_at, title, category_id, note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )

        rows = []
        for index in range(EXPENSES):
            day = start_day + timedelta(days=index * 1095 // EXPENSES)
            rows.append(
                (
                    ds(day),
                    rng.randint(500, 30000),
                    rng.choice(expense_cats),
                    rng.choice(["午餐", "地铁", "咖啡", "日用品", "书", ""]),
                    "2026-01-01 00:00:00",
                    "2026-01-01 00:00:00",
                )
            )
        conn.executemany(
            """INSERT INTO expenses(date, amount_fen, category_id, note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            rows,
        )

        rows = []
        for index in range(SCHEDULES):
            day = start_day + timedelta(days=index * 1095 // SCHEDULES)
            recurring = "daily" if index % 20 == 0 else "none"
            hours = rng.choice([9, 10, 14, 15, 19, 20])
            rows.append(
                (
                    ds(day),
                    f"{hours:02d}:00",
                    f"{hours + 1:02d}:00",
                    f"日程 {index % 50}",
                    rng.choice(time_cats),
                    "",
                    "pending",
                    recurring,
                    ds(day + timedelta(days=30)) if recurring != "none" else None,
                    "2026-01-01 00:00:00",
                    "2026-01-01 00:00:00",
                )
            )
        conn.executemany(
            """INSERT INTO schedules(date, start_time, end_time, title, category_id, note, status,
                                     recurrence, recurrence_end, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )

        rows = []
        for index in range(DIARIES):
            day = today - timedelta(days=index)
            rows.append(
                (
                    ds(day),
                    f"第 {index} 天的记录",
                    ("今天完成了计划中的事情，记录一下感受。关键词：持续。" * 3),
                    rng.choice(["great", "happy", "calm", "tired", ""]),
                    f"{ds(day)} 21:00:00",
                    f"{ds(day)} 21:00:00",
                )
            )
        conn.executemany(
            """INSERT INTO diaries(date, title, content, mood, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            rows,
        )

    habit_ids = []
    for index in range(HABITS):
        habit_ids.append(
            services.habit.create(f"长期习惯 {index + 1}", ["📚", "🏃", "🧘"][index % 3])
        )
    rows = []
    for habit_id in habit_ids:
        for offset in range(HABIT_LOGS):
            if offset % 4 == 0:
                continue
            day = today - timedelta(days=offset)
            rows.append((habit_id, ds(day), 1, f"{ds(day)} 22:00:00"))
    with db.transaction() as conn:
        conn.executemany(
            "INSERT INTO habit_logs(habit_id, date, done, created_at) VALUES (?, ?, ?, ?)", rows
        )


def timed(label: str, func):
    start = time.perf_counter()
    result = func()
    elapsed = (time.perf_counter() - start) * 1000
    print(f"{label}|{elapsed:.1f}")
    return result, elapsed


def main() -> int:
    from PyQt5.QtCore import Qt
    from PyQt5.QtWidgets import QApplication

    results: list[tuple[str, float]] = []

    def measure(label, func):
        value, elapsed = timed(label, func)
        results.append((label, elapsed))
        return value

    services = measure("初始化数据库", lambda: Services.create(TEMP_DIR / "lifetrack.db"))
    seed(services)

    size_mb = (TEMP_DIR / "lifetrack.db").stat().st_size / 1024 / 1024
    counts = {
        "时间记录": services.db.scalar("SELECT COUNT(*) FROM time_entries"),
        "花销": services.db.scalar("SELECT COUNT(*) FROM expenses"),
        "日程": services.db.scalar("SELECT COUNT(*) FROM schedules"),
        "日记": services.db.scalar("SELECT COUNT(*) FROM diaries"),
        "打卡": services.db.scalar("SELECT COUNT(*) FROM habit_logs"),
    }

    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())

    from lifetrack.ui.main_window import MainWindow

    window = measure("构建主窗口（8 个页面）", lambda: MainWindow(services))
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    app.processEvents()

    for key in ["dashboard", "time", "expense", "calendar", "diary", "habit", "stats", "settings"]:
        measure(f"打开页面：{key}", lambda k=key: (window.navigate(k), app.processEvents()))

    measure(
        "再次打开页面：calendar",
        lambda: (window.navigate("calendar"), app.processEvents()),
    )
    measure(
        "日历切换月份",
        lambda: (window.pages["calendar"]._shift(1), app.processEvents()),
    )

    today = date.today()
    measure("单日时间汇总", lambda: services.time.day_summary(today))
    measure("月度花销汇总", lambda: services.expense.month_summary(today.year, today.month))
    measure("月度预算状态", lambda: services.expense.budget_status(today.year, today.month))
    measure("本周统计聚合", lambda: services.stats.build(today - timedelta(days=6), today, "本周"))
    measure("本周回顾结论", lambda: services.stats.insights(today - timedelta(days=6), today))
    measure("日历整月查询", lambda: services.schedule.month_occurrences(today.year, today.month))
    measure("习惯当日汇总（8 项）", lambda: services.habit.summaries(today))
    measure("日记关键词搜索", lambda: services.diary.search("持续"))
    measure("近 6 个月趋势", lambda: services.expense.month_trend(6, today))
    measure("近 30 天每日序列", lambda: services.stats.daily_time_series(today - timedelta(days=29), today))

    window.shutdown()

    print("\n=== 环境 ===")
    print(f"系统：{platform.platform()}")
    print(f"CPU：{platform.processor() or '未知'} / {os.cpu_count()} 线程")
    print(f"Python：{platform.python_version()}")
    print(f"数据规模：{counts}，数据库 {size_mb:.1f} MB")
    print("\n=== 结果 ===")
    for label, elapsed in results:
        print(f"{label}: {elapsed:.1f} ms")

    if KEEP:
        print(f"\n数据保留在：{TEMP_DIR}")
    else:
        shutil.rmtree(TEMP_DIR, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
