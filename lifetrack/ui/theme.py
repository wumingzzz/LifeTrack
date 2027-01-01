"""界面主题：可切换配色（经典深蓝 / 清爽浅色）+ 全局 QSS。

- 配色数据集中在 ``_PALETTES``；``set_theme()`` 在创建任何窗口前调用，
  把选中配色的值写入模块级常量（全项目都通过 ``theme.XXX`` 动态取值）。
- QSS 模板只有一份，侧栏/导航等与配色强相关的颜色也做成占位符，
  保证深浅两套配色下 hover / 选中 / 焦点态都协调。
- 键盘焦点环（WCAG 2.4.7）与表格 hover 是验收断言，任何配色下都必须保留。
"""
from __future__ import annotations

from string import Template

from ..services.preferences import (
    THEME_CHOICES,
    THEME_CLASSIC,
    THEME_DEFAULT,
    THEME_LIGHT,
)

FONT_FAMILY = '"Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif'
# 等宽一族只给「时刻 / 金额」这类需要对齐的数字，不用于正文
FONT_NUM = '"Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace'

# ---------------------------------------------------------------- 配色数据
# 基础色 + 侧栏相关扩展色（QSS 占位符用）
_CLASSIC = {
    "BG": "#EEF2F8",
    "SURFACE": "#FFFFFF",
    "SURFACE_ALT": "#FAFBFE",
    "BORDER": "#DCE3EF",
    "BORDER_SOFT": "#F0F3F9",
    "TEXT": "#18212F",
    "TEXT_SECONDARY": "#46536B",
    "MUTED": "#5A6678",
    "PRIMARY": "#4B7BF0",
    "PRIMARY_600": "#3D6BE0",
    "PRIMARY_700": "#3563D6",
    "PRIMARY_DARK": "#2C55C2",
    "PRIMARY_SOFT": "#EDF2FE",
    "SUCCESS": "#3FB984",
    "SUCCESS_TEXT": "#1E7A54",
    "SUCCESS_SOLID": "#1E7A54",
    "SUCCESS_SOFT": "#E9F7F0",
    "WARNING": "#EFA43C",
    "WARNING_TEXT": "#8A5A12",
    "WARNING_SOFT": "#FEF4E6",
    "DANGER": "#E86A6A",
    "DANGER_TEXT": "#B23C36",
    "DANGER_SOFT": "#FDECEC",
    "PURPLE": "#7C5CFC",
    "SIDEBAR_BG": "#141E33",
    "SIDEBAR_ACTIVE": "#22314F",
    "SIDEBAR_TEXT": "#A9B5C9",
    "SIDEBAR_MUTED": "#99A5B9",
    # 侧栏扩展色
    "BRAND_COLOR": "#FFFFFF",
    "SECTION_COLOR": "#99A5B9",
    "NAV_HOVER_BG": "rgba(255, 255, 255, 0.06)",
    "NAV_HOVER_TEXT": "#E9EEF8",
    "NAV_FOCUS_BG": "rgba(255, 255, 255, 0.12)",
    "NAV_FOCUS_BORDER": "#7FA5F5",
    "NAV_CHECKED_TEXT": "#FFFFFF",
    "SEARCH_BG": "rgba(255, 255, 255, 0.06)",
    "SEARCH_BORDER": "rgba(255, 255, 255, 0.08)",
    "SEARCH_HOVER_BG": "rgba(255, 255, 255, 0.11)",
    "SEARCH_HOVER_BORDER": "rgba(255, 255, 255, 0.16)",
    "FOOTER_BG": "#1B2740",
    "FOOTER_BORDER": "#1B2740",
}

_CHART_CLASSIC = [
    "#4B7BF0", "#7C5CFC", "#2FA8A0", "#56C596",
    "#F5A623", "#F2716B", "#8B94A7", "#5AA9E6",
]

_LIGHT = {
    "BG": "#F4F6FB",
    "SURFACE": "#FFFFFF",
    "SURFACE_ALT": "#F8FAFD",
    "BORDER": "#E6EBF4",
    "BORDER_SOFT": "#EFF2F8",
    "TEXT": "#0F172A",
    "TEXT_SECONDARY": "#475569",
    "MUTED": "#5F6E86",
    "PRIMARY": "#3F6DF6",
    "PRIMARY_600": "#2F5CE6",
    "PRIMARY_700": "#2648BF",
    "PRIMARY_DARK": "#1E3AA0",
    "PRIMARY_SOFT": "#EDF2FF",
    "SUCCESS": "#34B27B",
    "SUCCESS_TEXT": "#1C7A55",
    "SUCCESS_SOLID": "#1C7A55",
    "SUCCESS_SOFT": "#E7F6EF",
    "WARNING": "#F0A23A",
    "WARNING_TEXT": "#8A5A12",
    "WARNING_SOFT": "#FEF4E6",
    "DANGER": "#E86464",
    "DANGER_TEXT": "#B23C36",
    "DANGER_SOFT": "#FDEDED",
    "PURPLE": "#7B5CFA",
    "SIDEBAR_BG": "#FFFFFF",
    "SIDEBAR_ACTIVE": "#EAF1FF",
    "SIDEBAR_TEXT": "#55627A",
    "SIDEBAR_MUTED": "#8994A8",
    # 侧栏扩展色
    "BRAND_COLOR": "#0F172A",
    "SECTION_COLOR": "#9AA5B8",
    "NAV_HOVER_BG": "#F4F7FC",
    "NAV_HOVER_TEXT": "#0F172A",
    "NAV_FOCUS_BG": "#EFF4FF",
    "NAV_FOCUS_BORDER": "#3F6DF6",
    "NAV_CHECKED_TEXT": "#2648BF",
    "SEARCH_BG": "#F5F8FD",
    "SEARCH_BORDER": "#E9EEF7",
    "SEARCH_HOVER_BG": "#EEF3FB",
    "SEARCH_HOVER_BORDER": "#DCE5F4",
    "FOOTER_BG": "#F5F8FD",
    "FOOTER_BORDER": "#E9EEF7",
}

_CHART_LIGHT = [
    "#3F6DF6", "#7B5CFA", "#2AA39A", "#4EC08D",
    "#F2A03D", "#EC6E68", "#7E89A0", "#57A6E8",
]

_PALETTES = {
    THEME_CLASSIC: (_CLASSIC, _CHART_CLASSIC),
    THEME_LIGHT: (_LIGHT, _CHART_LIGHT),
}

_active_theme = THEME_DEFAULT
globals().update(_PALETTES[_active_theme][0])
CHART_COLORS = list(_PALETTES[_active_theme][1])


def set_theme(name: str) -> str:
    """切换配色并写入模块常量。必须在创建任何窗口/图标之前调用。"""
    global _active_theme, CHART_COLORS
    if name not in THEME_CHOICES:
        name = THEME_DEFAULT
    _active_theme = name
    palette, chart = _PALETTES[name]
    globals().update(palette)
    CHART_COLORS = list(chart)
    return _active_theme


def active_theme() -> str:
    return _active_theme


# ---------------------------------------------------------------- 全局 QSS
_QSS = Template(
    """
* {
    font-family: $FONT_FAMILY;
    outline: none;
}
QWidget {
    color: $TEXT;
    font-size: 13px;
}
QMainWindow, QWidget#Root, QWidget#PageBody {
    background: $BG;
}
QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
    border: none;
}
QLabel { background: transparent; }
QLabel#H1 { font-size: 26px; font-weight: 700; color: $TEXT; }
QLabel#H2 { font-size: 15px; font-weight: 700; color: $TEXT; }
QLabel#H3 { font-size: 13px; font-weight: 600; color: $TEXT; }
QLabel#Muted { color: $MUTED; font-size: 12px; }
QLabel#Secondary { color: $TEXT_SECONDARY; font-size: 12px; }
QLabel#Caption { color: $TEXT_SECONDARY; font-size: 13px; font-weight: 600; }
QLabel#StatValue { font-size: 25px; font-weight: 700; color: $TEXT; }
QLabel#StatValueSmall { font-size: 17px; font-weight: 700; color: $TEXT; }
QLabel#ErrorText { color: $DANGER_TEXT; font-size: 12px; }
QLabel#SidebarBrand { color: $BRAND_COLOR; font-size: 16px; font-weight: 700; }
QLabel#SidebarTagline { color: $SIDEBAR_MUTED; font-size: 11px; }
QLabel#SidebarSection { color: $SECTION_COLOR; font-size: 11px; font-weight: 600; letter-spacing: 1px; }

QFrame#Card {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 16px;
}
QFrame#Card:hover { border-color: $PRIMARY_SOFT; }
QFrame#SoftCard {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER_SOFT;
    border-radius: 12px;
}
QFrame#Sidebar { background: $SIDEBAR_BG; border: none; border-right: 1px solid $BORDER; }
QFrame#Divider { background: $BORDER_SOFT; border: none; max-height: 1px; min-height: 1px; }
QFrame#VerticalDivider { background: $BORDER_SOFT; border: none; max-width: 1px; min-width: 1px; }
QFrame#AccentBar { border: none; border-radius: 2px; }

/* ---------------- 侧边栏 ---------------- */
QPushButton#NavButton {
    background: transparent;
    border: none;
    color: $SIDEBAR_TEXT;
    text-align: left;
    padding: 8px 12px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 500;
}
QPushButton#NavButton:hover { background: $NAV_HOVER_BG; color: $NAV_HOVER_TEXT; }
QPushButton#NavButton:focus { background: $NAV_FOCUS_BG; border: 1px solid $NAV_FOCUS_BORDER; }
QPushButton#NavButton:checked {
    background: $SIDEBAR_ACTIVE;
    color: $NAV_CHECKED_TEXT;
    font-weight: 600;
}
QPushButton#SidebarSearch {
    background: $SEARCH_BG;
    border: 1px solid $SEARCH_BORDER;
    border-radius: 10px;
    text-align: left;
    padding: 0 2px;
}
QPushButton#SidebarSearch:hover {
    background: $SEARCH_HOVER_BG;
    border-color: $SEARCH_HOVER_BORDER;
}
QPushButton#SidebarSearch:focus { border: 1px solid $NAV_FOCUS_BORDER; }

/* ---------------- 按钮 ---------------- */
QPushButton {
    background: transparent;
    border: none;
    color: $TEXT;
}
QPushButton#Primary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 $PRIMARY, stop:1 $PRIMARY_600);
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    min-height: 34px;
    padding: 0 16px;
    font-weight: 600;
}
QPushButton#Primary:hover { background: $PRIMARY_600; }
QPushButton#Primary:pressed { background: $PRIMARY_DARK; }
QPushButton#Primary:focus { border: 1px solid #FFFFFF; }
QPushButton#Primary:disabled { background: #E6EBF6; color: #A6B0C3; }
QPushButton#Secondary {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 10px;
    min-height: 34px;
    padding: 0 14px;
    color: $TEXT_SECONDARY;
    font-weight: 500;
}
QPushButton#Secondary:hover { border-color: $PRIMARY; color: $PRIMARY_700; }
QPushButton#Secondary:focus { border-color: $PRIMARY; }
QPushButton#Secondary:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Secondary:disabled { background: #F7F8FB; border-color: #E8EDF4; color: #A6B0C3; }
QPushButton#Ghost {
    background: transparent;
    border: none;
    color: $TEXT_SECONDARY;
    min-height: 30px;
    padding: 0 10px;
    border-radius: 8px;
    font-weight: 500;
}
QPushButton#Ghost:hover { background: $PRIMARY_SOFT; color: $PRIMARY_700; }
QPushButton#Ghost:focus { background: $PRIMARY_SOFT; color: $PRIMARY_700; }
QPushButton#Danger {
    background: $DANGER_SOFT;
    color: $DANGER_TEXT;
    border: none;
    border-radius: 10px;
    min-height: 34px;
    padding: 0 16px;
    font-weight: 600;
}
QPushButton#Danger:focus { border: 1px solid $DANGER_TEXT; }
QPushButton#Danger:hover { background: #FBDDDD; }
QPushButton#IconButton {
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 5px;
}
QPushButton#IconButton:hover { background: $PRIMARY_SOFT; }
QPushButton#IconButton:focus { background: $PRIMARY_SOFT; border: 1px solid $PRIMARY; }
QPushButton#IconButton:pressed { background: #E2EAF9; }
QPushButton#Segment {
    background: transparent;
    border: none;
    border-radius: 8px;
    min-height: 28px;
    padding: 0 12px;
    color: $TEXT_SECONDARY;
    font-weight: 500;
}
QPushButton#Segment:hover { color: $TEXT; }
QPushButton#Segment:focus { color: $TEXT; }
QPushButton#Segment:checked { background: $PRIMARY_SOFT; color: $PRIMARY_700; font-weight: 600; }
QPushButton#MoodButton {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 10px;
    padding: 6px 10px;
    color: $TEXT_SECONDARY;
    font-size: 14px;
}
QPushButton#MoodButton:hover { border-color: $PRIMARY; background: $SURFACE; }
QPushButton#MoodButton:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Chip {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 9px;
    padding: 6px 10px;
    color: $TEXT_SECONDARY;
    font-size: 13px;
}
QPushButton#Chip:hover { border-color: $PRIMARY; background: $SURFACE; }
QPushButton#Chip:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Chip:focus { border-color: $PRIMARY; }
QPushButton#Chip:disabled { color: #A6B0C3; background: #EDF1F7; }
QPushButton#TinyGhost {
    background: transparent;
    border: none;
    color: $MUTED;
    padding: 2px 4px;
    font-size: 12px;
    text-align: right;
}
QPushButton#TinyGhost:hover { color: $PRIMARY_700; text-decoration: underline; }
QPushButton#LinkAction {
    background: transparent;
    border: none;
    color: $PRIMARY_700;
    padding: 2px 6px;
    font-size: 13px;
    font-weight: 500;
    text-align: left;
}
QPushButton#LinkAction:hover { color: $PRIMARY_600; text-decoration: underline; }
QPushButton#TemplateChip {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 12px;
    padding: 7px 12px;
    color: $TEXT;
    font-size: 13px;
    text-align: left;
}
QPushButton#TemplateChip:hover { border-color: $PRIMARY; background: $PRIMARY_SOFT; }
QPushButton#TemplateChip:pressed { background: #E2EAFD; }

/* ---------------- 输入控件 ---------------- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 10px;
    padding: 6px 10px;
    color: $TEXT;
    selection-background-color: $PRIMARY;
    selection-color: #FFFFFF;
}
QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox { min-height: 34px; }
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus {
    border: 1px solid $PRIMARY;
}
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled, QTimeEdit:disabled {
    background: #F6F8FC;
    color: $MUTED;
}
QLineEdit#SearchBox {
    background: $SURFACE;
    padding-left: 34px;
    border-radius: 10px;
}
QLineEdit#TitleInput {
    font-size: 18px;
    font-weight: 700;
    border: none;
    border-bottom: 1px solid $BORDER_SOFT;
    border-radius: 0px;
    padding: 8px 2px;
}
QLineEdit#TitleInput:focus { border-bottom: 1px solid $PRIMARY; }
QTextEdit#DiaryEditor {
    border: none;
    background: transparent;
    font-size: 14px;
    padding: 4px 2px;
}
QPushButton#DateField {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 10px;
    padding: 0 28px 0 8px;
    color: $TEXT;
    font-weight: 500;
}
QPushButton#DateField:hover { border-color: $PRIMARY; }
QPushButton#DateField:focus { border-color: $PRIMARY; }
QFrame#CalendarPopup {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 14px;
}
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 12px;
    padding: 6px;
    selection-background-color: $PRIMARY_SOFT;
    selection-color: $PRIMARY_700;
    outline: none;
}
QDateEdit::drop-down {
    border: none;
    width: 26px;
    background: transparent;
}
QDateEdit::down-arrow { image: none; width: 0px; height: 0px; }
QDateEdit::up-button, QDateEdit::down-button,
QTimeEdit::up-button, QTimeEdit::down-button,
QSpinBox::up-button, QSpinBox::down-button {
    width: 0px;
    border: none;
}
QCheckBox { color: $TEXT_SECONDARY; spacing: 8px; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border: 1px solid $BORDER;
    border-radius: 5px;
    background: $SURFACE;
}
QCheckBox::indicator:checked {
    background: $PRIMARY;
    border: 1px solid $PRIMARY;
}

/* ---------------- 表格 ---------------- */
QTableWidget {
    background: $SURFACE;
    border: none;
    gridline-color: transparent;
    selection-background-color: $PRIMARY_SOFT;
    selection-color: $TEXT;
    alternate-background-color: #FCFDFF;
}
QTableWidget::item {
    border-bottom: 1px solid $BORDER_SOFT;
    padding: 6px 8px;
}
QTableWidget::item:hover { background: $PRIMARY_SOFT; }
QTableWidget::item:selected { background: $PRIMARY_SOFT; color: $TEXT; }
QHeaderView::section {
    background: $SURFACE;
    border: none;
    border-bottom: 1px solid $BORDER_SOFT;
    padding: 9px 8px;
    color: $MUTED;
    font-weight: 600;
    font-size: 12px;
}
QTableCornerButton::section { background: $SURFACE; border: none; }

/* ---------------- 列表 ---------------- */
QListWidget {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget::item {
    border-radius: 10px;
    padding: 8px;
    margin: 2px 0;
    color: $TEXT_SECONDARY;
}
QListWidget::item:hover { background: $PRIMARY_SOFT; }
QListWidget::item:selected { background: $PRIMARY_SOFT; color: $TEXT; }

/* ---------------- 日历格 ---------------- */
QFrame#DayCell {
    background: $SURFACE;
    border: 1px solid $BORDER_SOFT;
    border-radius: 12px;
}
QFrame#DayCell[cellState="muted"] { background: transparent; border-color: transparent; }
QFrame#DayCell[cellState="today"] { border-color: #C6D6F7; }
QFrame#DayCell[cellState="selected"] { border-color: $PRIMARY; }
QFrame#DayCell:hover { border-color: #AFC4EE; }
QLabel#DayNum {
    font-size: 12px;
    font-weight: 600;
    color: $TEXT;
    background: transparent;
    border-radius: 10px;
}
QLabel#DayNum[dayState="muted"] { color: #B9C2D0; }
QLabel#DayNum[dayState="today"] { color: #FFFFFF; background: $PRIMARY; font-weight: 700; }
QLabel#DayNum[dayState="selected"] { color: $PRIMARY_700; background: $PRIMARY_SOFT; font-weight: 700; }
QLabel#DayTime { font-family: $FONT_NUM; font-size: 10px; color: $MUTED; }

/* ---------------- 滚动条 ---------------- */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: #D7DEEA;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #C2CCDD; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 0 2px;
}
QScrollBar::handle:horizontal {
    background: #D7DEEA;
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ---------------- 菜单 / 提示 ---------------- */
QMenu {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 12px;
    padding: 6px;
}
QMenu::item {
    padding: 8px 20px 8px 14px;
    border-radius: 8px;
    color: $TEXT;
}
QMenu::item:selected { background: $PRIMARY_SOFT; color: $PRIMARY_700; }
QMenu::separator { height: 1px; background: $BORDER_SOFT; margin: 6px 10px; }
QToolTip {
    background: #0F172A;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 6px 9px;
    font-size: 12px;
}

/* ---------------- 进度条 ---------------- */
QProgressBar {
    background: $BORDER_SOFT;
    border: none;
    border-radius: 5px;
    height: 10px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $PRIMARY, stop:1 $PURPLE);
    border-radius: 5px;
}

/* ---------------- 弹窗 ---------------- */
QDialog { background: $BG; }
QWidget#DialogBody { background: $BG; }
QFrame#DialogCard { background: $SURFACE; border: 1px solid $BORDER; border-radius: 18px; }

QCalendarWidget QWidget { background: $SURFACE; }
QCalendarWidget QToolButton {
    color: $TEXT;
    background: transparent;
    border: none;
    padding: 4px 8px;
    border-radius: 6px;
}
QCalendarWidget QToolButton:hover { background: $PRIMARY_SOFT; }
QCalendarWidget QAbstractItemView:enabled {
    background: $SURFACE;
    color: $TEXT;
    selection-background-color: $PRIMARY;
    selection-color: #FFFFFF;
    outline: none;
}
QCalendarWidget QMenu { background: $SURFACE; }
QCalendarWidget QSpinBox { background: $SURFACE; }

QSplitter::handle { background: transparent; width: 1px; }

/* ---------------- 键盘焦点 ----------------
   WCAG 2.4.7 / 1.4.11：键盘导航时给焦点控件一圈 2px 高对比环。
   Qt 没有 :focus-visible，用 KeyboardFocus 打的 [kbFocus] 属性区分键鼠，
   鼠标点击后不留环。outline 不占布局，也不会改变控件尺寸。 */
*[kbFocus="true"]:focus {
    outline: 2px solid $PRIMARY_700;
    outline-offset: 2px;
    outline-radius: 10px;
}
/* 蓝底主按钮用白环；侧栏按配色选环色，保证对相邻色至少 3:1 */
QPushButton#Primary[kbFocus="true"]:focus { outline-color: #FFFFFF; }
QPushButton#NavButton[kbFocus="true"]:focus,
QPushButton#SidebarSearch[kbFocus="true"]:focus { outline-color: $NAV_FOCUS_BORDER; }
"""
)


def qss() -> str:
    values = dict(_PALETTES[_active_theme][0])
    values["FONT_FAMILY"] = FONT_FAMILY
    values["FONT_NUM"] = FONT_NUM
    return _QSS.substitute(values)
