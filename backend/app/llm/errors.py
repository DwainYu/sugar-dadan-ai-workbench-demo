"""模型调用相关的错误类型。

LLMError 的 message 可能被写进日志，因此约定：不放密钥，也不原样放服务商返回的内容。
"""

import logging

logger = logging.getLogger("app.llm")

# 服务端"很快就失败"的瞬时错误：重试一次通常就能成功。
RETRYABLE_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})


class LLMError(Exception):
    """模型调用失败的基类。"""


class LLMTimeoutError(LLMError):
    """模型服务在限定时间内没有响应。"""


class LLMProviderError(LLMError):
    """模型服务返回错误或无法连接。status_code 为 HTTP 状态码，连接失败时为 None。"""

    def __init__(
        self, message: str, *, status_code: int | None = None, retryable: bool = False
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class LLMBadOutputError(LLMError):
    """模型有输出，但不是约定的结构（无法解析为 JSON 对象，或被截断）。"""


class LLMConfigError(Exception):
    """模型配置不完整。在应用启动时抛出，避免演示到一半才发现。"""


def redact(text: str, secret: str) -> str:
    """把文本里出现的密钥替换掉。服务商偶尔会把密钥回显在错误正文里。"""
    return text.replace(secret, "***") if secret else text


def provider_error(status_code: int, detail: str, *, secret: str = "") -> LLMProviderError:
    """把服务商的错误转成领域错误：原始详情脱敏后只进日志，异常信息里只留状态码。"""
    logger.warning("模型服务返回错误：%s", redact(detail, secret))
    return LLMProviderError(
        f"模型服务返回 HTTP {status_code}",
        status_code=status_code,
        retryable=status_code in RETRYABLE_STATUSES,
    )
