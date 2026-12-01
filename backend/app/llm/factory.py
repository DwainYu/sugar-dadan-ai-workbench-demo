"""按配置构建模型客户端。配置不完整时立即报错，绝不静默回退到别的模式。"""

import logging
from typing import assert_never

from app.config import LLMProvider, Settings
from app.llm.anthropic_client import ANTHROPIC_DEFAULT_BASE_URL, AnthropicClient
from app.llm.base import LLMClient
from app.llm.errors import LLMConfigError
from app.llm.mock import MockLLMClient
from app.llm.openai_compatible_client import OpenAICompatibleClient

logger = logging.getLogger("app.llm")

# 每种服务商必须提供的配置项（环境变量名）。
REQUIRED_SETTINGS: dict[LLMProvider, tuple[str, ...]] = {
    "mock": (),
    "openai_compatible": ("LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL"),
    "anthropic": ("LLM_API_KEY", "LLM_MODEL"),
}


def create_llm_client(settings: Settings) -> LLMClient:
    provider = settings.llm_provider
    _check_configuration(settings, provider)

    # 密钥与接口地址一律显式传入：SDK 在留空时会自行读取 ANTHROPIC_*、OPENAI_* 环境变量，
    # 那是编程助手或其他工具的凭证，应用运行时不能悄悄借用。
    api_key = settings.llm_api_key.get_secret_value().strip()
    base_url = settings.llm_base_url.strip()

    match provider:
        case "mock":
            return MockLLMClient(fault=settings.llm_mock_fault)
        case "openai_compatible":
            return OpenAICompatibleClient(
                api_key=api_key,
                model=settings.llm_model,
                base_url=base_url,
                timeout=settings.llm_timeout_seconds,
            )
        case "anthropic":
            return AnthropicClient(
                api_key=api_key,
                model=settings.llm_model,
                base_url=base_url or ANTHROPIC_DEFAULT_BASE_URL,
                timeout=settings.llm_timeout_seconds,
            )
        case _:
            assert_never(provider)


def _check_configuration(settings: Settings, provider: LLMProvider) -> None:
    values: dict[str, str] = {
        "LLM_API_KEY": settings.llm_api_key.get_secret_value(),
        "LLM_MODEL": settings.llm_model,
        "LLM_BASE_URL": settings.llm_base_url,
    }
    missing = [name for name in REQUIRED_SETTINGS[provider] if not values[name].strip()]
    if missing:
        raise LLMConfigError(
            f"模型配置不完整：LLM_PROVIDER={provider} 还需要设置 {'、'.join(missing)}。"
            "请检查环境变量或 .env；只想演示可以改用 LLM_PROVIDER=mock。"
        )

    if provider != "mock" and settings.llm_mock_fault != "none":
        logger.warning("LLM_MOCK_FAULT 只在 mock 模式下生效，当前是 %s 模式，已忽略。", provider)
