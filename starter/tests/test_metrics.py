"""指标口径的回归测试（KB-001 §4）。"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kbqa.cleaning import build_clean_db
from kbqa.tools import DataTools


def make_source(path: Path, sales: list[tuple]) -> Path:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE stores (store_id TEXT PRIMARY KEY, store_name TEXT, category TEXT, district TEXT);
        CREATE TABLE products (product_id TEXT PRIMARY KEY, product_name TEXT,
                               product_category TEXT, unit_price REAL);
        CREATE TABLE sales (order_id TEXT, date TEXT, store_id TEXT, product_id TEXT,
                            qty TEXT, amount TEXT, payment TEXT);
        """
    )
    conn.executemany("INSERT INTO stores VALUES (?,?,?,?)", [
        ("S01", "店一", "快餐", "上海"),
        ("S02", "店二", "快餐", "上海"),
    ])
    conn.executemany("INSERT INTO products VALUES (?,?,?,?)", [
        ("P01", "商品一", "主食", 10.0),
        ("P02", "商品二", "主食", 20.0),
    ])
    conn.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?)", sales)
    conn.commit()
    conn.close()
    return path


@pytest.fixture()
def tools(tmp_path):
    source = tmp_path / "pos.db"
    make_source(source, [
        # 一张订单两行明细：10 + 20 = 30 元，2 件；有效订单数应为 1
        ("ORD1", "2026-06-01", "S01", "P01", "1", "10.00", "微信"),
        ("ORD1", "2026-06-01", "S01", "P02", "1", "20.00", "微信"),
        # 第二天：30 元，1 件，一笔退款 -5 元（1 件）
        ("ORD2", "2026-06-02", "S01", "P01", "1", "30.00", "现金"),
        ("ORD3", "2026-06-02", "S01", "P01", "1", "-5.00", "现金"),
        # 门店筛选用：S02 一笔 7 元
        ("ORD4", "2026-06-03", "S02", "P02", "1", "7.00", "微信"),
    ])
    clean = tmp_path / "clean.db"
    build_clean_db(source, clean)
    return DataTools(clean)


def test_summary_counts_multiline_order_once(tools):
    data = tools.query_metrics("2026-06-01", "2026-06-01")
    assert data["orders"] == 1
    assert data["net_revenue"] == 30.0
    assert data["qty"] == 2
    assert data["aov"] == 30.0


def test_summary_includes_refunds(tools):
    data = tools.query_metrics("2026-06-02", "2026-06-02")
    assert data["net_revenue"] == 25.0
    assert data["refund_amount"] == 5.0
    assert data["orders"] == 1
    # 销量 = 销售行 qty - 退款行 qty
    assert data["qty"] == 0
    assert data["aov"] == 25.0


def test_summary_range_and_filters(tools):
    data = tools.query_metrics("2026-06-01", "2026-06-03")
    assert data["net_revenue"] == 62.0
    assert data["refund_amount"] == 5.0
    assert data["orders"] == 3
    assert data["qty"] == 3

    only_s02 = tools.query_metrics("2026-06-01", "2026-06-03", store_id="s02 ")
    assert only_s02["net_revenue"] == 7.0
    assert only_s02["orders"] == 1

    only_p02 = tools.query_metrics("2026-06-01", "2026-06-03", product_id="P02")
    assert only_p02["net_revenue"] == 27.0
    assert only_p02["orders"] == 2


def test_summary_empty_range_is_zero_not_error(tools):
    data = tools.query_metrics("2026-09-01", "2026-09-30")
    assert data["net_revenue"] == 0.0
    assert data["refund_amount"] == 0.0
    assert data["orders"] == 0
    assert data["qty"] == 0
    assert data["aov"] is None


def test_zero_amount_rows_ignored_in_metrics(tmp_path):
    """0 元明细不是销售行也不是退款行，不能计入订单、销量或健康检查。"""
    source = tmp_path / "pos.db"
    make_source(source, [
        ("ORD1", "2026-06-01", "S01", "P01", "1", "10.00", "微信"),
        ("ORD2", "2026-06-01", "S01", "P01", "1", "0.00", "微信"),
        ("ORD3", "2026-06-02", "S01", "P01", "1", "¥0.00", "微信"),
        ("ORD4", "2026-06-02", "S01", "P01", "1", "0", "微信"),
    ])
    clean = tmp_path / "clean.db"
    build_clean_db(source, clean)
    tools = DataTools(clean)

    assert tools.valid_sales_rows() == 1

    first = tools.query_metrics("2026-06-01", "2026-06-01")
    assert (first["net_revenue"], first["orders"], first["qty"], first["aov"]) == (10.0, 1, 1, 10.0)

    only_zero = tools.query_metrics("2026-06-02", "2026-06-02")
    assert only_zero["net_revenue"] == 0.0
    assert only_zero["orders"] == 0
    assert only_zero["qty"] == 0
    assert only_zero["aov"] is None

    days = {item["date"]: item for item in
            tools.daily_metrics("2026-06-01", "2026-06-02")["days"]}
    assert days["2026-06-02"]["orders"] == 0
    assert days["2026-06-02"]["aov"] is None


def test_daily_has_every_day_and_refund_day(tools):
    data = tools.daily_metrics("2026-06-01", "2026-06-04")
    days = {item["date"]: item for item in data["days"]}
    assert len(data["days"]) == 4
    assert days["2026-06-01"]["net_revenue"] == 30.0
    assert days["2026-06-02"]["net_revenue"] == 25.0
    assert days["2026-06-02"]["orders"] == 1
    assert days["2026-06-04"]["net_revenue"] == 0.0
    assert days["2026-06-04"]["aov"] is None
