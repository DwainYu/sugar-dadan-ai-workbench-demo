"""文案助手相关的请求与响应模型。"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.api.knowledge_schemas import Response
from app.marketing.generator import Length, SceneCode, Tone

NAME_MAX_LENGTH = 40
LINE_MAX_LENGTH = 120
NOTE_MAX_LENGTH = 300
MAX_HIGHLIGHTS = 6
# 文案正文的上限。远大于正常篇幅，只用来挡住异常输入。
TEXT_MAX_LENGTH = 4000
PREVIEW_MAX_LENGTH = 40

ShortText = Annotated[str, Field(max_length=LINE_MAX_LENGTH)]


class SceneResponse(Response):
    code: str
    name: str
    suggested_length: int
    hint: str


class GenerateRequest(BaseModel):
    """店员填写的事实清单。枚举值与场景定义保持一致：新增场景时这里会测试失败。"""

    scene: SceneCode
    product_name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    price: ShortText = ""
    highlights: list[Annotated[str, Field(min_length=1, max_length=LINE_MAX_LENGTH)]] = Field(
        default_factory=list, max_length=MAX_HIGHLIGHTS
    )
    offer: ShortText = ""
    period: ShortText = ""
    note: str = Field(default="", max_length=NOTE_MAX_LENGTH)
    tone: Tone = "friendly"
    length: Length = "standard"

    @field_validator("product_name")
    @classmethod
    def _name_must_say_something(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("请填写商品名称")
        return value


class Choice(Response):
    code: str
    name: str


class StyleOptions(Response):
    tones: list[Choice]
    lengths: list[Choice]


class CatalogItem(Response):
    """可带入文案表单的商品。数据来自知识库的商品条目（虚构）。"""

    document_id: str
    name: str
    price: str
    highlights: list[str]
    source: str


class ValidationIssueResponse(Response):
    kind: Literal["unverified", "risk"]
    category: str
    text: str
    message: str


class ValidationResponse(Response):
    status: Literal["passed", "needs_review"]
    issues: list[ValidationIssueResponse] = Field(default_factory=list)


class FactsResponse(Response):
    """这次生成所依据的事实清单，原样回传，方便使用者核对。"""

    product_name: str
    price: str = ""
    highlights: list[str] = Field(default_factory=list)
    offer: str = ""
    period: str = ""
    note: str = ""


class DraftResponse(Response):
    """一份草稿（也是生成接口的返回）：正文、校验结果、所依据的事实与版本信息。"""

    id: int
    lineage_id: str
    # 同一份事实清单下的第几版；生成时从 1 开始，重新生成递增
    version: int
    scene: str
    tone: str
    length: str
    # 文案正文。不叫 copy：那会遮蔽 pydantic BaseModel.copy()
    text: str
    status: Literal["passed", "needs_review"]
    validation: ValidationResponse
    # 这份正文是否来自模型自动修正后的第二次生成（编辑保存后会复位为 false）
    repaired: bool = False
    facts: FactsResponse
    created_at: str
    updated_at: str


class DraftSummary(Response):
    """草稿历史列表里的一项。只带列出所需的信息，正文截断为预览。"""

    id: int
    lineage_id: str
    version: int
    scene: str
    product_name: str
    status: Literal["passed", "needs_review"]
    preview: str
    updated_at: str


class PatchDraftRequest(BaseModel):
    """编辑保存：只需提交新的正文，事实清单以草稿里保存的为准。"""

    text: str = Field(min_length=1, max_length=TEXT_MAX_LENGTH)

    @field_validator("text")
    @classmethod
    def _text_must_say_something(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("文案不能为空")
        return value
