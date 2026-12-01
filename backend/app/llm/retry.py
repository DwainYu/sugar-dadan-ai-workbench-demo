"""对瞬时服务端错误的重试策略：两种真实模型适配器共用。"""

import time
from collections.abc import Callable

from app.llm.errors import LLMProviderError

RETRY_DELAY_SECONDS = 0.5


def complete_with_one_retry(call: Callable[[], str]) -> str:
    """只对"很快就失败"的瞬时服务端错误重试一次。

    超时不重试：店员在等结果，等待时间必须可预期；界面上的"重试"按钮交还给使用者。
    """
    try:
        return call()
    except LLMProviderError as error:
        if not error.retryable:
            raise
    time.sleep(RETRY_DELAY_SECONDS)
    return call()
