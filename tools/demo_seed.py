"""生成一套演示数据，仅用于界面预览与手工体验（不会写入真实数据目录）。

用法：
    python tools/demo_seed.py [数据目录]
"""
from __future__ import annotations

import os
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if len(sys.argv) > 1:
    os.environ["LIFETRACK_DATA_DIR"] = str(Path(sys.argv[1]).resolve())

from lifetrack.services import Services  # noqa: E402


def seed(services: Services) -> None:
    today = date.today()
    time_cats = {c.name: c.id for c in services.categories.list("time")}
    expense_cats = {c.name: c.id for c in services.categories.list("expense")}

    def add_time(day: date, start: str, end: str, title: str, category: str):
        start_dt = datetime.combine(day, time.fromisoformat(start))
        end_dt = datetime.combine(day, time.fromisoformat(end))
        if end_dt <= start_dt:
            end_dt += timedelta(days=1)
        try:
            services.time.save_entry(start_dt, end_dt, title, time_cats.get(category))
        except Exception:
            pass

    def add_expense(day: date, amount: str, category: str, note: str = ""):
        try:
            services.expense.add(day, amount, expense_cats.get(category), note)
        except Exception:
            pass

    # 今天：一条「计划 09:00–11:00 / 实际 09:20–10:50」的联动示例
    plan_id = services.schedule.save(today, "论文写作", "09:00", "11:00", time_cats.get("学习"))
    services.time.save_entry(
        datetime.combine(today, time.fromisoformat("09:20")),
        datetime.combine(today, time.fromisoformat("10:50")),
        "论文写作",
        time_cats.get("学习"),
        schedule_id=plan_id,
        occurrence_date=today.isoformat(),
    )
    services.schedule.set_status(plan_id, today.isoformat(), "done")
    add_time(today, "14:00", "16:20", "实验数据分析", "科研")
    add_time(today, "19:30", "20:20", "慢跑 5 公里", "运动")
    add_expense(today, "28.50", "餐饮", "午餐 · 食堂")
    add_expense(today, "4", "交通", "地铁")
    add_expense(today, "32", "生活用品", "洗发水")

    # 常用活动模板
    for name, title, category, note in (
        ("写论文", "论文写作", "科研", "上午专注写作"),
        ("英语阅读", "英语阅读", "学习", "精读一篇外刊"),
        ("慢跑", "慢跑 5 公里", "运动", ""),
    ):
        try:
            services.templates.create(name, title, time_cats.get(category), note)
        except Exception:
            pass

    # 过去两周
    pattern = [
        ("09:20", "11:20", "论文写作", "科研"),
        ("13:40", "15:10", "课程学习", "学习"),
        ("19:00", "20:00", "健身", "运动"),
    ]
    rng = random.Random(7)
    for offset in range(1, 15):
        day = today - timedelta(days=offset)
        for start, end, title, category in pattern:
            if rng.random() < 0.75:
                add_time(day, start, end, title, category)
        add_expense(day, f"{rng.choice([18, 22, 25.5, 31, 45]):.2f}", "餐饮", "午餐")
        if rng.random() < 0.6:
            add_expense(day, f"{rng.choice([4, 6, 12, 18]):.2f}", "交通", "")
        if rng.random() < 0.25:
            add_expense(day, f"{rng.choice([68, 128, 259]):.2f}", "购物", "网购")

    # 日程
    services.schedule.save(today, "组会汇报", "14:00", "16:00", time_cats.get("科研"), "准备 8 页 PPT")
    services.schedule.save(today, "阅读《深度工作》", "20:30", "21:30", time_cats.get("学习"), "")
    target = date(today.year, 11, 10) if today.year == 2026 else today + timedelta(days=3)
    services.schedule.save(target, "项目评审", "14:00", "16:00", time_cats.get("科研"), "线上会议")
    services.schedule.save(today + timedelta(days=1), "体检", None, None, None, "早上空腹")
    services.schedule.save(
        today - timedelta(days=7),
        "每周复盘",
        "21:00",
        "21:40",
        time_cats.get("生活"),
        "回顾一周",
        recurrence="weekly",
        recurrence_end=today + timedelta(days=30),
    )
    occurrences = services.schedule.day_occurrences(today)
    if occurrences:
        services.schedule.set_status(occurrences[0].schedule.id, occurrences[0].date, "done")

    # 习惯
    habit_data = [
        ("阅读 30 分钟", "📚", "#4B7BF0", 0.85),
        ("运动", "🏃", "#56C596", 0.65),
        ("23 点前睡觉", "💤", "#7C5CFC", 0.55),
    ]
    for index, (name, icon, color, probability) in enumerate(habit_data):
        habit_id = services.habit.create(name, icon, color, "")
        services.db.execute(
            "UPDATE habits SET created_at = ? WHERE id = ?",
            (str(today - timedelta(days=120)), habit_id),
        )
        # 回填满一整块热力图（14 周 = 98 天），演示"一天一格"的连续性
        for offset in range(0, 98):
            day = today - timedelta(days=offset)
            if rng.random() < probability:
                services.habit_repo.set_done(habit_id, day, True)
        if index == 0:
            for offset in (0, 1, 2, 3, 4):
                services.habit_repo.set_done(habit_id, today - timedelta(days=offset), True)

    # 日记
    samples = [
        (today, "重新找到节奏", "今天把论文的引言重写了一遍，思路清楚了很多。晚上跑步时听了一期播客，讲的是如何保持长期专注。", "happy"),
        (today - timedelta(days=1), "普通的一天", "上午上课，下午处理数据，晚上和朋友吃了饭。没有什么特别的事，但心里很踏实。", "calm"),
        (today - timedelta(days=3), "有点累", "连续几天熬夜，效率明显下降。决定今晚十一点前睡。", "tired"),
        (today - timedelta(days=6), "周末复盘", "这周记录了 18 个小时的科研时间，比上周多一些。接下来要把实验部分推进。", "great"),
    ]
    for day, title, content, mood in samples:
        services.diary.save(day, title, content, mood)

    # 本月预算
    services.expense.set_budget(today.year, today.month, "3000")


def main() -> None:
    if len(sys.argv) > 1:
        data_dir = Path(sys.argv[1]).resolve()
    else:
        data_dir = (ROOT / "demo_data").resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["LIFETRACK_DATA_DIR"] = str(data_dir)
    services = Services.create(data_dir / "lifetrack.db")
    if services.db.scalar("SELECT COUNT(*) FROM expenses", default=0) == 0:
        seed(services)
        print(f"演示数据已生成：{data_dir}")
    else:
        print(f"目录已有数据，跳过：{data_dir}")
    services.close()


if __name__ == "__main__":
    main()
