"""Mock 模型：确定性的规则模拟器，不是语言模型。

它不联网、不需要密钥，但走与真实模型完全相同的链路：
读取同一份提示词接口、返回同一种 JSON 约定、抛出同一类错误。
用来在没有推理 API 时完整演示和测试"提示词组装 → 调用 → 解析 → 校验 → 展示"。

它不代表真实模型的语言理解能力，这一点在界面和文档里都会说明。

知识问答的模拟方式：条目明细是“标签：内容”的行（价格：22 元/袋…）。
Mock 找出标签对应问题所问信息（价格、保质期……）的那一行，原样念出来并引用它。
条目里没有那一行时回答未收录。所以它的回答要么是原文，要么不说。

文案生成的模拟方式：把店员填写的事实清单按场景的格式原样排列，见 `mock_marketing`。
"""

import json
import re
from typing import assert_never

from app.config import MOCK_MODEL_NAME, MockFault
from app.knowledge.guard import split_sentences
from app.llm.base import LLMRequest
from app.llm.errors import LLMProviderError, LLMTimeoutError
from app.llm.mock_marketing import marketing_copy

_LABEL = re.compile(r"^\s*(?P<label>[^：:]{1,12})[：:]")


class MockLLMClient:
    provider = "mock"

    def __init__(self, fault: MockFault = "none") -> None:
        self._fault = fault
        self.model = MOCK_MODEL_NAME

    @property
    def is_mock(self) -> bool:
        return True

    def complete(self, request: LLMRequest) -> str:
        match self._fault:
            case "timeout":
                raise LLMTimeoutError("模拟：模型服务响应超时")
            case "provider_error":
                raise LLMProviderError("模拟：模型服务返回错误", status_code=500)
            case "malformed":
                # 看起来是一句正常的话，但不是约定的 JSON
                return "抱歉，我暂时无法回答这个问题。"
            case "hallucination" | "none":
                result = generate(request, hallucinate=self._fault == "hallucination")
                return json.dumps(result, ensure_ascii=False)
            case _:
                assert_never(self._fault)


def generate(request: LLMRequest, *, hallucinate: bool) -> dict[str, object]:
    """按任务类型生成符合 JSON 约定的结果；hallucinate 为真时故意编造内容，用来演示防护。"""
    match request.task:
        case "knowledge_answer":
            return knowledge_answer(request, hallucinate=hallucinate)
        case "marketing_copy":
            return marketing_copy(dict(request.context), hallucinate=hallucinate)


def knowledge_answer(request: LLMRequest, *, hallucinate: bool) -> dict[str, object]:
    documents = request.context.get("documents", [])
    if not isinstance(documents, list) or not documents:
        # 检索不到条目时不应该调用模型；走到了说明调用顺序错了
        raise ValueError("没有检索到条目时不应调用模型")

    attributes = _strings(request.context.get("attributes", []))
    asked_for_a_specific_fact = bool(attributes)

    lines: list[tuple[dict[str, object], str]] = []
    for item in documents:
        if not isinstance(item, dict):
            continue
        # 问的是某一项信息（价格、保质期）：取条目里对应的那一行。
        # 没问具体哪一项（“打烊之后要检查什么”）：取这条知识的摘要——
        # Mock 不会展开步骤，只会念出摘要；真实模型才会依据全文分步回答。
        line = _line_about(item, attributes) if asked_for_a_specific_fact else item.get("summary")
        if isinstance(line, str) and line:
            lines.append((item, line))

    if not lines:
        return {"answerable": False, "answer": "", "citations": []}

    sentences: list[str] = []
    citations: list[dict[str, object]] = []
    for item, line in lines:
        n = item.get("n", 0)
        # 多条依据问同一项信息时，加上条目标题以免分不清是哪条的
        prefix = (
            f"{item.get('title', '')}：" if len(lines) > 1 and asked_for_a_specific_fact else ""
        )
        # 摘要里可能不止一句：每句都要自带引用，与真实模型遵守同一条规则
        for sentence in split_sentences(line):
            spoken = _NUMBER.sub(lambda m: _wrong(m.group()), sentence) if hallucinate else sentence
            # 摘要的句子自带句末标点；明细行（“价格：22 元/袋，会员价 19.8 元”）没有，补上句号
            if sentence[-1] not in "。！？；":
                spoken += "。"
            sentences.append(f"{prefix}{spoken[:-1]}[{n}]{spoken[-1]}")
        # 摘录始终是原文：hallucination 故障只改回答里的数字，引用仍然是真的
        citations.append({"n": n, "document_id": item.get("id", ""), "quote": line})
    return {"answerable": True, "answer": "".join(sentences), "citations": citations}


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _wrong(number: str) -> str:
    """把一个数字改成一个明显不对的数：整数部分加 66。22 → 88，19.8 → 85.8。"""
    if "." in number:
        whole, fraction = number.split(".", 1)
        return f"{int(whole) + 66}.{fraction}"
    return str(int(number) + 66)


def _line_about(item: dict[str, object], attributes: list[str]) -> str | None:
    """条目明细里，标签对应问题所问信息的第一行。"""
    details = item.get("details", [])
    if not isinstance(details, list) or not attributes:
        return None
    for detail in details:
        if not isinstance(detail, str):
            continue
        label = _LABEL.match(detail)
        if label and any(name in label.group("label") for name in attributes):
            return detail
    return None


def _strings(value: object) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []
