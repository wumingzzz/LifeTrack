"""业务服务装配：界面层只依赖这里。"""
from __future__ import annotations

from dataclasses import dataclass

from ..db import Database
from ..repo.categories import CategoryRepo
from ..repo.diary import DiaryRepo
from ..repo.expenses import BudgetRepo, ExpenseRepo
from ..repo.habits import HabitRepo
from ..repo.memories import MemoryRepo
from ..repo.reminders import ReminderRepo
from ..repo.schedules import ScheduleRepo
from ..repo.search import SearchRepo
from ..repo.settings import SettingsRepo
from ..repo.templates import TemplateRepo
from ..repo.time_entries import TimeEntryRepo
from ..repo.trash import TrashRepo
from .backup_service import BackupService
from .autostart import AutostartService
from .bill_import_service import BillImportService
from .diary_service import DiaryService
from .expense_service import ExpenseService
from .habit_service import HabitService
from .memory_service import MemoryService
from .preferences import PreferencesService
from .reminder_service import ReminderService
from .schedule_service import ScheduleService
from .search_service import SearchService
from .stats_service import StatsService
from .template_service import TemplateService
from .time_service import TimeService
from .trash_service import TrashService


@dataclass
class Services:
    db: Database
    settings_repo: SettingsRepo
    categories: CategoryRepo
    time_repo: TimeEntryRepo
    expense_repo: ExpenseRepo
    budget_repo: BudgetRepo
    schedule_repo: ScheduleRepo
    diary_repo: DiaryRepo
    memory_repo: MemoryRepo
    habit_repo: HabitRepo
    template_repo: TemplateRepo
    trash_repo: TrashRepo
    reminder_repo: ReminderRepo
    search_repo: SearchRepo
    time: TimeService
    expense: ExpenseService
    schedule: ScheduleService
    habit: HabitService
    diary: DiaryService
    memory: MemoryService
    stats: StatsService
    backup: BackupService
    preferences: PreferencesService
    templates: TemplateService
    trash: TrashService
    reminders: ReminderService
    search: SearchService
    autostart: AutostartService
    bill_import: BillImportService

    @classmethod
    def create(cls, db_path=None) -> "Services":
        db = Database(db_path).connect()
        settings_repo = SettingsRepo(db)
        categories = CategoryRepo(db)
        time_repo = TimeEntryRepo(db)
        expense_repo = ExpenseRepo(db)
        budget_repo = BudgetRepo(db)
        schedule_repo = ScheduleRepo(db)
        diary_repo = DiaryRepo(db)
        memory_repo = MemoryRepo(db)
        habit_repo = HabitRepo(db)
        template_repo = TemplateRepo(db)
        trash_repo = TrashRepo(db)
        reminder_repo = ReminderRepo(db)
        search_repo = SearchRepo(db)
        preferences = PreferencesService(settings_repo)

        time_service = TimeService(time_repo, categories)
        expense_service = ExpenseService(expense_repo, budget_repo, categories)
        schedule_service = ScheduleService(
            schedule_repo, categories, diary_repo, habit_repo, time_repo
        )
        habit_service = HabitService(habit_repo)
        diary_service = DiaryService(diary_repo)
        memory_service = MemoryService(memory_repo)
        stats_service = StatsService(
            time_service, schedule_service, habit_service, expense_repo, habit_repo, diary_repo
        )
        backup_service = BackupService(db, time_repo, expense_repo)
        trash_service = TrashService(trash_repo)
        template_service = TemplateService(template_repo, categories)
        reminder_service = ReminderService(schedule_service, reminder_repo, preferences)
        search_service = SearchService(search_repo)
        autostart_service = AutostartService()
        bill_import_service = BillImportService(db, expense_repo)

        # 删除统一进回收站（测试里也走同一条路径）
        for service in (time_service, expense_service, schedule_service, habit_service,
                        diary_service, template_service):
            service.trash = trash_service

        return cls(
            db=db,
            settings_repo=settings_repo,
            categories=categories,
            time_repo=time_repo,
            expense_repo=expense_repo,
            budget_repo=budget_repo,
            schedule_repo=schedule_repo,
            diary_repo=diary_repo,
            memory_repo=memory_repo,
            habit_repo=habit_repo,
            template_repo=template_repo,
            trash_repo=trash_repo,
            reminder_repo=reminder_repo,
            search_repo=search_repo,
            time=time_service,
            expense=expense_service,
            schedule=schedule_service,
            habit=habit_service,
            diary=diary_service,
            memory=memory_service,
            stats=stats_service,
            backup=backup_service,
            preferences=preferences,
            templates=template_service,
            trash=trash_service,
            reminders=reminder_service,
            search=search_service,
            autostart=autostart_service,
            bill_import=bill_import_service,
        )

    def close(self) -> None:
        self.db.close()
