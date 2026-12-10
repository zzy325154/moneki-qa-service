"""知识库加载与索引的回归测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kbqa.chunker import chunk_documents
from kbqa.index import load_index
from kbqa.loader import load_knowledge_base


def write(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=encoding)
    return path


def make_kb(root: Path) -> Path:
    write(root / "handbook" / "KB-101_手册.md", "# 手册\n\n净营业额含退款。\n")
    write(root / "legacy" / "KB-102_旧导出.txt", "营业时间 07:00-22:00。\n", encoding="gb18030")
    write(
        root / "reference" / "KB-103_FAQ.html",
        "<html><head><title>FAQ</title></head><body><p>发票请联系前台。</p></body></html>",
    )
    write(root / "README.md", "这个不是文档。\n")
    return root


def test_loads_md_txt_and_html(tmp_path):
    """交接文档说三种格式都支持，实际只加载了 .md。"""
    documents, _ = load_knowledge_base(make_kb(tmp_path))
    ids = sorted(document.doc_id for document in documents)
    assert ids == ["KB-101", "KB-102", "KB-103"]

    by_id = {document.doc_id: document for document in documents}
    assert "营业时间" in by_id["KB-102"].text
    assert by_id["KB-102"].fmt == "txt"
    assert "发票请联系前台" in by_id["KB-103"].text
    assert by_id["KB-103"].fmt == "html"


def test_doc_id_comes_from_filename_not_front_matter(tmp_path):
    """契约：doc_id 指知识库文件名开头的编号，文件头写错了也以文件名为准。"""
    path = tmp_path / "KB-074_通知.md"
    path.write_text(
        "---\ndoc_id: KB-047\ntitle: 通知\n---\n\n正文内容。\n", encoding="utf-8"
    )
    documents, _ = load_knowledge_base(tmp_path)
    assert [document.doc_id for document in documents] == ["KB-074"]


def test_every_chunk_is_indexed(tmp_path):
    """一篇文档的多个片段必须全部进索引，而不是每篇只留最后一块。"""
    root = make_kb(tmp_path)
    long_text = "# 长文档\n\n" + "\n\n".join("第 %d 段。" % i + "内容" * 60 for i in range(5)) + "\n"
    write(root / "handbook" / "KB-104_长文档.md", long_text)

    documents, _ = load_knowledge_base(root)
    expected = chunk_documents(documents)
    index = load_index(root, tmp_path / "cache" / "index.json")
    assert len(index.chunks) == len(expected)
    assert len(index.chunks) > len(documents)
    assert len({chunk.chunk_id for chunk in index.chunks}) == len(index.chunks)


def test_cache_follows_kb_content(tmp_path):
    """知识库内容变了，缓存必须失效（契约 §5：索引要能感知知识库变化）。"""
    root = tmp_path / "kb"
    write(root / "KB-201_通知.md", "# 通知\n\n旧内容：周五营业到九点。\n")
    cache = tmp_path / "cache" / "index.json"

    first = load_index(root, cache)
    assert "旧内容" in first.texts["KB-201"]

    write(root / "KB-201_通知.md", "# 通知\n\n新内容：周五营业到十点。\n")
    second = load_index(root, cache)
    assert "新内容" in second.texts["KB-201"]
