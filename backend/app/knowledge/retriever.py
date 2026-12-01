"""检索策略：一个问题，哪些条目可以作为回答依据。

`search` 服务于问答，宁缺毋滥：

1. 命中的条目必须“是关于某个主题的”：它的标题或常见叫法里出现了查询词，而且不只是
   “保质期”“价格”这类属性词。只问了“多少钱”时没有主题，知识库不知道问的是哪件商品，不作答。
2. 问题里带主题词（“蛋糕卷能放几天”里的“蛋糕卷”）时，标题或常见叫法必须对上主题词，
   这样只提到“蛋糕”的戚风蛋糕不会因为也有保质期而被当成依据。
   问题里没有主题词（“打烊之后要检查什么”“拉肚子了怎么办”）时，退回到第 1 条。
3. 得分低于最佳命中 75% 的条目去掉，最多取 5 条。
4. 例外：标题或常见叫法正好是某个同义说法的标准说法（“拉肚子”对“疑似食物中毒事件处理”），
   这样的条目一定保留。它和问题字面上可能一个词都不重合，第 2 步和第 3 步都会把它筛掉，
   而它往往才是最相关的那一条。

`browse` 服务于知识库浏览，口径宽松：只要命中就返回，按相关度排序。
"""

from dataclasses import dataclass

from app.knowledge.index import Aspect, ScoredDocument, SearchIndex
from app.knowledge.models import KnowledgeDocument
from app.knowledge.synonyms import QueryExpansion, SynonymExpander
from app.knowledge.tokenizer import tokenize

RELATIVE_THRESHOLD = 0.75
ANSWER_EVIDENCE_LIMIT = 5
CHECKED_LIMIT = 3


@dataclass(frozen=True)
class ExpandedQuery:
    """一次检索实际使用的查询词：主题词，以及按同义说法处理的部分。"""

    text: str
    # 问题里除同义说法之外的词，每个词单独计分
    subjects: tuple[str, ...]
    # 按同义说法处理的部分，每组只计一次
    aspects: tuple[Aspect, ...]
    # 其中属于“属性”的查询词（保质期、价格、储存、过敏原）切分后的词
    attribute_terms: frozenset[str]
    expansions: tuple[QueryExpansion, ...]
    # 问题问的是哪一项信息，用条目里的标准说法表示（“能放几天”“保质期是多久”都给出“保质期”）
    attributes: tuple[str, ...]

    @property
    def terms(self) -> tuple[str, ...]:
        """全部查询词，按“主题词、标准说法、原话”的顺序去重。"""
        return tuple(
            dict.fromkeys(
                (*self.subjects, *(term for aspect in self.aspects for term in aspect.terms))
            )
        )


@dataclass(frozen=True)
class RetrievedDocument:
    document: KnowledgeDocument
    score: float
    # 在这个条目里出现过的查询词，按查询词的顺序排列
    matched_terms: tuple[str, ...]


@dataclass(frozen=True)
class SearchResult:
    query: ExpandedQuery
    # 可以作为回答依据的条目；为空表示知识库回答不了这个问题
    hits: list[RetrievedDocument]
    # 系统为这个问题查阅过的最靠前的几个条目。没有答案时也要如实告诉使用者查过什么
    checked: list[RetrievedDocument]


def _retrieved(item: ScoredDocument) -> RetrievedDocument:
    return RetrievedDocument(item.document, item.score, item.matched_terms)


class Retriever:
    def __init__(self, index: SearchIndex, expander: SynonymExpander) -> None:
        self._index = index
        self._expander = expander

    def analyze(self, text: str) -> ExpandedQuery:
        expansions = tuple(self._expander.expand(text))
        attribute_names = self._expander.attribute_vocabulary
        # 同义说法（原话 → 标准说法）从问题里摘出来单独成组，剩下的才是主题词
        pairs = [(expansion.trigger, expansion.term) for expansion in expansions]
        pairs.extend((term, term) for term in self._expander.attributes_in(text))
        remainder = text
        for spoken, _ in sorted(pairs, key=lambda pair: len(pair[0]), reverse=True):
            remainder = remainder.replace(spoken, " ")
        aspects = tuple(
            Aspect(tuple(tokenize(spoken)), tuple(tokenize(written))) for spoken, written in pairs
        )
        attribute_terms = frozenset(
            term
            for _, written in pairs
            if written in self._expander.attribute_vocabulary
            for term in tokenize(written)
        )
        # 口语说法（“能放几天”）与直接写了标准说法（“保质期是多久”）都算，按出现顺序
        implied = [expansion.term for expansion in expansions if expansion.term in attribute_names]
        asked_about = tuple(dict.fromkeys((*implied, *self._expander.attributes_in(text))))
        return ExpandedQuery(
            text, tuple(tokenize(remainder)), aspects, attribute_terms, expansions, asked_about
        )

    def search(self, question: str) -> SearchResult:
        query = self.analyze(question.strip())
        scored = self._index.score(query.subjects, query.aspects)
        subjects = set(query.subjects)
        named_terms = {term for aspect in query.aspects for term in aspect.canonical}

        def about_a_topic(item: ScoredDocument) -> bool:
            # 标题或常见叫法里有查询词，且不只是“保质期”“价格”这类属性词
            return bool(set(item.headline_terms) - query.attribute_terms)

        def about_the_subject(item: ScoredDocument) -> bool:
            return bool(subjects & set(item.headline_terms))

        def named(item: ScoredDocument) -> bool:
            # 标题或常见叫法正好是某个同义说法的标准说法：这条知识就是讲它的。
            # 它和问题字面上可能一个词都不重合（“拉肚子”对“疑似食物中毒事件处理”）。
            return bool(named_terms & set(item.headline_terms))

        on_topic = [item for item in scored if about_a_topic(item)]
        on_the_subject = [item for item in on_topic if about_the_subject(item)]
        # 名字就是同义说法的条目不受相对阈值限制，也不要求标题里有主体词：
        # 它的标题就是问题所指的，不是“沾一点边”。阈值是为了去掉只沾边的条目，
        # 用它筛掉这样一条，会漏掉最相关的知识。
        named_entries = [item for item in on_topic if named(item)]
        candidates = on_the_subject or on_topic
        hits: list[RetrievedDocument] = []
        if candidates:
            floor = candidates[0].score * RELATIVE_THRESHOLD
            kept = [item for item in candidates if item.score >= floor]
            hits = [
                *(_retrieved(item) for item in kept),
                *(_retrieved(item) for item in named_entries if item not in kept),
            ][:ANSWER_EVIDENCE_LIMIT]
        return SearchResult(
            query=query, hits=hits, checked=[_retrieved(item) for item in scored[:CHECKED_LIMIT]]
        )

    def browse(self, text: str) -> list[RetrievedDocument]:
        query = self.analyze(text)
        return [_retrieved(item) for item in self._index.score(query.subjects, query.aspects)]
