"""清洗口径的回归测试（KB-001 §2–§3）。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kbqa.cleaning import clean_rows, parse_amount, parse_date


def row(**overrides):
    base = {
        "order_id": "ORD1",
        "date": "2026-06-01",
        "store_id": "S01",
        "product_id": "P01",
        "qty": "1",
        "amount": "10.00",
        "payment": "微信",
    }
    base.update(overrides)
    return base


STORES = {"S01"}
PRODUCTS = {"P01", "P02"}


def test_multi_line_order_is_not_a_duplicate():
    """同一订单点了两个商品是合法多行订单，必须全部保留（KB-001 §3.6）。"""
    rows = [
        row(product_id="P01", amount="10.00"),
        row(product_id="P02", amount="20.00"),
    ]
    kept, report = clean_rows(rows, STORES, PRODUCTS)
    assert len(kept) == 2
    assert report.removed["6_duplicate_row"] == 0


def test_identical_rows_are_deduplicated():
    """七个字段完全相同的行只保留一条。"""
    rows = [row(), row()]
    kept, report = clean_rows(rows, STORES, PRODUCTS)
    assert len(kept) == 1
    assert report.removed["6_duplicate_row"] == 1


def test_same_order_same_product_different_qty_is_kept():
    rows = [row(qty="1"), row(qty="2")]
    kept, _ = clean_rows(rows, STORES, PRODUCTS)
    assert len(kept) == 2


def test_zero_amount_rows_are_neither_sales_nor_refunds():
    """KB-001 §4 只定义了 amount>0 的销售行与 amount<0 的退款行。"""
    rows = [
        row(amount="0.00"),
        row(order_id="ORD2", amount="¥0.00"),
        row(order_id="ORD3", amount="0"),
    ]
    kept, report = clean_rows(rows, STORES, PRODUCTS)
    assert kept == []
    assert report.removed.get("zero_amount") == 3


def test_refund_row_has_negative_amount_but_positive_qty():
    kept, report = clean_rows([row(amount="-10.00", qty="2")], STORES, PRODUCTS)
    assert len(kept) == 1
    assert kept[0][-1] == 1
    assert report.kept_refund_rows == 1


def test_day_first_date_is_parsed_day_first():
    assert parse_date("25-07-2026").isoformat() == "2026-07-25"
    assert parse_date("07-06-2026").isoformat() == "2026-06-07"


def test_currency_amount_is_recoverable():
    assert parse_amount("¥38.00") == (3800, "ok")
    assert parse_amount(" 38.00 ") == (3800, "ok")
