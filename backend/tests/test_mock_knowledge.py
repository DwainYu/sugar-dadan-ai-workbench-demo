"""Mock 模型的知识问答输出。

Mock 不是语言模型，它按检索到的条目套规则生成答案。这些测试确认：
- 它遵守与真实模型相同的 JSON 约定，并且**自己生成的输出能通过真实的校验器**；
- 问某一项信息时取条目里对应的那一行，没问具体哪一项时念出摘要；
- 它的输出同样遵守“每句自带引用”的规则；
- hallucination 故障产出“格式正确、内容编造”的输出，端到端会被拦截；
- 没有检索到条目时不会走到模型这一步，走到了就是调用顺序错了。

期望值都是照着知识条目原文手写的，不从 Mock 的实现里推出来。
"""

import json

import pytest

from app.config import MockFault
from app.knowledge.answerer import answer_question, build_request
from app.knowledge.base import KnowledgeBase
from app.knowledge.guard import verify
from app.llm.base import LLMRequest
from app.llm.mock import MockLLMClient

# 推荐问题与 Mock 模式下预期出现的条目；评估脚本用的是同一批问题
CASES: list[tuple[str, str]] = [
    ("云朵芝士吐司多少钱", "product-yunduo-cheese-toast"),
    ("蛋糕卷能放几天", "product-swiss-cake-roll"),
    ("海盐泡芙需要冷藏吗", "product-sea-salt-puff"),
    ("打烊之后要检查什么", "ops-closing-checklist"),
    ("洗手要洗多久", "safety-hand-hygiene"),
    ("可以退货吗", "svc-refund"),
]


@pytest.fixture
def knowledge(real_knowledge_base: KnowledgeBase) -> KnowledgeBase:
    return real_knowledge_base


def mock(fault: MockFault = "none") -> MockLLMClient:
    return MockLLMClient(fault=fault)


class TestMockAnswers:
    @pytest.mark.parametrize(("question", "document_id"), CASES)
    def test_mock_answer_passes_the_real_guard(
        self, knowledge: KnowledgeBase, question: str, document_id: str
    ) -> None:
        """走完整的真实链路：检索 → Mock 生成 → 真实校验器。"""
        result = answer_question(question, knowledge, mock())

        assert result.status == "answered", result.reason
        assert result.answer
        assert document_id in [source.document.id for source in result.sources]
        # 每一处摘录都是知识条目原文的一部分
        for source in result.sources:
            document = source.document
            original = "\n".join((document.title, document.summary, *document.details))
            assert source.quote in original

    def test_asking_for_a_fact_reads_the_matching_line(self, knowledge: KnowledgeBase) -> None:
        toast = knowledge.get("product-yunduo-cheese-toast")
        assert toast is not None

        result = answer_question("云朵芝士吐司多少钱", knowledge, mock())

        assert result.answer == "价格：22 元/袋，会员价 19.8 元[1]。"
        assert [(source.n, source.document.id, source.quote) for source in result.sources] == [
            (1, toast.id, "价格：22 元/袋，会员价 19.8 元")
        ]

    def test_everyday_wording_reaches_the_right_line_through_synonyms(
        self, knowledge: KnowledgeBase
    ) -> None:
        """“能放几天”→保质期：Mock 复用的是检索层真实的同义词结果。两条蛋糕卷各答各的。"""
        roll = knowledge.get("product-swiss-cake-roll")
        matcha = knowledge.get("product-matcha-cake-roll")
        assert roll is not None and matcha is not None
        line = "保质期：冷藏 3 天，以包装标注的生产日期为准"

        result = answer_question("蛋糕卷能放几天", knowledge, mock())

        assert result.answer == f"原味瑞士蛋糕卷：{line}[1]。抹茶瑞士蛋糕卷：{line}[2]。"
        assert [(source.n, source.document.id, source.quote) for source in result.sources] == [
            (1, roll.id, line),
            (2, matcha.id, line),
        ]

    def test_all_toasts_report_their_own_allergens(self, knowledge: KnowledgeBase) -> None:
        result = answer_question("吐司有没有过敏原", knowledge, mock())

        assert result.answer == (
            "全麦吐司：过敏原：含小麦[1]。"
            "生吐司（厚切）：过敏原：含小麦、牛奶、鸡蛋[2]。"
            "云朵芝士吐司：过敏原：含小麦、牛奶、鸡蛋[3]。"
        )
        assert [source.n for source in result.sources] == [1, 2, 3]

    def test_question_about_a_procedure_reads_out_the_summaries(
        self, knowledge: KnowledgeBase
    ) -> None:
        """没问具体哪一项时，Mock 把每条依据的摘要念出来，不会展开步骤。"""
        result = answer_question("打烊之后要检查什么", knowledge, mock())

        assert result.answer == (
            "21:30 停止营业后，完成营业款清点、临期过期商品下架、清洁、设备断电、记录与设防[1]。"
            "每日 10:00、16:00 和闭店前各检查一次保质期[2]；"
            "过期商品立即下架并登记报损，不得销售、赠送或由员工带走[2]。"
        )
        assert [source.n for source in result.sources] == [1, 2]

    def test_every_sentence_carries_its_own_citation(self, knowledge: KnowledgeBase) -> None:
        """摘要里用分号分成两句，两句都要自带引用——与真实模型遵守同一条规则，
        标点保持原样。"""
        result = answer_question("洗手要洗多久", knowledge, mock())

        assert result.answer == (
            "接触食品前、如厕后、接触钱款或垃圾后必须洗手，揉搓不少于 20 秒[1]；"
            "接触即食食品须戴一次性手套[1]。"
        )

    def test_a_fact_the_entry_does_not_have_reads_out_the_summary(
        self, knowledge: KnowledgeBase
    ) -> None:
        """Mock 的局限：问一项条目里没有的信息（热量），Mock 分不清这是“问流程”
        还是“问一个没有的属性”，会念出摘要而不是回答未收录。

        真实模型受提示词约束，这种情况下应回答未收录；编排层的这条路径由
        test_knowledge_answerer 里的脚本化模型覆盖。这里把 Mock 的实际表现固定下来，
        免得文档里对 Mock 的描述与它的行为不一致。
        """
        lemon_tea = knowledge.get("product-lemon-tea")
        assert lemon_tea is not None

        result = answer_question("手打柠檬茶热量多少", knowledge, mock())

        assert result.status == "answered"
        assert (
            result.answer
            == "手打柠檬茶：每杯 500 毫升，售价 12 元，现制现售，建议 2 小时内饮用[1]。"
        )
        assert [source.document.id for source in result.sources] == [lemon_tea.id]


class TestHallucinationFault:
    def test_output_is_well_formed_but_the_number_is_invented(
        self, knowledge: KnowledgeBase
    ) -> None:
        search = knowledge.search("云朵芝士吐司多少钱")
        documents = [hit.document for hit in search.hits]

        text = mock("hallucination").complete(
            build_request("云朵芝士吐司多少钱", documents, ("价格",))
        )

        # 格式完全正确，引用也是原文……
        parsed = json.loads(text)
        assert parsed["answerable"] is True
        assert parsed["citations"] == [
            {
                "n": 1,
                "document_id": "product-yunduo-cheese-toast",
                "quote": "价格：22 元/袋，会员价 19.8 元",
            }
        ]
        # ……但回答里的数字被改过了，过不了校验器
        assert "88" in parsed["answer"]
        assert verify(text, documents).status == "blocked"

    def test_the_fault_is_intercepted_end_to_end(self, knowledge: KnowledgeBase) -> None:
        result = answer_question("云朵芝士吐司多少钱", knowledge, mock("hallucination"))

        assert result.status == "blocked"
        assert result.answer == ""
        assert result.sources == []
        # 候选条目照常给到，供人工查阅
        assert [document.id for document in result.candidates] == ["product-yunduo-cheese-toast"]


def test_mock_refuses_to_answer_without_evidence() -> None:
    request = LLMRequest(
        system="s", user="u", task="knowledge_answer", context={"question": "问问", "documents": []}
    )

    with pytest.raises(ValueError):
        mock().complete(request)
