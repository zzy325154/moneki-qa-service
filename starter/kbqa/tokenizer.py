"""分词。

中文的词之间没有空格，按空白切只能得到整句。这里用汉字二元组（bigram）
加单字、英文与数字按词取，BM25 才有可比的词项。
"""

from __future__ import annotations

import re
import unicodedata

#: 分词规则变了，索引缓存必须失效。
TOKENIZER_VERSION = "tokenizer-3"

#: 中文里几乎不携带信息的字。只用在“查询覆盖率”上，索引照常保留全部词。
STOP_CHARS = frozenset("的了吗呢是在有和与及或就都也还把被给对从向于个些这那哪什么怎样如何多少几请帮我你他它可以能要想会一下少吧啊呀们么样过得着为所")
STOP_WORDS = frozenset("the a an of to in is are and or for on at it this that how what".split())

_CJK = "㐀-䶿一-鿿豈-﫿"
_RUN = re.compile(r"[%s]+|[a-z0-9]+(?:[._\-/][a-z0-9]+)*" % _CJK)


def normalise(text: str) -> str:
    """全角转半角、统一大小写，比较与分词都走这一层。"""
    return unicodedata.normalize("NFKC", text or "").lower()


def _is_cjk(char: str) -> bool:
    return "㐀" <= char <= "䶿" or "一" <= char <= "鿿" or "豈" <= char <= "﫿"


def tokenize(text: str) -> list[str]:
    """切成 BM25 用的词项：汉字二元组 + 单字，英文/数字按整词。"""
    tokens: list[str] = []
    for match in _RUN.finditer(normalise(text)):
        run = match.group(0)
        if not _is_cjk(run[0]):
            tokens.append(run)
            continue
        tokens.append(run)
        tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def content_tokens(text: str) -> list[str]:
    """去掉虚词之后的查询词，用来算“这个问题被文档覆盖了多少”。"""
    kept = []
    for token in tokenize(text):
        if token in STOP_WORDS:
            continue
        if all(char in STOP_CHARS for char in token):
            continue
        kept.append(token)
    return kept
