"""Anthropic Messages API 适配器，基于官方 SDK。

只发送所有 Claude 模型都接受的基本参数（model、max_tokens、system、messages）。
thinking、effort 这类参数在不同代际的模型上有不同的取值规则，传错会直接 400；
模型由使用者通过 LLM_MODEL 配置，所以这里不替他们做模型专属的调优。
"""

import anthropic
import httpx2

from app.llm.base import LLMRequest
from app.llm.errors import (
    LLMBadOutputError,
    LLMProviderError,
    LLMTimeoutError,
    provider_error,
)
from app.llm.retry import complete_with_one_retry

ANTHROPIC_DEFAULT_BASE_URL = "https://api.anthropic.com"
# 输出上限只是一个封顶值，不会增加费用。给得宽裕一些，避免带思考过程的模型写到一半被截断。
MAX_OUTPUT_TOKENS = 16000


class AnthropicClient:
    provider = "anthropic"
    is_mock = False

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = ANTHROPIC_DEFAULT_BASE_URL,
        timeout: float,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self._api_key = api_key
        self._client = anthropic.Anthropic(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=0,
            http_client=anthropic.DefaultHttpxClient(transport=transport) if transport else None,
        )

    def complete(self, request: LLMRequest) -> str:
        return complete_with_one_retry(lambda: self._complete_once(request))

    def _complete_once(self, request: LLMRequest) -> str:
        try:
            message = self._client.messages.create(
                model=self.model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=request.system,
                messages=[{"role": "user", "content": request.user}],
            )
        except anthropic.APITimeoutError as error:
            raise LLMTimeoutError() from error
        except anthropic.APIConnectionError as error:
            raise LLMProviderError("连接模型服务失败", retryable=True) from error
        except anthropic.APIStatusError as error:
            raise provider_error(error.status_code, str(error), secret=self._api_key) from error

        if message.stop_reason == "refusal":
            raise LLMProviderError("模型拒绝处理这条请求")
        if message.stop_reason == "max_tokens":
            raise LLMBadOutputError("模型输出因达到长度上限被截断")

        text = "\n".join(block.text for block in message.content if block.type == "text").strip()
        if not text:
            raise LLMBadOutputError("模型没有返回文本内容")
        return text
