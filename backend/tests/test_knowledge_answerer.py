"""知识问答的编排：检索 → 提示词 → 模型 → 校验 → 结果。

在 LLMClient 接缝上测试：检索与校验是真实代码，模型换成按脚本输出的假模型。
这里关心的是"每一步给下一步什么"，所以会检查发给模型的提示词里装了什么。
"""

import json
from typing import Any

import pytest

from app.knowledge.answerer import answer_question
from app.knowledge.base import KnowledgeBase
from app.llm.base import LLMRequest
from tests.support import ScriptedClient, scripted

ASK_TOAST = "云朵芝士吐司多少钱"
TOAST_ID = "product-yunduo-cheese-toast"


@pytest.fixture
def knowledge(real_knowledge_base: KnowledgeBase) -> KnowledgeBase:
    return real_knowledge_base


def cited(answer: str, document_id: str, quote: str, n: int = 1) -> str:
    return json.dumps(
        {
            "answerable": True,
            "answer": answer,
            "citations": [{"n": n, "document_id": document_id, "quote": quote}],
        },
        ensure_ascii=False,
    )


def what_the_model_received(client: ScriptedClient) -> tuple[str, str, list[dict[str, Any]]]:
    request = client.requests[0]
    assert isinstance(request.context, dict)
    documents = request.context["documents"]
    assert isinstance(documents, list)
    return request.system, request.user, documents


class TestAnswered:
    def test_answer_is_returned_with_its_sources(self, knowledge: KnowledgeBase) -> None:
        client = scripted(cited("云朵芝士吐司 22 元一袋，会员价 19.8 元[1]。", TOAST_ID, "22 元"))

        result = answer_question(ASK_TOAST, knowledge, client)

        assert result.status == "answered"
        assert result.answer == "云朵芝士吐司 22 元一袋，会员价 19.8 元[1]。"
        assert [(source.n, source.document.id, source.quote) for source in result.sources] == [
            (1, TOAST_ID, "22 元")
        ]
        assert result.reason == ""
        assert result.candidates == []

    def test_model_is_called_once_with_the_retrieved_documents(
        self, knowledge: KnowledgeBase
    ) -> None:
        client = scripted(cited("云朵芝士吐司 22 元一袋[1]。", TOAST_ID, "22 元"))

        answer_question(ASK_TOAST, knowledge, client)

        assert len(client.requests) == 1
        request = client.requests[0]
        assert isinstance(request, LLMRequest)
        system, user, documents = what_the_model_received(client)
        assert system
        assert ASK_TOAST in user
        # 提示词里只有检索到的条目，编号从 1 连续，与回答里的引用编号一致
        assert [document["n"] for document in documents] == list(range(1, len(documents) + 1))
        assert documents[0]["id"] == TOAST_ID
        assert "19.8" in user
        assert "22 元" in user


class TestNotFound:
    def test_nothing_retrieved_means_the_model_is_not_called(
        self, knowledge: KnowledgeBase
    ) -> None:
        client = scripted()

        result = answer_question("榴莲披萨多少钱", knowledge, client)

        assert result.status == "not_found"
        assert result.answer == ""
        assert result.sources == []
        assert client.requests == []

    def test_model_judging_the_evidence_insufficient(self, knowledge: KnowledgeBase) -> None:
        client = scripted('{"answerable": false, "answer": "", "citations": []}')

        result = answer_question(ASK_TOAST, knowledge, client)

        assert result.status == "not_found"
        assert result.answer == ""
        assert result.sources == []
        # 模型当时看到的条目要如实告诉使用者：几种吐司都带“吐司”和价格，所以都被查阅过
        checked_ids = [item.document.id for item in result.checked]
        assert checked_ids[0] == TOAST_ID
        assert len(checked_ids) == 3


class TestBlocked:
    def test_fabricated_number_is_not_passed_on(self, knowledge: KnowledgeBase) -> None:
        client = scripted(cited("云朵芝士吐司 88 元一袋[1]。", TOAST_ID, "22 元"))

        result = answer_question(ASK_TOAST, knowledge, client)

        assert result.status == "blocked"
        assert result.answer == ""
        assert result.sources == []
        assert "88" in result.reason
        # 候选条目照常给到，供人工查阅
        assert [document.id for document in result.candidates] == [TOAST_ID]

    def test_citation_out_of_range(self, knowledge: KnowledgeBase) -> None:
        client = scripted(cited("云朵芝士吐司 22 元一袋[9]。", TOAST_ID, "22 元", n=9))

        result = answer_question(ASK_TOAST, knowledge, client)

        assert result.status == "blocked"
        assert result.answer == ""


def test_blank_question_is_rejected_before_any_work(knowledge: KnowledgeBase) -> None:
    client = scripted()

    with pytest.raises(ValueError):
        answer_question("   ", knowledge, client)

    assert client.requests == []
