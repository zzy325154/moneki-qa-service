"""健康检查的回归测试：计数要如实。"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kbqa.config import Settings
from kbqa.service import Service
from test_metrics import make_source


def make_settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    kb = tmp_path / "kb"
    data.mkdir()
    kb.mkdir()
    make_source(data / "pos.db", [
        ("ORD1", "2026-06-01", "S01", "P01", "1", "10.00", "微信"),
        ("ORD1", "2026-06-01", "S01", "P02", "1", "20.00", "微信"),
        ("ORD2", "2026-06-02", "S02", "P01", "1", "7.00", "现金"),
        # 0 元明细既不是销售行也不是退款行，不能进有效明细数
        ("ORD3", "2026-06-03", "S02", "P01", "1", "0.00", "现金"),
    ])
    (kb / "KB-101_手册.md").write_text("# 手册\n\n内容。\n", encoding="utf-8")
    (kb / "KB-102_通知.txt").write_text("通知内容。\n", encoding="utf-8")
    (kb / "README.md").write_text("目录说明，不是文档。\n", encoding="utf-8")
    return Settings(
        data_dir=data,
        kb_dir=kb,
        var_dir=tmp_path / "var",
        today=date(2026, 9, 1),
        llm_base_url="",
        llm_api_key="",
        llm_model="",
        llm_timeout=120.0,
        chat_budget=150.0,
    )


def test_health_counts_documents_not_files(tmp_path):
    service = Service(make_settings(tmp_path))
    body = service.health()
    assert body["kb_docs"] == 2, "README.md 没有 KB 编号，不算文档"
    assert body["kb_chunks"] >= 2
    assert body["valid_sales_rows"] == 3
