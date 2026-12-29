"""通用工具：日期区间、金额（整数分）、时长格式化、区间按天切分。"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Iterable
from . import i18n
from .i18n import tr

DATE_FMT = "%Y-%m-%d"
DATETIME_FMT = "%Y-%m-%d %H:%M"
TIME_FMT = "%H:%M"
_AMOUNT_RE = re.compile(r"^\s*[¥￥]?\s*(\d{1,9})(?:\.(\d{1,2}))?\s*$")


# ---------------------------------------------------------------- 日期 / 时间
def today() -> date:
    return date.today()


def ds(value: date) -> str:
    """date -> 'YYYY-MM-DD'"""
    return value.strftime(DATE_FMT)


def pd(value: str) -> date:
    """'YYYY-MM-DD' -> date"""
    return datetime.strptime(value, DATE_FMT).date()


def now_str() -> str:
    return datetime.now().strftime(DATETIME_FMT)


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def day_start(value: date) -> datetime:
    return datetime.combine(value, time.min)


def day_end(value: date) -> datetime:
    return datetime.combine(value + timedelta(days=1), time.min)


def month_bounds(year: int, month: int) -> tuple[date, date]:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def month_key(value: date) -> str:
    return value.strftime("%Y-%m")


def parse_month_key(key: str) -> tuple[int, int]:
    year, month = key.split("-")
    return int(year), int(month)


def week_bounds(value: date, week_start: int = 0) -> tuple[date, date]:
    """week_start: 0=周一 ... 6=周日"""
    delta = (value.weekday() - week_start) % 7
    start = value - timedelta(days=delta)
    return start, start + timedelta(days=6)


def daterange(start: date, end: date) -> Iterable[date]:
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


def days_between(start: date, end: date) -> int:
    return (end - start).days + 1


def parse_hhmm(text: str) -> time:
    text = (text or "").strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    raise ValueError(f"时间格式不正确：{text}")


def combine(value: date, clock: time) -> datetime:
    return datetime.combine(value, clock)


# ---------------------------------------------------------------- 金额（分）
def parse_amount_to_fen(text: str) -> int:
    """把用户输入的金额转成整数分。15.5 -> 1550，20 -> 2000。"""
    if text is None:
        raise ValueError("请输入金额")
    raw = str(text).strip().replace(",", "")
    match = _AMOUNT_RE.match(raw)
    if not match:
        raise ValueError("金额格式不正确，请输入不超过两位小数的非负数字")
    whole, frac = match.group(1), (match.group(2) or "")
    frac = (frac + "00")[:2]
    try:
        amount = Decimal(f"{whole}.{frac}")
    except InvalidOperation as exc:  # pragma: no cover - 正则已拦截
        raise ValueError("金额格式不正确") from exc
    fen = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if fen <= 0:
        raise ValueError("金额必须大于 0")
    if fen > 100_000_000:
        raise ValueError("金额过大，请确认后重新输入")
    return fen


def fen_to_yuan(fen: int) -> Decimal:
    return (Decimal(int(fen)) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def fen_to_input(fen: int) -> str:
    """1550 -> '15.50'（去掉多余的 .00）"""
    text = f"{fen_to_yuan(fen):.2f}"
    return text[:-3] if text.endswith(".00") else text


def format_money(fen: int, symbol: str = "¥") -> str:
    value = fen_to_yuan(fen)
    return f"{symbol}{value:,.2f}"


def format_money_short(fen: int) -> str:
    """大额时使用更紧凑的写法：¥1,280 / ¥12.5"""
    yuan = fen_to_yuan(fen)
    if yuan == yuan.to_integral_value():
        return f"¥{int(yuan):,}"
    return f"¥{yuan:,.2f}".rstrip("0").rstrip(".")


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(value) -> bool:
    return bool(_COLOR_RE.match(str(value or "")))


def csv_safe(value) -> str:
    """防止 Excel/WPS 把单元格内容当作公式执行（CSV Injection）。"""
    text = "" if value is None else str(value)
    if text.lstrip().startswith(_CSV_FORMULA_PREFIXES):
        return "'" + text
    return text


# ---------------------------------------------------------------- 时长
def format_minutes(minutes: int | float, compact: bool = False) -> str:
    minutes = int(round(minutes))
    if minutes <= 0:
        return tr("0 分钟")
    hours, mins = divmod(minutes, 60)
    if compact:
        if hours and mins:
            return f"{hours}h {mins}m"
        if hours:
            return f"{hours}h"
        return f"{mins}m"
    if hours and mins:
        return tr("{0} 小时 {1} 分钟", hours, mins)
    if hours:
        return tr("{0} 小时", hours)
    return tr("{0} 分钟", mins)


def format_hours(minutes: int | float) -> str:
    """用于统计文案：18.5 小时"""
    hours = round(minutes / 60, 1)
    text = f"{hours:.1f}".rstrip("0").rstrip(".")
    return f"{text}h" if i18n.is_english() else f"{text} 小时"


# ---------------------------------------------------------------- 区间切分
def split_interval_by_day(start: datetime, end: datetime) -> list[tuple[str, int]]:
    """把 [start, end) 按自然日切分，返回 [(日期字符串, 分钟数)]。

    23:30 -> 次日 00:30 会得到 [('2026-11-07', 30), ('2026-11-08', 30)]。
    """
    if end <= start:
        return []
    result: list[tuple[str, int]] = []
    cursor = start
    while cursor < end:
        boundary = datetime.combine(cursor.date() + timedelta(days=1), time.min)
        segment_end = min(boundary, end)
        minutes = int(round((segment_end - cursor).total_seconds() / 60))
        if minutes > 0:
            result.append((ds(cursor.date()), minutes))
        cursor = segment_end
    return result


def clip_minutes_to_day(start: datetime, end: datetime, day: date) -> int:
    lo = max(start, day_start(day))
    hi = min(end, day_end(day))
    if hi <= lo:
        return 0
    # 与 day_summary / split_interval_by_day 保持一致的四舍五入口径，避免同一条
    # 记录在这里被 floor 截成少 1 分钟，在别处又是 round，导致合计对不上。
    return int(round((hi - lo).total_seconds() / 60))


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def human_date(value: date) -> str:
    return tr("{0} 年 {1} 月 {2} 日", value.year, value.month, value.day)


def human_date_short(value: date) -> str:
    return tr("{0} 月 {1} 日", value.month, value.day)


def relative_day_label(value: date) -> str:
    delta = (value - today()).days
    if delta == 0:
        return tr("今天")
    if delta == -1:
        return tr("昨天")
    if delta == 1:
        return tr("明天")
    return ""
