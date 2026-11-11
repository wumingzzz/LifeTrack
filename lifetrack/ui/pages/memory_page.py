"""记忆点页：一天一条，放照片/视频、写当时的感受。

设计取舍（与日记页的分工）：
- 日记是「每天都在写」的连续记录，记忆点是「挑出来值得记住的那几天」；
- 两者按日期一一对应，但各有独立入口，互不污染：在记忆点页可以直接跳去写
  当天日记，在日记页看到当天有记忆点时给一个入口，不额外强调「这天没记忆点」；
- 媒体文件复制进 data/media，数据库只存相对路径，整目录拷走即可迁移。
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PyQt5.QtCore import QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QImageReader,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PyQt5.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QShortcut,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ... import config
from ...models import MemoryMedia
from ...utils import human_date, month_bounds
from .. import theme
from ..components import (
    Card,
    ConfirmDialog,
    DateNav,
    PageHeader,
    clear_layout,
    make_button,
    make_label,
)
from ..ime_widgets import CompositionLineEdit, CompositionTextEdit
from ..month_calendar import MonthCalendar
from .base import BasePage

_MAX_MEDIA_BYTES = 500 * 1024 * 1024
_PREVIEW_CACHE: dict[tuple[str, float, int, int], QPixmap] = {}
_PREVIEW_ORDER: list[tuple[str, float, int, int]] = []


def _preview_pixmap(path: Path, width: int, height: int) -> QPixmap:
    """按目标尺寸解码，避免把 6000px 的原图整张读进内存。"""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return QPixmap()
    key = (str(path), mtime, width, height)
    cached = _PREVIEW_CACHE.get(key)
    if cached is not None:
        return cached
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and size.width() > 0:
        target = size.scaled(
            QSize(max(1, width * 2), max(1, height * 2)), Qt.KeepAspectRatio
        )
        reader.setScaledSize(target)
    image = reader.read()
    pixmap = QPixmap.fromImage(image) if not image.isNull() else QPixmap()
    if len(_PREVIEW_ORDER) > 64:
        oldest = _PREVIEW_ORDER.pop(0)
        _PREVIEW_CACHE.pop(oldest, None)
    _PREVIEW_CACHE[key] = pixmap
    _PREVIEW_ORDER.append(key)
    return pixmap


class ThumbPreview(QWidget):
    """圆角缩略图：图片按 cover 裁切，视频与缺失文件画占位。"""

    def __init__(self, path: Path | None, is_video: bool, parent=None):
        super().__init__(parent)
        self._path = path
        self._is_video = is_video
        self._pixmap = QPixmap()
        self.setMinimumHeight(110)
        self.setFixedHeight(118)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._load()

    def _load(self) -> None:
        if self._is_video or self._path is None:
            return
        self._pixmap = _preview_pixmap(self._path, max(180, self.width()), 104)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._is_video:
            self._load()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        rect = self.rect()
        shape = QPainterPath()
        shape.addRoundedRect(0.5, 0.5, rect.width() - 1, rect.height() - 1, 8, 8)
        painter.setClipPath(shape)
        painter.fillRect(rect, QColor("#F2F5FB"))

        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            x = max(0, (scaled.width() - rect.width()) // 2)
            y = max(0, (scaled.height() - rect.height()) // 2)
            painter.drawPixmap(
                0, 0, scaled.copy(x, y, rect.width(), rect.height())
            )
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#E8EDF7"))
            painter.drawRoundedRect(rect, 8, 8)
            if self._is_video:
                cx, cy = rect.width() / 2, rect.height() / 2
                painter.setBrush(QColor(theme.PRIMARY))
                triangle = QPainterPath()
                triangle.moveTo(cx - 6, cy - 9)
                triangle.lineTo(cx + 10, cy)
                triangle.lineTo(cx - 6, cy + 9)
                triangle.closeSubpath()
                painter.drawPath(triangle)
            else:
                painter.setPen(QColor(theme.MUTED))
                font = QFont(self.font())
                font.setPixelSize(11)
                painter.setFont(font)
                painter.drawText(rect, Qt.AlignCenter, "无法预览")

        if self._is_video:
            badge = QRectF(8, 8, 42, 20)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 235))
            painter.drawRoundedRect(badge, 6, 6)
            painter.setPen(QColor(theme.PRIMARY_700))
            font = QFont(self.font())
            font.setPixelSize(11)
            painter.setFont(font)
            painter.drawText(badge, Qt.AlignCenter, "视频")
        painter.end()


class MediaTile(QFrame):
    removed = pyqtSignal(int)
    captionChanged = pyqtSignal(int, str)

    def __init__(self, media: MemoryMedia, path: Path | None, parent=None):
        super().__init__(parent)
        self.media = media
        self.path = path
        self.setObjectName("MediaTile")
        self.setMinimumWidth(150)
        self.setFixedHeight(150)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        preview = ThumbPreview(path, media.is_video, self)
        preview.setToolTip(media.rel_path)
        layout.addWidget(preview)

        row = QHBoxLayout()
        row.setSpacing(4)
        self.caption = QLineEdit(media.caption)
        self.caption.setPlaceholderText("加一句说明（可选）")
        self.caption.setStyleSheet(
            f"QLineEdit {{ border: none; background: transparent; padding: 0 2px;"
            f" font-size: 12px; color: {theme.TEXT_SECONDARY}; }}"
            f" QLineEdit:focus {{ border-bottom: 1px solid {theme.PRIMARY}; }}"
        )
        self.caption.editingFinished.connect(
            lambda m=media.id, e=self.caption: self.captionChanged.emit(m, e.text())
        )
        row.addWidget(self.caption, 1)
        remove = make_button("移除", "TinyGhost")
        remove.setToolTip("从记忆点移除，文件会移到 data/media/_removed")
        remove.clicked.connect(lambda _c=False, m=media.id: self.removed.emit(m))
        row.addWidget(remove)
        layout.addLayout(row)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.open_file()
        super().mouseDoubleClickEvent(event)

    def open_file(self) -> None:
        if self.path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))


class MediaDropArea(QScrollArea):
    """媒体网格容器：接受拖放文件，空的时候给出文字引导。"""

    filesDropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("MediaDrop")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(
            "QScrollArea#MediaDrop { background: transparent; border: none; }"
        )
        self.viewport().setAcceptDrops(True)
        self.setAcceptDrops(True)
        self.setMinimumHeight(150)

    def _has_media(self, event) -> bool:
        if not event.mimeData().hasUrls():
            return False
        for url in event.mimeData().urls():
            if url.isLocalFile():
                suffix = Path(url.toLocalFile()).suffix.lower()
                if suffix in {
                    ".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp",
                    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".wmv", ".webm",
                }:
                    return True
        return False

    def dragEnterEvent(self, event) -> None:
        if self._has_media(event):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if self._has_media(event):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        if not self._has_media(event):
            super().dropEvent(event)
            return
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        event.acceptProposedAction()
        self.filesDropped.emit(paths)


class MemoryPage(BasePage):
    def __init__(self, services, context):
        self.current_date = date.today()
        self._mood = ""
        self._dirty = False
        self._loading = False
        self._media_tiles: list[MediaTile] = []
        self._mood_buttons: dict[str, QPushButton] = {}
        self._cal_year = date.today().year
        self._cal_month = date.today().month
        super().__init__(services, context)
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

        self.header = PageHeader("记忆点", "挑出真正值得记住的日子。")
        self.date_nav = DateNav(date.today())
        self.date_nav.changed.connect(self._on_date_changed)
        self.header.actions.addWidget(self.date_nav)
        outer.addWidget(self.header)

        body = QHBoxLayout()
        body.setSpacing(10)

        # -------- 左：月历 + 最近记忆点
        self.side_card = Card(padding=(14, 12, 14, 12), spacing=8)
        month_row = QHBoxLayout()
        month_row.setSpacing(4)
        self.prev_btn = make_button("‹", "Ghost")
        self.prev_btn.setFixedSize(26, 26)
        self.prev_btn.setToolTip("上一个月")
        self.prev_btn.clicked.connect(lambda: self._change_month(-1))
        month_row.addWidget(self.prev_btn)
        self.month_label = make_label("", "Caption")
        self.month_label.setAlignment(Qt.AlignCenter)
        month_row.addWidget(self.month_label, 1)
        self.next_btn = make_button("›", "Ghost")
        self.next_btn.setFixedSize(26, 26)
        self.next_btn.setToolTip("下一个月")
        self.next_btn.clicked.connect(lambda: self._change_month(1))
        month_row.addWidget(self.next_btn)
        self.side_card.body.addLayout(month_row)

        self.calendar = MonthCalendar()
        self.calendar.clicked.connect(self._on_calendar_click)
        self.side_card.body.addWidget(self.calendar)
        self.side_card.body.addWidget(
            make_label("有记忆点的日子会标一个小圆点", "Muted", wrap=True)
        )

        self.side_card.body.addWidget(make_label("最近的记忆点", "Caption"))
        self.recent_list = QListWidget()
        self.recent_list.setSpacing(2)
        self.recent_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.recent_list.itemClicked.connect(self._on_recent_item)
        self.side_card.body.addWidget(self.recent_list, 1)
        self.recent_count = make_label("", "Muted")
        self.side_card.body.addWidget(self.recent_count)
        body.addWidget(self.side_card, 3)

        # -------- 右：当天记忆点
        self.editor_card = Card(padding=(24, 18, 24, 16), spacing=9)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.date_title = make_label("", "H1")
        top.addWidget(self.date_title)
        self.weekday_label = make_label("", "Muted")
        top.addWidget(self.weekday_label)
        top.addStretch(1)
        self.status_label = make_label("", "Muted")
        top.addWidget(self.status_label)
        self.editor_card.body.addLayout(top)

        mood_row = QHBoxLayout()
        mood_row.setSpacing(6)
        mood_row.addWidget(make_label("心情", "Muted"))
        self.mood_group = QButtonGroup(self)
        self.mood_group.setExclusive(False)
        for key, label, emoji, _color in config.MOODS:
            button = QPushButton(f"{emoji} {label}")
            button.setObjectName("MoodButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedHeight(32)
            button.setStyleSheet('font-family: "Segoe UI Emoji", "Microsoft YaHei UI";')
            button.clicked.connect(lambda _checked=False, k=key: self._on_mood(k))
            self.mood_group.addButton(button)
            self._mood_buttons[key] = button
            mood_row.addWidget(button)
        mood_row.addStretch(1)
        self.editor_card.body.addLayout(mood_row)

        self.title_edit = CompositionLineEdit(self._on_edit)
        self.title_edit.setObjectName("TitleInput")
        self.title_edit.setPlaceholderText("给这一天起个名字（可选）…")
        self.title_edit.textChanged.connect(self._on_edit)
        self.editor_card.body.addWidget(self.title_edit)

        self.feeling_edit = CompositionTextEdit(self._on_edit)
        self.feeling_edit.setObjectName("DiaryEditor")
        self.feeling_edit.setPlaceholderText("这天为什么值得记住？当时是什么感受……")
        self.feeling_edit.setAcceptRichText(False)
        self.feeling_edit.setMinimumHeight(104)
        self.feeling_edit.textChanged.connect(self._on_edit)
        self.editor_card.body.addWidget(self.feeling_edit)

        media_head = QHBoxLayout()
        media_head.setSpacing(8)
        media_head.addWidget(make_label("照片与视频", "Caption"))
        self.media_count = make_label("", "Muted")
        media_head.addWidget(self.media_count)
        media_head.addStretch(1)
        self.add_top_btn = make_button("添加照片/视频", "Secondary", "plus")
        self.add_top_btn.clicked.connect(self._add_media)
        media_head.addWidget(self.add_top_btn)
        self.editor_card.body.addLayout(media_head)

        self.media_area = MediaDropArea()
        self.media_area.filesDropped.connect(self._add_paths)
        self.media_host = QWidget()
        self.media_host.setStyleSheet("background: transparent;")
        self.media_grid = QGridLayout(self.media_host)
        self.media_grid.setContentsMargins(0, 0, 0, 0)
        self.media_grid.setHorizontalSpacing(8)
        self.media_grid.setVerticalSpacing(8)
        for col in range(3):
            self.media_grid.setColumnStretch(col, 1)
        self.media_area.setWidget(self.media_host)
        self.editor_card.body.addWidget(self.media_area, 1)

        self.media_empty = make_label(
            "这一天还没有照片或视频。点「添加照片/视频」，或把文件拖到上面。",
            "Muted",
            wrap=True,
        )
        self.media_empty.setAlignment(Qt.AlignCenter)
        self.editor_card.body.addWidget(self.media_empty)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.delete_btn = make_button("删除这天的记忆点", "Ghost", "trash")
        self.delete_btn.clicked.connect(self._delete_memory)
        footer.addWidget(self.delete_btn)
        self.diary_btn = make_button("写这天日记", "Secondary", "book")
        self.diary_btn.setToolTip("跳到日记页，写这一天")
        self.diary_btn.clicked.connect(self._open_diary)
        footer.addWidget(self.diary_btn)
        footer.addStretch(1)
        self.word_count = make_label("0 字", "Muted")
        footer.addWidget(self.word_count)
        self.save_btn = make_button("保存", "Primary")
        self.save_btn.clicked.connect(self.save_now)
        footer.addWidget(self.save_btn)
        self.editor_card.body.addLayout(footer)
        body.addWidget(self.editor_card, 8)
        outer.addLayout(body, 1)

        self._save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        self._save_shortcut.activated.connect(self.save_now)

    # ------------------------------------------------------------ 数据加载
    def load_date(self, day: date, force: bool = False) -> None:
        if not force and self._dirty:
            if not self.save_now():
                self.context.toast("当前记忆点还未保存，已保留在本页", "error")
                self.date_nav.blockSignals(True)
                self.date_nav.set_date(self.current_date)
                self.date_nav.blockSignals(False)
                return
        self.current_date = day
        self._loading = True
        memory = self.services.memory.load(day)
        self.date_nav.blockSignals(True)
        self.date_nav.set_date(day)
        self.date_nav.blockSignals(False)
        self.date_title.setText(f"{day.year} 年 {day.month} 月 {day.day} 日")
        self.weekday_label.setText(config.WEEKDAY_NAMES[day.weekday()])
        if memory is not None and not memory.is_empty:
            self.title_edit.setText(memory.title)
            self.feeling_edit.setPlainText(memory.feeling)
            self._mood = memory.mood
            stamp = memory.updated_at[11:16] if len(memory.updated_at) >= 16 else ""
            self.status_label.setText(f"已保存 {stamp}" if stamp else "已保存")
            self.status_label.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px;")
        else:
            self.title_edit.clear()
            self.feeling_edit.clear()
            self._mood = ""
            self.status_label.setText("尚未记录")
            self.status_label.setStyleSheet(f"color: {theme.MUTED}; font-size: 12px;")
        self._sync_mood_buttons()
        self._rebuild_media(memory.media if memory is not None else [])
        self._dirty = False
        self._loading = False
        self._update_word_count()
        self.delete_btn.setEnabled(bool(memory is not None and not memory.is_empty))
        has_diary = self.services.diary.has_entry(day)
        self.diary_btn.setToolTip("查看这天的日记" if has_diary else "跳到日记页，写这一天")
        self._select_calendar_month(day)
        self._refresh_calendar()
        self._refresh_recent()
        self._select_recent(day)

    def _on_date_changed(self, day: date) -> None:
        self.context.set_date(day)
        self.load_date(day)

    def set_date(self, day: date) -> None:
        self.context.set_date(day)
        self.load_date(day)

    # ------------------------------------------------------------ 媒体
    def _rebuild_media(self, items: list[MemoryMedia]) -> None:
        clear_layout(self.media_grid)
        self._media_tiles = []
        for index, media in enumerate(items):
            path = self.services.memory.path_for(media)
            tile = MediaTile(media, path)
            tile.removed.connect(self._remove_media)
            tile.captionChanged.connect(self._save_caption)
            tile.setToolTip(media.rel_path)
            self.media_grid.addWidget(tile, index // 3, index % 3)
            self._media_tiles.append(tile)
        for row in range(self.media_grid.rowCount()):
            self.media_grid.setRowStretch(row, 0)
        self.media_grid.setAlignment(Qt.AlignTop)
        self.media_area.setVisible(bool(items))
        self.media_empty.setVisible(not items)
        if items:
            photos = sum(1 for item in items if not item.is_video)
            videos = len(items) - photos
            parts = []
            if photos:
                parts.append(f"{photos} 张照片")
            if videos:
                parts.append(f"{videos} 个视频")
            self.media_count.setText(" · ".join(parts))
        else:
            self.media_count.setText("")

    def _add_media(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "添加照片或视频",
            str(Path.home()),
            "图片与视频 (*.jpg *.jpeg *.png *.bmp *.gif *.webp "
            "*.mp4 *.mov *.m4v *.avi *.mkv *.wmv *.webm)",
        )
        if paths:
            self._add_paths(paths)

    def _add_paths(self, paths: list[str]) -> None:
        # 加完媒体要重载当天数据，先把未保存的正文落库，否则会被旧值覆盖
        if not self.flush():
            self.context.toast("正文还在输入中，请稍后再添加", "info")
            return
        accepted = []
        oversized = []
        for path in paths:
            try:
                if Path(path).stat().st_size > _MAX_MEDIA_BYTES:
                    oversized.append(Path(path).name)
                    continue
            except OSError:
                continue
            accepted.append(path)
        if not accepted:
            if oversized:
                self.context.toast("文件超过 500 MB，请先压缩再添加", "error")
            return
        added, errors = self.services.memory.add_files(self.current_date, accepted)
        if added:
            self.context.notify(f"已添加 {len(added)} 个文件")
        if oversized:
            errors.append(("、".join(oversized), "超过 500 MB"))
        if errors:
            first = errors[0]
            more = f" 等 {len(errors)} 个文件" if len(errors) > 1 else ""
            self.context.toast(f"{first[0]}：{first[1]}{more}", "error")
        self.load_date(self.current_date, force=True)

    def _remove_media(self, media_id: int) -> None:
        if not ConfirmDialog.ask(
            self,
            "移除这个文件？",
            "会从这天的记忆点里移除，文件移到 data/media/_removed，仍可找回。",
            "移除",
        ):
            return
        if not self.flush():
            self.context.toast("正文还在输入中，请稍后再试", "info")
            return
        if self.services.memory.remove_media(media_id):
            self.context.notify("已移除")
            self.load_date(self.current_date, force=True)
        else:
            self.context.toast("这个文件已经不在了", "error")

    def _save_caption(self, media_id: int, text: str) -> None:
        self.services.memory.set_caption(media_id, text)
        self.context.notify()

    # ------------------------------------------------------------ 保存
    def _on_edit(self) -> None:
        if self._loading:
            return
        self._dirty = True
        self.status_label.setText("未保存")
        self.status_label.setStyleSheet(f"color: {theme.WARNING_TEXT}; font-size: 12px;")
        self._update_word_count()
        self._autosave.start()

    def _on_mood(self, key: str) -> None:
        if self._loading:
            return
        self._mood = "" if self._mood == key else key
        self._sync_mood_buttons()
        self._dirty = True
        self.status_label.setText("未保存")
        self.status_label.setStyleSheet(f"color: {theme.WARNING_TEXT}; font-size: 12px;")
        self._autosave.start()

    def _sync_mood_buttons(self) -> None:
        for key, button in self._mood_buttons.items():
            button.setChecked(key == self._mood)

    def _update_word_count(self) -> None:
        text = self.feeling_edit.toPlainText()
        self.word_count.setText(f"{len(''.join(text.split()))} 字")

    def save_now(self) -> bool:
        if self._loading:
            return True
        if self.title_edit.is_composing() or self.feeling_edit.is_composing():
            # 拼音串还在预编辑，此刻写库会把半截拼音存进去
            self._autosave.start()
            return False
        for tile in self._media_tiles:
            if tile.caption.text().strip() != tile.media.caption.strip():
                self.services.memory.set_caption(tile.media.id, tile.caption.text())
        if not self._dirty:
            return True
        self.status_label.setText("保存中…")
        try:
            kept = self.services.memory.save(
                self.current_date,
                self.title_edit.text(),
                self.feeling_edit.toPlainText(),
                self._mood,
            )
        except Exception as exc:
            self.status_label.setText(f"保存失败：{exc}")
            self.status_label.setStyleSheet(f"color: {theme.DANGER_TEXT}; font-size: 12px;")
            self._dirty = True
            return False
        self._dirty = False
        self.status_label.setText(
            f"已保存 {datetime.now().strftime('%H:%M')}" if kept else "已清空"
        )
        self.status_label.setStyleSheet(f"color: {theme.SUCCESS_TEXT}; font-size: 12px;")
        self.delete_btn.setEnabled(bool(kept))
        self.context.notify()
        self._refresh_calendar()
        self._refresh_recent()
        return True

    def flush(self) -> bool:
        if self._dirty:
            return self.save_now()
        return True

    def _delete_memory(self) -> None:
        if not ConfirmDialog.ask(
            self,
            "删除这天的记忆点？",
            f"{human_date(self.current_date)} 的照片、视频与感受都会被移除，"
            "文件移到 data/media/_removed，仍可找回。",
            "删除",
        ):
            return
        self.services.memory.delete(self.current_date)
        self._dirty = False
        self.load_date(self.current_date, force=True)
        self.context.notify("已删除这天的记忆点")

    def _open_diary(self) -> None:
        if not self.flush():
            return
        self.context.open_diary(self.current_date)

    # ------------------------------------------------------------ 日历与列表
    def _change_month(self, delta: int) -> None:
        year, month = self._cal_year, self._cal_month + delta
        if month < 1:
            year, month = year - 1, 12
        elif month > 12:
            year, month = year + 1, 1
        self._cal_year, self._cal_month = year, month
        self.calendar.set_month(year, month)
        self.month_label.setText(f"{year} 年 {month} 月")
        self._refresh_calendar()

    def _select_calendar_month(self, day: date) -> None:
        if (day.year, day.month) != (self._cal_year, self._cal_month):
            self._cal_year, self._cal_month = day.year, day.month
            self.calendar.set_month(day.year, day.month)
            self.month_label.setText(f"{day.year} 年 {day.month} 月")
        self.calendar.set_selected(day)

    def _refresh_calendar(self) -> None:
        self.month_label.setText(f"{self._cal_year} 年 {self._cal_month} 月")
        start, end = month_bounds(self._cal_year, self._cal_month)
        self.calendar.set_marks(self.services.memory.dates_with_memory(start, end))
        self.calendar.set_selected(self.current_date)

    def _on_calendar_click(self, day: date) -> None:
        if (day.year, day.month) != (self._cal_year, self._cal_month):
            self._cal_year, self._cal_month = day.year, day.month
            self.calendar.set_month(day.year, day.month)
            self._refresh_calendar()
        if day != self.current_date:
            self.load_date(day)

    def _refresh_recent(self) -> None:
        self.recent_list.clear()
        memories = self.services.memory.recent(30)
        for memory in memories:
            day = date.fromisoformat(memory.date)
            title = memory.title.strip() or "未命名"
            count = len(memory.media)
            suffix = f" · {count} 项" if count else ""
            item = QListWidgetItem(
                f"{day.month} 月 {day.day} 日 · {title}{suffix}"
            )
            item.setData(Qt.UserRole, memory.date)
            item.setSizeHint(QSize(0, 32))
            self.recent_list.addItem(item)
        total = self.services.memory.count()
        self.recent_count.setText(f"共 {total} 个记忆点")

    def _select_recent(self, day: date) -> None:
        for index in range(self.recent_list.count()):
            item = self.recent_list.item(index)
            if item.data(Qt.UserRole) == day.isoformat():
                self.recent_list.setCurrentItem(item)
                return
        self.recent_list.clearSelection()

    def _on_recent_item(self, item: QListWidgetItem) -> None:
        value = item.data(Qt.UserRole)
        if value:
            day = date.fromisoformat(value)
            if day != self.current_date:
                self.load_date(day)

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        self._refresh_calendar()
        self._refresh_recent()
        if not self._dirty:
            memory = self.services.memory.load(self.current_date)
            stored = (
                (memory.title, memory.feeling, memory.mood, len(memory.media))
                if memory is not None
                else ("", "", "", 0)
            )
            editor = (
                self.title_edit.text(),
                self.feeling_edit.toPlainText(),
                self._mood,
                len(self._media_tiles),
            )
            if stored != editor:
                self.load_date(self.current_date, force=True)
