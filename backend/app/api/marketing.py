"""文案助手的接口：场景定义、商品目录、生成文案。草稿的存取在 T06 加入。"""

from fastapi import APIRouter, Request

from app.api.deps import LLMDependency
from app.api.marketing_schemas import (
    CatalogItem,
    Choice,
    FactsResponse,
    GenerateRequest,
    GenerateResponse,
    SceneResponse,
    StyleOptions,
    ValidationIssueResponse,
    ValidationResponse,
)
from app.knowledge.base import KnowledgeBase
from app.knowledge.models import KnowledgeDocument
from app.marketing.generator import LENGTHS, SCENES, TONES, GenerateInput, generate_copy
from app.marketing.validator import ValidationIssue

router = APIRouter(prefix="/marketing", tags=["marketing"])

PRICE_LABEL = "价格"
LABEL_SEPARATOR = "："
# 适合当"卖点"带入文案的条目明细。保质期、储存方式、过敏原是必须准确的信息，
# 但不适合直接当宣传语，所以不放进卖点——它们仍然留在知识库条目里可查。
SALES_LABELS = ("规格", "食用提示")


def get_knowledge_base(request: Request) -> KnowledgeBase:
    knowledge: KnowledgeBase = request.app.state.knowledge
    return knowledge


@router.get("/scenes")
def scenes() -> list[SceneResponse]:
    return [
        SceneResponse(
            code=scene.code,
            name=scene.name,
            suggested_length=scene.suggested_length,
            hint=scene.hint,
        )
        for scene in SCENES
    ]


@router.get("/style-options")
def style_options() -> StyleOptions:
    return StyleOptions(
        tones=[Choice(code=code, name=name) for code, name in TONES.items()],
        lengths=[Choice(code=code, name=name) for code, name in LENGTHS.items()],
    )


@router.get("/catalog")
def catalog(request: Request) -> list[CatalogItem]:
    """可带入文案表单的商品。只取商品条目里写明的价格，不推测。"""
    knowledge = get_knowledge_base(request)
    return [
        _catalog_item(document) for document in knowledge.documents if document.kind == "product"
    ]


def _catalog_item(document: KnowledgeDocument) -> CatalogItem:
    return CatalogItem(
        document_id=document.id,
        name=document.title,
        price=_detail(document, PRICE_LABEL),
        highlights=[line for line in document.details if _label_of(line) in SALES_LABELS],
        source=document.source,
    )


def _label_of(line: str) -> str:
    """明细行开头"标签："里的标签；没有标签时返回空串。"""
    label, separator, _ = line.partition(LABEL_SEPARATOR)
    return label if separator else ""


def _detail(document: KnowledgeDocument, label: str) -> str:
    for line in document.details:
        if line.startswith(f"{label}{LABEL_SEPARATOR}"):
            return line.removeprefix(f"{label}{LABEL_SEPARATOR}")
    return ""


@router.post("/generate")
def generate(payload: GenerateRequest, llm: LLMDependency) -> GenerateResponse:
    """生成一篇文案并校验。有未核实事实时自动修正一次；仍未通过则标为 needs_review。"""
    result = generate_copy(
        GenerateInput(
            scene=payload.scene,
            product_name=payload.product_name,
            price=payload.price,
            highlights=tuple(payload.highlights),
            offer=payload.offer,
            period=payload.period,
            note=payload.note,
            tone=payload.tone,
            length=payload.length,
        ),
        llm,
    )
    return GenerateResponse(
        scene=payload.scene,
        text=result.copy,
        status=result.status,
        validation=ValidationResponse(
            status=result.status, issues=[_issue(item) for item in result.issues]
        ),
        repaired=result.repaired,
        facts=FactsResponse(
            product_name=payload.product_name,
            price=payload.price,
            highlights=payload.highlights,
            offer=payload.offer,
            period=payload.period,
            note=payload.note,
        ),
    )


def _issue(issue: ValidationIssue) -> ValidationIssueResponse:
    return ValidationIssueResponse(
        kind=issue.kind,
        category=issue.category,
        text=issue.text,
        message=issue.message,
    )
