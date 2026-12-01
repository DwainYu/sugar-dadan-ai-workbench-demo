"""知识库对象：应用运行期间知识的唯一来源，只读。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from app.knowledge.index import SearchIndex
from app.knowledge.loader import read_knowledge_base
from app.knowledge.models import Category, KnowledgeDocument, SynonymGroup
from app.knowledge.retriever import RetrievedDocument, Retriever, SearchResult
from app.knowledge.synonyms import SynonymExpander


class KnowledgeBase:
    def __init__(
        self,
        categories: Sequence[Category],
        documents: Sequence[KnowledgeDocument],
        synonyms: Sequence[SynonymGroup],
    ) -> None:
        self.categories = tuple(categories)
        self._documents = tuple(documents)
        self._by_id = {document.id: document for document in self._documents}
        self._category_names = {category.code: category.name for category in self.categories}
        self._retriever = Retriever(SearchIndex(self._documents), SynonymExpander(synonyms))

    @classmethod
    def load(cls, directory: Path) -> KnowledgeBase:
        """读取并校验目录中的知识库文件；不合法时抛出 `KnowledgeBaseError`。"""
        data = read_knowledge_base(directory)
        return cls(data.categories, data.documents, data.synonyms)

    @property
    def documents(self) -> tuple[KnowledgeDocument, ...]:
        return self._documents

    def get(self, document_id: str) -> KnowledgeDocument | None:
        return self._by_id.get(document_id)

    def has_category(self, code: str) -> bool:
        return code in self._category_names

    def category_name(self, code: str) -> str:
        return self._category_names[code]

    def counts(self) -> list[tuple[Category, int]]:
        """按分类登记的顺序返回每个分类的条目数。"""
        counts = Counter(document.category for document in self._documents)
        return [(category, counts[category.code]) for category in self.categories]

    def search(self, question: str) -> SearchResult:
        """问答用的检索：只返回可以作为回答依据的条目。"""
        return self._retriever.search(question)

    def browse(
        self, *, category: str | None = None, q: str | None = None
    ) -> list[RetrievedDocument]:
        """浏览用的检索：有关键词时按相关度排序，没有时按文件顺序返回。"""
        text = (q or "").strip()
        if text:
            return [
                item
                for item in self._retriever.browse(text)
                if category in (None, item.document.category)
            ]
        documents = [
            document for document in self._documents if category in (None, document.category)
        ]
        return [RetrievedDocument(document, 0.0, ()) for document in documents]
