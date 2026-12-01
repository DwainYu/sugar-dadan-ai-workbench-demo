"""回答校验：模型的回答能不能下发。

这是防编造的最后一道闸门。规则见 SPEC 的 R1、R2：
- 引用标记 [n] 必须对应一条引用，n 不越界，引用的条目必须在本次检索结果里；
- 每条引用的摘录必须是该条目原文的子串；
- 回答里的每个句子都要带引用，不能夹带不挂靠任何条目的论断；
- 回答里的阿拉伯数字必须能在**被引用条目**的原文里找到。

结构不对（不是 JSON 对象、字段类型不符）抛 LLMBadOutputError，由接口层映射为 502；
内容不合规返回 blocked，调用方据此不下发模型回答。
"""

import json

import pytest

from app.knowledge.models import KnowledgeDocument
from app.llm.errors import LLMBadOutputError

SOURCE = "模拟产品手册（虚构数据）"


def document(
    document_id: str,
    title: str,
    summary: str,
    *details: str,
) -> KnowledgeDocument:
    return KnowledgeDocument(
        id=document_id,
        title=title,
        category="products",
        kind="product",
        keywords=[title],
        summary=summary,
        details=list(details),
        source=SOURCE,
        updated_at="2026-11-01",
    )


TOAST = document(
    "product-toast",
    "云朵芝士吐司",
    "云朵芝士吐司：22 元/袋，常温可放 2 天。",
    "价格：22 元/袋，会员价 19.8 元",
    "保质期：常温 2 天",
    "储存：常温保存，避免暴晒",
)
TART = document(
    "product-tart",
    "葡式蛋挞",
    "葡式蛋挞：5 元/个，常温可放 1 天。",
    "价格：5 元/个，2 个 10 元",
    "保质期：常温 1 天",
)
EVIDENCE = [TOAST, TART]

TOAST_SHELF_LIFE = "保质期：常温 2 天"


def reply(answer: str, *citations: dict[str, object]) -> str:
    """拼成模型约定输出的 JSON 字符串。"""
    return json.dumps(
        {"answerable": True, "answer": answer, "citations": list(citations)},
        ensure_ascii=False,
    )


def quote(n: int, document_id: str, text: str) -> dict[str, object]:
    return {"n": n, "document_id": document_id, "quote": text}


def verify(text: str, evidence: list[KnowledgeDocument] | None = None):
    from app.knowledge.guard import verify as run

    return run(text, EVIDENCE if evidence is None else evidence)


class TestAccepted:
    def test_citation_in_range_and_numbers_grounded(self) -> None:
        text = reply("云朵芝士吐司常温可放 2 天[1]。", quote(1, "product-toast", TOAST_SHELF_LIFE))

        result = verify(text)

        assert result.status == "answered"
        assert result.answer == "云朵芝士吐司常温可放 2 天[1]。"
        assert [(c.n, c.document_id, c.quote) for c in result.citations] == [
            (1, "product-toast", TOAST_SHELF_LIFE)
        ]
        assert result.reason == ""

    def test_citation_numbers_follow_the_citation_list_not_the_document_order(self) -> None:
        text = reply("云朵芝士吐司常温可放 2 天[2]。", quote(2, "product-toast", TOAST_SHELF_LIFE))

        result = verify(text)

        assert result.status == "answered"
        assert [c.n for c in result.citations] == [2]

    def test_citation_marker_can_sit_after_the_sentence_punctuation(self) -> None:
        """“……设防。[1]”与“……设防[1]。”等价：模型两种写法都很常见。"""
        text = reply(
            "云朵芝士吐司常温可放 2 天。[1]会员价 19.8 元[1]。",
            quote(1, "product-toast", "价格：22 元/袋，会员价 19.8 元"),
        )

        result = verify(text)

        assert result.status == "answered"

    def test_marker_after_punctuation_still_belongs_to_the_previous_sentence(self) -> None:
        """引用标记跟在前一句后面，救不了后面那句没有引用的话。"""
        text = reply(
            "云朵芝士吐司常温可放 2 天。[1]买两袋送咖啡。",
            quote(1, "product-toast", TOAST_SHELF_LIFE),
        )

        result = verify(text)

        assert result.status == "blocked"
        assert "买两袋送咖啡" in result.reason

    def test_numbers_may_come_from_different_cited_documents(self) -> None:
        text = reply(
            "云朵芝士吐司常温可放 2 天[1]。葡式蛋挞只能放 1 天[2]。",
            quote(1, "product-toast", TOAST_SHELF_LIFE),
            quote(2, "product-tart", "保质期：常温 1 天"),
        )

        result = verify(text)

        assert result.status == "answered"
        assert [c.n for c in result.citations] == [1, 2]

    def test_quote_may_be_taken_from_the_summary_or_the_title(self) -> None:
        text = reply("常温可放 2 天[1]。", quote(1, "product-toast", "常温可放 2 天"))

        result = verify(text)

        assert result.status == "answered"

    def test_numbers_written_in_chinese_are_not_subject_to_the_number_rule(self) -> None:
        """R2 只管阿拉伯数字：“两天”“两个”不做核对，避免误拦。"""
        text = reply(
            "建议顾客当天吃完，最多放两天[1]。", quote(1, "product-toast", TOAST_SHELF_LIFE)
        )

        result = verify(text)

        assert result.status == "answered"

    def test_citation_marker_can_sit_inside_parentheses(self) -> None:
        text = reply(
            "云朵芝士吐司常温可放 2 天（见知识库[1]）。",
            quote(1, "product-toast", TOAST_SHELF_LIFE),
        )

        result = verify(text)

        assert result.status == "answered"


class TestBlocked:
    def test_citation_number_out_of_range(self) -> None:
        text = reply("云朵芝士吐司常温可放 2 天[3]。", quote(3, "product-toast", TOAST_SHELF_LIFE))

        result = verify(text)

        assert result.status == "blocked"
        assert result.answer == ""
        assert result.citations == []
        assert "引用越界" in result.reason

    def test_marker_without_a_matching_citation(self) -> None:
        text = reply("云朵芝士吐司常温可放 2 天[1]。", quote(2, "product-toast", TOAST_SHELF_LIFE))

        result = verify(text)

        assert result.status == "blocked"
        assert "引用" in result.reason

    def test_no_citation_at_all(self) -> None:
        result = verify(reply("云朵芝士吐司常温可放 2 天。"))

        assert result.status == "blocked"
        assert "没有引用" in result.reason

    def test_sentence_without_citation_next_to_a_cited_one(self) -> None:
        text = reply(
            "云朵芝士吐司常温可放 2 天[1]。买两袋送咖啡。",
            quote(1, "product-toast", TOAST_SHELF_LIFE),
        )

        result = verify(text)

        assert result.status == "blocked"
        assert "买两袋送咖啡" in result.reason

    def test_citation_pointing_outside_the_retrieved_evidence(self) -> None:
        text = reply("别的面包 5 元[1]。", quote(1, "product-not-retrieved", "价格：5 元"))

        result = verify(text)

        assert result.status == "blocked"
        assert "product-not-retrieved" in result.reason

    def test_quote_that_is_not_verbatim_from_the_source(self) -> None:
        text = reply(
            "云朵芝士吐司常温可放 2 天[1]。",
            quote(1, "product-toast", "常温可放两天，开封后尽快食用"),
        )

        result = verify(text)

        assert result.status == "blocked"
        assert "原文" in result.reason

    def test_number_not_in_the_cited_document(self) -> None:
        text = reply("云朵芝士吐司常温可放 7 天[1]。", quote(1, "product-toast", TOAST_SHELF_LIFE))

        result = verify(text)

        assert result.status == "blocked"
        assert "7" in result.reason

    def test_number_from_a_document_that_is_not_cited(self) -> None:
        """“1 天”确实在知识库里，但出自没被引用的葡式蛋挞。回答只引用了吐司，
        所以按被引用条目核对，1 找不到。"""
        text = reply("云朵芝士吐司常温可放 1 天[1]。", quote(1, "product-toast", TOAST_SHELF_LIFE))

        result = verify(text)

        assert result.status == "blocked"
        assert "1" in result.reason

    def test_partial_match_of_a_number_does_not_count(self) -> None:
        """知识里是 19.8 元，回答写成 19 元：不能因为“19 是 19.8 的一部分”就放行。"""
        text = reply(
            "云朵芝士吐司会员价 19 元[1]。",
            quote(1, "product-toast", "价格：22 元/袋，会员价 19.8 元"),
        )

        result = verify(text)

        assert result.status == "blocked"

    def test_result_of_arithmetic_is_blocked(self) -> None:
        """模型自己算出来的差价不是知识库事实。宁可拦，也不放行推算出的数字。"""
        text = reply(
            "云朵芝士吐司会员价 19.8 元，比原价便宜 2.2 元[1]。",
            quote(1, "product-toast", "价格：22 元/袋，会员价 19.8 元"),
        )

        result = verify(text)

        assert result.status == "blocked"
        assert "2.2" in result.reason

    def test_english_sentence_without_citation_is_blocked(self) -> None:
        """英文用句点分句；小数点后面紧跟数字，不算句子边界。"""
        text = reply(
            "Toast is 22 yuan[1]. Member price is 19.8 yuan, a real bargain.",
            quote(1, "product-toast", "价格：22 元/袋，会员价 19.8 元"),
        )

        result = verify(text)

        assert result.status == "blocked"
        assert "real bargain" in result.reason

    def test_english_sentences_that_each_carry_a_citation_are_accepted(self) -> None:
        text = reply(
            "Toast is 22 yuan[1]. Member price is 19.8 yuan[1].",
            quote(1, "product-toast", "价格：22 元/袋，会员价 19.8 元"),
        )

        result = verify(text)

        assert result.status == "answered"

    def test_leading_line_without_a_citation_is_blocked(self) -> None:
        """“根据知识库：”这类引导语如果不带引用，也算没有依据的句子。"""
        text = reply(
            "根据知识库：\n云朵芝士吐司常温可放 2 天[1]。",
            quote(1, "product-toast", TOAST_SHELF_LIFE),
        )

        result = verify(text)

        assert result.status == "blocked"


class TestNotFound:
    def test_model_says_the_evidence_is_insufficient(self) -> None:
        result = verify('{"answerable": false, "answer": "", "citations": []}')

        assert result.status == "not_found"
        assert result.answer == ""
        assert result.citations == []

    def test_unanswerable_output_cannot_smuggle_in_an_answer(self) -> None:
        """模型说答不了，却又附了一段回答：回答不下发。"""
        result = verify('{"answerable": false, "answer": "大概能放 7 天", "citations": []}')

        assert result.status == "not_found"
        assert result.answer == ""
        assert result.citations == []


class TestMalformedOutput:
    @pytest.mark.parametrize("text", ["抱歉，我无法回答。", "[1, 2, 3]", '{"answerable": "yes"}'])
    def test_output_without_the_agreed_structure(self, text: str) -> None:
        with pytest.raises(LLMBadOutputError):
            verify(text)


def test_verify_refuses_to_run_without_evidence() -> None:
    """没有依据就不该走到模型这一步；走到这里说明调用方出错了。"""
    with pytest.raises(ValueError):
        verify(reply("随便写[1]。", quote(1, "product-toast", TOAST_SHELF_LIFE)), [])
