"""门店知识助手相关的请求与响应模型。"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Response(BaseModel):
    """接口响应的基类。

    响应里带默认值的字段（空列表、空字符串）后端总会返回。OpenAPI 默认把带默认值的字段
    标成“可能没有”，前端类型里就成了可选，到处都要写兜底。这里让响应模型在契约里
    把这些字段标成必有——契约如实描述后端的行为。
    """

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class DocumentSummary(Response):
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


class DocumentListResponse(Response):
    category: str | None
    q: str | None
    total: int
    items: list[DocumentSummary]


# ---- 知识问答 ----

QUESTION_MAX_LENGTH = 200


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=QUESTION_MAX_LENGTH)

    @field_validator("question")
    @classmethod
    def _question_must_say_something(cls, value: str) -> str:
        """去掉首尾空白；纯空白的问题当作没填。"""
        value = value.strip()
        if not value:
            raise ValueError("请输入问题")
        return value


class DocumentRef(Response):
    """一条知识的身份信息，足以在界面上显示并链接到条目全文。"""

    id: str
    title: str
    category: str
    category_name: str
    source: str


class AnswerSource(Response):
    """回答里的一处引用：第几号、指向哪条知识、摘录了哪句原文。"""

    n: int
    document: DocumentRef
    # 知识条目原文的一部分，逐字一致
    quote: str


class Suggestion(Response):
    label: str
    question: str


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    NOT_FOUND = "not_found"
    BLOCKED = "blocked"


class AskResponse(Response):
    question: str
    status: AnswerStatus
    # 仅 answered 时有内容
    answer: str = ""
    sources: list[AnswerSource] = Field(default_factory=list)
    # 系统为这个问题查阅过的最靠前的几个条目
    checked: list[DocumentRef] = Field(default_factory=list)
    # blocked 时：拦在哪里，以及留给使用者人工查阅的候选条目
    reason: str = ""
    candidates: list[DocumentRef] = Field(default_factory=list)
