"""账单文件解析：微信 / 支付宝 / 银行通用 CSV → 标准花销行。

纯本地解析，不联网、不存凭据。编码与表头都自动探测，避免用户手工改文件。
"""
from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..utils import parse_amount_to_fen


class BillFormatError(ValueError):
    """账单格式无法识别或文件不可读。"""


@dataclass(frozen=True)
class BillRow:
    source: str
    date: str
    amount_fen: int
    counterparty: str
    product: str
    direction: str
    txn_id: str
    status: str
    suggest_category: str
    duplicate: str = ""

    @property
    def note(self) -> str:
        parts = [self.counterparty, self.product]
        return " ".join(p for p in parts if p).strip()[:120]


@dataclass
class BillParseResult:
    source: str
    rows: list[BillRow] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)
    encoding: str = "utf-8"
    header_line: int = 0
    file_name: str = ""

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1

    @property
    def expense_count(self) -> int:
        return len(self.rows)


# ------------------------------------------------------------------ 编码
def detect_encoding(data: bytes | str) -> str:
    """按 utf-8-sig → utf-8 → gb18030 严格解码，首个成功者胜出。

    gb18030 是 GBK 超集，覆盖支付宝/微信的历史 GBK 导出。
    """
    if isinstance(data, str):
        return "utf-8-sig" if data.startswith("\ufeff") else "utf-8"
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    for enc in ("utf-8", "gb18030"):
        try:
            data.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    raise BillFormatError("文件编码无法识别，请另存为 UTF-8 或 GBK 编码的 CSV")


# ------------------------------------------------------------------ 表头
_HEADER_KEYS: dict[str, tuple[str, ...]] = {
    "wechat": ("交易时间", "收/支", "金额(元)", "交易单号"),
    "alipay": ("交易号", "收/支", "金额(元)", "交易创建时间"),
}

_DATE_KEYS = ("交易时间", "交易创建时间", "交易日期", "日期", "时间")
_AMOUNT_KEYS = ("金额(元)", "金额", "交易金额", "发生额")
_DIRECTION_KEYS = ("收/支", "收支", "收支标志", "收付款")
_TXN_KEYS = ("交易单号", "交易号", "交易流水号", "流水号")
_PARTY_KEYS = ("交易对方", "对方户名", "商户名称", "收款方")
_PRODUCT_KEYS = ("商品", "商品名称", "商品说明", "交易摘要", "摘要")
_STATUS_KEYS = ("当前状态", "交易状态", "状态")


def _pick(headers: list[str], candidates: tuple[str, ...]) -> str:
    for key in candidates:
        for header in headers:
            if header.strip() == key:
                return header
    for key in candidates:
        for header in headers:
            if key in header:
                return header
    return ""


def _locate_header(table: list[list[str]]) -> tuple[int, str, dict[str, str]]:
    """扫描前 60 行，按关键列命中数定位表头。"""
    best: tuple[int, int, dict[str, str]] | None = None
    for index, row in enumerate(table[:60]):
        headers = [cell.strip() for cell in row]
        if len(headers) < 2:
            continue
        source = "generic"
        score = 0
        for name, keys in _HEADER_KEYS.items():
            matched = sum(1 for key in keys if key in headers)
            if matched > score:
                score, source = matched, name
        mapped = {
            "date": _pick(headers, _DATE_KEYS),
            "amount": _pick(headers, _AMOUNT_KEYS),
            "direction": _pick(headers, _DIRECTION_KEYS),
            "txn": _pick(headers, _TXN_KEYS),
            "party": _pick(headers, _PARTY_KEYS),
            "product": _pick(headers, _PRODUCT_KEYS),
            "status": _pick(headers, _STATUS_KEYS),
        }
        generic_score = (1 if mapped["date"] else 0) + (1 if mapped["amount"] else 0)
        if generic_score > score:
            score, source = generic_score, "generic"
        if best is None or score > best[0]:
            best = (score, index, mapped, source)  # type: ignore[assignment]
    if best is None or best[0] < 2:
        raise BillFormatError("未找到可识别的账单表头（需同时包含日期列与金额列）")
    _, index, mapped, source = best  # type: ignore[misc]
    return index, source, mapped


# ------------------------------------------------------------------ 归类
_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("餐饮", ("餐饮", "饭店", "美食", "外卖", "美团", "饿了么", "咖啡", "奶茶",
              "肯德基", "麦当劳", "星巴克", "食堂", "拿铁", "午餐", "晚餐")),
    ("交通", ("打车", "出行", "地铁", "公交", "滴滴", "高铁", "火车", "加油",
              "停车", "机票", "共享单车", "快车")),
    ("学习", ("书店", "图书", "教育", "课程", "培训", "学费", "文具")),
    ("购物", ("淘宝", "京东", "拼多多", "天猫", "唯品会", "购物", "商场", "服饰")),
    ("娱乐", ("电影", "游戏", "音乐", "视频", "会员", "KTV", "旅游", "演出")),
    ("生活用品", ("超市", "便利店", "日用", "药店", "水电", "话费", "燃气", "物业")),
)


def suggest_category(text: str) -> str:
    for category, keywords in _CATEGORY_RULES:
        if any(keyword in text for keyword in keywords):
            return category
    return "其他"


# ------------------------------------------------------------------ 行解析
def _norm_date(text: str) -> str:
    raw = (text or "").strip().split(" ")[0]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"日期格式不正确：{text}")


def _norm_direction(text: str) -> str:
    raw = (text or "").strip()
    if raw in ("支出", "付款", "expense", "-"):
        return "expense"
    if raw in ("收入", "收款", "income", "+"):
        return "income"
    return "neutral"


def _is_void(status: str) -> bool:
    return any(word in status for word in ("退款", "已关闭", "交易关闭", "失败", "撤销"))


def _stub_txn_id(source: str, row: BillRow) -> str:
    raw = f"{source}|{row.date}|{row.amount_fen}|{row.counterparty}|{row.product}"
    return "auto-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _row_from_values(
    values: list[str], index: dict[str, str], source: str
) -> BillRow | str:
    """返回 BillRow 或跳过原因字符串。"""
    def cell(key: str) -> str:
        name = index.get(key, "")
        if not name:
            return ""
        pos = _col_pos.get(name)
        return values[pos].strip() if pos is not None and pos < len(values) else ""

    direction = _norm_direction(cell("direction"))
    if direction != "expense":
        return "收入" if direction == "income" else "中性交易"
    if _is_void(cell("status")):
        return "退款/关闭"
    try:
        day = _norm_date(cell("date"))
        amount_text = cell("amount").replace("¥", "").replace("￥", "").replace(" ", "")
        fen = parse_amount_to_fen(amount_text)
    except ValueError:
        return "无效行"
    party = cell("party")
    product = cell("product")
    row = BillRow(
        source=source,
        date=day,
        amount_fen=fen,
        counterparty=party,
        product=product,
        direction=direction,
        txn_id=cell("txn"),
        status=cell("status"),
        suggest_category=suggest_category(f"{party} {product}"),
    )
    if not row.txn_id:
        row = BillRow(**{**row.__dict__, "txn_id": _stub_txn_id(source, row)})
    return row


_col_pos: dict[str, int] = {}


def parse_bill_text(text: str, file_name: str = "") -> BillParseResult:
    """解析账单文本（调用方已解码）。"""
    if not text.strip():
        raise BillFormatError("账单文件为空")
    table = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    header_index, source, mapped = _locate_header(table)
    _col_pos.clear()
    # 表头行中的列号由实际表头决定，用 mapped 的名称在表头行里定位
    for raw in mapped.values():
        if raw:
            _col_pos[raw] = table[header_index].index(raw)
    result = BillParseResult(
        source=source,
        encoding="utf-8",
        header_line=header_index + 1,
        file_name=file_name,
    )
    for values in table[header_index + 1 :]:
        if not any(v.strip() for v in values):
            continue
        parsed = _row_from_values(values, mapped, source)
        if isinstance(parsed, str):
            result.skip(parsed)
        else:
            result.rows.append(parsed)
    return result


def parse_bill_file(path: str | Path) -> BillParseResult:
    """从文件解析账单，自动识别编码；xlsx 需 openpyxl。"""
    path = Path(path)
    data = path.read_bytes()
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            import openpyxl  # type: ignore[import-not-found]
        except ImportError as exc:
            raise BillFormatError(
                "读取 Excel 账单需要 openpyxl，请先安装，或另存为 CSV 后重试"
            ) from exc
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = workbook.active
        table = [["" if c is None else str(c) for c in row] for row in sheet.iter_rows(values_only=True)]
        workbook.close()
        header_index, source, mapped = _locate_header(table)
        _col_pos.clear()
        for raw in mapped.values():
            if raw:
                _col_pos[raw] = table[header_index].index(raw)
        result = BillParseResult(
            source=source, encoding="xlsx", header_line=header_index + 1, file_name=path.name
        )
        for values in table[header_index + 1 :]:
            if not any(str(v).strip() for v in values):
                continue
            parsed = _row_from_values([str(v) for v in values], mapped, source)
            if isinstance(parsed, str):
                result.skip(parsed)
            else:
                result.rows.append(parsed)
        return result
    encoding = detect_encoding(data)
    text = data.decode(encoding)
    result = parse_bill_text(text, path.name)
    result.encoding = encoding
    return result
