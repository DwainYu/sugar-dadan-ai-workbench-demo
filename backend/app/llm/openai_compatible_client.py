"""OpenAI 兼容接口适配器：覆盖国内外大多数服务商与自建推理服务。

只发送所有兼容实现都支持的最小参数（model + messages），不传 max_tokens、
response_format 这类各家支持不一的可选字段，换成哪家服务都能直接用。
"输出必须是 JSON"由提示词约束，再由 output.parse_json_object 统一解析。
"""

import httpx2
import openai

from app.llm.base import LLMRequest
from app.llm.errors import (
    LLMBadOutputError,
    LLMProviderError,
    LLMTimeoutError,
    provider_error,
)
from app.llm.retry import complete_with_one_retry


class OpenAICompatibleClient:
    provider = "openai_compatible"
    is_mock = False

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        timeout: float,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self._api_key = api_key
        self._client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            # 重试策略由本项目统一控制（见 retry.py），不让 SDK 再悄悄叠加一层
            max_retries=0,
            # transport 只用于测试：换成模拟传输后不产生任何网络请求
            http_client=openai.DefaultHttpxClient(transport=transport) if transport else None,
        )

    def complete(self, request: LLMRequest) -> str:
        return complete_with_one_retry(lambda: self._complete_once(request))

    def _complete_once(self, request: LLMRequest) -> str:
        try:
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": request.user},
                ],
            )
        except openai.APITimeoutError as error:
            raise LLMTimeoutError() from error
        except openai.APIConnectionError as error:
            raise LLMProviderError("连接模型服务失败", retryable=True) from error
        except openai.APIStatusError as error:
            raise provider_error(error.status_code, str(error), secret=self._api_key) from error

        content = completion.choices[0].message.content
        if not isinstance(content, str) or not content.strip():
            raise LLMBadOutputError("模型没有返回文本内容")
        return content
