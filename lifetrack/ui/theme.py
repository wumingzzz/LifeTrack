"""统一的浅色主题：颜色常量与全局 QSS（2027 版设计系统）。

设计取向：浅色画布 + 白色浮层卡片 + 浅色侧栏 + 单一靛蓝强调色。
- 层级：BG(#F4F6FB) → SURFACE(#FFFFFF) → 悬浮阴影；发丝级边框代替重描边。
- 字体：标题加大加重、说明文字 12px 弱化，靠字重与留白区分层级。
- 交互：主按钮渐变、悬停/按下/焦点三态完整，键盘焦点环保留（WCAG 2.4.7）。
"""
from __future__ import annotations

from string import Template

# 颜色
BG = "#F4F6FB"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#F8FAFD"
BORDER = "#E6EBF4"
BORDER_SOFT = "#EFF2F8"
TEXT = "#0F172A"
TEXT_SECONDARY = "#475569"
MUTED = "#5F6E86"  # 5.3:1 on white / 4.9:1 on BG，弱化文字的唯一定义
PRIMARY = "#3F6DF6"  # 填充/选中/图表
PRIMARY_600 = "#2F5CE6"  # 主按钮底色，白字 > 4.5:1
PRIMARY_700 = "#2648BF"  # 浅底上的蓝色文字
PRIMARY_DARK = "#1E3AA0"  # 按下态
PRIMARY_SOFT = "#EDF2FF"
SUCCESS = "#34B27B"
SUCCESS_TEXT = "#1C7A55"
SUCCESS_SOLID = "#1C7A55"
SUCCESS_SOFT = "#E7F6EF"
WARNING = "#F0A23A"
WARNING_TEXT = "#8A5A12"
WARNING_SOFT = "#FEF4E6"
DANGER = "#E86464"
DANGER_TEXT = "#B23C36"
DANGER_SOFT = "#FDEDED"
PURPLE = "#7B5CFA"
# 浅色侧栏：白底 + 发丝分隔线 + 淡蓝选中胶囊
SIDEBAR_BG = "#FFFFFF"
SIDEBAR_ACTIVE = "#EAF1FF"
SIDEBAR_TEXT = "#55627A"
SIDEBAR_MUTED = "#8994A8"

CHART_COLORS = [
    "#3F6DF6",
    "#7B5CFA",
    "#2AA39A",
    "#4EC08D",
    "#F2A03D",
    "#EC6E68",
    "#7E89A0",
    "#57A6E8",
]

FONT_FAMILY = '"Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif'
# 等宽一族只给「时刻 / 金额」这类需要对齐的数字，不用于正文
FONT_NUM = '"Cascadia Mono", "Consolas", "Microsoft YaHei UI", monospace'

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
QLabel#SidebarBrand { color: $TEXT; font-size: 16px; font-weight: 700; }
QLabel#SidebarTagline { color: $SIDEBAR_MUTED; font-size: 11px; }
QLabel#SidebarSection { color: #9AA5B8; font-size: 11px; font-weight: 600; letter-spacing: 1px; }

QFrame#Card {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 16px;
}
QFrame#Card:hover { border-color: #D6E1F7; }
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
QPushButton#NavButton:hover { background: #F4F7FC; color: $TEXT; }
QPushButton#NavButton:focus { background: #EFF4FF; border: 1px solid $PRIMARY; }
QPushButton#NavButton:checked {
    background: $SIDEBAR_ACTIVE;
    color: $PRIMARY_700;
    font-weight: 600;
}
QPushButton#SidebarSearch {
    background: #F5F8FD;
    border: 1px solid #E9EEF7;
    border-radius: 10px;
    text-align: left;
    padding: 0 2px;
}
QPushButton#SidebarSearch:hover {
    background: #EEF3FB;
    border-color: #DCE5F4;
}
QPushButton#SidebarSearch:focus { border: 1px solid $PRIMARY; }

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

/* ---------------- 按钮 ---------------- */
QPushButton {
    background: transparent;
    border: none;
    color: $TEXT;
}
QPushButton#Primary {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4A7AF8, stop:1 $PRIMARY_600);
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    min-height: 34px;
    padding: 0 16px;
    font-weight: 600;
}
QPushButton#Primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3F6FF0, stop:1 #2A52D6);
}
QPushButton#Primary:pressed { background: $PRIMARY_DARK; }
QPushButton#Primary:focus { border: 1px solid #FFFFFF; }
QPushButton#Primary:disabled { background: #E6EBF6; color: #A6B0C3; }
QPushButton#Secondary {
    background: $SURFACE;
    border: 1px solid #E0E6F0;
    border-radius: 10px;
    min-height: 34px;
    padding: 0 14px;
    color: #334155;
    font-weight: 500;
}
QPushButton#Secondary:hover { border-color: $PRIMARY; color: $PRIMARY_700; background: #FBFDFF; }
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
QPushButton#Ghost:hover { background: #EEF3FC; color: $PRIMARY_700; }
QPushButton#Ghost:focus { background: #EEF3FC; color: $PRIMARY_700; }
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
QPushButton#IconButton:hover { background: #EEF3FC; }
QPushButton#IconButton:focus { background: #EEF3FC; border: 1px solid $PRIMARY; }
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
QPushButton#Segment:checked { background: #E9F0FF; color: $PRIMARY_700; font-weight: 600; }
QPushButton#MoodButton {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 10px;
    padding: 6px 10px;
    color: $TEXT_SECONDARY;
    font-size: 14px;
}
QPushButton#MoodButton:hover { border-color: #C9D6F5; background: #FFFFFF; }
QPushButton#MoodButton:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Chip {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 9px;
    padding: 6px 10px;
    color: $TEXT_SECONDARY;
    font-size: 13px;
}
QPushButton#Chip:hover { border-color: #C9D6F5; background: #FBFCFF; }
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
    border: 1px solid #E1E7F1;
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
QPushButton#DateField {
    background: $SURFACE;
    border: 1px solid #E1E7F1;
    border-radius: 10px;
    padding: 0 28px 0 8px;
    color: $TEXT;
    font-weight: 500;
}
QPushButton#DateField:hover { border-color: #C9D6F5; }
QPushButton#DateField:focus { border-color: $PRIMARY; }
QFrame#CalendarPopup {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 14px;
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
    border: 1px solid #D5DDEB;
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
    border-bottom: 1px solid #F3F5FA;
    padding: 6px 8px;
}
QTableWidget::item:hover { background: #F5F8FE; }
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
QListWidget::item:hover { background: #F5F8FE; }
QListWidget::item:selected { background: $PRIMARY_SOFT; color: $TEXT; }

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
    background: #EEF2F9;
    border: none;
    border-radius: 5px;
    height: 10px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4A7AF8, stop:1 #7B5CFA);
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
/* 蓝底主按钮用白环、浅色侧栏用深一点的蓝环，保证对相邻色至少 3:1 */
QPushButton#Primary[kbFocus="true"]:focus { outline-color: #FFFFFF; }
QPushButton#NavButton[kbFocus="true"]:focus,
QPushButton#SidebarSearch[kbFocus="true"]:focus { outline-color: $PRIMARY; }
"""
)


def qss() -> str:
    return _QSS.substitute(
        FONT_FAMILY=FONT_FAMILY,
        FONT_NUM=FONT_NUM,
        BG=BG,
        SURFACE=SURFACE,
        SURFACE_ALT=SURFACE_ALT,
        BORDER=BORDER,
        BORDER_SOFT=BORDER_SOFT,
        TEXT=TEXT,
        TEXT_SECONDARY=TEXT_SECONDARY,
        MUTED=MUTED,
        PRIMARY=PRIMARY,
        PRIMARY_600=PRIMARY_600,
        PRIMARY_700=PRIMARY_700,
        PRIMARY_DARK=PRIMARY_DARK,
        PRIMARY_SOFT=PRIMARY_SOFT,
        SUCCESS=SUCCESS,
        SUCCESS_TEXT=SUCCESS_TEXT,
        DANGER=DANGER,
        DANGER_TEXT=DANGER_TEXT,
        DANGER_SOFT=DANGER_SOFT,
        SIDEBAR_BG=SIDEBAR_BG,
        SIDEBAR_ACTIVE=SIDEBAR_ACTIVE,
        SIDEBAR_TEXT=SIDEBAR_TEXT,
        SIDEBAR_MUTED=SIDEBAR_MUTED,
    )
