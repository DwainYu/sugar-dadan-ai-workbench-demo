"""知识库的接口：分类浏览、关键词搜索与条目详情。"""

from fastapi import APIRouter, Query, Request

from app.api.knowledge_schemas import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentSummary,
)
from app.errors import InvalidInputError, NotFoundError
from app.knowledge.base import KnowledgeBase
from app.knowledge.retriever import RetrievedDocument
from app.knowledge.tokenizer import readable_terms

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def get_knowledge_base(request: Request) -> KnowledgeBase:
    knowledge: KnowledgeBase = request.app.state.knowledge
    return knowledge


def _category_names(knowledge: KnowledgeBase) -> dict[str, str]:
    return {category.code: category.name for category, _ in knowledge.counts()}


def _summary(item: RetrievedDocument, names: dict[str, str]) -> DocumentSummary:
    document = item.document
    return DocumentSummary(
        id=document.id,
        title=document.title,
        category=document.category,
        category_name=names[document.category],
        kind=document.kind,
        keywords=document.keywords,
        summary=document.summary,
        source=document.source,
        updated_at=document.updated_at,
        matched_terms=readable_terms(item.matched_terms),
    )


@router.get("/documents")
def list_documents(
    request: Request,
    category: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=100),
) -> DocumentListResponse:
    knowledge = get_knowledge_base(request)
    if category is not None and not knowledge.has_category(category):
        raise InvalidInputError("没有这个分类", details=[{"field": "category"}])
    names = _category_names(knowledge)
    found = knowledge.browse(category=category, q=q)
    return DocumentListResponse(
        category=category,
        q=q,
        total=len(found),
        items=[_summary(item, names) for item in found],
    )


@router.get("/documents/{document_id}")
def get_document(document_id: str, request: Request) -> DocumentDetailResponse:
    knowledge = get_knowledge_base(request)
    document = knowledge.get(document_id)
    if document is None:
        raise NotFoundError("知识库里没有这条知识")
    names = _category_names(knowledge)
    return DocumentDetailResponse(
        id=document.id,
        title=document.title,
        category=document.category,
        category_name=names[document.category],
        kind=document.kind,
        keywords=document.keywords,
        summary=document.summary,
        details=document.details,
        source=document.source,
        updated_at=document.updated_at,
    )
