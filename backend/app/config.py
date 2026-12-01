"""运行配置：全部来自环境变量或仓库根目录的 .env。

密钥只在这里进入进程，且只供后端的模型适配层使用，永远不会出现在接口响应里。
"""

from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

MockFault = Literal["none", "timeout", "provider_error", "malformed", "hallucination"]
LLMProvider = Literal["mock", "openai_compatible", "anthropic"]

MOCK_MODEL_NAME = "mock-simulator-v1"
APP_NAME = "糖大丹门店 AI 工作台"
API_TITLE = "糖大丹门店 AI 工作台（演示）API"
DEFAULT_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
DEFAULT_KNOWLEDGE_DIR = BACKEND_DIR / "data" / "knowledge"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 模型适配层。LLM_API_KEY 是「应用运行时」的推理 API 密钥，
    # 与编程助手（如 Claude Code）使用的凭证无关，不要互相复用。
    llm_provider: LLMProvider = "mock"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = ""
    llm_timeout_seconds: float = 30.0
    llm_mock_fault: MockFault = "none"

    database_path: Path = REPO_ROOT / "var" / "app.db"
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR

    cors_allow_origins: str = DEFAULT_CORS_ORIGINS

    @field_validator("database_path", "knowledge_dir", mode="after")
    @classmethod
    def _resolve_relative_path(cls, value: Path) -> Path:
        """相对路径以仓库根目录为基准，而不是进程的工作目录。"""
        return value if value.is_absolute() else REPO_ROOT / value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]
