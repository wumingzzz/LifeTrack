"""账单解析层测试：微信 / 支付宝 / 银行通用 CSV。"""
from __future__ import annotations

import unittest

from lifetrack.services.bill_import import (
    BillFormatError,
    detect_encoding,
    parse_bill_file,
    parse_bill_text,
    suggest_category,
)

WECHAT_HEADER = "交易时间,交易类型,交易对方,商品,收/支,金额(元),支付方式,当前状态,交易单号,商户单号,备注"
ALIPAY_HEADER = (
    "交易号,商家订单号,交易创建时间,付款时间,最近修改时间,交易来源地,类型,交易对方,"
    "商品名称,金额(元),收/支,交易状态,服务费(元),成功退款(元),备注,资金状态"
)
BANK_HEADER = "交易日期,交易摘要,交易对方,金额,收支,交易流水号"


def _wechat_csv() -> str:
    lines = [f"微信支付账单明细 {i}" for i in range(16)]
    lines.append(WECHAT_HEADER)
    lines.extend(
        [
            "2026-01-05 12:30:00,商户消费,星巴克,拿铁,支出,¥35.00,零钱,支付成功,wx001,mch001,",
            "2026-01-06 08:00:00,转账,张三,转账,收入,¥100.00,零钱,支付成功,wx002,mch002,",
            "2026-01-07 10:00:00,零钱充值,财付通,充值,不计收支,¥200.00,银行卡,支付成功,wx003,mch003,",
            "2026-01-08 11:00:00,商户消费,某店,商品,支出,¥50.00,零钱,已全额退款,wx004,mch004,",
            "2026-01-09 11:00:00,商户消费,滴滴出行,快车,支出,¥18.50,零钱,支付成功,wx005,mch005,",
            "2026-01-10 11:00:00,商户消费,京东商城,图书,支出,¥12.00,零钱,交易关闭,wx006,mch006,",
            "2026-01-11 11:00:00,商户消费,美团外卖,午餐,支出,26.8,零钱,支付成功,wx007,mch007,",
        ]
    )
    return "\n".join(lines) + "\n"


def _alipay_csv() -> str:
    lines = [f"支付宝交易明细说明 {i}" for i in range(4)]
    lines.append(ALIPAY_HEADER)
    lines.extend(
        [
            "ali001,,2026-02-01 09:00:00,2026-02-01 09:00:00,2026-02-01 09:00:00,支付宝, merchant,支付宝,餐饮,38.50,支出,交易成功,0.00,0.00,,",
            "ali002,,2026-02-02 09:00:00,2026-02-02 09:00:00,2026-02-02 09:00:00,支付宝,转账,李四,,100.00,收入,交易成功,0.00,0.00,,",
            "ali003,,2026-02-03 09:00:00,2026-02-03 09:00:00,2026-02-03 09:00:00,支付宝,退款,某店,商品,25.00,支出,已全额退款,0.00,0.00,,",
            'ali004,,2026-02-04 09:00:00,2026-02-04 09:00:00,2026-02-04 09:00:00,支付宝,消费,淘宝,日用品,"1,280.00",支出,交易成功,0.00,0.00,,',
        ]
    )
    return "\n".join(lines) + "\n"


class EncodingTest(unittest.TestCase):
    def test_detect_utf8_bom(self):
        self.assertEqual(detect_encoding("\ufeff" + WECHAT_HEADER), "utf-8-sig")

    def test_detect_utf8(self):
        self.assertEqual(detect_encoding(WECHAT_HEADER), "utf-8")

    def test_detect_gb18030(self):
        data = WECHAT_HEADER.encode("gb18030")
        self.assertEqual(detect_encoding(data), "gb18030")

    def test_detect_gbk_bytes(self):
        data = WECHAT_HEADER.encode("gbk")
        self.assertEqual(detect_encoding(data), "gb18030")


class WechatParseTest(unittest.TestCase):
    def test_skips_preamble_and_non_expenses(self):
        result = parse_bill_text(_wechat_csv(), "wechat-bill.csv")
        self.assertEqual(result.source, "wechat")
        self.assertEqual(result.header_line, 17)
        # 7 行数据：2 支出有效 + 1 收入 + 1 中性 + 1 退款 + 1 关闭 = 3 支出（35/18.5/26.8）
        self.assertEqual(len(result.rows), 3)
        self.assertEqual([r.amount_fen for r in result.rows], [3500, 1850, 2680])
        self.assertEqual(result.skipped["收入"], 1)
        self.assertEqual(result.skipped["中性交易"], 1)
        self.assertEqual(result.skipped["退款/关闭"], 2)

    def test_fields_and_stub_txn_id(self):
        result = parse_bill_text(_wechat_csv(), "wechat-bill.csv")
        first = result.rows[0]
        self.assertEqual(first.date, "2026-01-05")
        self.assertEqual(first.counterparty, "星巴克")
        self.assertEqual(first.product, "拿铁")
        self.assertEqual(first.txn_id, "wx001")
        self.assertEqual(first.direction, "expense")
        self.assertEqual(first.suggest_category, "餐饮")

    def test_empty_txn_id_gets_stub(self):
        text = _wechat_csv().replace("wx001,mch001,", ",mch001,")
        result = parse_bill_text(text, "wechat-bill.csv")
        self.assertTrue(result.rows[0].txn_id)
        self.assertNotEqual(result.rows[0].txn_id, ",")


class AlipayParseTest(unittest.TestCase):
    def test_parses_alipay_columns(self):
        result = parse_bill_text(_alipay_csv(), "alipay.csv")
        self.assertEqual(result.source, "alipay")
        self.assertEqual(result.header_line, 5)
        # 4 行：ali001 支出、ali002 收入、ali003 退款、ali004 支出
        self.assertEqual(len(result.rows), 2)
        self.assertEqual([r.amount_fen for r in result.rows], [3850, 128000])
        self.assertEqual(result.rows[0].counterparty, "支付宝")
        self.assertEqual(result.rows[1].counterparty, "淘宝")
        self.assertEqual(result.skipped["收入"], 1)
        self.assertEqual(result.skipped["退款/关闭"], 1)

    def test_alipay_amount_with_comma(self):
        result = parse_bill_text(_alipay_csv(), "alipay.csv")
        self.assertEqual(result.rows[1].amount_fen, 128000)


class BankParseTest(unittest.TestCase):
    def test_generic_bank_header(self):
        text = (
            f"招商银行交易明细\n{BANK_HEADER}\n"
            "2026/03/01,消费,沃尔玛,88.80,支出,bank001\n"
            "2026/03/02,工资,公司,5000.00,收入,bank002\n"
            "2026/03/03,转账,本人,,不计收支,bank003"
        )
        result = parse_bill_text(text, "bank.csv")
        self.assertEqual(result.source, "generic")
        self.assertEqual(len(result.rows), 1)
        self.assertEqual(result.rows[0].date, "2026-03-01")
        self.assertEqual(result.rows[0].amount_fen, 8880)
        self.assertEqual(result.rows[0].txn_id, "bank001")

    def test_unknown_header_raises(self):
        with self.assertRaises(BillFormatError):
            parse_bill_text("完全不相关的文本\n随便一列,另一列\n1,2\n", "unknown.csv")

    def test_empty_file_raises(self):
        with self.assertRaises(BillFormatError):
            parse_bill_text("", "empty.csv")


class FileParseTest(unittest.TestCase):
    def test_parse_from_bytes_gbk(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wechat.csv"
            path.write_bytes(_wechat_csv().encode("gb18030"))
            result = parse_bill_file(path)
            self.assertEqual(result.source, "wechat")
            self.assertEqual(len(result.rows), 3)

    def test_xlsx_without_openpyxl_gives_clear_error(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bill.xlsx"
            path.write_bytes(b"PK\x03\x04fake")
            try:
                parse_bill_file(path)
            except BillFormatError as exc:
                self.assertIn("openpyxl", str(exc))
            else:
                self.fail("xlsx 应给出明确错误")


class SuggestCategoryTest(unittest.TestCase):
    def test_keyword_hits(self):
        self.assertEqual(suggest_category("星巴克 咖啡"), "餐饮")
        self.assertEqual(suggest_category("滴滴出行 快车"), "交通")
        self.assertEqual(suggest_category("京东商城 图书"), "学习")
        self.assertEqual(suggest_category("美团外卖 午餐"), "餐饮")

    def test_fallback(self):
        self.assertEqual(suggest_category("不认识的商户"), "其他")
        self.assertEqual(suggest_category(""), "其他")


if __name__ == "__main__":
    unittest.main()
