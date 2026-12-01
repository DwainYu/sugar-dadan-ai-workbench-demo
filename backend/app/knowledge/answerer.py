"""知识问答的编排：检索 → 提示词 → 模型 → 校验 → 结果。

这一层不做检索（交给 retriever），也不做校验（交给 guard），它负责把两者接起来，
并且保证几条与安全直接相关的顺序：

- 检索不到条目时**不调用模型**，直接返回未收录。没有依据就不给模型开口的机会。
- 模型的输出一律经过校验。校验不通过就不下发回答，只给原因与候选条目。
- 提示词里只放检索到的条目，编号与引用编号一致。
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.knowledge.base import KnowledgeBase
from app.knowledge.guard import VerifiedAnswer, source_text, verify
from app.knowledge.models import KnowledgeDocument
from app.knowledge.prompts import SYSTEM_PROMPT, USER_TEMPLATE
from app.knowledge.retriever import RetrievedDocument
from app.llm.base import LLMClient, LLMRequest

AnswerStatus = Literal["answered", "blocked", "not_found"]


@dataclass(frozen=True)
class Source:
    """回答里的一处引用：指向哪条知识、摘录了哪句原文。"""

    n: int
    document: KnowledgeDocument
    quote: str


@dataclass(frozen=True)
class AnswerResult:
    status: AnswerStatus
    # 仅 answered 时有内容
    answer: str
    sources: list[Source]
    # 系统为这个问题查阅过的最靠前的几个条目
    checked: list[RetrievedDocument]
    # blocked 时说明拦在哪里
    reason: str = ""
    # blocked 时留给使用者人工查阅的候选条目
    candidates: list[KnowledgeDocument] = field(default_factory=list)


def answer_question(question: str, knowledge: KnowledgeBase, llm: LLMClient) -> AnswerResult:
    """回答一个问题。question 必须是非空字符串；是否为空由接口层校验。"""
    stripped = question.strip()
    if not stripped:
        raise ValueError("问题不能为空")

    search = knowledge.search(stripped)
    if not search.hits:
        # 没有依据：不调用模型
        return AnswerResult("not_found", "", [], list(search.checked))

    documents = [item.document for item in search.hits]
    request = build_request(stripped, documents, search.query.attributes)
    verified = verify(llm.complete(request), documents)
    return _result(verified, documents, list(search.checked))


def build_request(
    question: str, documents: list[KnowledgeDocument], attributes: Sequence[str] = ()
) -> LLMRequest:
    """组装发给模型的请求。条目编号从 1 开始，与回答里的引用编号一致。

    attributes 是问题问的那项信息的标准说法（价格、保质期……）。真实模型不需要它，
    Mock 用它来定位条目里对应的那一行，从而走通与真实模型相同的链路。
    """
    blocks = [
        f"[{n}] {document.title}（id：{document.id}）\n{source_text(document)}"
        for n, document in enumerate(documents, start=1)
    ]
    return LLMRequest(
        system=SYSTEM_PROMPT,
        user=USER_TEMPLATE.format(documents="\n\n".join(blocks), question=question),
        task="knowledge_answer",
        context={
            "question": question,
            "attributes": list(attributes),
            "documents": [
                {
                    "n": n,
                    "id": document.id,
                    "title": document.title,
                    "summary": document.summary,
                    "details": list(document.details),
                }
                for n, document in enumerate(documents, start=1)
            ],
        },
    )


def _result(
    verified: VerifiedAnswer, documents: list[KnowledgeDocument], checked: list[RetrievedDocument]
) -> AnswerResult:
    if verified.status == "answered":
        by_id = {document.id: document for document in documents}
        sources = [
            Source(citation.n, by_id[citation.document_id], citation.quote)
            for citation in verified.citations
        ]
        return AnswerResult("answered", verified.answer, sources, checked)
    candidates = documents if verified.status == "blocked" else []
    return AnswerResult(verified.status, "", [], checked, verified.reason, candidates)
