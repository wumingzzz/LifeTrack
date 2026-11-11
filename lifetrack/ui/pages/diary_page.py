"""日记页：按日期书写、心情、自动保存、搜索与历史列表。"""
from __future__ import annotations

from datetime import date, datetime

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QShortcut,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...models import DiaryEntry
from ...utils import human_date
from .. import icons, theme
from ..ime_widgets import CompositionLineEdit, CompositionTextEdit
from ..components import (
    Card,
    ConfirmDialog,
    DateNav,
    PageHeader,
    make_button,
    make_label,
)
from ..month_calendar import MonthCalendar
from .base import BasePage


class DiaryListItem(QWidget):
    def __init__(self, entry: DiaryEntry, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        try:
            day = date.fromisoformat(entry.date)
            date_text = f"{day.month} 月 {day.day} 日 · {config.WEEKDAY_SHORT[day.weekday()]}"
        except ValueError:
            date_text = entry.date
        top.addWidget(make_label(date_text, size=11, weight=600, color=theme.PRIMARY))
        top.addStretch(1)
        mood = config.MOOD_MAP.get(entry.mood)
        if mood:
            emoji = QLabel(mood[1])
            emoji.setStyleSheet('font-family: "Segoe UI Emoji"; font-size: 14px;')
            top.addWidget(emoji)
        layout.addLayout(top)
        title = entry.title or "无标题"
        layout.addWidget(make_label(title, size=13, weight=600))
        snippet = entry.content.strip().replace("\n", " ")
        if snippet:
            layout.addWidget(make_label(snippet[:36] + ("…" if len(snippet) > 36 else ""), "Muted"))


class DiaryPage(BasePage):
    def __init__(self, services, context):
        self.current_date = date.today()
        self._mood = ""
        self._dirty = False
        self._loading = False
        self._mood_buttons: dict[str, QPushButton] = {}
        self._cal_year = date.today().year
        self._cal_month = date.today().month
        self._search_timer = QTimer()
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(260)
        super().__init__(services, context)
        self._search_timer.timeout.connect(self._run_search)
        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(900)
        self._autosave.timeout.connect(self.save_now)
        self.load_date(date.today(), force=True)

    # ------------------------------------------------------------ 布局
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 18)
        outer.setSpacing(12)

        self.header = PageHeader("日记", "每天写一点，自动保存，随时可以回来修改。")
        self.date_nav = DateNav(date.today())
        self.date_nav.changed.connect(self._on_date_changed)
        self.header.actions.addWidget(self.date_nav)
        outer.addWidget(self.header)

        body = QHBoxLayout()
        body.setSpacing(10)

        self.list_card = Card(padding=(14, 12, 14, 12), spacing=8)

        cal_head = QHBoxLayout()
        cal_head.setSpacing(4)
        self.cal_prev = make_button("‹", "Ghost")
        self.cal_prev.setFixedSize(24, 24)
        self.cal_prev.setToolTip("上一个月")
        self.cal_prev.clicked.connect(lambda: self._change_month(-1))
        cal_head.addWidget(self.cal_prev)
        self.cal_month_label = make_label("", "Caption")
        self.cal_month_label.setAlignment(Qt.AlignCenter)
        cal_head.addWidget(self.cal_month_label, 1)
        self.cal_next = make_button("›", "Ghost")
        self.cal_next.setFixedSize(24, 24)
        self.cal_next.setToolTip("下一个月")
        self.cal_next.clicked.connect(lambda: self._change_month(1))
        cal_head.addWidget(self.cal_next)
        self.list_card.body.addLayout(cal_head)

        self.diary_calendar = MonthCalendar(cell_height=24)
        self.diary_calendar.clicked.connect(self._on_calendar_click)
        self.list_card.body.addWidget(self.diary_calendar)
        self.list_card.body.addWidget(
            make_label("有小圆点的日子写过日记，点日期直接翻到那天", "Muted", wrap=True)
        )

        self.search_edit = CompositionLineEdit(lambda: self._search_timer.start())
        self.search_edit.setObjectName("SearchBox")
        self.search_edit.setPlaceholderText("搜索日记内容…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.addAction(
            QIcon(icons.icon_pixmap("search", theme.MUTED, 16)), QLineEdit.LeadingPosition
        )
        self.search_edit.textChanged.connect(lambda _text: self._search_timer.start())
        self.list_card.body.addWidget(self.search_edit)
        self.list_caption = make_label("最近记录", "Caption")
        self.list_card.body.addWidget(self.list_caption)
        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.list_widget.itemClicked.connect(self._on_list_item)
        self.list_card.body.addWidget(self.list_widget, 1)
        self.list_count = make_label("", "Muted")
        self.list_card.body.addWidget(self.list_count)
        body.addWidget(self.list_card, 3)

        self.editor_card = Card(padding=(24, 20, 24, 18), spacing=10)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.date_title = make_label("", "H1")
        top.addWidget(self.date_title)
        self.weekday_label = make_label("", "Muted")
        top.addWidget(self.weekday_label)
        self.memory_btn = make_button("这天有记忆点", "TinyGhost", "star")
        self.memory_btn.setToolTip("打开记忆点页看这天的照片和感受")
        self.memory_btn.clicked.connect(self._open_memory)
        self.memory_btn.hide()
        top.addWidget(self.memory_btn)
        top.addStretch(1)
        self.status_label = make_label("", "Muted")
        top.addWidget(self.status_label)
        self.editor_card.body.addLayout(top)

        mood_row = QHBoxLayout()
        mood_row.setSpacing(6)
        mood_row.addWidget(make_label("心情", "Muted"))
        self.mood_group = QButtonGroup(self)
        self.mood_group.setExclusive(False)
        for key, label, emoji, color in config.MOODS:
            button = QPushButton(f"{emoji} {label}")
            button.setObjectName("MoodButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedHeight(34)
            button.setStyleSheet('font-family: "Segoe UI Emoji", "Microsoft YaHei UI";')
            button.clicked.connect(lambda _checked=False, k=key: self._on_mood(k))
            self.mood_group.addButton(button)
            self._mood_buttons[key] = button
            mood_row.addWidget(button)
        mood_row.addStretch(1)
        self.editor_card.body.addLayout(mood_row)

        self.title_edit = CompositionLineEdit(self._on_composition_finished)
        self.title_edit.setObjectName("TitleInput")
        self.title_edit.setPlaceholderText("给今天起个标题…")
        self.title_edit.textChanged.connect(self._on_edit)
        self.editor_card.body.addWidget(self.title_edit)

        self.content_edit = CompositionTextEdit(self._on_composition_finished)
        self.content_edit.setObjectName("DiaryEditor")
        self.content_edit.setPlaceholderText("今天发生了什么？记录一点也好……")
        self.content_edit.textChanged.connect(self._on_edit)
        self.content_edit.setAcceptRichText(False)
        self.editor_card.body.addWidget(self.content_edit, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.word_count = make_label("0 字", "Muted")
        footer.addWidget(self.word_count)
        footer.addStretch(1)
        self.delete_btn = make_button("删除", "Ghost", "trash")
        self.delete_btn.clicked.connect(self._delete_entry)
        self.save_btn = make_button("保存", "Primary")
        self.save_btn.clicked.connect(self.save_now)
        self.save_btn.setToolTip("立即保存（Ctrl + S）；停止输入约 1 秒也会自动保存")
        footer.addWidget(self.delete_btn)
        footer.addWidget(self.save_btn)
        self._save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self._save_shortcut.activated.connect(self.save_now)
        self.editor_card.body.addLayout(footer)
        body.addWidget(self.editor_card, 8)
        outer.addLayout(body, 1)

    # ------------------------------------------------------------ 数据加载
    def load_date(self, day: date, force: bool = False) -> None:
        if not force and self._dirty:
            if not self.save_now():
                self.context.toast("当前日记还未保存完成，已保留在本页，请稍后重试", "error")
                self.date_nav.blockSignals(True)
                self.date_nav.set_date(self.current_date)
                self.date_nav.blockSignals(False)
                return
        self.current_date = day
        self._loading = True
        entry = self.services.diary.load(day)
        self.date_nav.blockSignals(True)
        self.date_nav.set_date(day)
        self.date_nav.blockSignals(False)
        self.date_title.setText(f"{day.month} 月 {day.day} 日")
        self.weekday_label.setText(config.WEEKDAY_NAMES[day.weekday()])
        if entry:
            self.title_edit.setText(entry.title)
            self.content_edit.setPlainText(entry.content)
            self._mood = entry.mood
            self.status_label.setText(f"已保存 {entry.updated_at[11:16]}" if entry.updated_at else "已保存")
            self.status_label.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px;")
        else:
            self.title_edit.clear()
            self.content_edit.clear()
            self._mood = ""
            self.status_label.setText("尚未记录")
            self.status_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self._sync_mood_buttons()
        self._dirty = False
        self._loading = False
        self._update_word_count()
        self.delete_btn.setEnabled(bool(entry and (entry.title or entry.content or entry.mood)))
        self._sync_memory_link(day)
        self._refresh_list()
        self._select_current_in_list()

    def _on_date_changed(self, day: date) -> None:
        self.context.set_date(day)
        self.load_date(day)

    def set_date(self, day: date) -> None:
        self.context.set_date(day)
        self.load_date(day)

    def prefill_title(self, text: str) -> None:
        """命令面板「用关键词写日记」：只填空白标题，不覆盖已写内容。"""
        if not self.title_edit.text().strip():
            self.title_edit.setText(text)
            self._on_edit()

    # ------------------------------------------------------------ 保存
    def _on_composition_finished(self) -> None:
        """一次中文组合结束（上屏或取消）后，补启动自动保存。"""
        self._on_edit()

    def _on_edit(self) -> None:
        if self._loading:
            return
        if self.title_edit.is_composing() or self.content_edit.is_composing():
            # 拼音串还在预编辑，此刻 textChanged 的内容不是最终正文
            return
        self._dirty = True
        self.status_label.setText("未保存")
        self.status_label.setStyleSheet(f"color: {theme.WARNING_TEXT}; font-size: 12px;")
        self._update_word_count()
        self._autosave.start()

    def _on_mood(self, key: str) -> None:
        if self._loading:
            return
        if self._mood == key:
            self._mood = ""
        else:
            self._mood = key
        self._sync_mood_buttons()
        self._dirty = True
        self.status_label.setText("未保存")
        self.status_label.setStyleSheet(f"color: {theme.WARNING_TEXT}; font-size: 12px;")
        self._autosave.start()

    def _sync_mood_buttons(self) -> None:
        for key, button in self._mood_buttons.items():
            button.setChecked(key == self._mood)

    def _update_word_count(self) -> None:
        text = self.content_edit.toPlainText()
        count = len("".join(text.split()))
        self.word_count.setText(f"{count} 字")

    def save_now(self) -> bool:
        if self._loading:
            return True
        if self.title_edit.is_composing() or self.content_edit.is_composing():
            # 双保险：即便计时器恰好在组合中到期，也不能把预编辑文本写进数据库
            self._autosave.start()
            return False
        if not self._dirty:
            return True
        self.status_label.setText("保存中…")
        try:
            kept = self.services.diary.save(
                self.current_date,
                self.title_edit.text(),
                self.content_edit.toPlainText(),
                self._mood,
            )
        except Exception as exc:  # 磁盘异常等
            self.status_label.setText(f"保存失败：{exc}")
            self.status_label.setStyleSheet(f"color: {theme.DANGER_TEXT}; font-size: 12px;")
            self._dirty = True
            return False
        self._dirty = False
        self.status_label.setText(f"已保存 {datetime.now().strftime('%H:%M')}" if kept else "已清空")
        self.status_label.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px;")
        self.delete_btn.setEnabled(bool(kept))
        self._refresh_list()
        self.context.notify()
        self._select_current_in_list()
        return True

    def flush(self) -> bool:
        if self._dirty:
            return self.save_now()
        return True

    def _delete_entry(self) -> None:
        if not ConfirmDialog.ask(
            self,
            "删除这篇日记？",
            f"{human_date(self.current_date)} 的日记会先进入回收站，之后仍可恢复。",
            "删除",
        ):
            return
        trash_id = self.services.diary.delete(self.current_date)
        self._dirty = False
        self.load_date(self.current_date, force=True)
        self.context.notify_deleted("日记已删除", trash_id)

    # ------------------------------------------------------------ 列表与搜索
    def _refresh_list(self) -> None:
        keyword = self.search_edit.text().strip()
        entries = self.services.diary.search(keyword) if keyword else self.services.diary.recent(50)
        self.list_widget.clear()
        for entry in entries:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 82))
            item.setData(Qt.UserRole, entry.date)
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, DiaryListItem(entry))
        if keyword:
            self.list_caption.setText(f"搜索结果 · {len(entries)} 条")
        else:
            self.list_caption.setText("最近记录")
        total = self.services.diary.count()
        self.list_count.setText(f"共 {total} 篇日记")
        self._refresh_calendar()
        self._select_current_in_list()

    # ------------------------------------------------------------ 月历
    def _refresh_calendar(self) -> None:
        self.cal_month_label.setText(f"{self._cal_year} 年 {self._cal_month} 月")
        self.diary_calendar.set_month(self._cal_year, self._cal_month)
        self.diary_calendar.set_marks(
            self.services.diary.dates_in_month(self._cal_year, self._cal_month)
        )
        self.diary_calendar.set_selected(self.current_date)

    def _change_month(self, delta: int) -> None:
        year, month = self._cal_year, self._cal_month + delta
        if month < 1:
            year, month = year - 1, 12
        elif month > 12:
            year, month = year + 1, 1
        self._cal_year, self._cal_month = year, month
        self._refresh_calendar()

    def _on_calendar_click(self, day: date) -> None:
        if (day.year, day.month) != (self._cal_year, self._cal_month):
            self._cal_year, self._cal_month = day.year, day.month
            self._refresh_calendar()
        if day != self.current_date:
            self.flush()
            self.load_date(day)

    def _sync_memory_link(self, day: date) -> None:
        """当天有记忆点才显示入口；没有时什么都不显示，不强调「这天没记」。"""
        memory_service = getattr(self.services, "memory", None)
        memory = memory_service.load(day) if memory_service is not None else None
        has_memory = bool(memory and not memory.is_empty)
        self.memory_btn.setVisible(has_memory)
        if has_memory:
            count = len(memory.media)
            self.memory_btn.setText(f"这天有记忆点 · {count} 项" if count else "这天有记忆点")

    def _open_memory(self) -> None:
        if not self.flush():
            return
        self.context.open_memory(self.current_date)

    def _select_current_in_list(self) -> None:
        for index in range(self.list_widget.count()):
            item = self.list_widget.item(index)
            if item.data(Qt.UserRole) == self.current_date.isoformat():
                self.list_widget.setCurrentItem(item)
                return
        self.list_widget.clearSelection()

    def _on_list_item(self, item: QListWidgetItem) -> None:
        value = item.data(Qt.UserRole)
        if not value:
            return
        day = date.fromisoformat(value)
        if day != self.current_date:
            self.flush()
            self.load_date(day)

    def _run_search(self) -> None:
        if self.search_edit.is_composing():
            self._search_timer.start()
            return
        self._refresh_list()

    # ------------------------------------------------------------ 刷新（外部数据变化）
    def refresh(self) -> None:
        self._refresh_list()
        if not self._dirty:
            entry = self.services.diary.load(self.current_date)
            stored = (
                (entry.title, entry.content, entry.mood)
                if entry is not None
                else ("", "", "")
            )
            editor = (
                self.title_edit.text(),
                self.content_edit.toPlainText(),
                self._mood,
            )
            if stored != editor:
                self.load_date(self.current_date, force=True)
