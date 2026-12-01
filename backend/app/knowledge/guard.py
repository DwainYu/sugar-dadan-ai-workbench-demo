"""回答校验：模型的回答能不能下发给使用者。

这是防编造的最后一道闸门，对应 SPEC 的 R1、R2。它只看三样东西——模型的输出、
本次检索到的条目——不做任何"理解"，全部是可以逐条复现的字符串规则：

1. 结构：必须是一个 JSON 对象，answerable 是布尔值；可回答时 answer 是字符串、
   citations 是 {n, document_id, quote} 的列表。结构不对抛 LLMBadOutputError。
2. 引用：n 在 1..N 之内（N 为检索到的条目数），document_id 必须是本次检索到的条目，
   quote 必须是该条目原文（标题、摘要、明细）的子串。
3. 回答：每个有实质内容的句子都带 [n] 标记，每个 [n] 都有对应的引用。
4. 数字：回答里出现的阿拉伯数字，必须能在**该句所引用条目**的原文里按完整数字找到。

任一内容规则不满足 → blocked，回答与引用都不下发，只返回原因和候选条目。
模型判断证据不足 → not_found。
"""

import re
from dataclasses import dataclass
from typing import Literal

from app.knowledge.models import KnowledgeDocument
from app.llm.errors import LLMBadOutputError
from app.llm.output import parse_json_object

AnswerStatus = Literal["answered", "blocked", "not_found"]

# 引用标记：方括号里一个正整数
_MARKER = re.compile(r"\[(\d+)\]")
# 阿拉伯数字：整数或小数（不含正负号，"0-4" 会得到 0 和 4）
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
# 句子边界：中文句末标点、换行；英文句点只在后面是空白或结束时算（19.8 不受影响）。
# 句末标点后面紧跟的空白与引用标记一并算作这句的结尾。
_SENTENCE_END = re.compile(r"[。！？；\n]+(?:[ \t]*\[\d+\])*|\.(?=\s|$)")


@dataclass(frozen=True)
class Citation:
    n: int
    document_id: str
    quote: str


@dataclass(frozen=True)
class VerifiedAnswer:
    status: AnswerStatus
    # 仅 answered 时有内容
    answer: str
    citations: list[Citation]
    # blocked 时说明拦在哪里，面向使用者
    reason: str


def source_text(document: KnowledgeDocument) -> str:
    """一条知识的全部原文。摘录与数字都只认这里的文字。"""
    return "\n".join((document.title, document.summary, *document.details))


def verify(text: str, evidence: list[KnowledgeDocument]) -> VerifiedAnswer:
    """校验一次模型输出。evidence 为空属于调用方的错误：没有依据时不应调用模型。

    结构不对时抛 LLMBadOutputError，由接口层映射为 502 llm_bad_output。
    """
    if not evidence:
        raise ValueError("没有检索到依据时不应校验模型输出")

    answerable, answer, citations = _parse(text)
    if not answerable:
        # 证据不足：模型附带的任何回答都不下发
        return VerifiedAnswer("not_found", "", [], "")

    documents = {document.id: document for document in evidence}
    known: dict[int, KnowledgeDocument] = {}
    for citation in citations:
        if citation.n > len(evidence):
            return _blocked(f"引用越界：[{citation.n}] 超出了本次检索到的 {len(evidence)} 条知识")
        if citation.n in known:
            return _blocked(f"引用重复：[{citation.n}] 出现了两次")
        document = documents.get(citation.document_id)
        if document is None:
            return _blocked(f"引用的条目不在本次检索结果里：{citation.document_id}")
        if citation.quote not in source_text(document):
            return _blocked("引用的摘录不是知识条目的原文")
        known[citation.n] = document

    problem = _check_answer(answer, known)
    if problem:
        return _blocked(problem)
    return VerifiedAnswer("answered", answer, citations, "")


def _parse(text: str) -> tuple[bool, str, list[Citation]]:
    value = parse_json_object(text)

    answerable = value.get("answerable")
    if not isinstance(answerable, bool):
        raise LLMBadOutputError("模型输出缺少 answerable")

    answer = value.get("answer", "")
    if not isinstance(answer, str):
        raise LLMBadOutputError("模型输出的 answer 不是字符串")

    raw_citations = value.get("citations", [])
    if not isinstance(raw_citations, list):
        raise LLMBadOutputError("模型输出的 citations 不是列表")
    citations = [_citation(item) for item in raw_citations]
    return answerable, answer, citations


def _citation(item: object) -> Citation:
    if not isinstance(item, dict):
        raise LLMBadOutputError("模型输出的引用不是对象")
    n = item.get("n")
    document_id = item.get("document_id")
    quote = item.get("quote")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise LLMBadOutputError("模型输出的引用编号不合法")
    if not isinstance(document_id, str) or not document_id:
        raise LLMBadOutputError("模型输出的引用缺少条目")
    if not isinstance(quote, str) or not quote.strip():
        raise LLMBadOutputError("模型输出的引用缺少摘录")
    return Citation(n=n, document_id=document_id, quote=quote.strip())


def split_sentences(text: str) -> list[str]:
    """按句末标点切成句子，保留句末标点，去掉空句子。

    回答校验与 Mock 生成共用这一份“什么算一句话”的定义，两边不会不一致：
    - 英文的句点只在后面是空白或结束时才算：19.8 元 不会被切开。
    - 紧跟在句末标点后面的引用标记算前一句的：“……设防。[1]”与“……设防[1]。”等价。
      模型两种写法都很常见，不该因为标点的位置被判成“没有引用”。
    """
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        sentence = text[start : match.end()]
        if sentence.strip():
            sentences.append(sentence.strip())
        start = match.end()
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


def _check_answer(answer: str, known: dict[int, KnowledgeDocument]) -> str | None:
    """返回第一处不合规的说明；全部合规返回 None。known 的键都已通过引用校验。"""
    stripped = _MARKER.sub("", answer).strip()
    if not stripped:
        return "回答内容为空"
    if not known:
        return "回答没有引用任何知识条目"

    missing = sorted({int(marker) for marker in _MARKER.findall(answer)} - known.keys())
    if missing:
        return f"回答里的引用标记 {missing} 没有对应的引用"

    # 逐句检查：去掉引用标记后仍有实质内容的句子，必须自带引用
    for sentence in split_sentences(answer):
        cited = {int(marker) for marker in _MARKER.findall(sentence)}
        content = _MARKER.sub("", sentence).strip()
        if not cited:
            return f"有句子没有带引用：{content}"
        sources = [source_text(known[n]) for n in cited]
        for number in _NUMBER.findall(content):
            if not any(_has_number(source, number) for source in sources):
                return f"回答里的数字 {number} 在所引用的知识原文里找不到"
    return None


def _has_number(source: str, number: str) -> bool:
    """原文里是否有这个**完整**数字。19 不算出现在 19.8 里，5 不算出现在 15 里。"""
    return number in _NUMBER.findall(source)


def _blocked(reason: str) -> VerifiedAnswer:
    return VerifiedAnswer("blocked", "", [], reason)
