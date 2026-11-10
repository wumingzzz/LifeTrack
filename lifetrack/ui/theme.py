"""统一的浅色主题：颜色常量与全局 QSS。"""
from __future__ import annotations

from string import Template

# 颜色
BG = "#EEF2F8"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#FAFBFE"
BORDER = "#DCE3EF"
BORDER_SOFT = "#F0F3F9"
TEXT = "#18212F"
TEXT_SECONDARY = "#46536B"
MUTED = "#5A6678"  # 5.82:1 on white / 5.18:1 on BG，弱化文字的唯一定义
PRIMARY = "#4B7BF0"  # 填充/选中/图表：亮蓝只用于面
PRIMARY_600 = "#3D6BE0"  # 主按钮底色，白字 4.80:1
PRIMARY_700 = "#3563D6"  # 浅底上的蓝色文字，4.79:1 on PRIMARY_SOFT
PRIMARY_DARK = "#2C55C2"  # 按下态，比 PRIMARY_600 再暗一档
PRIMARY_SOFT = "#EDF2FE"
SUCCESS = "#3FB984"  # 填充/图标：保持鲜亮
SUCCESS_TEXT = "#1E7A54"  # 浅底上的成功文字，4.80:1 on SUCCESS_SOFT
SUCCESS_SOLID = "#1E7A54"  # 完成态实心控件底色：白勾 5.29:1，且与 SUCCESS_TEXT 同色
SUCCESS_SOFT = "#E9F7F0"
WARNING = "#EFA43C"  # 填充/图标
WARNING_TEXT = "#8A5A12"  # 浅底上的警示文字，6.31:1 on WARNING_SOFT
WARNING_SOFT = "#FEF4E6"
DANGER = "#E86A6A"  # 填充/图标
DANGER_TEXT = "#B23C36"  # 浅底上的危险文字，5.12:1 on DANGER_SOFT
DANGER_SOFT = "#FDECEC"
PURPLE = "#7C5CFC"
SIDEBAR_BG = "#141E33"
SIDEBAR_ACTIVE = "#22314F"
SIDEBAR_TEXT = "#A9B5C9"  # 8.03:1 on SIDEBAR_BG
SIDEBAR_MUTED = "#99A5B9"  # 6.68:1 on SIDEBAR_BG，在选中底上也达标

CHART_COLORS = [
    "#4B7BF0",
    "#7C5CFC",
    "#2FA8A0",
    "#56C596",
    "#F5A623",
    "#F2716B",
    "#8B94A7",
    "#5AA9E6",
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
QLabel#H1 { font-size: 22px; font-weight: 700; color: $TEXT; }
QLabel#H2 { font-size: 15px; font-weight: 600; color: $TEXT; }
QLabel#H3 { font-size: 13px; font-weight: 600; color: $TEXT; }
QLabel#Muted { color: $MUTED; font-size: 12px; }
QLabel#Secondary { color: $TEXT_SECONDARY; font-size: 12px; }
QLabel#Caption { color: $TEXT_SECONDARY; font-size: 13px; font-weight: 600; }
QLabel#StatValue { font-size: 23px; font-weight: 700; color: $TEXT; }
QLabel#StatValueSmall { font-size: 17px; font-weight: 700; color: $TEXT; }
QLabel#ErrorText { color: $DANGER_TEXT; font-size: 12px; }
QLabel#SidebarBrand { color: #FFFFFF; font-size: 16px; font-weight: 700; }
QLabel#SidebarTagline { color: $SIDEBAR_MUTED; font-size: 12px; }
QLabel#SidebarSection { color: $SIDEBAR_MUTED; font-size: 12px; font-weight: 600; letter-spacing: 1px; }

QFrame#Card {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 13px;
}
QFrame#Card:hover { border-color: #D7E1F6; }
QFrame#SoftCard {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER_SOFT;
    border-radius: 10px;
}
QFrame#Sidebar { background: $SIDEBAR_BG; border: none; }
QFrame#Divider { background: $BORDER_SOFT; border: none; max-height: 1px; min-height: 1px; }
QFrame#VerticalDivider { background: $BORDER_SOFT; border: none; max-width: 1px; min-width: 1px; }
QFrame#AccentBar { border: none; border-radius: 2px; }

/* ---------------- 侧边栏 ---------------- */
QPushButton#NavButton {
    background: transparent;
    border: none;
    color: $SIDEBAR_TEXT;
    text-align: left;
    padding: 7px 12px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 500;
}
QPushButton#NavButton:hover { background: rgba(255, 255, 255, 0.06); color: #E9EEF8; }
QPushButton#NavButton:focus { background: rgba(255, 255, 255, 0.12); border: 1px solid #7FA5F5; }
QPushButton#NavButton:checked {
    background: $SIDEBAR_ACTIVE;
    color: #FFFFFF;
    font-weight: 600;
    border-left: 3px solid $PRIMARY;
    padding-left: 9px;
}
QPushButton#SidebarSearch {
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 9px;
    text-align: left;
    padding: 0 2px;
}
QPushButton#SidebarSearch:hover {
    background: rgba(255, 255, 255, 0.11);
    border-color: rgba(255, 255, 255, 0.16);
}
QPushButton#SidebarSearch:focus { border: 1px solid #7FA5F5; }

/* ---------------- 按钮 ---------------- */
QPushButton {
    background: transparent;
    border: none;
    color: $TEXT;
}
QPushButton#Primary {
    background: $PRIMARY_600;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    min-height: 32px;
    padding: 0 16px;
    font-weight: 600;
}
QPushButton#Primary:hover { background: #3562D6; }
QPushButton#Primary:pressed { background: $PRIMARY_DARK; }
QPushButton#Primary:focus { border: 1px solid #FFFFFF; }
QPushButton#Primary:disabled { background: #E8EDF7; color: #A8B3C6; }
QPushButton#Secondary {
    background: $SURFACE;
    border: 1px solid #DFE5F1;
    border-radius: 10px;
    min-height: 32px;
    padding: 0 14px;
    color: #2C3748;
    font-weight: 500;
}
QPushButton#Secondary:hover { border-color: $PRIMARY; color: $PRIMARY_700; }
QPushButton#Secondary:focus { border-color: $PRIMARY; }
QPushButton#Secondary:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Secondary:disabled { background: #F7F8FB; border-color: #E6EBF3; color: #A8B3C6; }
QPushButton#Ghost {
    background: transparent;
    border: none;
    color: $TEXT_SECONDARY;
    min-height: 30px;
    padding: 0 10px;
    border-radius: 8px;
    font-weight: 500;
}
QPushButton#Ghost:hover { background: #EFF3FB; color: $PRIMARY_700; }
QPushButton#Ghost:focus { background: #EFF3FB; color: $PRIMARY_700; }
QPushButton#Danger {
    background: $DANGER_SOFT;
    color: $DANGER_TEXT;
    border: none;
    border-radius: 10px;
    min-height: 32px;
    padding: 0 16px;
    font-weight: 600;
}
QPushButton#Danger:focus { border: 1px solid $DANGER_TEXT; }
QPushButton#Danger:hover { background: #FBDDDD; }
QPushButton#IconButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 5px;
}
QPushButton#IconButton:hover { background: #EFF3FB; }
QPushButton#IconButton:focus { background: #EFF3FB; border: 1px solid $PRIMARY; }
QPushButton#IconButton:pressed { background: #E3EAF9; }
QPushButton#Segment {
    background: transparent;
    border: none;
    border-radius: 8px;
    min-height: 30px;
    padding: 0 12px;
    color: $TEXT_SECONDARY;
    font-weight: 500;
}
QPushButton#Segment:hover { color: $TEXT; }
QPushButton#Segment:focus { color: $TEXT; }
QPushButton#Segment:checked { background: $SURFACE; color: $PRIMARY_700; font-weight: 600; }
QPushButton#MoodButton {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 10px;
    padding: 6px 10px;
    color: $TEXT_SECONDARY;
    font-size: 14px;
}
QPushButton#MoodButton:hover { border-color: #C9D6F5; }
QPushButton#MoodButton:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Chip {
    background: $SURFACE_ALT;
    border: 1px solid $BORDER;
    border-radius: 9px;
    padding: 6px 10px;
    color: $TEXT_SECONDARY;
    font-size: 13px;
}
QPushButton#Chip:hover { border-color: #C9D6F5; background: #F7F9FE; }
QPushButton#Chip:checked { background: $PRIMARY_SOFT; border-color: $PRIMARY; color: $PRIMARY_700; font-weight: 600; }
QPushButton#Chip:focus { border-color: $PRIMARY; }
QPushButton#Chip:disabled { color: #A8B3C6; background: #E8EDF7; }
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
    border: 1px solid #DEE4F0;
    border-radius: 10px;
    padding: 6px 10px;
    color: $TEXT;
    selection-background-color: $PRIMARY;
    selection-color: #FFFFFF;
}
QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox { min-height: 32px; }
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
    font-size: 17px;
    font-weight: 600;
    border: none;
    border-bottom: 1px solid $BORDER_SOFT;
    border-radius: 0px;
    padding: 8px 2px;
}
QLineEdit#TitleInput:focus { border-bottom: 1px solid $PRIMARY; }
QTextEdit#DiaryEditor {
    border: none;
    background: transparent;
    font-size: 13px;
    line-height: 165%;
    padding: 4px 2px;
}
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: $SURFACE;
    border: 1px solid $BORDER;
    border-radius: 10px;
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
    border-bottom: 1px solid #F2F5FA;
    padding: 4px 6px;
}
QTableWidget::item:hover { background: #F4F7FD; }
QTableWidget::item:selected { background: $PRIMARY_SOFT; color: $TEXT; }
QHeaderView::section {
    background: $SURFACE;
    border: none;
    border-bottom: 1px solid $BORDER_SOFT;
    padding: 8px 6px;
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
QListWidget::item:hover { background: #F4F7FD; }
QListWidget::item:selected { background: $PRIMARY_SOFT; color: $TEXT; }

/* ---------------- 滚动条 ---------------- */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: #D6DDEA;
    border-radius: 5px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #C1CCDE; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 0 2px;
}
QScrollBar::handle:horizontal {
    background: #D6DDEA;
    border-radius: 5px;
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
    background: #1E293B;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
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
QProgressBar::chunk { background: $PRIMARY; border-radius: 5px; }

/* ---------------- 弹窗 ---------------- */
QDialog { background: $BG; }
QWidget#DialogBody { background: $BG; }
QFrame#DialogCard { background: $SURFACE; border: 1px solid $BORDER; border-radius: 16px; }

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
/* 蓝底主按钮用白环、深色侧栏用浅蓝环，保证对相邻色至少 3:1 */
QPushButton#Primary[kbFocus="true"]:focus { outline-color: #FFFFFF; }
QPushButton#NavButton[kbFocus="true"]:focus,
QPushButton#SidebarSearch[kbFocus="true"]:focus { outline-color: #9FC0FF; }
"""
)


def qss() -> str:
    return _QSS.substitute(
        FONT_FAMILY=FONT_FAMILY,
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
