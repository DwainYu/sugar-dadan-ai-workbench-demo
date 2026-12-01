"""知识库的接口：分类浏览、关键词搜索、条目详情，以及知识问答。"""

from fastapi import APIRouter, Query, Request

from app.api.deps import LLMDependency
from app.api.knowledge_schemas import (
    AnswerSource,
    AskRequest,
    AskResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentRef,
    DocumentSummary,
    Suggestion,
)
from app.errors import InvalidInputError, NotFoundError
from app.knowledge.answerer import AnswerResult, answer_question
from app.knowledge.base import KnowledgeBase
from app.knowledge.models import KnowledgeDocument
from app.knowledge.retriever import RetrievedDocument
from app.knowledge.tokenizer import readable_terms

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

# 推荐问题：点一下就能看到问答的每一种结果，覆盖不同的知识分类。
# test_knowledge_ask_api 会逐个确认它们在 Mock 模式下都能走通。
SUGGESTIONS: list[Suggestion] = [
    Suggestion(label="商品价格", question="云朵芝士吐司多少钱"),
    Suggestion(label="保质期", question="蛋糕卷能放几天"),
    Suggestion(label="过敏原", question="吐司有没有过敏原"),
    Suggestion(label="闭店检查", question="打烊之后要检查什么"),
    Suggestion(label="食品安全", question="顾客说吃了拉肚子怎么办"),
    Suggestion(label="知识库未收录", question="今天谁值班"),
]


def get_knowledge_base(request: Request) -> KnowledgeBase:
    knowledge: KnowledgeBase = request.app.state.knowledge
    return knowledge


def _category_names(knowledge: KnowledgeBase) -> dict[str, str]:
    return {category.code: category.name for category, _ in knowledge.counts()}


def _ref(document: KnowledgeDocument, names: dict[str, str]) -> DocumentRef:
    return DocumentRef(
        id=document.id,
        title=document.title,
        category=document.category,
        category_name=names[document.category],
        source=document.source,
    )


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


@router.get("/suggestions")
def suggestions() -> list[Suggestion]:
    return SUGGESTIONS


@router.post("/ask")
def ask(payload: AskRequest, request: Request, llm: LLMDependency) -> AskResponse:
    """回答一个问题。模型的回答一律经过校验才会下发；模型失败由统一错误处理映射为 502/504。"""
    knowledge = get_knowledge_base(request)
    names = _category_names(knowledge)
    result: AnswerResult = answer_question(payload.question, knowledge, llm)
    return AskResponse(
        question=payload.question,
        status=result.status,
        answer=result.answer,
        sources=[
            AnswerSource(n=source.n, document=_ref(source.document, names), quote=source.quote)
            for source in result.sources
        ],
        checked=[_ref(item.document, names) for item in result.checked],
        reason=result.reason,
        candidates=[_ref(document, names) for document in result.candidates],
    )
