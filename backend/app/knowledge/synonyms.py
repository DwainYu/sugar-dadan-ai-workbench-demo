"""同义词扩展：把口语说法换成条目里的标准说法。

例如条目里写的是“保质期”，店员会问“能放几天”。检索时两者按同一个意思处理，
并把“因为问的是能放几天，所以按保质期查了”记下来，用于向使用者解释。
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.knowledge.models import SynonymGroup


@dataclass(frozen=True)
class QueryExpansion:
    """一次扩展：问题里出现了 `trigger`（与标准说法不同的写法），因此也按 `term` 检索。"""

    term: str
    trigger: str


class SynonymExpander:
    def __init__(self, groups: Iterable[SynonymGroup]) -> None:
        self._groups = tuple(groups)
        self.attribute_vocabulary = frozenset(
            group.canonical for group in self._groups if group.attribute
        )

    def expand(self, text: str) -> list[QueryExpansion]:
        """返回 `text` 中隐含的标准说法。问题里已经直接写了标准说法的，不算扩展。"""
        return [
            QueryExpansion(group.canonical, written)
            for group, written in self._mentions(text)
            if written != group.canonical
        ]

    def attributes_in(self, text: str) -> list[str]:
        """问题里直接写了标准说法的商品属性（“保质期是多久”里的“保质期”）。"""
        return [
            group.canonical for group in self._groups if group.attribute and group.canonical in text
        ]

    def _mentions(self, text: str) -> list[tuple[SynonymGroup, str]]:
        """每个同义词组在问题里最多出现一次：写了标准说法，或写了其中一种口语说法。"""
        mentions: list[tuple[SynonymGroup, str]] = []
        for group in self._groups:
            if group.canonical in text:
                mentions.append((group, group.canonical))
                continue
            variants = [variant for variant in group.variants if variant in text]
            if variants:
                # 多个说法同时出现时，报告最长的那一个，读起来最接近原话
                mentions.append((group, max(variants, key=len)))
        return mentions
