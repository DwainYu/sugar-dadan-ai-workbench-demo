"""知识库文件的数据形状。校验规则写在这里，读文件时逐条执行。"""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

DocumentKind = Literal["product", "policy", "procedure"]

# 每条知识的来源都必须以“模拟”开头：这是“不使用真实企业数据”在数据层面的一道硬约束。
SIMULATED_MARKER = "模拟"

NonBlankText = Annotated[str, Field(min_length=1, max_length=120)]


class Category(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str = Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=32)
    name: str = Field(min_length=1, max_length=12)
    description: str = Field(min_length=1, max_length=80)


class KnowledgeDocument(BaseModel):
    """一条知识 = 一个主题（一个商品、一项制度或一个流程）。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)
    title: str = Field(min_length=1, max_length=40)
    category: str
    kind: DocumentKind
    keywords: list[NonBlankText] = Field(min_length=1, max_length=12)
    summary: str = Field(min_length=1, max_length=120)
    details: list[NonBlankText] = Field(min_length=1, max_length=12)
    source: str = Field(min_length=1, max_length=40)
    updated_at: date

    @field_validator("source")
    @classmethod
    def _source_must_be_marked_simulated(cls, value: str) -> str:
        if not value.startswith(SIMULATED_MARKER):
            raise ValueError(f"来源必须以“{SIMULATED_MARKER}”开头，标明数据为虚构")
        return value


class SynonymGroup(BaseModel):
    """一组同义说法：`variants` 里的口语说法在检索时按 `canonical` 处理。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    canonical: NonBlankText
    variants: list[NonBlankText] = Field(min_length=1, max_length=24)
    # 这组说法是不是商品的一个“属性”（保质期、价格、储存、过敏原）。
    # 只问属性、不说是哪件商品的问题（“保质期是多久”）知识库回答不了，检索据此拒绝作答。
    attribute: bool = False

    @field_validator("variants")
    @classmethod
    def _variants_exclude_canonical(cls, variants: list[str], info: ValidationInfo) -> list[str]:
        if info.data["canonical"] in variants:
            raise ValueError("variants 不能包含 canonical 本身")
        return variants
