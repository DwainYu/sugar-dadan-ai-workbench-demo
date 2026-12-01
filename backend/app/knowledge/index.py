"""检索索引：带字段权重的 BM25。

为什么打分是可以解释的：每个条目的得分只来自“查询词在这个条目的哪些字段里出现了几次”，
没有任何隐藏语义。标题里出现比正文里出现更重要（权重更大），几乎所有条目都有的词不重要（逆文档频率）。
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from app.knowledge.models import KnowledgeDocument
from app.knowledge.tokenizer import tokenize

# 标题与常见叫法最能说明“这条知识是关于什么的”，所以权重最高
FIELD_WEIGHTS: dict[str, float] = {
    "title": 3.0,
    "keywords": 2.5,
    "summary": 1.5,
    "details": 1.0,
}
_K1 = 1.5
_B = 0.75


@dataclass(frozen=True)
class Aspect:
    """同一个意思的两种写法：`trigger` 是问题里的原话，`canonical` 是条目里的标准说法。

    打分时只算一次，并且优先用原话：条目里写了原话就按原话算，没写才按标准说法算。
    """

    trigger: tuple[str, ...]
    canonical: tuple[str, ...]

    @property
    def terms(self) -> tuple[str, ...]:
        """查询词顺序：先原话，后标准说法——“打烊 → 闭店”读起来最接近使用者的提问。"""
        return self.trigger + self.canonical


@dataclass(frozen=True)
class ScoredDocument:
    document: KnowledgeDocument
    score: float
    # 在这个条目里出现过的查询词，按“主题词、标准说法、原话”的顺序排列
    matched_terms: tuple[str, ...]
    # 其中出现在标题或常见叫法里的查询词。只在正文里碰到同一个词的条目，可能只是顺带提到
    headline_terms: tuple[str, ...]


def _fields(document: KnowledgeDocument) -> dict[str, str]:
    return {
        "title": document.title,
        "keywords": " ".join(document.keywords),
        "summary": document.summary,
        "details": "\n".join(document.details),
    }


def _alternative_score(weights: dict[str, float], terms: Sequence[str]) -> float:
    return sum(weights.get(term, 0.0) for term in terms)


class SearchIndex:
    def __init__(self, documents: Sequence[KnowledgeDocument]) -> None:
        self._documents = tuple(documents)
        self._weighted_tf: list[dict[str, float]] = []
        self._headline_terms: list[frozenset[str]] = []
        self._document_frequency: Counter[str] = Counter()
        lengths: list[float] = []

        for document in self._documents:
            texts = _fields(document)
            self._headline_terms.append(
                frozenset(tokenize(texts["title"]) + tokenize(texts["keywords"]))
            )
            term_frequency: dict[str, float] = {}
            for field_name, weight in FIELD_WEIGHTS.items():
                for term, count in Counter(tokenize(texts[field_name])).items():
                    term_frequency[term] = term_frequency.get(term, 0.0) + weight * count
            self._weighted_tf.append(term_frequency)
            self._document_frequency.update(term_frequency.keys())
            lengths.append(sum(term_frequency.values()))

        self._lengths = lengths
        self._average_length = sum(lengths) / len(lengths) if lengths else 0.0

    def score(
        self, subjects: Sequence[str], aspects: Sequence[Aspect] = ()
    ) -> list[ScoredDocument]:
        """给每个至少命中一个查询词的条目打分，按得分从高到低返回；得分相同的保持文件顺序。

        `subjects` 是问题里除同义说法之外的词，每个词单独计分；`aspects` 是同义说法，每组只计一次。
        """
        terms = tuple(
            dict.fromkeys((*subjects, *(term for aspect in aspects for term in aspect.terms)))
        )
        scored: list[ScoredDocument] = []
        for position, term_frequency in enumerate(self._weighted_tf):
            matched = tuple(term for term in terms if term in term_frequency)
            if not matched:
                continue
            # 条目越长，同一个词出现同样的次数越不算什么（BM25 的长度归一化）
            length_factor = _K1 * (1 - _B + _B * self._lengths[position] / self._average_length)
            weights = {
                term: self._idf(term)
                * term_frequency[term]
                * (_K1 + 1)
                / (term_frequency[term] + length_factor)
                for term in matched
            }
            headline = self._headline_terms[position]
            total = _alternative_score(weights, subjects) + sum(
                self._aspect_score(weights, aspect) for aspect in aspects
            )
            scored.append(
                ScoredDocument(
                    document=self._documents[position],
                    score=total,
                    matched_terms=matched,
                    headline_terms=tuple(term for term in matched if term in headline),
                )
            )
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored

    @staticmethod
    def _aspect_score(weights: dict[str, float], aspect: Aspect) -> float:
        trigger_score = _alternative_score(weights, aspect.trigger)
        if trigger_score > 0.0:
            return trigger_score
        return _alternative_score(weights, aspect.canonical)

    def _idf(self, term: str) -> float:
        """出现在越多条目里的词越不重要；加 1 保证分数不会为负。"""
        document_frequency = self._document_frequency[term]
        corpus_size = len(self._documents)
        return math.log(1 + (corpus_size - document_frequency + 0.5) / (document_frequency + 0.5))
