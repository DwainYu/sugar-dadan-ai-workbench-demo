"""中文分词：二元切分。

不做词典分词。中文相邻两个字组成一个词元（“保质期”→“保质”“质期”），
英文与数字按整体计（“WiFi”→“wifi”，“19.8”→“19.8”），标点与空格用来断开。

对几十条短条目来说，二元切分的召回够用，而且命中的词可以直接讲给使用者听。
代价是词元不是完整的词，所以“能放几天”这种与原文没有共同词元的说法要靠同义词扩展。
"""

import re
from collections.abc import Iterable

# CJK 统一表意文字：扩展 A 区与基本区
_CJK_RANGE = r"㐀-䶿一-鿿"
_RUN = re.compile(rf"[{_CJK_RANGE}]+|[0-9]+(?:\.[0-9]+)?|[A-Za-z]+")

# 含这些字的词元一定是虚词（助词、语气词、代词、连词），直接丢弃。
_STOP_IF_EITHER = frozenset("的了吗呢吧啊呀嘛与和及是我你他她它这那哪怎什")
# 这些字只有相邻两个都是时才构成虚词（“可以”“多少”）。
# 不能一律丢弃：“可颂”“不得”“有效期”“申请”“是否”是实词，要保留。
_STOP_ONLY_IF_BOTH = frozenset("在有无不没就都也还又可要需做几多少个")
# 客套话与口语填充词，整体出现时丢弃。为了不出怪词元，切成词元前先从文本里挖掉。
_FILLER = re.compile(
    "|".join(sorted(("请问", "麻烦", "一下", "告诉", "想知道"), key=len, reverse=True))
)


def _is_stopword(token: str) -> bool:
    if any(char in _STOP_IF_EITHER for char in token):
        return True
    return len(token) == 2 and all(char in _STOP_ONLY_IF_BOTH for char in token)


def _is_cjk(text: str) -> bool:
    if not text:
        return False
    code = ord(text[0])
    return 0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF


def _split_run(run: str) -> Iterable[str]:
    if not _is_cjk(run):
        return (run,)
    if len(run) == 1:
        # 单独成段的汉字（“元”“袋”）：虚词不要，其余保留
        return () if _is_stopword(run) else (run,)
    return (run[start : start + 2] for start in range(len(run) - 1))


def tokenize(text: str) -> list[str]:
    """把一段文字切成检索用的词元，保持出现顺序。空字符串得到空列表。"""
    tokens: list[str] = []
    for match in _RUN.finditer(_FILLER.sub(" ", text).lower()):
        tokens.extend(piece for piece in _split_run(match.group()) if not _is_stopword(piece))
    return tokens


def readable_terms(terms: Iterable[str]) -> list[str]:
    """把命中的词元合并成读得懂的词，用于向使用者解释命中了什么。

    按原顺序，把首尾相接的词元连成一个词：["蛋糕", "糕卷", "保质", "质期"] → ["蛋糕卷", "保质期"]。
    """

    def joins(previous: str, term: str) -> bool:
        return _is_cjk(term) and _is_cjk(previous) and len(term) == 2 and previous.endswith(term[0])

    merged: list[str] = []
    for term in terms:
        if merged and joins(merged[-1], term):
            merged[-1] = merged[-1] + term[1]
        else:
            merged.append(term)
    return merged
