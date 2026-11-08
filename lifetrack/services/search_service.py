"""全局搜索业务层：把仓储层的行转换成可直接展示的命中项。"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..repo.search import SearchRepo
from ..utils import format_money, format_minutes, human_date_short, pd, relative_day_label

KIND_LABELS = {
    "time": "时间记录",
    "expense": "花销",
    "schedule": "日程",
    "diary": "日记",
    "habit": "习惯",
}


@dataclass
class SearchHit:
    kind: str
    title: str
    subtitle: str
    day: str = ""
    ref_id: int = 0
    # 花销跳转时用关键词过滤表格；其他类型不使用
    keyword: str = ""


@dataclass
class SearchGroup:
    kind: str
    label: str
    hits: list[SearchHit] = field(default_factory=list)


def _excerpt(text: str, keyword: str, width: int = 46) -> str:
    """截取命中位置附近的片段，压缩换行与连续空白。"""
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    lowered, needle = clean.lower(), keyword.lower()
    index = lowered.find(needle) if needle else -1
    if index < 0:
        return clean[:width] + ("…" if len(clean) > width else "")
    start = max(0, index - width // 3)
    end = min(len(clean), start + width)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(clean) else ""
    return f"{prefix}{clean[start:end]}{suffix}"


def _day_label(day_text: str, compact: bool = False) -> str:
    try:
        day = pd(day_text)
    except (TypeError, ValueError):
        return day_text or ""
    relative = relative_day_label(day)
    if relative and not compact:
        return f"{relative} · {human_date_short(day)}"
    return human_date_short(day)


class SearchService:
    def __init__(self, repo: SearchRepo) -> None:
        self.repo = repo

    def search(self, keyword: str, per_group: int = 6) -> list[SearchGroup]:
        keyword = (keyword or "").strip()
        if not keyword:
            return []
        groups = [
            self._time_group(keyword, per_group),
            self._expense_group(keyword, per_group),
            self._schedule_group(keyword, per_group),
            self._diary_group(keyword, per_group),
            self._habit_group(keyword, per_group),
        ]
        return [group for group in groups if group.hits]

    def count(self, keyword: str) -> int:
        return sum(len(group.hits) for group in self.search(keyword))

    # ------------------------------------------------------------ 分组
    def _time_group(self, keyword: str, limit: int) -> SearchGroup:
        hits = []
        for row in self.repo.time_entries(keyword, limit):
            start, end = str(row["start_at"]), str(row["end_at"])
            minutes = 0
            try:
                from datetime import datetime

                minutes = int(
                    (datetime.strptime(end, "%Y-%m-%d %H:%M")
                     - datetime.strptime(start, "%Y-%m-%d %H:%M")).total_seconds() // 60
                )
            except ValueError:
                pass
            parts = [_day_label(row["date"]), f"{start[11:]}–{end[11:]}"]
            if row["category_name"]:
                parts.append(str(row["category_name"]))
            parts.append(format_minutes(minutes))
            note = _excerpt(row["note"], keyword)
            if note:
                parts.append(note)
            hits.append(
                SearchHit(
                    kind="time",
                    title=str(row["title"]),
                    subtitle=" · ".join(parts),
                    day=str(row["date"]),
                    ref_id=int(row["id"]),
                )
            )
        return SearchGroup("time", KIND_LABELS["time"], hits)

    def _expense_group(self, keyword: str, limit: int) -> SearchGroup:
        hits = []
        for row in self.repo.expenses(keyword, limit):
            category = str(row["category_name"] or "未分类")
            title = str(row["note"] or category)
            subtitle = " · ".join(
                part for part in (_day_label(row["date"]), format_money(int(row["amount_fen"])), category) if part
            )
            hits.append(
                SearchHit(
                    kind="expense",
                    title=title,
                    subtitle=subtitle,
                    day=str(row["date"]),
                    ref_id=int(row["id"]),
                    keyword=keyword,
                )
            )
        return SearchGroup("expense", KIND_LABELS["expense"], hits)

    def _schedule_group(self, keyword: str, limit: int) -> SearchGroup:
        hits = []
        for row in self.repo.schedules(keyword, limit):
            start, end = row["start_time"], row["end_time"]
            if start and end:
                clock = f"{start}–{end}"
            elif start:
                clock = f"{start} 开始"
            else:
                clock = "全天"
            status = {"pending": "待完成", "done": "已完成", "cancelled": "已取消"}.get(
                str(row["status"]), "待完成"
            )
            parts = [_day_label(row["date"]), clock, status]
            note = _excerpt(row["note"], keyword)
            if note:
                parts.append(note)
            title = str(row["title"])
            if row["recurrence"] and row["recurrence"] != "none":
                title += " · 重复"
            hits.append(
                SearchHit(
                    kind="schedule",
                    title=title,
                    subtitle=" · ".join(parts),
                    day=str(row["date"]),
                    ref_id=int(row["id"]),
                )
            )
        return SearchGroup("schedule", KIND_LABELS["schedule"], hits)

    def _diary_group(self, keyword: str, limit: int) -> SearchGroup:
        hits = []
        for row in self.repo.diaries(keyword, limit):
            title = str(row["title"] or "").strip() or _day_label(row["date"], compact=True)
            excerpt = _excerpt(row["content"], keyword)
            parts = [_day_label(row["date"])]
            if row["mood"]:
                parts.append(str(row["mood"]))
            if excerpt:
                parts.append(excerpt)
            hits.append(
                SearchHit(
                    kind="diary",
                    title=title,
                    subtitle=" · ".join(parts),
                    day=str(row["date"]),
                    ref_id=int(row["id"]),
                )
            )
        return SearchGroup("diary", KIND_LABELS["diary"], hits)

    def _habit_group(self, keyword: str, limit: int) -> SearchGroup:
        hits = []
        for row in self.repo.habits(keyword, limit):
            note = _excerpt(row["note"], keyword)
            subtitle = note or ("进行中" if row["is_active"] else "已停用")
            if not row["is_active"]:
                subtitle = f"已停用 · {subtitle}" if note else "已停用"
            hits.append(
                SearchHit(
                    kind="habit",
                    title=f"{row['icon']} {row['name']}",
                    subtitle=subtitle,
                    ref_id=int(row["id"]),
                )
            )
        return SearchGroup("habit", KIND_LABELS["habit"], hits)
