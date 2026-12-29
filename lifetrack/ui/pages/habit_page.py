"""习惯打卡页：今日打卡、连续天数、完成率与热力图。"""
from __future__ import annotations

from datetime import date, timedelta

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...models import Habit
from .. import icons, theme
from ..charts import HabitHeatmap
from ..components import (
    Card,
    ConfirmDialog,
    DateNav,
    EmptyState,
    PageHeader,
    ProgressLine,
    SectionHeader,
    clear_layout,
    make_button,
    make_icon_button,
    make_label,
    rgba,
)
from ..dialogs.habit_dialog import HabitDialog
from .base import ScrollPage
from ...i18n import tr


class HabitPage(ScrollPage):
    def __init__(self, services, context):
        self.current_date = date.today()
        super().__init__(services, context)

    def build_content(self) -> None:
        self.header = PageHeader(tr("习惯打卡"), tr("连续天数与完成率都由打卡记录实时计算，停用后历史不会丢失。"))
        self.date_nav = DateNav(self.current_date)
        self.date_nav.changed.connect(self._on_date_changed)
        self.header.actions.addWidget(self.date_nav)
        add_btn = make_button(tr("新建习惯"), "Primary", "plus", "#FFFFFF")
        add_btn.clicked.connect(self._add_habit)
        self.header.actions.addWidget(add_btn)
        self.content.addWidget(self.header)

        self.today_card = Card()
        head = SectionHeader(tr("打卡"), "")
        self.today_summary = make_label("", "Muted")
        head.actions.addWidget(self.today_summary)
        self.today_card.body.addWidget(head)
        self.progress = ProgressLine(height=8)
        self.today_card.body.addWidget(self.progress)
        self.habit_rows = QVBoxLayout()
        self.habit_rows.setSpacing(2)
        self.today_card.body.addLayout(self.habit_rows)
        self.today_card.body.addStretch(1)
        self.content.addWidget(self.today_card)

        grid_head = SectionHeader(tr("我的习惯"), tr("每张卡片展示近 30 天完成率与 14 周打卡热力图"))
        self.content.addWidget(grid_head)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self.content.addWidget(self.grid_host)
        self.empty = EmptyState(
            tr("还没有打卡项目"), tr("从阅读、运动或早睡开始建立第一个习惯"), "check",
            action_text=tr("新建习惯"), on_action=self._add_habit,
        )
        self.content.addWidget(self.empty)
        self.content.addStretch(1)

    # ------------------------------------------------------------ 交互
    def set_date(self, day: date) -> None:
        """供跨页跳转使用：只改状态，由 navigate/on_show 统一刷新。"""
        self.current_date = day
        self.context.set_date(day)
        self.date_nav.set_date(day)

    def _on_date_changed(self, day: date) -> None:
        self.current_date = day
        self.context.set_date(day)
        self.refresh()

    def _add_habit(self) -> None:
        dialog = HabitDialog(self.services, self)
        if dialog.exec_():
            self.context.notify(tr("习惯已创建"))
            self.refresh()

    def _edit_habit(self, habit: Habit) -> None:
        dialog = HabitDialog(self.services, self, habit=habit)
        if dialog.exec_():
            self.context.notify(tr("习惯已更新"))
            self.refresh()

    def _toggle(self, habit: Habit) -> None:
        done = self.services.habit.toggle(habit.id, self.current_date)
        self.context.notify(tr("「{0}」{1}打卡", habit.name, tr("已完成") if done else tr("已取消")))
        self.refresh()

    def _set_active(self, habit: Habit, active: bool) -> None:
        self.services.habit.set_active(habit.id, active)
        self.context.notify(tr("已启用") if active else tr("已停用（历史记录保留）"))
        self.refresh()

    def _delete(self, habit: Habit) -> None:
        if ConfirmDialog.ask(
            self,
            tr("删除习惯「{0}」？", habit.name),
            tr("删除会同时移除它的所有打卡记录（会进入回收站，可连同历史一起恢复）。如果只是想暂时不打卡，建议使用「停用」。"),
            tr("删除"),
        ):
            trash_id = self.services.habit.delete(habit.id)
            self.context.notify_deleted(tr("习惯已删除"), trash_id)
            self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        all_habits = self.services.habit.summaries(self.current_date, include_inactive=True)
        habits = [habit for habit in all_habits if habit.is_active]
        inactive = [habit for habit in all_habits if not habit.is_active]
        done = sum(1 for habit in habits if habit.done_today)
        total = len(habits)
        self.header.subtitle_label.setText(
            tr("{0} 年 {1} 月 {2} 日 · 共 {3} 个习惯", self.current_date.year, self.current_date.month, self.current_date.day, len(habits) + len(inactive))
        )
        self.today_summary.setText(tr("{0} / {1} 已完成", done, total) if total else tr("还没有习惯"))
        self.progress.set_value(done / total * 100 if total else 0, theme.SUCCESS)

        clear_layout(self.habit_rows)
        if not habits:
            self.habit_rows.addWidget(
                EmptyState(
                    tr("还没有打卡项目"), tr("从一个小习惯开始"), "check",
                    action_text=tr("新建习惯"), on_action=self._add_habit,
                )
            )
        else:
            for habit in habits:
                self.habit_rows.addWidget(self._habit_row(habit))

        clear_layout(self.grid)
        cards = [self._habit_card(habit) for habit in habits]
        if inactive:
            cards.append(self._inactive_block(inactive))
        for index, widget in enumerate(cards):
            self.grid.addWidget(widget, index // 2, index % 2)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        self.empty.setVisible(not cards)

    def _habit_row(self, habit: Habit) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(6, 7, 6, 7)
        layout.setSpacing(10)
        badge = QLabel(habit.icon)
        badge.setTextFormat(Qt.PlainText)
        badge.setFixedSize(36, 36)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            'font-family: "Segoe UI Emoji"; font-size: 18px;'
            f"background: {rgba(habit.color, 0.12)}; border-radius: 11px;"
        )
        layout.addWidget(badge)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        text_box.addWidget(make_label(habit.name, "Secondary", weight=600))
        text_box.addWidget(
            make_label(tr("连续 {0} 天 · 累计 {1} 天", habit.streak, habit.total_done), "Muted")
        )
        layout.addLayout(text_box, 1)

        check = QPushButton()
        check.setFixedSize(30, 30)
        check.setCursor(QCursor(Qt.PointingHandCursor))
        check.setToolTip(tr("标记完成 / 取消完成"))
        if habit.done_today:
            check.setIcon(icons.make_icon("check", "#FFFFFF", 17))
            check.setStyleSheet(
                f"QPushButton {{ background: {theme.SUCCESS_SOLID}; border: none; border-radius: 15px; }}"
            )
        else:
            check.setStyleSheet(
                "QPushButton { background: #FFFFFF; border: 1.8px solid #D5DDEB; border-radius: 15px; }"
                "QPushButton:hover { border-color: #4B7BF0; background: #F4F7FF; }"
            )
        check.clicked.connect(lambda: self._toggle(habit))
        layout.addWidget(check)
        if habit.done_today:
            layout.addWidget(make_label(tr("已完成"), "Muted"))
        return row

    def _habit_card(self, habit: Habit) -> Card:
        card = Card(padding=(18, 16, 18, 14), spacing=8)
        header = QHBoxLayout()
        header.setSpacing(10)
        badge = QLabel(habit.icon)
        badge.setTextFormat(Qt.PlainText)
        badge.setFixedSize(42, 42)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            'font-family: "Segoe UI Emoji"; font-size: 21px;'
            f"background: {rgba(habit.color, 0.12)}; border-radius: 12px;"
        )
        header.addWidget(badge)
        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        text_box.addWidget(make_label(habit.name, "H2"))
        if habit.note:
            text_box.addWidget(make_label(habit.note, "Muted"))
        header.addLayout(text_box, 1)
        edit_btn = make_icon_button("edit", tr("编辑"))
        edit_btn.clicked.connect(lambda: self._edit_habit(habit))
        header.addWidget(edit_btn)
        toggle_btn = make_icon_button("pause", tr("停用"))
        toggle_btn.clicked.connect(lambda: self._set_active(habit, False))
        header.addWidget(toggle_btn)
        delete_btn = make_icon_button("trash", tr("删除"))
        delete_btn.clicked.connect(lambda: self._delete(habit))
        header.addWidget(delete_btn)
        card.body.addLayout(header)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        streak = QFrame()
        streak.setObjectName("SoftCard")
        streak_layout = QHBoxLayout(streak)
        streak_layout.setContentsMargins(10, 7, 10, 7)
        streak_layout.setSpacing(6)
        flame = QLabel()
        flame.setPixmap(icons.icon_pixmap("flame", "#F5A623", 16))
        streak_layout.addWidget(flame)
        streak_layout.addWidget(make_label(tr("连续 {0} 天", habit.streak), "Secondary", weight=600))
        stats.addWidget(streak)
        total = QFrame()
        total.setObjectName("SoftCard")
        total_layout = QHBoxLayout(total)
        total_layout.setContentsMargins(10, 7, 10, 7)
        check_icon = QLabel()
        check_icon.setPixmap(icons.icon_pixmap("check", theme.SUCCESS_TEXT, 16))
        total_layout.addWidget(check_icon)
        total_layout.addWidget(make_label(tr("累计 {0} 天", habit.total_done), "Secondary", weight=600))
        stats.addWidget(total)
        stats.addStretch(1)
        card.body.addLayout(stats)

        rate = self.services.habit.rate(
            habit.id, self.current_date - timedelta(days=29), self.current_date
        )
        rate_row = QHBoxLayout()
        rate_row.addWidget(make_label(tr("近 30 天完成率"), "Caption"))
        rate_row.addStretch(1)
        rate_row.addWidget(make_label(f"{rate:.0f}%", size=12, weight=600, color=theme.TEXT))
        card.body.addLayout(rate_row)
        bar = ProgressLine(height=7)
        bar.set_value(rate, habit.color)
        card.body.addWidget(bar)

        heatmap = HabitHeatmap()
        try:
            created = date.fromisoformat(habit.created_at) if habit.created_at else None
        except ValueError:
            created = None
        heatmap.set_data(
            self.services.habit.heatmap(habit.id, weeks=14, end=self.current_date),
            habit.color,
            created,
        )
        card.body.addWidget(heatmap)
        footer = QHBoxLayout()
        footer.addWidget(make_label(tr("近 14 周打卡热力图"), "Caption"))
        footer.addStretch(1)
        footer.addWidget(make_label(tr("最长连续 {0} 天", self.services.habit.longest_streak(habit.id)), "Muted"))
        card.body.addLayout(footer)
        return card

    def _inactive_block(self, habits: list[Habit]) -> Card:
        card = Card(padding=(18, 14, 18, 14), spacing=8)
        card.body.addWidget(make_label(tr("已停用的习惯"), "H3"))
        card.body.addWidget(make_label(tr("停用不会清除历史打卡记录。"), "Muted"))
        for habit in habits:
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(make_label(habit.icon, size=16))
            row.addWidget(make_label(habit.name, "Secondary"))
            row.addWidget(make_label(tr("累计 {0} 天", habit.total_done), "Muted"))
            row.addStretch(1)
            enable = make_button(tr("启用"), "Secondary")
            enable.clicked.connect(lambda _checked=False, h=habit: self._set_active(h, True))
            delete = make_icon_button("trash", tr("删除"))
            delete.clicked.connect(lambda _checked=False, h=habit: self._delete(h))
            row.addWidget(enable)
            row.addWidget(delete)
            card.body.addLayout(row)
        return card
