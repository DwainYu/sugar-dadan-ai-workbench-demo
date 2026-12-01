"""运行信息：供前端展示当前环境、模型模式与知识库规模。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import LLMDependency
from app.api.knowledge import get_knowledge_base
from app.api.schemas import CategoryCount, HealthResponse, KnowledgeInfo, LLMInfo, MetaResponse
from app.config import APP_NAME
from app.knowledge.base import KnowledgeBase

DISCLAIMER = (
    "本项目为个人作品集演示。所有门店、商品、价格、活动与制度均为虚构数据，不是糖大丹官方产品。"
)

router = APIRouter(tags=["meta"])


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@router.get("/meta")
def meta(
    request: Request,
    llm: LLMDependency,
    knowledge: Annotated[KnowledgeBase, Depends(get_knowledge_base)],
) -> MetaResponse:
    return MetaResponse(
        app_name=APP_NAME,
        version=request.app.version,
        # 模式信息来自实际装配的客户端，而不是配置文本：界面显示的就是真正在用的模型
        llm=LLMInfo(provider=llm.provider, model=llm.model, is_mock=llm.is_mock),
        knowledge=KnowledgeInfo(
            document_count=len(knowledge.documents),
            categories=[
                CategoryCount(code=category.code, name=category.name, count=count)
                for category, count in knowledge.counts()
            ],
        ),
        disclaimer=DISCLAIMER,
    )
