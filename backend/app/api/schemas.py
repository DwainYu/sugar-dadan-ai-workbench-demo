"""跨模块共用的响应模型。各功能自己的请求/响应模型放在对应路由模块里。"""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, object]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorBody


class LLMInfo(BaseModel):
    """当前使用的模型模式。只暴露服务商与模型名，绝不包含密钥或内网地址。"""

    provider: str
    model: str
    is_mock: bool


class CategoryCount(BaseModel):
    code: str
    name: str
    count: int


class KnowledgeInfo(BaseModel):
    document_count: int
    categories: list[CategoryCount]


class MetaResponse(BaseModel):
    app_name: str
    version: str
    environment: Literal["demo"] = "demo"
    llm: LLMInfo
    knowledge: KnowledgeInfo
    disclaimer: str
