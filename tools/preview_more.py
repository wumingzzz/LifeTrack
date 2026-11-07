"""补充预览：滚动到底部、周/日视图、各类弹窗。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEMO_DIR = ROOT / "demo_data"
os.environ.setdefault("LIFETRACK_DATA_DIR", str(DEMO_DIR))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from lifetrack.services import Services  # noqa: E402
from lifetrack.ui import theme  # noqa: E402

OUT = ROOT / "screenshots"


def snap(widget, name: str) -> None:
    widget.setAttribute(Qt.WA_DontShowOnScreen, True)
    widget.show()
    QApplication.processEvents()
    widget.grab().save(str(OUT / name))
    print(f"saved {name}")


def main() -> None:
    services = Services.create(DEMO_DIR / "lifetrack.db")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())

    from lifetrack.ui.main_window import MainWindow

    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    QApplication.processEvents()

    for key in ("time", "expense", "habit", "stats", "settings"):
        window.navigate(key)
        page = window.pages[key]
        bar = page.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        QApplication.processEvents()
        snap(window, f"{key}_bottom.png")

    # 日历周 / 日视图
    window.navigate("calendar")
    calendar = window.pages["calendar"]
    calendar.view_mode = "week"
    calendar.refresh()
    QApplication.processEvents()
    snap(window, "calendar_week.png")
    calendar.view_mode = "day"
    calendar.refresh()
    QApplication.processEvents()
    snap(window, "calendar_day.png")

    from lifetrack.ui.dialogs.expense_dialog import ExpenseDialog
    from lifetrack.ui.dialogs.habit_dialog import HabitDialog
    from lifetrack.ui.dialogs.schedule_dialog import ScheduleDialog
    from lifetrack.ui.dialogs.settings_dialogs import BudgetDialog, CategoryDialog
    from lifetrack.ui.dialogs.time_dialog import TimeEntryDialog
    from lifetrack.ui.components import ConfirmDialog

    from datetime import date

    dialogs = [
        ("dialog_time.png", TimeEntryDialog(services, None, initial_date=date.today())),
        ("dialog_expense.png", ExpenseDialog(services, None, initial_date=date.today())),
        ("dialog_schedule.png", ScheduleDialog(services, None, initial_date=date.today())),
        ("dialog_habit.png", HabitDialog(services, None)),
        ("dialog_category.png", CategoryDialog(services, "time", None)),
        ("dialog_budget.png", BudgetDialog(services, date.today().year, date.today().month, None)),
        (
            "dialog_confirm.png",
            ConfirmDialog("删除这条记录？", "此操作不可撤销，记录将被永久删除。", "删除"),
        ),
    ]
    for name, dialog in dialogs:
        dialog.show()
        QApplication.processEvents()
        dialog.grab().save(str(OUT / name))
        print(f"saved {name}")

    services.close()


if __name__ == "__main__":
    main()
