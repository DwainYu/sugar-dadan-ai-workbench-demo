"""测试辅助：在 LLMClient 边界替换模型、在 HTTP 传输边界模拟服务商。"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2

from app.llm.anthropic_client import AnthropicClient
from app.llm.base import LLMRequest
from app.llm.openai_compatible_client import OpenAICompatibleClient

TEST_API_KEY = "sk-test-key-NOT-A-REAL-KEY"


class ScriptedClient:
    """按脚本依次返回文本或抛出异常的假模型。用于测试"检索 → 提示词 → 校验 → 结果"的编排。"""

    provider = "scripted"
    model = "scripted-model"
    is_mock = True

    def __init__(self, *outcomes: str | Exception) -> None:
        self._outcomes = list(outcomes)
        self.requests: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> str:
        self.requests.append(request)
        if not self._outcomes:
            raise AssertionError("测试没有为这次模型调用准备脚本")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def scripted(*outcomes: str | Exception) -> ScriptedClient:
    return ScriptedClient(*outcomes)


Handler = Callable[[httpx2.Request], httpx2.Response]


class FakeProvider:
    """记录 SDK 实际发出的请求，并依次返回预设的响应或异常（最后一个会重复使用）。"""

    def __init__(self, *outcomes: httpx2.Response | Exception) -> None:
        if not outcomes:
            raise ValueError("至少需要一个预设结果")
        self._outcomes = list(outcomes)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        outcome = self._outcomes.pop(0) if len(self._outcomes) > 1 else self._outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def last_body(self) -> dict[str, Any]:
        return json.loads(self.requests[-1].content)

    def last_authorization(self) -> str | None:
        return self.requests[-1].headers.get("authorization")


def anthropic_client(provider: Handler) -> AnthropicClient:
    return AnthropicClient(
        api_key=TEST_API_KEY,
        model="claude-opus-5-5",
        base_url="https://api.anthropic.example.test",
        timeout=5.0,
        transport=httpx2.MockTransport(provider),
    )


def openai_client(provider: Handler) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(
        api_key=TEST_API_KEY,
        model="vendor-model",
        base_url="https://vendor.example.test/v1",
        timeout=5.0,
        transport=httpx2.MockTransport(provider),
    )


def anthropic_response(text: str, stop_reason: str = "end_turn") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "test-model",
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 12, "output_tokens": 7},
        },
    )


def openai_response(text: str, finish_reason: str = "stop") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 1700000000,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 7, "total_tokens": 19},
        },
    )


def anthropic_error_response(status_code: int, message: str) -> httpx2.Response:
    return httpx2.Response(
        status_code,
        json={"type": "error", "error": {"type": "api_error", "message": message}},
    )


def openai_error_response(status_code: int, message: str) -> httpx2.Response:
    return httpx2.Response(
        status_code,
        json={"error": {"message": message, "type": "server_error", "code": None}},
    )


def timed_out() -> httpx2.ReadTimeout:
    return httpx2.ReadTimeout("read timed out")


def connection_refused() -> httpx2.ConnectError:
    return httpx2.ConnectError("connection refused")


# ---- 知识库 ----

PRODUCT_CATEGORY = {"code": "products", "name": "商品信息", "description": "虚构商品"}

SIMULATED_PRODUCT: dict[str, Any] = {
    "id": "product-test-bread",
    "title": "测试面包",
    "category": "products",
    "kind": "product",
    "keywords": ["面包"],
    "summary": "测试面包：售价 9 元，常温保质期 1 天。",
    "details": ["价格：9 元/袋", "保质期：常温 1 天"],
    "source": "模拟产品手册（虚构数据）",
    "updated_at": "2026-11-01",
}


def write_knowledge_base(directory: Path, overrides: dict[str, object] | None = None) -> Path:
    """写出一个最小的合法知识库；overrides 用来替换或追加其中的文件。"""

    files: dict[str, object] = {
        "categories.json": [PRODUCT_CATEGORY],
        "products.json": [SIMULATED_PRODUCT],
        "synonyms.json": {"groups": []},
    }
    files.update(overrides or {})
    directory.mkdir(parents=True, exist_ok=True)
    for name, payload in files.items():
        (directory / name).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return directory
