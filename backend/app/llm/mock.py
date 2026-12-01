"""Mock 模型：确定性的规则模拟器，不是语言模型。

它不联网、不需要密钥，但走与真实模型完全相同的链路：
读取同一份提示词接口、返回同一种 JSON 约定、抛出同一类错误。
用来在没有推理 API 时完整演示和测试"提示词组装 → 调用 → 解析 → 校验 → 展示"。

它不代表真实模型的语言理解能力，这一点在界面和文档里都会说明。
"""

import json
from typing import assert_never

from app.config import MOCK_MODEL_NAME, MockFault
from app.llm.base import LLMRequest
from app.llm.errors import LLMProviderError, LLMTimeoutError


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
    raise NotImplementedError(f"Mock 尚未实现任务 {request.task!r} 的正常输出")
