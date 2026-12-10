"""历史时点检索的回归测试。

问“某个月当时有效的规定”时，检索要按那个时间点判生效/废止，
不能只按系统的“今天”过滤。
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kbqa.index import load_index
from kbqa.retriever import Retriever

TODAY = date(2026, 9, 1)


def write_doc(root: Path, name: str, body: str, meta: dict) -> None:
    head = "\n".join("%s: %s" % (key, value) for key, value in meta.items())
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n%s\n---\n\n%s\n" % (head, body), encoding="utf-8")


def add_distractors(root: Path) -> None:
    for index in range(1, 7):
        write_doc(
            root,
            "notices/KB-9%02d_通知.md" % index,
            "# 通知 %d\n\n本周门店排班与设备巡检安排，详见附件。" % index,
            {"doc_id": "KB-9%02d" % index, "title": "通知 %d" % index,
             "type": "通知", "status": "现行", "effective_from": "2026-01-01"},
        )


def build(tmp_path: Path) -> Retriever:
    kb = tmp_path / "kb"
    kb.mkdir()
    write_doc(
        kb, "policies/KB-012_退款政策_v1.md",
        "# 退款政策 v1\n\n外卖订单在订单送达后 48 小时内可以申请退款。",
        {"doc_id": "KB-012", "title": "退款政策 v1", "type": "政策",
         "status": "已废止", "effective_from": "2025-10-01", "superseded_by": "KB-013"},
    )
    write_doc(
        kb, "policies/KB-013_退款政策_v2.md",
        "# 退款政策 v2\n\n外卖订单在订单送达后 24 小时内可以申请退款。",
        {"doc_id": "KB-013", "title": "退款政策 v2", "type": "政策",
         "status": "现行", "effective_from": "2026-06-15"},
    )
    write_doc(
        kb, "policies/KB-010_会员储值政策_v1.md",
        "# 会员储值政策 v1\n\n单笔充值满 500 元送 50 元。",
        {"doc_id": "KB-010", "title": "会员储值政策 v1", "type": "政策",
         "status": "已废止", "effective_from": "2026-01-01", "superseded_by": "KB-011"},
    )
    write_doc(
        kb, "policies/KB-011_会员储值政策_v2.md",
        "# 会员储值政策 v2\n\n单笔充值满 500 元送 80 元。",
        {"doc_id": "KB-011", "title": "会员储值政策 v2", "type": "政策",
         "status": "现行", "effective_from": "2026-07-01"},
    )
    add_distractors(kb)
    return Retriever(load_index(kb, tmp_path / "cache" / "index.json"), TODAY)


def test_may_refund_policy_is_v1(tmp_path):
    retriever = build(tmp_path)
    hits = retriever.search("2026年5月的时候外卖订单的退款期限是多久", top_k=5)
    ids = [hit.doc_id for hit in hits.hits]
    assert "KB-012" in ids, ids
    assert "KB-013" not in ids, "6 月才生效的 v2 不该出现在 5 月的问题里"


def test_june_membership_policy_is_v1(tmp_path):
    retriever = build(tmp_path)
    hits = retriever.search("2026年6月的时候充500送多少", top_k=5)
    ids = [hit.doc_id for hit in hits.hits]
    assert "KB-010" in ids, ids
    assert "KB-011" not in ids, "7 月才生效的 v2 不该出现在 6 月的问题里"


def test_top_k_counts_filtered_chunks(tmp_path):
    """被版本过滤掉的片段也要能垫满 top_k：契约只按索引片段总数允许少给。"""
    kb = tmp_path / "kb"
    kb.mkdir()
    write_doc(
        kb, "policies/KB-501_旧.md", "# 旧政策\n\n外卖退款规则。",
        {"doc_id": "KB-501", "title": "旧政策", "type": "政策", "status": "已废止",
         "effective_from": "2025-01-01", "superseded_by": "KB-502"},
    )
    write_doc(
        kb, "policies/KB-502_新.md", "# 新政策\n\n现行业务说明。",
        {"doc_id": "KB-502", "title": "新政策", "type": "政策", "status": "现行",
         "effective_from": "2026-06-01"},
    )
    retriever = Retriever(load_index(kb, tmp_path / "cache" / "index.json"), TODAY)
    result = retriever.search("外卖退款规则", top_k=2)
    assert len(result.hits) == 2
    assert result.hits[0].doc_id == "KB-502"
    assert result.hits[1].padded is True


def test_superseded_version_still_found_for_its_own_period(tmp_path):
    """KB-013 被 2026-08 的新版取代后，问 7 月仍要能取到 KB-013。"""
    retriever = build(tmp_path)
    write_doc(
        tmp_path / "kb", "policies/KB-014_退款政策_v3.md",
        "# 退款政策 v3\n\n外卖订单在订单送达后 12 小时内可以申请退款。",
        {"doc_id": "KB-014", "title": "退款政策 v3", "type": "政策",
         "status": "现行", "effective_from": "2026-08-01"},
    )
    # 重写 KB-013 的头，声明已被 KB-014 取代
    write_doc(
        tmp_path / "kb", "policies/KB-013_退款政策_v2.md",
        "# 退款政策 v2\n\n外卖订单在订单送达后 24 小时内可以申请退款。",
        {"doc_id": "KB-013", "title": "退款政策 v2", "type": "政策",
         "status": "已废止", "effective_from": "2026-06-15", "superseded_by": "KB-014"},
    )
    retriever = Retriever(
        load_index(tmp_path / "kb", tmp_path / "cache2" / "index.json"), TODAY
    )
    hits = retriever.search("今年7月的时候外卖订单多久内可以退款", top_k=5)
    ids = [hit.doc_id for hit in hits.hits]
    assert "KB-013" in ids, ids
    assert "KB-014" not in ids, "8 月才生效的新版不该出现在 7 月的问题里"
