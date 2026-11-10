"""设置页：数据备份与导出、预算、分类管理、关于。"""
from __future__ import annotations

from datetime import date, datetime

from PyQt5.QtCore import QUrl, Qt
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...models import Category
from ...services.preferences import (
    CLOSE_ASK,
    CLOSE_QUIT,
    CLOSE_TRAY,
    FONT_RENDER_AUTO,
    FONT_RENDER_GRAY,
    FONT_RENDER_SYSTEM,
)
from ...utils import format_money, today
from .. import theme
from ..components import (
    Card,
    CheckBox,
    ComboBox,
    ConfirmDialog,
    Dot,
    PageHeader,
    ProgressLine,
    SectionHeader,
    clear_layout,
    divider,
    make_button,
    make_icon_button,
    make_label,
)
from ..dialogs.settings_dialogs import BudgetDialog, CategoryDialog
from .base import ScrollPage


class SettingsPage(ScrollPage):
    def build_content(self) -> None:
        self.header = PageHeader("设置", "数据保存在本机，离线可用；建议定期备份。")
        self.content.addWidget(self.header)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.content.addLayout(top)

        # 左栏自己吸收多余高度，避免 QHBoxLayout 把卡片拉到和右栏等高后，
        # 卡片内的 QVBoxLayout 又把这些高度均分给每一行的元素。
        left = QVBoxLayout()
        left.setSpacing(10)

        # 数据与备份
        data_card = Card(padding=(22, 18, 22, 18), spacing=10)
        self.data_card = data_card
        data_card.body.addWidget(SectionHeader("数据与备份", "运行中勿直接复制 .db，请用内置备份"))
        path_label = make_label(str(config.DATA_DIR), "Secondary", wrap=True)
        path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        path_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        path_label.setMinimumHeight(38)
        path_label.setStyleSheet(
            f"background: #FAFBFE; border: 1px solid {theme.BORDER_SOFT}; border-radius: 8px;"
            f"padding: 9px 12px; color: {theme.TEXT_SECONDARY}; font-size: 12px;"
        )
        data_card.body.addWidget(path_label)
        self.last_backup_label = make_label("", "Muted")
        data_card.body.addWidget(self.last_backup_label)

        buttons = QGridLayout()
        buttons.setHorizontalSpacing(8)
        buttons.setVerticalSpacing(8)
        open_btn = make_button("打开数据目录", "Secondary", "folder")
        backup_btn = make_button("立即备份", "Secondary", "download")
        restore_btn = make_button("从备份恢复", "Secondary", "upload")
        export_time_btn = make_button("导出时间 CSV", "Secondary", "download")
        export_expense_btn = make_button("导出花销 CSV", "Secondary", "download")
        open_export_btn = make_button("打开导出目录", "Secondary", "folder")
        open_btn.clicked.connect(self._open_data_dir)
        backup_btn.clicked.connect(self._backup_now)
        restore_btn.clicked.connect(self._restore)
        export_time_btn.clicked.connect(self._export_time)
        export_expense_btn.clicked.connect(self._export_expense)
        open_export_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.EXPORT_DIR)))
        )
        for index, button in enumerate(
            (open_btn, backup_btn, restore_btn, export_time_btn, export_expense_btn, open_export_btn)
        ):
            buttons.addWidget(button, index // 3, index % 3)
        data_card.body.addLayout(buttons)
        data_card.body.addWidget(
            make_label(
                "恢复备份会用备份文件替换当前数据库；恢复前会自动生成一份安全备份。",
                "Muted",
                wrap=True,
            )
        )
        data_card.body.addStretch(1)
        left.addWidget(data_card)
        top.addLayout(left, 5)

        right = QVBoxLayout()
        right.setSpacing(10)
        self.budget_card = Card(padding=(20, 16, 20, 16), spacing=8)
        budget_head = QHBoxLayout()
        budget_head.addWidget(make_label("本月预算", "H2"))
        budget_head.addStretch(1)
        budget_btn = make_button("设置", "Ghost")
        budget_btn.clicked.connect(self._edit_budget)
        budget_head.addWidget(budget_btn)
        self.budget_card.body.addLayout(budget_head)
        self.budget_value = make_label("", "StatValueSmall")
        self.budget_card.body.addWidget(self.budget_value)
        self.budget_sub = make_label("", "Muted")
        self.budget_card.body.addWidget(self.budget_sub)
        self.budget_bar = ProgressLine(height=8)
        self.budget_card.body.addWidget(self.budget_bar)
        right.addWidget(self.budget_card)

        appearance_card = Card(padding=(20, 16, 20, 16), spacing=8)
        appearance_card.body.addWidget(make_label("外观", "H2"))
        font_row = QHBoxLayout()
        font_row.setSpacing(8)
        font_row.addWidget(make_label("字体渲染", "Secondary"))
        self.font_render_combo = ComboBox()
        self.font_render_combo.addItem("自动", FONT_RENDER_AUTO)
        self.font_render_combo.addItem("灰度抗锯齿", FONT_RENDER_GRAY)
        self.font_render_combo.addItem("系统 ClearType", FONT_RENDER_SYSTEM)
        index = self.font_render_combo.findData(self.services.preferences.font_render)
        self.font_render_combo.setCurrentIndex(index if index >= 0 else 0)
        self.font_render_combo.currentIndexChanged.connect(self._on_font_render_changed)
        font_row.addWidget(self.font_render_combo)
        font_row.addStretch(1)
        appearance_card.body.addLayout(font_row)
        appearance_card.body.addWidget(
            make_label(
                "ClearType 用 RGB 子像素拼字形，笔画边缘会有红蓝彩边，中文小字看着发毛；"
                "灰度抗锯齿边缘中性，但 emoji 会变成黑白线稿。「自动」= 125% 以上缩放用灰度。"
                "切换后重启软件生效。",
                "Muted",
                wrap=True,
            )
        )
        right.addWidget(appearance_card)

        reminder_card = Card(padding=(20, 16, 20, 16), spacing=8)
        reminder_head = QHBoxLayout()
        reminder_head.addWidget(make_label("提醒与托盘", "H2"))
        reminder_head.addStretch(1)
        reminder_card.body.addLayout(reminder_head)

        close_row = QHBoxLayout()
        close_row.setSpacing(8)
        close_row.addWidget(make_label("关闭窗口时", "Secondary"))
        self.close_combo = ComboBox()
        self.close_combo.addItem("每次询问", CLOSE_ASK)
        self.close_combo.addItem("直接退出程序", CLOSE_QUIT)
        self.close_combo.addItem("最小化到系统托盘", CLOSE_TRAY)
        index = self.close_combo.findData(self.services.preferences.close_behavior)
        self.close_combo.setCurrentIndex(index if index >= 0 else 0)
        self.close_combo.currentIndexChanged.connect(self._on_close_behavior_changed)
        close_row.addWidget(self.close_combo)
        close_row.addStretch(1)
        reminder_card.body.addLayout(close_row)
        reminder_card.body.addWidget(
            make_label(
                "「每次询问」：点关闭按钮时弹出选择；「直接退出」：关闭即完全退出，提醒随之停止；"
                "「最小化到托盘」：关闭后驻留后台，提醒继续，右键托盘图标可完全退出。",
                "Muted",
                wrap=True,
            )
        )

        self.reminder_check = CheckBox("启用日程提醒")
        self.reminder_check.setChecked(self.services.preferences.reminders_enabled)
        self.reminder_check.toggled.connect(self._toggle_reminders)
        reminder_card.body.addWidget(self.reminder_check)

        self.autostart_check = CheckBox("开机时自动启动（最小化到托盘）")
        self.autostart_check.setVisible(self.services.autostart.supported())
        if self.services.autostart.supported():
            self.autostart_check.setChecked(self.services.autostart.is_enabled())
            self.autostart_check.toggled.connect(self._toggle_autostart)
            reminder_card.body.addWidget(self.autostart_check)
            reminder_card.body.addWidget(
                make_label(
                    "开启后 Windows 登录时自动在托盘运行，日程提醒不再依赖手动打开。",
                    "Muted",
                    wrap=True,
                )
            )

        lead_row = QHBoxLayout()
        lead_row.setSpacing(8)
        lead_row.addWidget(make_label("提前", "Secondary"))
        self.lead_spin = QSpinBox()
        self.lead_spin.setRange(0, 24 * 60)
        self.lead_spin.setSingleStep(5)
        self.lead_spin.setSuffix(" 分钟")
        self.lead_spin.setValue(self.services.preferences.reminder_lead_minutes)
        self.lead_spin.valueChanged.connect(self._on_lead_changed)
        lead_row.addWidget(self.lead_spin)
        lead_row.addStretch(1)
        reminder_card.body.addLayout(lead_row)
        reminder_card.body.addWidget(
            make_label(
                "只在 LifeTrack 运行时提醒（窗口打开或驻留托盘）。完全退出程序或 Windows 关机后不会提醒；"
                "睡眠唤醒后会跳过已经过期的提醒。",
                "Muted",
                wrap=True,
            )
        )
        self.sync_date_check = CheckBox("切换页面时同步日期")
        self.sync_date_check.setChecked(self.services.preferences.sync_page_dates)
        self.sync_date_check.toggled.connect(self._toggle_sync_dates)
        reminder_card.body.addWidget(self.sync_date_check)
        reminder_card.body.addWidget(
            make_label(
                "开启后，在概览、时间、日历、日记等页面间切换会保持同一天；"
                "Ctrl+T 可随时回到今天，Alt+← / Alt+→ 可后退/前进到上一个页面。",
                "Muted",
                wrap=True,
            )
        )
        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)
        self.trash_btn = make_button("回收站", "Secondary", "inbox")
        self.trash_btn.clicked.connect(self._open_trash)
        tools_row.addWidget(self.trash_btn)
        template_btn = make_button("常用活动模板", "Secondary", "zap")
        template_btn.clicked.connect(self._open_templates)
        tools_row.addWidget(template_btn)
        reminder_card.body.addLayout(tools_row)
        right.addWidget(reminder_card)


        about_card = Card(padding=(20, 16, 20, 16), spacing=6)
        about_card.body.addWidget(make_label("关于 LifeTrack", "H2"))
        about_card.body.addWidget(
            make_label(f"版本 {config.APP_VERSION} · Windows 桌面版", "Secondary")
        )
        about_card.body.addWidget(
            make_label("Python 3 + PyQt5 + SQLite，图表为自绘组件，无联网依赖。", "Muted", wrap=True)
        )
        about_card.body.addWidget(
            make_label("所有日记、花销与时间记录只保存在本机，不会上传。", "Muted", wrap=True)
        )
        right.addWidget(about_card)
        right.addStretch(1)
        top.addLayout(right, 4)

        # 分类管理
        self.categories_card = Card(padding=(22, 18, 22, 18), spacing=10)
        cat_head = SectionHeader("分类管理", "分类颜色会同步用于图表与标签")
        self.categories_card.body.addWidget(cat_head)
        columns = QHBoxLayout()
        columns.setSpacing(20)
        self.time_cat_box = QVBoxLayout()
        self.time_cat_box.setSpacing(4)
        self.expense_cat_box = QVBoxLayout()
        self.expense_cat_box.setSpacing(4)
        columns.addLayout(self._category_column("时间分类", "time", self.time_cat_box), 1)
        columns.addLayout(self._category_column("花销分类", "expense", self.expense_cat_box), 1)
        self.categories_card.body.addLayout(columns)
        # 放到左栏数据卡片下方，填掉右栏较长时左栏留下的大片空白
        left.addWidget(self.categories_card)
        left.addStretch(1)
        self.content.addStretch(1)

    def _category_column(self, title: str, kind: str, box: QVBoxLayout) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(make_label(title, "H3"))
        head.addStretch(1)
        add_btn = make_button("新增", "Ghost", "plus")
        add_btn.clicked.connect(lambda: self._add_category(kind))
        head.addWidget(add_btn)
        column.addLayout(head)
        column.addLayout(box)
        return column

    # ------------------------------------------------------------ 数据操作
    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.DATA_DIR)))

    def _backup_now(self) -> None:
        try:
            path = self.services.backup.backup_now("manual")
        except Exception as exc:
            self.context.toast(f"备份失败：{exc}", "error")
            return
        self._refresh_backup_label()
        self.context.notify(f"备份完成：{path.name}")

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择备份文件", str(config.BACKUP_DIR), "SQLite 数据库 (*.db)"
        )
        if not path:
            return
        if not ConfirmDialog.ask(
            self,
            "从备份恢复？",
            "当前数据会被备份文件覆盖，恢复前会自动保存一份当前数据的备份。",
            "恢复",
        ):
            return
        try:
            safety = self.services.backup.restore(path)
        except Exception as exc:
            self.context.toast(f"恢复失败：{exc}", "error")
            return
        self.context.notify(f"已恢复备份（恢复前的数据保存在 {safety.name}）")
        self.refresh()

    def _export_time(self) -> None:
        earliest = self.services.time_repo.earliest_date()
        if not earliest:
            self.context.toast("还没有时间记录可以导出", "error")
            return
        start = date.fromisoformat(earliest)
        end = today()
        default = config.EXPORT_DIR / f"时间记录_{start}_{end}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "导出时间记录", str(default), "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            target, count = self.services.backup.export_time_csv(start, end, path)
        except Exception as exc:
            self.context.toast(f"导出失败：{exc}", "error")
            return
        self.context.notify(f"已导出 {count} 条时间记录")

    def _export_expense(self) -> None:
        earliest = self.services.expense_repo.earliest_date()
        if not earliest:
            self.context.toast("还没有花销记录可以导出", "error")
            return
        start = date.fromisoformat(earliest)
        end = today()
        default = config.EXPORT_DIR / f"花销记录_{start}_{end}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "导出花销记录", str(default), "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            target, count = self.services.backup.export_expense_csv(start, end, path)
        except Exception as exc:
            self.context.toast(f"导出失败：{exc}", "error")
            return
        self.context.notify(f"已导出 {count} 条花销记录")

    # ------------------------------------------------------------ 预算与分类
    def _edit_budget(self) -> None:
        now = today()
        dialog = BudgetDialog(self.services, now.year, now.month, self)
        if dialog.exec_():
            self.context.notify("预算已更新")
            self.refresh()

    def _add_category(self, kind: str) -> None:
        dialog = CategoryDialog(self.services, kind, self)
        if dialog.exec_():
            self.context.notify("分类已创建")
            self.refresh()

    def _edit_category(self, category: Category) -> None:
        dialog = CategoryDialog(self.services, category.kind, self, category)
        if dialog.exec_():
            self.context.notify("分类已更新")
            self.refresh()

    def _delete_category(self, category: Category) -> None:
        used = self.services.categories.usage_count(category.id)
        message = f"分类「{category.name}」将被删除。"
        if used:
            message += f"\n已有 {used} 条记录使用该分类，删除后会显示为「未分类」，记录本身不会被删除。"
        if ConfirmDialog.ask(self, "删除分类？", message, "删除"):
            self.services.categories.delete(category.id)
            self.context.notify("分类已删除")
            self.refresh()

    # ------------------------------------------------------------ 刷新
    def _on_close_behavior_changed(self) -> None:
        behavior = self.close_combo.currentData()
        if behavior is None:
            return
        self.services.preferences.close_behavior = behavior
        if behavior == CLOSE_QUIT:
            hint = "关闭窗口将直接退出程序，期间不会触发提醒"
        elif behavior == CLOSE_TRAY:
            hint = "关闭窗口将驻留托盘；右键托盘图标可完全退出"
        else:
            hint = "每次关闭窗口都会询问：退出还是驻留后台"
        self.context.toast(hint)

    def _toggle_sync_dates(self, checked: bool) -> None:
        self.services.preferences.sync_page_dates = checked
        self.context.sync_dates = checked
        self.context.toast("已开启跨页日期联动" if checked else "各页面将各自记住日期")

    def _on_font_render_changed(self) -> None:
        value = self.font_render_combo.currentData()
        self.services.preferences.font_render = value
        # 字体引擎在 QApplication 之前就已确定，改设置必须重启才生效
        self.context.notify("字体渲染已保存，重启软件后生效")

    def _toggle_autostart(self, checked: bool) -> None:
        try:
            self.services.autostart.set_enabled(checked)
        except Exception as exc:
            self.context.toast(str(exc), "error")
            self.autostart_check.blockSignals(True)
            self.autostart_check.setChecked(not checked)
            self.autostart_check.blockSignals(False)
            return
        if checked and self.services.preferences.close_behavior != CLOSE_TRAY:
            self.close_combo.blockSignals(True)
            self.close_combo.setCurrentIndex(self.close_combo.findData(CLOSE_TRAY))
            self.close_combo.blockSignals(False)
            self.services.preferences.close_behavior = CLOSE_TRAY
        if checked:
            self.context.notify("已开启开机自启；关闭窗口将驻留托盘")
        else:
            self.context.notify("已关闭开机自启")

    def _toggle_reminders(self, checked: bool) -> None:
        self.services.preferences.reminders_enabled = checked
        tray = getattr(self.context.main, "tray", None)
        if tray is not None:
            tray.refresh_status()
        self.context.toast("已开启日程提醒" if checked else "已关闭日程提醒")

    def _on_lead_changed(self, value: int) -> None:
        self.services.preferences.reminder_lead_minutes = value
        # 提前量变化后，旧的去重记录不再适用，清空以避免重复提醒或漏提醒
        self.services.reminder_repo.clear_all()
        tray = getattr(self.context.main, "tray", None)
        if tray is not None:
            tray.refresh_status()

    def _open_trash(self) -> None:
        from ..dialogs.trash_dialog import TrashDialog

        dialog = TrashDialog(self.services, self)
        dialog.exec_()
        if dialog.restored:
            self.context.notify()
        self.refresh()

    def _open_templates(self) -> None:
        from ..dialogs.template_dialog import TemplateManagerDialog

        TemplateManagerDialog(self.services, self).exec_()

    def _refresh_backup_label(self) -> None:
        backups = self.services.backup.managed_backups()
        if backups:
            newest = backups[0]
            stamp = datetime.fromtimestamp(newest.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            size_kb = max(1, newest.stat().st_size // 1024)
            self.last_backup_label.setText(f"最近备份：{stamp} · {size_kb} KB · 共 {len(backups)} 份")
        else:
            self.last_backup_label.setText("还没有备份，建议点击「立即备份」生成第一份。")

    def refresh(self) -> None:
        self._refresh_backup_label()
        count = self.services.trash.count()
        self.trash_btn.setText(f"回收站（{count}）" if count else "回收站")
        self.trash_btn.setEnabled(True)
        now = today()
        status = self.services.expense.budget_status(now.year, now.month)
        if status.has_budget:
            self.budget_value.setText(f"{format_money(status.spent_fen)} / {format_money(status.budget_fen)}")
            if status.remaining_fen >= 0:
                self.budget_sub.setText(f"剩余 {format_money(status.remaining_fen)} · 已用 {status.percent:.0f}%")
                self.budget_bar.set_value(status.percent, theme.PRIMARY)
            else:
                self.budget_sub.setText(f"已超支 {format_money(-status.remaining_fen)}")
                self.budget_bar.set_value(100, theme.DANGER)
        else:
            self.budget_value.setText("尚未设置")
            self.budget_sub.setText(f"{now.year} 年 {now.month} 月 · 点击「设置」填写预算")
            self.budget_bar.set_value(0)

        self._fill_categories("time", self.time_cat_box)
        self._fill_categories("expense", self.expense_cat_box)

    def _fill_categories(self, kind: str, box: QVBoxLayout) -> None:
        clear_layout(box)
        categories = self.services.categories.list(kind, include_inactive=True)
        for index, category in enumerate(categories):
            used = self.services.categories.usage_count(category.id)
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(2, 7, 2, 7)
            layout.setSpacing(8)
            layout.addWidget(Dot(category.color, 10))
            layout.addWidget(make_label(category.name, "Secondary"))
            if not category.is_active:
                layout.addWidget(make_label("已停用", "Muted"))
            layout.addStretch(1)
            layout.addWidget(make_label(f"{used} 条记录", "Muted"))
            edit_btn = make_icon_button("edit", "编辑")
            edit_btn.clicked.connect(lambda _checked=False, c=category: self._edit_category(c))
            delete_btn = make_icon_button("trash", "删除")
            delete_btn.clicked.connect(lambda _checked=False, c=category: self._delete_category(c))
            layout.addWidget(edit_btn)
            layout.addWidget(delete_btn)
            box.addWidget(row)
            if index < len(categories) - 1:
                box.addWidget(divider())
        if not categories:
            box.addWidget(make_label("还没有分类。", "Muted"))
