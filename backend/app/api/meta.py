"""运行信息：供前端展示当前环境、模型模式与知识库规模。"""

from fastapi import APIRouter, Request

from app.api.deps import LLMDependency
from app.api.schemas import HealthResponse, KnowledgeInfo, LLMInfo, MetaResponse
from app.config import APP_NAME

DISCLAIMER = (
    "本项目为个人作品集演示。所有门店、商品、价格、活动与制度均为虚构数据，不是糖大丹官方产品。"
)

router = APIRouter(tags=["meta"])


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@router.get("/meta")
def meta(request: Request, llm: LLMDependency) -> MetaResponse:
    return MetaResponse(
        app_name=APP_NAME,
        version=request.app.version,
        # 模式信息来自实际装配的客户端，而不是配置文本：界面显示的就是真正在用的模型
        llm=LLMInfo(provider=llm.provider, model=llm.model, is_mock=llm.is_mock),
        knowledge=KnowledgeInfo(document_count=0, categories=[]),
        disclaimer=DISCLAIMER,
    )
