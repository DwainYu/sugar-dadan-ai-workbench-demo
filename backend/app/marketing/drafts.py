"""草稿的编排：生成、重新生成、编辑保存（重新校验），并把结果落到仓库。

与生成器（`generator`）的分工：generator 只负责"事实清单 → 模型 → 解析 → 校验"，
本模块负责把结果、版本关系写进存储，并在重新生成时还原当初的事实清单。

返回 `None` 表示草稿不存在——由接口层翻译成 404，业务层不认识 HTTP。
"""

from app.llm.base import LLMClient
from app.marketing.generator import GenerateInput, fact_sheet_of, generate_copy
from app.marketing.repository import DraftRecord, DraftRepository
from app.marketing.validator import FactSheet, ValidationIssue, validate_copy


def fact_sheet_dict(facts: FactSheet) -> dict[str, object]:
    """存进 SQLite 之前的事实清单：纯 JSON 友好的 dict。"""
    return {
        "product_name": facts.product_name,
        "price": facts.price,
        "highlights": list(facts.highlights),
        "offer": facts.offer,
        "period": facts.period,
        "note": facts.note,
    }


def fact_sheet_from_dict(facts: dict[str, object]) -> FactSheet:
    highlights = facts.get("highlights")
    return FactSheet(
        product_name=str(facts.get("product_name", "")),
        price=str(facts.get("price", "")),
        highlights=tuple(str(item) for item in highlights) if isinstance(highlights, list) else (),
        offer=str(facts.get("offer", "")),
        period=str(facts.get("period", "")),
        note=str(facts.get("note", "")),
    )


def _issues_list(issues: list[ValidationIssue]) -> list[dict[str, object]]:
    return [
        {"kind": item.kind, "category": item.category, "text": item.text, "message": item.message}
        for item in issues
    ]


def _generate_input(scene: str, tone: str, length: str, facts: FactSheet) -> GenerateInput:
    return GenerateInput(
        scene=scene,
        tone=tone,
        length=length,
        product_name=facts.product_name,
        price=facts.price,
        highlights=facts.highlights,
        offer=facts.offer,
        period=facts.period,
        note=facts.note,
    )


def generate_draft(
    repository: DraftRepository, llm: LLMClient, payload: GenerateInput
) -> DraftRecord:
    """生成一篇文案并作为新血脉的第一版存下来。"""
    result = generate_copy(payload, llm)
    return repository.create(
        scene=payload.scene,
        tone=payload.tone,
        length=payload.length,
        facts=fact_sheet_dict(fact_sheet_of(payload)),
        text=result.copy,
        status=result.status,
        issues=_issues_list(result.issues),
        repaired=result.repaired,
    )


def regenerate_draft(
    repository: DraftRepository, llm: LLMClient, draft_id: int
) -> DraftRecord | None:
    """沿用原草稿的事实清单重新生成，产生同一血脉的下一个版本。"""
    parent = repository.get(draft_id)
    if parent is None:
        return None
    facts = fact_sheet_from_dict(parent.facts)
    payload = _generate_input(parent.scene, parent.tone, parent.length, facts)
    result = generate_copy(payload, llm)
    return repository.create(
        scene=parent.scene,
        tone=parent.tone,
        length=parent.length,
        facts=fact_sheet_dict(facts),
        text=result.copy,
        status=result.status,
        issues=_issues_list(result.issues),
        repaired=result.repaired,
        lineage_id=parent.lineage_id,
    )


def save_draft_text(repository: DraftRepository, draft_id: int, text: str) -> DraftRecord | None:
    """保存编辑后的正文：按草稿既有的事实清单重新校验，结果一起持久化。

    手动改过就不再算"模型自动修正的结果"，所以 repaired 复位为 False。
    """
    record = repository.get(draft_id)
    if record is None:
        return None
    result = validate_copy(text, fact_sheet_from_dict(record.facts))
    return repository.update_text(
        draft_id,
        text=text,
        status=result.status,
        issues=_issues_list(result.issues),
        repaired=False,
    )
