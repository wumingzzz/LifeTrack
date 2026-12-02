"""界面级验收：在真实 Qt 窗口中操作各模块，输出可核对的测试结果。

运行：
    python tools/ui_acceptance.py
窗口使用 WA_DontShowOnScreen，不会打断桌面操作。
"""
from __future__ import annotations

import base64
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TEMP_DIR = Path(tempfile.mkdtemp(prefix="lifetrack_accept_"))
os.environ["LIFETRACK_DATA_DIR"] = str(TEMP_DIR)
os.environ["LIFETRACK_NO_TRAY"] = "1"

from PyQt5.QtCore import QDate, QEvent, QPoint, QPointF, QTime, Qt  # noqa: E402
from PyQt5.QtGui import QKeyEvent, QMouseEvent  # noqa: E402
from PyQt5.QtWidgets import QApplication, QPushButton  # noqa: E402

from lifetrack import config  # noqa: E402
from lifetrack.services import Services  # noqa: E402
from lifetrack.services.bill_import import parse_bill_text  # noqa: E402
from lifetrack.services.bill_import_service import BillImportService  # noqa: E402
from lifetrack.services.preferences import CLOSE_TRAY  # noqa: E402
from lifetrack.ui import components, theme  # noqa: E402
from lifetrack.ui.dialogs.bill_import_dialog import BillImportDialog  # noqa: E402
from lifetrack.ui.components import ClickableCard, KeyboardFocus, StatCard  # noqa: E402
from lifetrack.ui.dialogs.expense_dialog import ExpenseDialog  # noqa: E402
from lifetrack.ui.dialogs.habit_dialog import HabitDialog  # noqa: E402
from lifetrack.ui.dialogs.quick_add import QuickAddDialog  # noqa: E402
from lifetrack.ui.dialogs.schedule_dialog import ScheduleDialog  # noqa: E402
from lifetrack.ui.dialogs.settings_dialogs import BudgetDialog  # noqa: E402
from lifetrack.ui.dialogs.time_dialog import TimeEntryDialog  # noqa: E402
from lifetrack.ui.time_range import clock_text  # noqa: E402
from lifetrack.utils import format_hours, format_money  # noqa: E402

RESULTS: list[tuple[str, str, str, bool]] = []


def check(name: str, expected: str, actual: str, ok: bool) -> None:
    RESULTS.append((name, expected, actual, ok))
    print(("PASS " if ok else "FAIL ") + name + " | " + actual)


def category_id(services: Services, name: str, kind: str) -> int:
    for category in services.categories.list(kind):
        if category.name == name:
            return category.id
    raise AssertionError(f"缺少分类 {name}")


def set_date_edit(widget, value: date) -> None:
    widget.setDate(QDate(value.year, value.month, value.day))


def ensure_confirm_true() -> None:
    components.ConfirmDialog.ask = staticmethod(lambda *args, **kwargs: True)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())
    focus_guard = KeyboardFocus(app)  # 与 app.main() 的真实启动路径一致
    services = Services.create()

    from lifetrack.ui.main_window import MainWindow

    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    app.processEvents()

    # ---------------- 启动与导航
    check(
        "软件启动",
        "主窗口打开并进入今日概览",
        f"页面数={len(window.pages)}，当前={window.current_key}",
        len(window.pages) == 9 and window.current_key == "dashboard",
    )
    nav_ok = True
    for key in ("time", "expense", "calendar", "diary", "memory", "habit", "stats", "settings", "dashboard"):
        window.navigate(key)
        app.processEvents()
        if window.stack.currentWidget() is not window.pages[key]:
            nav_ok = False
    check("模块切换", "9 个页面均可切换", "全部切换成功" if nav_ok else "存在切换失败", nav_ok)

    # ---------------- 时间记录
    day = date(2026, 11, 10)
    dialog = TimeEntryDialog(services, window, initial_date=day)
    set_date_edit(dialog.date_edit, day)
    dialog.start_edit.setTime(QTime(9, 0))
    dialog.end_edit.setTime(QTime(11, 0))
    dialog.title_edit.setText("验收学习")
    dialog.category_combo.setCurrentIndex(dialog.category_combo.findData(category_id(services, "学习", "time")))
    dialog.perform_save()
    dialog2 = TimeEntryDialog(services, window, initial_date=day)
    set_date_edit(dialog2.date_edit, day)
    dialog2.start_edit.setTime(QTime(14, 0))
    dialog2.end_edit.setTime(QTime(15, 30))
    dialog2.title_edit.setText("验收科研")
    dialog2.category_combo.setCurrentIndex(dialog2.category_combo.findData(category_id(services, "科研", "time")))
    dialog2.perform_save()
    total = services.time.day_summary(day).total_minutes
    check("时间统计", "09:00-11:00 + 14:00-15:30 = 210 分钟", f"{total} 分钟", total == 210)

    # 跨午夜
    night = date(2026, 11, 7)
    night_dialog = TimeEntryDialog(services, window, initial_date=night)
    set_date_edit(night_dialog.date_edit, night)
    night_dialog.start_edit.setTime(QTime(23, 30))
    night_dialog.end_edit.setTime(QTime(0, 30))
    night_dialog.title_edit.setText("夜间验收")
    night_dialog.perform_save()
    first_day = services.time.day_summary(night).total_minutes
    second_day = services.time.day_summary(night + timedelta(days=1)).total_minutes
    check(
        "跨午夜记录",
        "23:30-00:30 拆分为两天各 30 分钟",
        f"{night} {first_day} 分钟 / 次日 {second_day} 分钟",
        first_day == 30 and second_day == 30,
    )

    # 重叠拦截
    overlap = TimeEntryDialog(services, window, initial_date=day)
    set_date_edit(overlap.date_edit, day)
    overlap.start_edit.setTime(QTime(10, 0))
    overlap.end_edit.setTime(QTime(12, 0))
    overlap.title_edit.setText("重叠活动")
    overlap_ok = False
    try:
        overlap.perform_save()
    except ValueError as exc:
        overlap_ok = "重叠" in str(exc)
    check("时间重叠校验", "拒绝与已有记录重叠的时间段", "已拦截" if overlap_ok else "未拦截", overlap_ok)

    # 编辑与删除
    entries = services.time_repo.list_for_day(day)
    target = next(entry for entry in entries if entry.title == "验收学习")
    edit_dialog = TimeEntryDialog(services, window, entry=target)
    edit_dialog.end_edit.setTime(QTime(12, 0))
    edit_dialog.perform_save()
    edited = next(entry for entry in services.time_repo.list_for_day(day) if entry.id == target.id)
    check("编辑时间记录", "结束时间改为 12:00，时长 180 分钟", f"{edited.minutes} 分钟", edited.minutes == 180)

    ensure_confirm_true()
    time_page = window.pages["time"]
    time_page.current_date = day
    time_page.refresh()
    time_page._delete_entry(edited)
    remaining = len(services.time_repo.list_for_day(day))
    check("删除时间记录", "删除后该日剩余 1 条", f"{remaining} 条", remaining == 1)

    # ---------------- 拖选快速记录
    # 用独立日期，避免影响末尾「重启后数据保留」对 11/10 的 90 分钟统计
    quick_day = date(2026, 11, 9)
    time_page.current_date = quick_day
    time_page.refresh()
    app.processEvents()
    bar = time_page.range_bar
    bar_y = int(bar._track_rect().center().y())

    def bar_x(minute: int) -> int:
        return int(bar._x_of(minute))

    def bar_event(kind, minute: int, button, buttons) -> None:
        # offscreen 平台下 QTest.mouse* 不派发给自绘控件，还会在退出时留下
        # mouse grabber 导致段错误；统一直接送进 Qt 事件管线。
        point = QPointF(bar_x(minute), bar_y)
        QApplication.sendEvent(
            bar, QMouseEvent(kind, point, point, point, button, buttons, Qt.NoModifier)
        )
        app.processEvents()

    def bar_press(minute: int) -> None:
        bar_event(QEvent.MouseButtonPress, minute, Qt.LeftButton, Qt.LeftButton)

    def bar_move(minute: int) -> None:
        bar_event(QEvent.MouseMove, minute, Qt.NoButton, Qt.LeftButton)

    def bar_release(minute: int) -> None:
        bar_event(QEvent.MouseButtonRelease, minute, Qt.LeftButton, Qt.NoButton)

    bar_press(8 * 60)
    bar_move(10 * 60 + 30)
    bar_release(10 * 60 + 30)
    dragged = bar.range()
    check(
        "拖动条框选时间段",
        "08:00 拖到 10:30 → 480–630 分钟，吸附 15 分钟",
        f"{dragged} · {clock_text(dragged[0])}–{clock_text(dragged[1])}",
        dragged == (480, 630),
    )

    bar_press(630)
    bar_move(660)
    bar_release(660)
    check("拖动条拉伸端点", "右端拖到 11:00，起点不动", f"{bar.range()}", bar.range() == (480, 660))

    bar.setFocus()
    app.processEvents()
    QApplication.sendEvent(bar, QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
    check("拖动条键盘微调", "右方向键整体平移 15 分钟", f"{bar.range()}", bar.range() == (495, 675))

    combo = time_page.quick_event
    groups = [combo.itemText(i) for i in range(combo.count())]
    has_group = any(g.startswith("── ") for g in groups)
    has_choice = any(not g.startswith("── ") for g in groups)
    check(
        "事件下拉结构",
        "可编辑、按来源分组、含可选项（今日日程 / 常用活动 / 最近记录）",
        f"{len(groups)} 项 · {' / '.join(groups[:3])}",
        combo.isEditable() and has_group and has_choice,
    )

    choice_index = next(
        (i for i in range(combo.count()) if not combo.itemText(i).startswith("── ")), -1
    )
    combo.setCurrentIndex(choice_index)
    app.processEvents()
    picked_title, picked_data = time_page._selected_event()
    check(
        "选事件带入标题与分类",
        "选一条最近记录后标题、分类自动填好",
        f"标题={picked_title} · 分类={time_page.quick_category.currentText()} · 有数据={picked_data is not None}",
        picked_title == "验收科研"
        and picked_data is not None
        and time_page.quick_category.currentData() == category_id(services, "科研", "time"),
    )

    bar.set_range(6 * 60, 7 * 60)
    time_page.quick_event.setEditText("拖选验收活动")
    app.processEvents()
    before_quick = len(services.time_repo.list_for_day(quick_day))
    time_page.quick_add_btn.click()
    app.processEvents()
    saved = [e for e in services.time_repo.list_for_day(quick_day) if e.title == "拖选验收活动"]
    check(
        "拖选后添加记录",
        "06:00–07:00 落库 1 条，选区顺移到 07:00–08:00 且不误报重叠",
        f"新增 {len(saved)} 条 · 区间 {bar.range()} · 按钮可用={time_page.quick_add_btn.isEnabled()}",
        len(saved) == 1
        and len(services.time_repo.list_for_day(quick_day)) == before_quick + 1
        and saved[0].start_at[11:] == "06:00"
        and saved[0].end_at[11:] == "07:00"
        and bar.range() == (420, 480)
        and time_page.quick_add_btn.isEnabled(),
    )

    bar.set_range(6 * 60, 7 * 60)
    app.processEvents()
    check(
        "拖选冲突预检",
        "与已有记录重叠时标红并禁用添加按钮",
        f"按钮可用={time_page.quick_add_btn.isEnabled()} · {time_page.quick_status.text()[:34]}",
        not time_page.quick_add_btn.isEnabled()
        and bar._conflict
        and "重叠" in time_page.quick_status.text(),
    )

    # 日程事件自动带入计划时间：用不落库的临时项验证 UI 行为
    time_page._range_touched = False
    combo = time_page.quick_event
    combo.blockSignals(True)
    time_page._event_payloads.append(
        {
            "title": "验收计划事件",
            "category_id": None,
            "schedule_id": 10**9,
            "occurrence_date": str(quick_day),
            "start": 13 * 60 + 15,
            "end": 14 * 60 + 45,
        }
    )
    combo.addItem("13:15 – 14:45  验收计划事件", len(time_page._event_payloads) - 1)
    combo.setCurrentIndex(combo.count() - 1)
    combo.blockSignals(False)
    time_page._on_event_changed(combo.currentIndex())
    check(
        "选日程事件带入计划时间",
        "13:15–14:45 自动填入拖动条（用户已拖过则不覆盖）",
        f"{bar.range()} · {clock_text(bar.range()[0])}–{clock_text(bar.range()[1])}",
        bar.range() == (795, 885),
    )

    # 计时器
    # 计时总是落在「现在」。先临时挪开与当前时刻重叠的既有记录——否则那条
    # 1 分钟的计时会被裁剪成 0 而不落库，断言随运行时刻漂移——测完原样还回去。
    now = datetime.now()
    held = [
        entry
        for entry in services.time_repo.list_for_day(now.date())
        if entry.start_dt <= now <= entry.end_dt
    ]
    for entry in held:
        services.time_repo.delete(entry.id)
    time_page.current_date = date.today()
    time_page.timer_title.setText("验收计时")
    time_page._start_timer()
    running = services.time.timer_state().running
    time_page._pause_timer()
    paused = not services.time.timer_state().running
    time_page._resume_timer()
    time_page._stop_timer()
    timer_entries = [e for e in services.time_repo.list_for_day(date.today()) if e.title == "验收计时"]
    check(
        "计时器开始/暂停/继续/结束",
        "状态流转正确并落库一条记录",
        f"运行={running} 暂停={paused} 落库={len(timer_entries)}",
        running and paused and len(timer_entries) == 1,
    )
    # 不把这条 1 分钟计时带进后面的「重启后数据保留」断言，并还原让位的记录。
    for entry in services.time_repo.list_for_day(date.today()):
        if entry.title == "验收计时" and entry.minutes <= 2:
            services.time_repo.delete(entry.id)
    for entry in held:
        services.time_repo.create(
            entry.start_dt,
            entry.end_dt,
            entry.title,
            entry.category_id,
            entry.note,
            entry.schedule_id,
            entry.occurrence_date,
        )

    # ---------------- 花销
    expense_day = date(2026, 11, 5)
    for amount, category, note in (("20", "餐饮", "验收午餐"), ("15.50", "交通", "验收地铁")):
        dlg = ExpenseDialog(services, window, initial_date=expense_day)
        set_date_edit(dlg.date_edit, expense_day)
        dlg.amount_edit.setText(amount)
        dlg.category_combo.setCurrentIndex(dlg.category_combo.findData(category_id(services, category, "expense")))
        dlg.note_edit.setText(note)
        dlg.perform_save()
    expense_total = services.expense.day_summary(expense_day).total_fen
    check("花销统计", "20 + 15.50 = ¥35.50", format_money(expense_total), expense_total == 3550)

    bad = ExpenseDialog(services, window, initial_date=expense_day)
    bad.amount_edit.setText("abc")
    bad_ok = False
    try:
        bad.perform_save()
    except ValueError:
        bad_ok = True
    check("金额校验", "非法金额被拒绝且不崩溃", "已拦截" if bad_ok else "未拦截", bad_ok)

    expense_page = window.pages["expense"]
    expense_page.month_nav.set_month(2026, 11, emit=True)
    app.processEvents()
    check("花销页面统计", "页面合计与服务层一致", expense_page.month_card.value_label.text(), "¥35.50" in expense_page.month_card.value_label.text())

    budget_dialog = BudgetDialog(services, 2026, 11, window)
    budget_dialog.amount_edit.setText("1000")
    budget_dialog.perform_save()
    status = services.expense.budget_status(2026, 11)
    check(
        "预算计算",
        "预算 1000，已花 35.50，剩余 964.50",
        f"剩余 {format_money(status.remaining_fen)}",
        status.remaining_fen == 96450,
    )

    clear_dialog = BudgetDialog(services, 2026, 11, window)
    clear_dialog._clear()
    cleared = services.expense.budget_status(2026, 11)
    check(
        "清除预算",
        "点击清除后预算为空",
        f"budget={cleared.budget_fen}",
        cleared.budget_fen is None,
    )

    # 分类筛选
    expense_page.filter_category.setCurrentIndex(expense_page.filter_category.findData(category_id(services, "餐饮", "expense")))
    expense_page._apply_filter()
    app.processEvents()
    rows = expense_page.table.rowCount()
    check("按类别查询", "餐饮筛选后 1 条记录", f"{rows} 条", rows == 1)

    # 删除一笔
    ensure_confirm_true()
    expense_page.filter_category.setCurrentIndex(0)
    expense_page._apply_filter()
    expense_page.table.selectRow(0)
    expense_page._delete_selected()
    left = len(services.expense_repo.list_range(date(2026, 11, 1), date(2026, 11, 30)))
    check("删除花销", "删除后剩余 1 笔", f"{left} 笔", left == 1)

    # ---------------- 账单导入
    wechat_header = "交易时间,交易类型,交易对方,商品,收/支,金额(元),支付方式,当前状态,交易单号,商户单号,备注"
    bill_text = "\n".join(
        [
            *[f"说明行 {i}" for i in range(16)],
            wechat_header,
            "2026-11-15 12:00:00,商户消费,星巴克,拿铁,支出,¥42.00,零钱,支付成功,acc-wx-001,mch,",
            "2026-11-16 12:00:00,转账,张三,转账,收入,¥100.00,零钱,支付成功,acc-wx-002,mch,",
            "2026-11-17 12:00:00,商户消费,滴滴出行,快车,支出,¥23.50,零钱,支付成功,acc-wx-003,mch,",
        ]
    )
    parsed = parse_bill_text(bill_text, "验收微信账单.csv")
    check(
        "账单解析",
        "跳过说明行与收入，保留 2 笔支出",
        f"{len(parsed.rows)} 笔 / 跳过 {sum(parsed.skipped.values())}",
        len(parsed.rows) == 2 and parsed.skipped.get("收入") == 1,
    )
    import_dialog = BillImportDialog([parsed], services.bill_import, window)
    check(
        "账单导入预览",
        "预览表有 2 行且默认全选",
        f"{import_dialog.table.rowCount()} 行",
        import_dialog.table.rowCount() == 2 and all(
            import_dialog.table.item(i, 0).checkState() == Qt.Checked
            for i in range(import_dialog.table.rowCount())
        ),
    )
    import_outcome = services.bill_import.import_rows(import_dialog.selected_items())
    check(
        "账单批量入库",
        "导入 2 笔，分类自动映射",
        f"导入 {import_outcome.imported} 笔 / {import_outcome.total_fen} 分",
        import_outcome.imported == 2 and import_outcome.total_fen == 6550,
    )
    repeat = services.bill_import.import_rows(import_dialog.selected_items())
    check(
        "账单重复导入去重",
        "同文件再导入不再新增",
        f"新增 {repeat.imported} / 跳过 {repeat.skipped}",
        repeat.imported == 0 and repeat.skipped == 2,
    )
    import_btn = [
        b for b in expense_page.header.findChildren(QPushButton) if b.text() == "导入账单"
    ]
    check("账单导入入口", "花销页有导入按钮", f"{len(import_btn)} 个", len(import_btn) == 1)

    # ---------------- 日程
    schedule_day = date(2026, 11, 10)
    sched = ScheduleDialog(services, window, initial_date=schedule_day)
    set_date_edit(sched.date_edit, schedule_day)
    sched.title_edit.setText("验收组会")
    sched.start_edit.setTime(QTime(14, 0))
    sched.end_edit.setTime(QTime(16, 0))
    sched.perform_save()
    occurrences = services.schedule.day_occurrences(schedule_day)
    check(
        "创建日程",
        "11 月 10 日 14:00-16:00 出现 1 次",
        f"{len(occurrences)} 次 · {occurrences[0].schedule.time_text if occurrences else '无'}",
        len(occurrences) == 1 and occurrences[0].schedule.time_text == "14:00 – 16:00",
    )

    occ = occurrences[0]
    edit_sched = ScheduleDialog(services, window, schedule=occ.schedule)
    edit_sched.start_edit.setTime(QTime(15, 0))
    edit_sched.end_edit.setTime(QTime(17, 0))
    edit_sched.perform_save()
    updated = services.schedule.day_occurrences(schedule_day)[0]
    check("修改日程", "时间改为 15:00-17:00", updated.schedule.time_text, updated.schedule.time_text == "15:00 – 17:00")

    calendar_page = window.pages["calendar"]
    calendar_page.selected = schedule_day
    calendar_page.year, calendar_page.month = schedule_day.year, schedule_day.month
    calendar_page.refresh()
    calendar_page._toggle_occurrence(updated)
    done_occ = services.schedule.day_occurrences(schedule_day)[0]
    check(
        "标记完成",
        "状态为 done 且日程仍存在",
        f"状态={done_occ.status}，数量={len(services.schedule.day_occurrences(schedule_day))}",
        done_occ.status == "done" and len(services.schedule.day_occurrences(schedule_day)) == 1,
    )

    # 重复日程
    repeat_day = date(2026, 12, 30)
    repeat = ScheduleDialog(services, window, initial_date=repeat_day)
    set_date_edit(repeat.date_edit, repeat_day)
    repeat.title_edit.setText("跨年重复")
    repeat.start_edit.setTime(QTime(9, 0))
    repeat.end_edit.setTime(QTime(10, 0))
    repeat.recurrence_combo.setCurrentIndex(repeat.recurrence_combo.findData("daily"))
    repeat.recurrence_end.setDate(QDate(2027, 1, 2))
    repeat.perform_save()
    occurrences = services.schedule.range_occurrences(date(2026, 12, 30), date(2027, 1, 2))
    check(
        "重复日程跨年",
        "12/30-1/2 共 4 次",
        f"{len(occurrences)} 次",
        len(occurrences) == 4,
    )

    # 日历跨年切换
    cross_ok = True
    for year, month in ((2026, 12), (2027, 1), (2026, 11)):
        calendar_page.year, calendar_page.month = year, month
        calendar_page.selected = date(year, month, 1)
        try:
            calendar_page.refresh()
            app.processEvents()
        except Exception:
            cross_ok = False
    check("日历跨年切换", "2026/12 → 2027/1 → 2026/11 无异常", "切换正常" if cross_ok else "出现异常", cross_ok)

    # 删除日程
    ensure_confirm_true()
    occ = services.schedule.day_occurrences(schedule_day)[0]
    calendar_page._delete_occurrence(occ)
    check(
        "删除日程",
        "删除后当天无日程",
        f"{len(services.schedule.day_occurrences(schedule_day))} 条",
        len(services.schedule.day_occurrences(schedule_day)) == 0,
    )

    # ---------------- 日记
    diary_day = date(2026, 11, 6)
    diary_page = window.pages["diary"]
    diary_page.load_date(diary_day)
    diary_page.title_edit.setText("验收日记")
    diary_page.content_edit.setPlainText("这是一篇用于验收的日记，包含关键词：生活轨迹。")
    diary_page._on_mood("happy")
    diary_page.save_now()
    saved = services.diary.load(diary_day)
    check(
        "日记保存",
        "标题、正文、心情完整保存",
        f"{saved.title if saved else '无'} / {len(saved.content) if saved else 0} 字 / {saved.mood if saved else ''}",
        bool(saved and saved.title == "验收日记" and saved.mood == "happy"),
    )

    diary_page.load_date(date(2026, 11, 7))
    diary_page.load_date(diary_day)
    restored = diary_page.content_edit.toPlainText()
    check("切换日期恢复", "返回后内容完整", restored[:12], "生活轨迹" in restored)

    diary_page.content_edit.setPlainText("内容已修改，仍然只有一个条目。")
    diary_page.save_now()
    count = services.db.scalar("SELECT COUNT(*) FROM diaries WHERE date = ?", (diary_day.isoformat(),))
    check("修改不重复", "同一日期只有 1 条记录", f"{count} 条", count == 1)

    diary_page.search_edit.setText("内容已修改")
    diary_page._run_search()
    app.processEvents()
    found = diary_page.list_widget.count()
    check("日记搜索", "搜索关键词找到 1 条", f"{found} 条", found == 1)

    ensure_confirm_true()
    diary_page.load_date(diary_day)
    diary_page._delete_entry()
    check("删除日记", "日记被删除", str(services.diary.load(diary_day)), services.diary.load(diary_day) is None)

    # ---------------- 记忆点
    memory_day = date(2026, 11, 8)
    empty_day = date(2026, 11, 9)
    memory_page = window.pages["memory"]
    check(
        "记忆点页可达",
        "侧栏有独立页面，且能切换到该页",
        f"存在={memory_page is not None}，导航键={'memory' in window.nav_buttons}",
        memory_page is not None and "memory" in window.nav_buttons,
    )

    memory_page.load_date(memory_day, force=True)
    memory_page.title_edit.setText("搬家第一天")
    memory_page.feeling_edit.setPlainText("累但很踏实，晚上在新家吃了第一顿饭。")
    memory_page._on_mood("great")
    memory_page.save_now()
    saved_memory = services.memory.load(memory_day)
    check(
        "记忆点保存",
        "标题、感受、心情完整保存",
        f"{saved_memory.title if saved_memory else '无'} / {saved_memory.mood if saved_memory else ''}",
        bool(
            saved_memory
            and saved_memory.title == "搬家第一天"
            and saved_memory.mood == "great"
            and "第一顿饭" in saved_memory.feeling
        ),
    )

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
    photo = TEMP_DIR / "accept_photo.png"
    photo.write_bytes(png)
    memory_page._add_paths([str(photo)])
    app.processEvents()
    memory_after_add = services.memory.load(memory_day)
    stored_photo = (
        config.MEDIA_DIR / memory_after_add.media[0].rel_path
        if memory_after_add and memory_after_add.media
        else None
    )
    check(
        "记忆点添加图片",
        "文件复制进 data/media，页面出现 1 个缩略图",
        f"记录 {len(memory_page._media_tiles)} 个，文件存在={bool(stored_photo and stored_photo.is_file())}",
        len(memory_page._media_tiles) == 1 and bool(stored_photo and stored_photo.is_file()),
    )

    memory_page._refresh_calendar()
    memory_marks = memory_page.calendar.marks()
    check(
        "记忆点月历标记",
        "只标记有记忆点的日期，相邻空白日不标记",
        f"标记={sorted(memory_marks)}",
        memory_day.isoformat() in memory_marks and empty_day.isoformat() not in memory_marks,
    )

    memory_page.load_date(empty_day, force=True)
    check(
        "空白日不显示内容",
        "切到没有记忆点的日期：无缩略图、显示空状态引导",
        f"缩略图={len(memory_page._media_tiles)}，空状态可见={not memory_page.media_empty.isHidden()}",
        len(memory_page._media_tiles) == 0 and not memory_page.media_empty.isHidden(),
    )

    # 日记页：只标记真正写过的日期
    diary_marks_day_a = date(2026, 11, 4)
    diary_marks_day_b = date(2026, 11, 5)
    services.diary.save(diary_marks_day_a, "", "验收标记 A")
    services.diary.save(diary_marks_day_b, "", "验收标记 B")
    diary_page.load_date(diary_marks_day_a, force=True)
    diary_marks = diary_page.diary_calendar.marks()
    check(
        "日记月历标记",
        "写过的日期有标记，已删除的日记不再标记",
        f"标记={sorted(diary_marks)}",
        diary_marks_day_a.isoformat() in diary_marks
        and diary_marks_day_b.isoformat() in diary_marks
        and diary_day.isoformat() not in diary_marks,
    )

    # 日记 ↔ 记忆点互跳
    window.go_to("diary", memory_day)
    diary_page.load_date(memory_day, force=True)
    diary_page.title_edit.setText("有记忆点的一天")
    diary_page.save_now()
    diary_page.load_date(memory_day, force=True)
    app.processEvents()
    check(
        "日记页记忆点入口",
        "当天有记忆点时显示入口与媒体数量",
        f"可见={diary_page.memory_btn.isVisible()}，文案={diary_page.memory_btn.text()}",
        diary_page.memory_btn.isVisible() and "1 项" in diary_page.memory_btn.text(),
    )
    diary_page._open_memory()
    app.processEvents()
    check(
        "日记跳到记忆点",
        "跳转后停在记忆点页的当天",
        f"{window.current_key} / {memory_page.current_date}",
        window.current_key == "memory" and memory_page.current_date == memory_day,
    )

    memory_page._open_diary()
    app.processEvents()
    check(
        "记忆点跳回日记",
        "跳转后停在日记页的当天",
        f"{window.current_key} / {diary_page.current_date}",
        window.current_key == "diary" and diary_page.current_date == memory_day,
    )

    memory_page.load_date(memory_day, force=True)
    media_id = services.memory.load(memory_day).media[0].id
    memory_page._remove_media(media_id)
    app.processEvents()
    removed_files = list((config.MEDIA_DIR / "_removed").glob("*"))
    check(
        "移除记忆点媒体",
        "记录删除、文件移到 _removed 可找回、正文保留",
        f"剩余媒体={len(services.memory.load(memory_day).media)}，_removed={len(removed_files)} 个",
        len(services.memory.load(memory_day).media) == 0 and len(removed_files) == 1,
    )

    memory_page._delete_memory()
    app.processEvents()
    memory_page._refresh_calendar()
    check(
        "删除记忆点",
        "记忆点被删除，月历标记同步消失，日记仍在",
        f"记忆点={services.memory.load(memory_day)}，日记={bool(services.diary.load(memory_day))}",
        services.memory.load(memory_day) is None
        and bool(services.diary.load(memory_day))
        and memory_day.isoformat() not in memory_page.calendar.marks(),
    )

    # ---------------- 习惯
    habit_dialog = HabitDialog(services, window)
    habit_dialog.name_edit.setText("验收阅读")
    habit_dialog.icon_edit.setText("📚")
    habit_dialog.perform_save()
    habit = next(h for h in services.habit_repo.list() if h.name == "验收阅读")
    for offset in (2, 1, 0):
        services.habit.toggle(habit.id, date.today() - timedelta(days=offset))
    streak = services.habit.streak(habit.id, date.today())
    check("连续打卡", "连续 3 天显示 3", f"{streak} 天", streak == 3)

    # 完成率 5/7
    created = date.today() - timedelta(days=30)
    services.db.execute("UPDATE habits SET created_at = ? WHERE id = ?", (created.isoformat(), habit.id))
    services.db.execute("DELETE FROM habit_logs WHERE habit_id = ?", (habit.id,))
    for offset in (6, 5, 4, 2, 0):
        services.habit_repo.set_done(habit.id, date.today() - timedelta(days=offset), True)
    rate = services.habit.rate(habit.id, date.today() - timedelta(days=6), date.today())
    check("习惯完成率", "7 天完成 5 次 = 71.4%", f"{rate:.1f}%", abs(rate - 71.428) < 0.1)

    habit_page = window.pages["habit"]
    habit_page.current_date = date.today()
    habit_page.refresh()
    before = services.habit.total_done(habit.id)
    services.habit.set_active(habit.id, False)
    habit_page.refresh()
    after = services.habit.total_done(habit.id)
    check("停用习惯", "停用后历史记录保留", f"停用前 {before} 天 / 停用后 {after} 天", before == after and before == 5)
    services.habit.set_active(habit.id, True)

    # ---------------- 仪表盘
    dashboard = window.pages["dashboard"]
    dashboard.set_date(schedule_day)
    app.processEvents()
    expected_time = format_hours(services.time.day_summary(schedule_day).total_minutes)
    check(
        "仪表盘时间联动",
        f"切换到 11/10 后显示 {expected_time}",
        dashboard.time_card.value_label.text(),
        dashboard.time_card.value_label.text() == expected_time,
    )
    expected_money = format_money(services.expense.day_summary(schedule_day).total_fen)
    check(
        "仪表盘花销联动",
        f"显示 {expected_money}",
        dashboard.money_card.value_label.text(),
        dashboard.money_card.value_label.text() == expected_money,
    )
    check(
        "纯文本渲染",
        "日记标题等用户内容不会被当作 HTML 解析",
        f"textFormat={dashboard.diary_title.textFormat()}",
        dashboard.diary_title.textFormat() == Qt.PlainText,
    )

    # ---------------- 统计
    stats_page = window.pages["stats"]
    stats_page.mode = "month"
    stats_page.offset = 0
    stats_page.refresh()
    app.processEvents()
    total_text = stats_page.time_stat.value_label.text()
    check(
        "统计与回顾",
        "月统计生成真实结论",
        f"结论条数={stats_page.insight_box.count()}，时间={total_text}",
        stats_page.insight_box.count() >= 1 and ("小时" in total_text or total_text == "0 小时"),
    )

    # ---------------- 备份 / 恢复
    backup_path = services.backup.backup_now("acceptance")
    before_restore = services.expense_repo.total_for_month("2026-11")
    services.expense.add(date(2026, 11, 20), "88", category_id(services, "购物", "expense"), "恢复前新增")
    after_add = services.expense_repo.total_for_month("2026-11")
    services.backup.restore(backup_path)
    app.processEvents()
    after_restore = services.expense_repo.total_for_month("2026-11")
    check(
        "备份与恢复",
        "恢复后回到备份时的金额",
        f"备份前 {format_money(before_restore)} / 新增后 {format_money(after_add)} / 恢复后 {format_money(after_restore)}",
        before_restore == after_restore and after_add > before_restore,
    )

    # ---------------- CSV
    time_csv, time_count = services.backup.export_time_csv(date(2026, 1, 1), date(2026, 12, 31))
    expense_csv, expense_count = services.backup.export_expense_csv(date(2026, 1, 1), date(2026, 12, 31))
    check(
        "CSV 导出",
        "时间与花销均导出成功",
        f"{time_csv.name}({time_count} 行) / {expense_csv.name}({expense_count} 行)",
        time_csv.exists() and expense_csv.exists() and time_count > 0 and expense_count > 0,
    )

    # ---------------- 1.1.0 快速记录
    before_total = services.expense_repo.total_for_month("2026-11")
    quick = QuickAddDialog(services, window, mode="expense")
    quick.amount_edit.setText("18.50")
    quick.expense_note.setText("快速记录测试")
    quick.expense_date.setDate(QDate(2026, 11, 6))
    quick.expense_chips.set_value(category_id(services, "餐饮", "expense"))
    quick._save()
    after_total = services.expense_repo.total_for_month("2026-11")
    check(
        "快速记录花销",
        "新增 ¥18.50 并记住分类",
        f"总额 {format_money(before_total)} → {format_money(after_total)}，上次分类={services.preferences.last_category('expense')}",
        after_total - before_total == 1850
        and services.preferences.last_category("expense") == category_id(services, "餐饮", "expense"),
    )

    failed = QuickAddDialog(services, window, mode="expense")
    failed.setAttribute(Qt.WA_DontShowOnScreen, True)
    failed.show()
    failed.amount_edit.setText("abc")
    failed._save()
    app.processEvents()
    check(
        "快速记录非法输入",
        "弹窗内提示原因，不写入数据",
        f"错误提示：{failed.error_label.text()}；总额 {format_money(services.expense_repo.total_for_month('2026-11'))}",
        failed.error_label.isVisible() and bool(failed.error_label.text())
        and services.expense_repo.total_for_month("2026-11") == after_total,
    )
    failed.close()

    # ---------------- 模板一键计时
    template_id = services.templates.create("验收模板", "写论文", category_id(services, "学习", "time"), "专注")
    time_page.refresh()
    templates = [t for t in services.templates.list() if t.id == template_id]
    time_page._run_template(templates[0])
    app.processEvents()
    timer = services.time.timer_state()
    check(
        "常用活动模板",
        "点击模板直接开始计时并累计使用次数",
        f"标题={timer.title}，running={timer.running}，使用次数={services.template_repo.get(template_id).usage_count}",
        timer.title == "写论文" and timer.running
        and services.template_repo.get(template_id).usage_count == 1,
    )
    services.time.cancel_timer()

    # ---------------- 日程计划 vs 实际
    plan_day = date(2026, 11, 13)
    plan_id = services.schedule.save(
        plan_day, "验收计划", "09:00", "11:00", category_id(services, "学习", "time")
    )
    services.time.save_entry(
        datetime(2026, 11, 13, 9, 20),
        datetime(2026, 11, 13, 10, 50),
        "验收计划",
        category_id(services, "学习", "time"),
        schedule_id=plan_id,
        occurrence_date="2026-11-13",
    )
    occurrence = services.schedule.day_occurrences(plan_day)[0]
    plan = services.schedule.plan_actual(occurrence)
    check(
        "计划与实际联动",
        "计划 120 / 实际 90 / 75% / 晚 20 / 早 10",
        f"计划 {plan.planned_minutes} / 实际 {plan.actual_minutes} / {plan.ratio:.0f}% / {plan.start_delay} / {plan.end_delta}",
        plan.planned_minutes == 120 and plan.actual_minutes == 90
        and round(plan.ratio) == 75 and plan.start_delay == 20 and plan.end_delta == -10,
    )
    calendar_page = window.pages["calendar"]
    calendar_page.selected = plan_day
    calendar_page.year, calendar_page.month = plan_day.year, plan_day.month
    calendar_page.view_mode = "day"
    calendar_page.refresh()
    app.processEvents()
    row_text = " ".join(
        label.text()
        for label in calendar_page.day_view.findChildren(type(calendar_page.period_label))
        if label.text()
    )
    check(
        "日历显示计划/实际",
        "日视图包含 75% 与两项时长",
        "找到 75%" if "75%" in row_text else "未找到 75%",
        "75%" in row_text and "计划" in row_text and "实际" in row_text,
    )

    # ---------------- 提醒
    # 用固定安全时间（当天 12:00）而非真实 now：临近午夜时 +35min 会跨天，
    # HH:MM 结束早于开始会触发日程校验，导致验收假失败。
    reminder_now = datetime.combine(date(2026, 11, 20), datetime.min.time()).replace(hour=12)
    reminder_start = reminder_now + timedelta(minutes=5)
    reminder_ok = (reminder_start + timedelta(minutes=30)).date() == reminder_now.date()
    if reminder_ok:
        services.preferences.reminder_lead_minutes = 2
        services.preferences.reminders_enabled = True
        reminder_schedule = services.schedule.save(
            reminder_start.date(),
            "验收提醒",
            reminder_start.strftime("%H:%M"),
            (reminder_start + timedelta(minutes=30)).strftime("%H:%M"),
            category_id(services, "学习", "time"),
        )
        window.tray.check_reminders(reminder_now + timedelta(minutes=3))
        fired = services.db.scalar(
            "SELECT COUNT(*) FROM reminder_log WHERE schedule_id = ?", (reminder_schedule,), 0
        )
        banner_visible = window.banner.isVisible() and "验收提醒" in window.banner.title_label.text()
        window.tray.check_reminders(reminder_now + timedelta(minutes=4))
        fired_again = services.db.scalar(
            "SELECT COUNT(*) FROM reminder_log WHERE schedule_id = ?", (reminder_schedule,), 0
        )
        check(
            "日程提醒",
            "到点触发一次，横幅可见，不重复弹出",
            f"提醒记录 {fired} → {fired_again}，横幅={banner_visible}",
            fired == 1 and fired_again == 1 and banner_visible,
        )
        services.schedule.set_status(reminder_schedule, reminder_start.date().isoformat(), "cancelled")
        window.banner.setVisible(False)
    else:
        check("日程提醒", "到点触发一次", "跨午夜，未执行（需人工在白天重跑）", False)

    # ---------------- 删除撤销与回收站
    undo_expense = services.expense.add(
        date(2026, 11, 6), "20", category_id(services, "餐饮", "expense"), "撤销测试"
    )
    total_with = services.expense_repo.total_for_month("2026-11")
    expense_page.refresh()
    expense_page.year, expense_page.month = 2026, 11
    expense_page.refresh()
    trash_id = services.expense.delete(undo_expense)
    window.context.notify_deleted("花销已删除", trash_id)
    app.processEvents()
    total_without = services.expense_repo.total_for_month("2026-11")
    window.undo_last_delete()
    app.processEvents()
    total_restored = services.expense_repo.total_for_month("2026-11")
    check(
        "删除撤销",
        "删除后总额减少，撤销后恢复",
        f"{format_money(total_with)} → {format_money(total_without)} → {format_money(total_restored)}",
        total_without == total_with - 2000 and total_restored == total_with,
    )

    # 回收站跨重启
    pending_expense = services.expense.add(
        date(2026, 11, 6), "9", category_id(services, "餐饮", "expense"), "回收站测试"
    )
    pending_trash = services.expense.delete(pending_expense)
    check(
        "回收站条目",
        "删除后回收站有 1 条记录可恢复",
        f"回收站 {services.trash.count()} 条",
        services.trash.count() >= 1 and pending_trash is not None,
    )

    # ---------------- 统计中的计划/实际
    stats_page.mode = "month"
    stats_page.offset = 0
    stats_page.refresh()
    app.processEvents()
    check(
        "统计计划对比",
        "统计页显示计划与实际情况",
        f"计划={stats_page.plan_planned.text()}，实际={stats_page.plan_actual.text()}，达成率={stats_page.plan_ratio.text()}",
        stats_page.plan_planned.text() != "—" and "小时" in stats_page.plan_planned.text(),
    )

    # ---------------- 本年统计
    today_date = date.today()
    expense_page.year, expense_page.month = today_date.year, today_date.month
    expense_page.refresh()
    year_data = services.expense.year_summary(today_date.year)
    check(
        "花销页本年支出卡",
        "数值、月均与标题和年度汇总一致",
        f"{expense_page.year_card.title_label.text()} / {expense_page.year_card.value_label.text()}"
        f" / {expense_page.year_card.sub_label.text()}",
        expense_page.year_card.title_label.text() == "本年支出"
        and expense_page.year_card.value_label.text() == format_money(year_data.total_fen)
        and "月均" in expense_page.year_card.sub_label.text(),
    )

    expense_page.year_card.clicked.emit()
    app.processEvents()
    year_start, year_end, year_label, year_prev = stats_page._period()
    year_stats = services.stats.build(year_start, year_end, year_label)
    check(
        "年卡进入统计本年",
        "跳转后统计页选中本年，范围为本年 1 月 1 日到今天",
        f"{window.current_key} / {stats_page.mode} / {year_start} – {year_end}",
        window.current_key == "stats"
        and stats_page.mode == "year"
        and year_start == date(today_date.year, 1, 1)
        and year_end == today_date
        and year_label == "本年"
        and year_prev == "去年同期",
    )
    check(
        "统计本年指标",
        "总支出为年度汇总，副标题改为月均",
        f"{stats_page.money_stat.value_label.text()} / {stats_page.money_stat.sub_label.text()}",
        stats_page.money_stat.value_label.text() == format_money(year_stats.expense_fen)
        and "月均" in stats_page.money_stat.sub_label.text(),
    )
    year_bars = stats_page.daily_money_chart._values
    check(
        "统计本年按月聚合",
        "柱状图从每日改为每月，只到当前月",
        f"{len(year_bars)} 根，首={year_bars[0][0] if year_bars else '无'}，末={year_bars[-1][0] if year_bars else '无'}",
        len(year_bars) == today_date.month
        and bool(year_bars)
        and year_bars[0][0] == "1 月"
        and year_bars[-1][0] == f"{today_date.month} 月",
    )
    check(
        "统计本年标题与冗余卡",
        "图表标题改为每月，近 6 个月卡片收起",
        f"{stats_page.daily_money_head.title_label.text()} / 可见={stats_page.monthly_card.isVisible()}",
        stats_page.daily_money_head.title_label.text() == "每月支出"
        and not stats_page.monthly_card.isVisible(),
    )
    prev_start, prev_end = stats_page._previous_range
    check(
        "统计本年对比期",
        "对比区间为去年 1 月 1 日到去年同一天",
        f"{prev_start} – {prev_end}",
        prev_start == date(today_date.year - 1, 1, 1)
        and prev_end == date(today_date.year - 1, today_date.month, today_date.day)
        and stats_page.insight_title.text() == "年度回顾",
    )

    # 往年：标题跟随年份，回到本月避免影响后续用例
    expense_page.year, expense_page.month = today_date.year - 1, 12
    expense_page.refresh()
    check(
        "往年支出卡标题",
        "浏览往年时标题显示具体年份",
        expense_page.year_card.title_label.text(),
        expense_page.year_card.title_label.text() == f"{today_date.year - 1} 年支出",
    )
    stats_page.open_mode("month")
    expense_page.year, expense_page.month = today_date.year, today_date.month
    expense_page.refresh()
    app.processEvents()

    # ---------------- 跨页联动与便捷操作
    # QPoint 已在模块顶部导入；这里再做一次局部 import 会让 main() 把 QPoint
    # 判为局部变量，前面嵌套函数里对它的引用会变成未绑定的闭包变量。
    # config 同理（曾因这里重复 import 导致前面的 config.MEDIA_DIR 变成局部变量）。
    from lifetrack.ui.charts import BarChart, DonutChart  # noqa: E402
    from lifetrack.ui.components import EmptyState  # noqa: E402
    from lifetrack.ui.dialogs.command_palette import CommandPalette  # noqa: E402

    ctx = window.context
    link_day = date(2026, 11, 10)

    ctx.open_time(link_day)
    app.processEvents()
    check(
        "跨页跳转带日期",
        "打开时间页且日期同步为 2026-11-10",
        f"页面={window.current_key}，全局={ctx.current_date}，时间页={window.pages['time'].current_date}",
        window.current_key == "time"
        and ctx.current_date == link_day
        and window.pages["time"].current_date == link_day,
    )

    follow_ok = True
    for key in ("diary", "calendar", "habit", "dashboard", "time"):
        window.navigate(key)
        app.processEvents()
        page = window.pages[key]
        actual = page.selected if key == "calendar" else page.current_date
        if actual != link_day:
            follow_ok = False
    check(
        "全局日期联动",
        "概览/时间/日历/日记/习惯切换时保持同一天",
        "全部跟随" if follow_ok else "存在未跟随的页面",
        follow_ok,
    )

    ctx.open_expense(date(2026, 11, 5), keyword="验收")
    app.processEvents()
    expense_target = window.pages["expense"]
    check(
        "关键词下钻",
        "花销页切到 2026 年 11 月并带上搜索词",
        f"{expense_target.year}-{expense_target.month}，搜索={expense_target.search_edit.text()}",
        expense_target.year == 2026
        and expense_target.month == 11
        and expense_target.search_edit.text() == "验收",
    )

    window.go_today()
    app.processEvents()
    check(
        "回到今天",
        "全局日期与侧栏都回到今天",
        f"全局={ctx.current_date}，侧栏={window.sidebar_date.text()}",
        ctx.current_date == date.today(),
    )

    window.navigate("time")
    window.navigate("stats")
    window.navigate("settings")
    window.navigate_back()
    app.processEvents()
    back_key = window.current_key
    window.navigate_forward()
    app.processEvents()
    check(
        "导航前进后退",
        "Alt+← 回到统计页，Alt+→ 回到设置页",
        f"后退={back_key}，前进={window.current_key}",
        back_key == "stats" and window.current_key == "settings",
    )

    dash = window.pages["dashboard"]
    dash.set_date(link_day)
    dash.time_card.clicked.emit()
    app.processEvents()
    check(
        "统计卡点击下钻",
        "点「时间记录」卡跳到时间页且日期不变",
        f"页面={window.current_key}，日期={ctx.current_date}",
        window.current_key == "time" and ctx.current_date == link_day,
    )

    bar = BarChart()
    bar.resize(400, 200)
    bar.set_data([("11/1", 30), ("11/2", 60), ("11/3", 90)])
    plot = bar._geometry()
    slot = plot.width() / 3
    bar_index = bar._index_at(
        QPoint(int(plot.left() + slot * 1.5), int(plot.bottom() - 10))
    )
    donut = DonutChart()
    donut.resize(220, 220)
    donut.set_data([("学习", 60, "#4B7BF0"), ("科研", 40, "#7C5CFC")])
    import math

    angle = math.radians(-18)
    ring = (212 - max(10.0, 212 * 0.16)) / 2
    donut_name = donut._slice_at(
        QPoint(int(110 + ring * math.cos(angle)), int(110 - ring * math.sin(angle)))
    )
    check(
        "图表点击命中",
        "柱图命中第 2 根、环图命中「学习」扇区",
        f"柱索引={bar_index}，扇区={donut_name}",
        bar_index == 1 and donut_name == "学习",
    )

    empty = EmptyState("空", "提示", action_text="新建", on_action=lambda: None)
    check(
        "空状态行动出口",
        "空状态自带可点击的主行动按钮",
        f"按钮={empty.action_btn.text() if empty.action_btn else '无'}",
        empty.action_btn is not None and empty.action_btn.text() == "新建",
    )

    palette = CommandPalette(services, window)
    palette.input.setText("xyz-not-found")
    palette._run_search()
    app.processEvents()
    new_actions = [row.item.action for row in palette._rows]
    check(
        "命令面板无结果可新建",
        "无结果时给出 4 个带关键词的新建动作",
        f"{len(new_actions)} 项：{new_actions[:2]}",
        len(new_actions) == 4 and all(a.startswith("new:") and "xyz-not-found" in a for a in new_actions),
    )
    palette.input.setText("")
    palette._run_search()
    palette._jump_group(1)
    check(
        "命令面板分组跳转",
        "Tab 从第一组跳到下一组",
        f"分组起点={palette._group_starts}，当前行={palette._index}",
        len(palette._group_starts) >= 2 and palette._index > 0,
    )
    quick = QuickAddDialog(services, window, mode="timer", keyword="写论文")
    check(
        "快速记录预填关键词",
        "timer 归一化为 time 且活动名预填",
        f"mode={quick.mode}，标题={quick.time_title.text()}",
        quick.mode == "time" and quick.time_title.text() == "写论文",
    )

    settings_target = window.pages["settings"]
    settings_target.sync_date_check.setChecked(False)
    app.processEvents()
    sync_off = not ctx.sync_dates and not services.preferences.sync_page_dates
    settings_target.sync_date_check.setChecked(True)
    check(
        "日期联动开关",
        "设置里关闭后 context 与偏好同步",
        f"关闭生效={sync_off}，恢复后={ctx.sync_dates}",
        sync_off and ctx.sync_dates,
    )

    # 字体渲染选项：三档齐全，切换后写进偏好（引擎在启动时定，重启才生效）
    combo = settings_target.font_render_combo
    options = [combo.itemData(i) for i in range(combo.count())]
    before = services.preferences.font_render
    combo.setCurrentIndex(combo.findData("gray"))
    app.processEvents()
    stored = services.preferences.font_render
    combo.setCurrentIndex(combo.findData(before or "auto"))
    app.processEvents()
    check(
        "字体渲染设置",
        "auto/gray/system 三档，改后落库并恢复",
        f"选项={options}，切换后={stored}，恢复后={services.preferences.font_render}",
        options == ["auto", "gray", "system"]
        and stored == "gray"
        and services.preferences.font_render == (before or "auto"),
    )

    # 设置页布局：左栏不能因为右栏更高而被拉长，否则卡片内元素会被均分撑开
    data_card = settings_target.data_card
    header_item = data_card.body.itemAt(0)
    card_h, card_hint = data_card.height(), data_card.sizeHint().height()
    head_h, head_hint = header_item.geometry().height(), header_item.sizeHint().height()
    check(
        "设置页数据卡片紧凑",
        "卡片内元素按自身高度排列，不被右栏高度撑出大片空白",
        f"卡片={card_h}/{card_hint}，标题区={head_h}/{head_hint}",
        card_h <= card_hint + 4 and head_h <= head_hint + 4,
    )
    left_layout = settings_target.content.itemAt(1).itemAt(0).layout()
    check(
        "设置页左栏填充",
        "分类管理放在左栏数据卡片下方，填掉右栏较长时的空白",
        f"左栏项数={left_layout.count()}，第二项=分类管理",
        left_layout.count() >= 3
        and left_layout.itemAt(1).widget() is settings_target.categories_card,
    )

    # ---------------- 键盘可达性：焦点环、可点卡片、行反馈
    qss = theme.qss()
    check(
        "键盘焦点环",
        "键盘导航时出现 2px 环，鼠标点击不留痕；表格行有 hover 反馈",
        "焦点环=" + str('[kbFocus="true"]:focus' in qss) + "，行 hover=" + str("QTableWidget::item:hover" in qss),
        '[kbFocus="true"]:focus' in qss and "QTableWidget::item:hover" in qss,
    )
    probe_card = ClickableCard()
    probe_stat = StatCard("验收", clickable=True)
    fired = []
    probe_card.clicked.connect(lambda: fired.append("card"))
    probe_stat.clicked.connect(lambda: fired.append("stat"))
    app.sendEvent(probe_card, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    app.sendEvent(probe_stat, QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
    # offscreen 平台不发 focusChanged，直接驱动焦点变化槽验证键鼠两态
    focus_target = settings_target.font_render_combo
    focus_guard._keyboard = True
    focus_guard._on_focus_changed(None, focus_target)
    marked_on = focus_target.property("kbFocus") == "true"
    focus_guard._keyboard = False
    focus_guard._on_focus_changed(None, focus_target)
    marked_off = focus_target.property("kbFocus") == "false"
    check(
        "卡片键盘可达",
        "可点卡片进 Tab 链，回车/空格激活，只有键盘态才打焦点标记",
        f"TabFocus={probe_card.focusPolicy() == Qt.TabFocus}/{probe_stat.focusPolicy() == Qt.TabFocus}，"
        f"触发={fired}，键盘态={marked_on}，鼠标态清除={marked_off}",
        probe_card.focusPolicy() == Qt.TabFocus
        and probe_stat.focusPolicy() == Qt.TabFocus
        and fired == ["card", "stat"]
        and marked_on
        and marked_off,
    )
    diary_head = window.pages["dashboard"].diary_card_body.body.itemAt(0).widget()
    diary_btn = diary_head.actions.itemAt(0).widget() if diary_head.actions.count() else None
    check(
        "卡片入口一致",
        "概览页日记入口是可点按钮，与其他卡片的跳转入口同款",
        f"入口类型={type(diary_btn).__name__}，文字={getattr(diary_btn, 'text', lambda: '')()}",
        isinstance(diary_btn, QPushButton),
    )

    stats_target = window.pages["stats"]
    stats_target.mode = "month"
    stats_target.offset = 0
    stats_target.refresh()
    stats_target._export_period()
    app.processEvents()
    exports = list(config.EXPORT_DIR.glob("*.csv"))
    check(
        "导出本期 CSV",
        "按当前周期导出时间与花销两份 CSV",
        f"导出文件 {len(exports)} 份",
        len(exports) >= 2,
    )

    # ---------------- 图表提示：不能点的不要给「点击查看明细」的假承诺
    from lifetrack.ui.charts import _click_hint, _has_click_handler  # noqa: E402

    passive_charts = [
        time_page.donut,
        time_page.week_chart,
        expense_page.trend_chart,
        expense_page.category_donut,
    ]
    no_fake_hint = all(
        not _has_click_handler(chart)
        and _click_hint(chart) == ""
        and chart.cursor().shape() == Qt.ArrowCursor
        for chart in passive_charts
    )
    check(
        "不可下钻图表无假提示",
        "时间页/花销页 4 个图表未接点击 → 无「点击查看明细」、无手型光标",
        f"已检查 {len(passive_charts)} 个图表，无假提示={no_fake_hint}",
        no_fake_hint,
    )

    active_charts = [
        stats_page.daily_time_chart,
        stats_page.daily_money_chart,
        stats_page.monthly_chart,
        stats_page.expense_donut,
        stats_page.time_hbar,
        dashboard.donut,
    ]
    real_hint = all(
        _has_click_handler(chart) and "点击查看明细" in _click_hint(chart)
        for chart in active_charts
    )
    check(
        "可下钻图表保留提示",
        "统计页与仪表盘已接下钻的图表仍显示「点击查看明细」",
        f"保留提示 {sum(1 for c in active_charts if '点击查看明细' in _click_hint(c))}/{len(active_charts)} 个",
        real_hint,
    )

    window.go_today()
    app.processEvents()

    # ---------------- 重启持久化（关闭时应暂停计时）
    time_page.current_date = date.today()
    time_page.timer_title.setText("关闭暂停测试")
    time_page._start_timer()

    # 托盘分支：模拟系统托盘可用（脚本无法验证真实通知气泡，只能验证窗口/进程行为）
    window.tray.available = True
    services.preferences.close_behavior = CLOSE_TRAY
    services.preferences.tray_hint_shown = True
    window.show()
    app.processEvents()
    window.close()
    app.processEvents()
    hidden_to_tray = (not window.isVisible()) and services.db.conn is not None
    window.quit_app()
    app.processEvents()
    quit_closed = services.db.conn is None
    check(
        "托盘驻留与完全退出",
        "关闭窗口→隐藏但数据库仍打开；退出→数据库关闭、无后台残留",
        f"关闭后隐藏={hidden_to_tray}，退出后数据库关闭={quit_closed}",
        hidden_to_tray and quit_closed,
    )
    services2 = Services.create(TEMP_DIR / "lifetrack.db")
    timer_state = services2.time.timer_state()
    check(
        "关闭时暂停计时",
        "计时保留为暂停状态，不把关闭期间计入",
        f"标题={timer_state.title}，running={timer_state.running}，paused={timer_state.is_paused}",
        timer_state.title == "关闭暂停测试" and timer_state.is_paused and not timer_state.running,
    )
    persisted_time = services2.time.day_summary(date(2026, 11, 10)).total_minutes
    persisted_expense = services2.expense.day_summary(date(2026, 11, 5)).total_fen
    persisted_habit = services2.habit.total_done(
        next(h.id for h in services2.habit_repo.list(include_inactive=True) if h.name == "验收阅读")
    )
    check(
        "重启后数据保留",
        "时间 90 分钟 / 花销 1 笔 / 习惯 5 天",
        f"时间 {persisted_time} 分钟 / 花销 {persisted_expense} 分 / 习惯 {persisted_habit} 天",
        # 90 分钟是种子数据；刚启动又暂停的计时器会给「今天」多加不到 1 分钟
        90 <= persisted_time <= 95 and persisted_expense > 0 and persisted_habit == 5,
    )
    services2.close()

    # ---------------- 输出
    passed = sum(1 for *_, ok in RESULTS if ok)
    print("\n" + "=" * 78)
    print(f"界面级验收：{passed}/{len(RESULTS)} 通过")
    print("=" * 78)
    print(f"临时数据目录：{TEMP_DIR}")

    report = TEMP_DIR / "ui_acceptance.md"
    with report.open("w", encoding="utf-8") as fh:
        fh.write("# LifeTrack 界面级验收记录\n\n")
        fh.write(f"时间：{datetime.now():%Y-%m-%d %H:%M}\n\n")
        fh.write("| 项目 | 预期 | 实际 | 状态 |\n|---|---|---|---|\n")
        for name, expected, actual, ok in RESULTS:
            fh.write(f"| {name} | {expected} | {actual} | {'通过' if ok else '失败'} |\n")
    print(f"报告：{report}")
    window.clearFocus()
    app.processEvents()
    code = 0 if passed == len(RESULTS) else 1
    # 结果已全部输出并写入报告。offscreen 平台在解释器退出析构这一大堆
    # Qt 对象时偶发 access violation，会把「全通过」误报成 rc=139；
    # 验收脚本不需要 Python 的退出清理，flush 后直接以真实结果结束进程。
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    sys.exit(main())
