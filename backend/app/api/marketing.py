"""文案助手的接口：场景、目录、生成、草稿（读写/版本/删除）。"""

from typing import Literal, cast

from fastapi import APIRouter, Request, Response, status

from app.api.deps import DraftsDependency, LLMDependency
from app.api.marketing_schemas import (
    PREVIEW_MAX_LENGTH,
    CatalogItem,
    Choice,
    DraftResponse,
    DraftSummary,
    FactsResponse,
    GenerateRequest,
    PatchDraftRequest,
    SceneResponse,
    StyleOptions,
    ValidationIssueResponse,
    ValidationResponse,
)
from app.errors import NotFoundError
from app.knowledge.base import KnowledgeBase
from app.knowledge.models import KnowledgeDocument
from app.marketing.drafts import generate_draft, regenerate_draft, save_draft_text
from app.marketing.generator import LENGTHS, SCENES, TONES, GenerateInput
from app.marketing.repository import DraftRecord

router = APIRouter(prefix="/marketing", tags=["marketing"])

PRICE_LABEL = "价格"
LABEL_SEPARATOR = "："
# 适合当"卖点"带入文案的条目明细。保质期、储存方式、过敏原是必须准确的信息，
# 但不适合直接当宣传语，所以不放进卖点——它们仍然留在知识库条目里可查。
SALES_LABELS = ("规格", "食用提示")
IssueKind = Literal["unverified", "risk"]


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


def _generate_input(payload: GenerateRequest) -> GenerateInput:
    return GenerateInput(
        scene=payload.scene,
        product_name=payload.product_name,
        price=payload.price,
        highlights=tuple(payload.highlights),
        offer=payload.offer,
        period=payload.period,
        note=payload.note,
        tone=payload.tone,
        length=payload.length,
    )


def _issue(item: dict[str, object]) -> ValidationIssueResponse:
    return ValidationIssueResponse(
        kind=cast(IssueKind, item["kind"]),
        category=str(item.get("category", "")),
        text=str(item["text"]),
        message=str(item["message"]),
    )


def _facts(record: DraftRecord) -> FactsResponse:
    facts = record.facts
    highlights = facts.get("highlights")
    return FactsResponse(
        product_name=str(facts.get("product_name", "")),
        price=str(facts.get("price", "")),
        highlights=[str(item) for item in highlights] if isinstance(highlights, list) else [],
        offer=str(facts.get("offer", "")),
        period=str(facts.get("period", "")),
        note=str(facts.get("note", "")),
    )


def _draft_response(record: DraftRecord) -> DraftResponse:
    return DraftResponse(
        id=record.id,
        lineage_id=record.lineage_id,
        version=record.version,
        scene=record.scene,
        tone=record.tone,
        length=record.length,
        text=record.text,
        status=record.status,
        validation=ValidationResponse(
            status=record.status, issues=[_issue(item) for item in record.issues]
        ),
        repaired=record.repaired,
        facts=_facts(record),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _draft_summary(record: DraftRecord) -> DraftSummary:
    preview = record.text
    if len(preview) > PREVIEW_MAX_LENGTH:
        preview = preview[:PREVIEW_MAX_LENGTH] + "…"
    return DraftSummary(
        id=record.id,
        lineage_id=record.lineage_id,
        version=record.version,
        scene=record.scene,
        product_name=str(record.facts.get("product_name", "")),
        status=record.status,
        preview=preview,
        updated_at=record.updated_at,
    )


def _missing() -> NotFoundError:
    return NotFoundError("这份草稿不存在或已被删除")


@router.post("/generate")
def generate(
    payload: GenerateRequest, llm: LLMDependency, drafts: DraftsDependency
) -> DraftResponse:
    """生成一篇文案并作为新草稿保存。有未核实事实时自动修正一次；仍未通过则标为 needs_review。"""
    record = generate_draft(drafts, llm, _generate_input(payload))
    return _draft_response(record)


@router.get("/drafts")
def list_drafts(drafts: DraftsDependency, lineage_id: str | None = None) -> list[DraftSummary]:
    """草稿历史（新→旧）。给了 lineage_id 就只列同一事实清单下的各个版本。"""
    return [_draft_summary(record) for record in drafts.history(lineage_id)]


@router.get("/drafts/{draft_id}")
def get_draft(draft_id: int, drafts: DraftsDependency) -> DraftResponse:
    record = drafts.get(draft_id)
    if record is None:
        raise _missing()
    return _draft_response(record)


@router.patch("/drafts/{draft_id}")
def save_draft(
    draft_id: int, payload: PatchDraftRequest, drafts: DraftsDependency
) -> DraftResponse:
    """保存编辑后的正文：用草稿的事实清单重新校验，结果随草稿一起保存。"""
    record = save_draft_text(drafts, draft_id, payload.text)
    if record is None:
        raise _missing()
    return _draft_response(record)


@router.post("/drafts/{draft_id}/regenerate")
def regenerate(draft_id: int, llm: LLMDependency, drafts: DraftsDependency) -> DraftResponse:
    """用原草稿的事实清单重新生成，产生同一血脉的下一个版本。"""
    record = regenerate_draft(drafts, llm, draft_id)
    if record is None:
        raise _missing()
    return _draft_response(record)


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(draft_id: int, drafts: DraftsDependency) -> Response:
    if not drafts.delete(draft_id):
        raise _missing()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/drafts", status_code=status.HTTP_204_NO_CONTENT)
def clear_drafts(drafts: DraftsDependency) -> Response:
    """清空全部草稿，用于演示重置。"""
    drafts.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
