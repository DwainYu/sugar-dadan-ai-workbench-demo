"""运行信息：供前端展示当前环境、模型模式与知识库规模。"""

from fastapi import APIRouter, Request

from app.api.schemas import HealthResponse, KnowledgeInfo, LLMInfo, MetaResponse
from app.config import APP_NAME, MOCK_MODEL_NAME

DISCLAIMER = (
    "本项目为个人作品集演示。所有门店、商品、价格、活动与制度均为虚构数据，不是糖大丹官方产品。"
)

router = APIRouter(tags=["meta"])


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@router.get("/meta")
def meta(request: Request) -> MetaResponse:
    settings = request.app.state.settings
    is_mock = settings.llm_provider == "mock"
    return MetaResponse(
        app_name=APP_NAME,
        version=request.app.version,
        llm=LLMInfo(
            provider=settings.llm_provider,
            model=MOCK_MODEL_NAME if is_mock else settings.llm_model,
            is_mock=is_mock,
        ),
        knowledge=KnowledgeInfo(document_count=0, categories=[]),
        disclaimer=DISCLAIMER,
    )
