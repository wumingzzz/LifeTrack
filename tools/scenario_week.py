"""模拟一周真实使用：按天写入日程、时间、花销、日记与打卡，再核对统计。

这不是单元测试的替代品，而是把各模块串起来跑一遍真实使用路径，
用于验收「周统计、计划/实际、习惯完成率、回顾结论」是否自洽。
数据写入临时目录，不会影响真实数据。

用法：
    python tools/scenario_week.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TEMP_DIR = Path(tempfile.mkdtemp(prefix="lifetrack_week_"))
os.environ["LIFETRACK_DATA_DIR"] = str(TEMP_DIR)
os.environ["LIFETRACK_NO_TRAY"] = "1"

from lifetrack.services import Services  # noqa: E402
from lifetrack.utils import format_hours, format_money  # noqa: E402

# 以「本周一」为起点，构造一周的数据
TODAY = date.today()
MONDAY = TODAY - timedelta(days=TODAY.weekday())

PLAN = [
    ("论文写作", "09:00", "11:00", 20, 110),   # 晚开始 20 分钟，实际 110 分钟
    ("文献阅读", "14:00", "15:30", 0, 90),
    ("健身", "19:00", "20:00", -10, 60),
]
EXPENSES = [("28.50", "餐饮", "午餐"), ("4.00", "交通", "地铁"), ("32.00", "生活用品", "洗发水")]
MOODS = ["great", "happy", "calm", "tired", "happy", "great", "calm"]


def check(label: str, expected, actual) -> bool:
    ok = expected == actual
    print(("PASS " if ok else "FAIL ") + f"{label}：期望 {expected}，实际 {actual}")
    return ok


def main() -> int:
    services = Services.create()
    cats = {c.name: c.id for c in services.categories.list("time")}
    expense_cats = {c.name: c.id for c in services.categories.list("expense")}
    habit_ids = [services.habit.create(name) for name in ("阅读 30 分钟", "运动", "23 点前睡觉")]
    for habit_id in habit_ids:  # 习惯在周一之前就已存在
        services.db.execute(
            "UPDATE habits SET created_at = ? WHERE id = ?", (MONDAY.isoformat(), habit_id)
        )

    period_end = min(MONDAY + timedelta(days=6), TODAY)
    start = MONDAY
    expected_time = 0
    expected_expense = 0
    failures = 0

    for offset in range(7):
        day = MONDAY + timedelta(days=offset)
        for title, start_text, end_text, delay, actual_minutes in PLAN:
            start_dt = datetime.combine(day, time.fromisoformat(start_text))
            end_dt = datetime.combine(day, time.fromisoformat(end_text))
            planned = int((end_dt - start_dt).total_seconds() // 60)
            schedule_id = services.schedule.save(day, title, start_text, end_text, cats.get("运动" if title == "健身" else "学习"))
            actual_start = start_dt + timedelta(minutes=delay)
            actual_end = actual_start + timedelta(minutes=actual_minutes)
            services.time.save_entry(
                actual_start,
                actual_end,
                title,
                cats.get("运动" if title == "健身" else "学习"),
                schedule_id=schedule_id,
                occurrence_date=day.isoformat(),
            )
            if day <= period_end:
                expected_time += actual_minutes
            if offset % 3 == 0:
                services.schedule.set_status(schedule_id, day.isoformat(), "done")

        for amount, category, note in EXPENSES:
            services.expense.add(day, amount, expense_cats.get(category), note)
            if day <= period_end:
                expected_expense += int(round(float(amount) * 100))

        services.diary.save(
            day,
            f"{day.month} 月 {day.day} 日的记录",
            "今天按计划完成了学习任务，晚上运动了一会儿。关键词：节奏。",
            MOODS[offset],
        )
        for habit_id in habit_ids:
            if (habit_id + offset) % 3 != 0:
                services.habit.toggle(habit_id, day)

    # 本周统计（周一到今天，避免把未来日期算进去）
    stats = services.stats.build(start, period_end, "本周")
    insights = services.stats.insights(start, period_end, "本周", "上周")
    plan = services.schedule.plan_actual_summary(start, period_end)
    habits = services.habit.summaries(period_end)
    habit_days = sum(1 for h in habits if h.done_today)
    diary_count = len(services.diary_repo.dates_with_content(start, period_end))

    print("\n=== 一周场景结果 ===")
    print(f"周期：{start} – {period_end}（{period_end.day - start.day + 1} 天）")
    print(f"时间合计：{stats.time_minutes} 分钟（{format_hours(stats.time_minutes)}）")
    print(f"花销合计：{format_money(stats.expense_fen)}")
    print(f"计划 / 实际：{plan.planned_minutes} / {plan.actual_minutes} 分钟，达成率 {plan.ratio:.0f}%")
    print(f"日程完成：{stats.schedule_done}/{stats.schedule_total}")
    print(f"习惯今日完成：{habit_days}/{len(habits)}")
    print(f"日记：{diary_count} 篇")
    print("回顾结论：")
    for line in insights:
        print(f"  - {line}")

    failures += not check("时间合计", expected_time, stats.time_minutes)
    failures += not check("花销合计（分）", expected_expense, stats.expense_fen)
    failures += not check(
        "计划时长",
        sum(
            int((datetime.combine(date.min, time.fromisoformat(e)) - datetime.combine(date.min, time.fromisoformat(s))).total_seconds() // 60)
            for _, s, e, _d, _m in PLAN
        )
        * (period_end.day - start.day + 1),
        plan.planned_minutes,
    )
    failures += not check(
        "实际时长",
        sum(m for *_rest, m in PLAN) * (period_end.day - start.day + 1),
        plan.actual_minutes,
    )
    failures += not check("日记篇数", (period_end - start).days + 1, diary_count)
    failures += not any("累计记录" in line for line in insights)

    services.close()
    shutil.rmtree(TEMP_DIR, ignore_errors=True)
    print("\n结果：" + ("全部一致" if failures == 0 else f"{failures} 项不一致"))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
