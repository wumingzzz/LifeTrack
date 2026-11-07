"""业务服务装配：界面层只依赖这里。"""
from __future__ import annotations

from dataclasses import dataclass

from ..db import Database
from ..repo.categories import CategoryRepo
from ..repo.diary import DiaryRepo
from ..repo.expenses import BudgetRepo, ExpenseRepo
from ..repo.habits import HabitRepo
from ..repo.schedules import ScheduleRepo
from ..repo.time_entries import TimeEntryRepo
from .backup_service import BackupService
from .diary_service import DiaryService
from .expense_service import ExpenseService
from .habit_service import HabitService
from .schedule_service import ScheduleService
from .stats_service import StatsService
from .time_service import TimeService


@dataclass
class Services:
    db: Database
    categories: CategoryRepo
    time_repo: TimeEntryRepo
    expense_repo: ExpenseRepo
    budget_repo: BudgetRepo
    schedule_repo: ScheduleRepo
    diary_repo: DiaryRepo
    habit_repo: HabitRepo
    time: TimeService
    expense: ExpenseService
    schedule: ScheduleService
    habit: HabitService
    diary: DiaryService
    stats: StatsService
    backup: BackupService

    @classmethod
    def create(cls, db_path=None) -> "Services":
        db = Database(db_path).connect()
        categories = CategoryRepo(db)
        time_repo = TimeEntryRepo(db)
        expense_repo = ExpenseRepo(db)
        budget_repo = BudgetRepo(db)
        schedule_repo = ScheduleRepo(db)
        diary_repo = DiaryRepo(db)
        habit_repo = HabitRepo(db)

        time_service = TimeService(time_repo, categories)
        expense_service = ExpenseService(expense_repo, budget_repo, categories)
        schedule_service = ScheduleService(schedule_repo, categories, diary_repo, habit_repo)
        habit_service = HabitService(habit_repo)
        diary_service = DiaryService(diary_repo)
        stats_service = StatsService(
            time_service, schedule_service, habit_service, expense_repo, habit_repo, diary_repo
        )
        backup_service = BackupService(db, time_repo, expense_repo)
        return cls(
            db=db,
            categories=categories,
            time_repo=time_repo,
            expense_repo=expense_repo,
            budget_repo=budget_repo,
            schedule_repo=schedule_repo,
            diary_repo=diary_repo,
            habit_repo=habit_repo,
            time=time_service,
            expense=expense_service,
            schedule=schedule_service,
            habit=habit_service,
            diary=diary_service,
            stats=stats_service,
            backup=backup_service,
        )

    def close(self) -> None:
        self.db.close()
