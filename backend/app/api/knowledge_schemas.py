"""门店知识助手相关的请求与响应模型。"""

from datetime import date

from pydantic import BaseModel, Field


class DocumentSummary(BaseModel):
    """知识条目的摘要，用于知识库浏览列表。"""

    id: str
    title: str
    category: str
    category_name: str
    kind: str
    keywords: list[str]
    summary: str
    source: str
    updated_at: date
    # 搜索时命中的词；没有搜索或没有命中时为空
    matched_terms: list[str] = Field(default_factory=list)


class DocumentDetailResponse(DocumentSummary):
    details: list[str]


class DocumentListResponse(BaseModel):
    category: str | None
    q: str | None
    total: int
    items: list[DocumentSummary]
