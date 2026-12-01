"""营销文案的编排：事实清单 → 提示词 → 模型 → 解析 → 校验 → （必要时）修正一次。

与知识问答不同，文案校验不通过时不拦截整篇：文案仍然返回给店员，但标成
`needs_review` 并列出哪几处没有依据，由店员逐项核对。原因见 docs/DECISIONS.md 的 D-34。
"""

from dataclasses import dataclass, field
from typing import Literal

from app.llm.base import LLMClient, LLMRequest
from app.llm.errors import LLMBadOutputError, LLMProviderError, LLMTimeoutError
from app.llm.output import parse_json_object
from app.marketing.prompts import REPAIR_USER_TEMPLATE, SYSTEM_PROMPT, USER_TEMPLATE
from app.marketing.validator import FactSheet, ValidationIssue, ValidationStatus, validate_copy

SceneCode = Literal["moments", "group", "video"]
Tone = Literal["friendly", "lively", "professional"]
Length = Literal["short", "standard", "detailed"]

TONES: dict[str, str] = {"friendly": "亲切", "lively": "活泼", "professional": "专业"}
LENGTHS: dict[str, str] = {"short": "精简", "standard": "标准", "detailed": "详细"}


@dataclass(frozen=True)
class Scene:
    code: str
    name: str
    # 建议字数
    suggested_length: int
    # 写给模型的场景要求；也显示在表单里，告诉店员这个场景适合写什么
    hint: str


SCENES: tuple[Scene, ...] = (
    Scene("moments", "朋友圈", 80, "两三句话，像店员随手发的一条动态，可以带一个话题标签"),
    Scene("group", "社群推广", 120, "面向群里的老顾客，先打招呼再说优惠，结尾提醒到店或下单"),
    Scene("video", "短视频脚本", 150, "分镜头写成三行：画面、口播、字幕，每个镜头一句话"),
)


@dataclass(frozen=True)
class GenerateInput:
    """店员填写的事实清单，加上场景、语气、篇幅。"""

    scene: str
    product_name: str
    price: str = ""
    highlights: tuple[str, ...] = ()
    offer: str = ""
    period: str = ""
    note: str = ""
    tone: str = "friendly"
    length: str = "standard"


@dataclass(frozen=True)
class GenerateResult:
    status: ValidationStatus
    copy: str
    issues: list[ValidationIssue] = field(default_factory=list)
    # 这次结果是否来自修正后的第二次生成
    repaired: bool = False


def fact_sheet_of(payload: GenerateInput) -> FactSheet:
    return FactSheet(
        product_name=payload.product_name,
        price=payload.price,
        highlights=tuple(item for item in payload.highlights if item),
        offer=payload.offer,
        period=payload.period,
        note=payload.note,
    )


def _scene(code: str) -> Scene:
    return next(scene for scene in SCENES if scene.code == code)


def _facts_text(facts: FactSheet) -> str:
    lines = [f"商品名称：{facts.product_name}"]
    lines += [f"卖点：{item}" for item in facts.highlights]
    lines += [
        f"{label}：{value}"
        for label, value in (
            ("价格", facts.price),
            ("优惠", facts.offer),
            ("活动时间", facts.period),
        )
        if value
    ]
    # 备注是店员"其他想写进去的内容"，同样是允许使用的事实，必须进提示词，
    # 否则填了也不会出现在文案里（模型看不到），与表单承诺不符。
    if facts.note:
        lines.append(f"备注：{facts.note}")
    return "\n".join(lines)


def build_request(payload: GenerateInput, facts: FactSheet) -> LLMRequest:
    """组装首次请求。scene 以外的内容原样进入提示词；context 给 Mock 用。"""
    scene = _scene(payload.scene)
    style = {"tone": TONES[payload.tone], "length": LENGTHS[payload.length]}
    return LLMRequest(
        system=SYSTEM_PROMPT,
        user=USER_TEMPLATE.format(
            scene=scene.name,
            scene_hint=scene.hint,
            facts=_facts_text(facts),
            **style,
        ),
        task="marketing_copy",
        context={
            "scene": scene.code,
            "tone": payload.tone,
            "length": payload.length,
            "note": payload.note,
            "facts": {
                "product_name": facts.product_name,
                "price": facts.price,
                "highlights": list(facts.highlights),
                "offer": facts.offer,
                "period": facts.period,
                "note": facts.note,
            },
        },
    )


def _repair_request(
    first: LLMRequest, payload: GenerateInput, facts: FactSheet, issues: list[ValidationIssue]
) -> LLMRequest:
    scene = _scene(payload.scene)
    listed = "\n".join(f"- {issue.message}" for issue in issues if issue.kind == "unverified")
    return LLMRequest(
        system=first.system,
        user=REPAIR_USER_TEMPLATE.format(
            issues=listed,
            facts=_facts_text(facts),
            scene=scene.name,
            scene_hint=scene.hint,
            tone=TONES[payload.tone],
            length=LENGTHS[payload.length],
        ),
        task="marketing_copy",
        # 事实清单不变；Mock 据此知道这是修正请求
        context={**first.context, "repairing": True},
    )


def _parse(output: str) -> str:
    value = parse_json_object(output)
    copy = value.get("copy")
    if not isinstance(copy, str) or not copy.strip():
        raise LLMBadOutputError("模型输出里没有 copy 字段")
    return copy.strip()


def generate_copy(payload: GenerateInput, llm: LLMClient) -> GenerateResult:
    """生成一篇文案并校验。有未核实事实时修正一次；仍不通过就标为 needs_review。"""
    facts = fact_sheet_of(payload)
    request = build_request(payload, facts)

    copy = _parse(llm.complete(request))
    result = validate_copy(copy, facts)
    if result.status == "passed":
        return GenerateResult("passed", copy, result.issues)

    try:
        repaired = _parse(llm.complete(_repair_request(request, payload, facts, result.issues)))
    except (LLMTimeoutError, LLMProviderError, LLMBadOutputError):
        # 修正这一趟失败时，不要把已经拿到的初稿丢掉：初稿仍然是有问题的草稿，
        # 交给店员核对（needs_review）比直接报错、什么都不给更有用。
        return GenerateResult(result.status, copy, result.issues)
    repaired_result = validate_copy(repaired, facts)
    return GenerateResult(
        repaired_result.status,
        repaired,
        repaired_result.issues,
        repaired=repaired_result.status == "passed",
    )
