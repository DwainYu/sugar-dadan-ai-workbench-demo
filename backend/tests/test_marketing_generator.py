"""文案生成的编排：事实清单 → 提示词 → 模型 → 解析 → 校验 → （必要时）修正一次。

与知识问答不同的是，文案校验不通过时不拦截整篇：文案会返回给店员，但标成
`needs_review`，并列出哪几处没有依据。原因见 docs/DECISIONS.md 的 D-34。
"""

import json
from dataclasses import replace

import pytest

from app.llm.errors import LLMBadOutputError, LLMProviderError, LLMTimeoutError
from app.marketing.generator import (
    SCENES,
    GenerateInput,
    fact_sheet_of,
    generate_copy,
)
from app.marketing.validator import FactSheet
from tests.support import scripted

FACTS = GenerateInput(
    scene="moments",
    product_name="云朵芝士吐司",
    price="22 元/袋，会员价 19.8 元",
    highlights=("每袋 6 片", "含芝士"),
    offer="周末满 50 元减 8 元",
    period="2026 年 12 月 1 日至 12 月 31 日",
)


def reply(copy: str) -> str:
    return json.dumps({"copy": copy}, ensure_ascii=False)


GOOD = "云朵芝士吐司，22 元一袋，会员价 19.8 元。周末满 50 元减 8 元，活动到 12 月 31 日。"
MADE_UP = "云朵芝士吐司上新！今日特价 15 元，全场 5 折！"


def test_scenes_cover_the_three_channels() -> None:
    assert [scene.code for scene in SCENES] == ["moments", "group", "video"]
    for scene in SCENES:
        assert scene.name and scene.suggested_length > 0 and scene.hint


def test_copy_that_only_uses_the_facts_is_returned_as_passed() -> None:
    model = scripted(reply(GOOD))

    result = generate_copy(FACTS, model)

    assert result.copy == GOOD
    assert result.status == "passed"
    assert result.issues == []
    assert result.repaired is False
    assert len(model.requests) == 1


def test_request_tells_the_model_the_facts_the_scene_and_the_rules() -> None:
    model = scripted(reply(GOOD))

    generate_copy(FACTS, model)

    request = model.requests[0]
    assert request.task == "marketing_copy"
    assert "22 元/袋" in request.user and "云朵芝士吐司" in request.user
    # 事实清单以结构化形式随请求传给 Mock
    assert request.context["facts"]["product_name"] == "云朵芝士吐司"
    assert request.context["scene"] == "moments"


@pytest.mark.parametrize(
    ("scene", "name"), [("moments", "朋友圈"), ("group", "社群推广"), ("video", "短视频脚本")]
)
def test_every_scene_names_the_scene_and_its_hint_in_the_prompt(scene: str, name: str) -> None:
    model = scripted(reply(GOOD))

    generate_copy(replace(FACTS, scene=scene), model)

    request = model.requests[0]
    assert request.context["scene"] == scene
    assert f"场景：{name}" in request.user


def test_made_up_offer_triggers_one_repair_and_the_repaired_copy_is_returned() -> None:
    model = scripted(reply(MADE_UP), reply(GOOD))

    result = generate_copy(FACTS, model)

    assert result.status == "passed"
    assert result.copy == GOOD
    assert result.repaired is True
    assert len(model.requests) == 2
    # 第二次请求要告诉模型第一次错在哪里
    repair = model.requests[1]
    assert "15 元" in repair.user and "5 折" in repair.user


def test_repair_that_still_fails_is_marked_for_review_and_stops() -> None:
    model = scripted(reply(MADE_UP), reply("限时秒杀，仅剩 3 天！"))

    result = generate_copy(FACTS, model)

    assert result.status == "needs_review"
    assert result.repaired is False
    assert result.copy == "限时秒杀，仅剩 3 天！"
    assert [issue.text for issue in result.issues] == ["限时", "秒杀"]
    assert len(model.requests) == 2  # 只修正一次，不无限重试


def test_risk_words_alone_do_not_trigger_a_repair() -> None:
    risky = "全市最好吃的吐司，22 元一袋。"
    model = scripted(reply(risky))

    result = generate_copy(FACTS, model)

    assert result.status == "passed"
    assert result.copy == risky
    assert [issue.kind for issue in result.issues] == ["risk"]
    assert len(model.requests) == 1


def test_model_output_without_copy_is_a_bad_output_error() -> None:
    model = scripted('{"text": "云朵芝士吐司 22 元"}', "不是 JSON")

    with pytest.raises(LLMBadOutputError):
        generate_copy(FACTS, model)
    with pytest.raises(LLMBadOutputError):
        generate_copy(FACTS, model)


def test_provider_failures_are_not_swallowed() -> None:
    with pytest.raises(LLMTimeoutError):
        generate_copy(FACTS, scripted(LLMTimeoutError("超时")))
    with pytest.raises(LLMProviderError):
        generate_copy(FACTS, scripted(LLMProviderError("错误", status_code=500)))


def test_validation_uses_the_same_facts_for_every_attempt() -> None:
    """修正请求不能悄悄放宽事实清单。"""
    model = scripted(reply(MADE_UP), reply(GOOD))

    generate_copy(FACTS, model)

    assert model.requests[0].context["facts"] == model.requests[1].context["facts"]


def test_fact_sheet_is_built_from_the_input() -> None:
    sheet = fact_sheet_of(FACTS)

    assert isinstance(sheet, FactSheet)
    assert sheet.product_name == "云朵芝士吐司"
    assert sheet.highlights == ("每袋 6 片", "含芝士")
    assert sheet.note == ""


def test_note_is_sent_to_the_model_as_a_fact() -> None:
    """备注也是店员填写的事实，必须进提示词，否则填了也不会出现在文案里。"""
    model = scripted(reply(GOOD))

    generate_copy(replace(FACTS, note="只在本店有售"), model)

    assert "备注：只在本店有售" in model.requests[0].user
    assert model.requests[0].context["facts"]["note"] == "只在本店有售"


def test_repair_call_failure_keeps_the_first_draft_for_review() -> None:
    """修正这一趟失败时，不丢掉已经拿到的初稿，而是交回给人核对。"""
    model = scripted(reply(MADE_UP), LLMTimeoutError("超时"))

    result = generate_copy(FACTS, model)

    assert result.status == "needs_review"
    assert result.copy == MADE_UP
    assert result.repaired is False
    assert len(model.requests) == 2
