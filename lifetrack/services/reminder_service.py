"""日程提醒：计算「现在该提醒哪一条」，并保证同一次日程只提醒一次。

重要边界（界面与文档都必须如实说明）：
- 提醒只在 LifeTrack 进程运行时触发：窗口可见或驻留系统托盘都算运行中；
- 完全退出程序（右键托盘 → 退出 / 任务管理器结束进程）后不会提醒；
- Windows 关机或休眠期间不会触发，唤醒后会跳过已经过期的提醒（最多补发 2 小时内开始的日程）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ..models import Occurrence
from ..repo.reminders import ReminderRepo
from .preferences import PreferencesService
from .schedule_service import ScheduleService

# 超过开始时间这么久之后就不再补发提醒，避免一开机弹出十几个过期通知
LATE_TOLERANCE_MINUTES = 120


@dataclass
class Reminder:
    occurrence: Occurrence
    remind_at: datetime
    lead_minutes: int

    @property
    def schedule(self):
        return self.occurrence.schedule

    @property
    def start_at(self) -> datetime:
        schedule = self.occurrence.schedule
        return datetime.strptime(
            f"{self.occurrence.date} {schedule.start_time}", "%Y-%m-%d %H:%M"
        )

    @property
    def minutes_until_start(self) -> int:
        return int(round((self.start_at - datetime.now()).total_seconds() / 60))


class ReminderService:
    def __init__(
        self,
        schedules: ScheduleService,
        repo: ReminderRepo,
        preferences: PreferencesService,
    ) -> None:
        self.schedules = schedules
        self.repo = repo
        self.preferences = preferences

    @property
    def enabled(self) -> bool:
        return self.preferences.reminders_enabled

    @property
    def lead_minutes(self) -> int:
        return self.preferences.reminder_lead_minutes

    def candidates(self, now: datetime | None = None) -> list[Occurrence]:
        """今天和明天里、带具体开始时间且未取消的日程。"""
        now = now or datetime.now()
        today = now.date()
        occurrences = self.schedules.range_occurrences(today, today + timedelta(days=1))
        return [
            occ
            for occ in occurrences
            if occ.status == "pending" and occ.schedule.start_time
        ]

    def due(self, now: datetime | None = None) -> list[Reminder]:
        """返回此刻应当提醒、且尚未提醒过的日程（按开始时间排序）。"""
        if not self.enabled:
            return []
        now = now or datetime.now()
        lead = self.lead_minutes
        result: list[Reminder] = []
        for occurrence in self.candidates(now):
            schedule = occurrence.schedule
            try:
                start_at = datetime.strptime(
                    f"{occurrence.date} {schedule.start_time}", "%Y-%m-%d %H:%M"
                )
            except ValueError:
                continue
            remind_at = start_at - timedelta(minutes=lead)
            if now < remind_at:
                continue
            if now > start_at + timedelta(minutes=LATE_TOLERANCE_MINUTES):
                continue
            if self.repo.already_fired(schedule.id, occurrence.date, lead):
                continue
            result.append(Reminder(occurrence=occurrence, remind_at=remind_at, lead_minutes=lead))
        result.sort(key=lambda item: item.start_at)
        return result

    def mark_fired(self, reminder: Reminder) -> None:
        self.repo.mark_fired(
            reminder.schedule.id, reminder.occurrence.date, reminder.lead_minutes
        )

    def preview_for_day(self, day: date) -> list[tuple[str, str]]:
        """给日程详情用的提醒预览：[(日程标题, 'HH:MM 提醒')]。"""
        lead = self.lead_minutes
        rows: list[tuple[str, str]] = []
        for occurrence in self.schedules.day_occurrences(day):
            if occurrence.status != "pending" or not occurrence.schedule.start_time:
                continue
            start_at = datetime.strptime(
                f"{occurrence.date} {occurrence.schedule.start_time}", "%Y-%m-%d %H:%M"
            )
            remind_at = start_at - timedelta(minutes=lead)
            text = remind_at.strftime("%H:%M") if remind_at.date() == day else "前一天 " + remind_at.strftime("%H:%M")
            rows.append((occurrence.schedule.title, text))
        return rows
