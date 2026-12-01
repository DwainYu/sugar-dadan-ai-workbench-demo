"""Mock 模式下的文案生成：三种场景都能产出只用事实清单的文案，校验通过。

Mock 不是语言模型，它不会"写作"，只是把事实清单按场景的格式排列。这里验证的是：
它走通了与真实模型相同的链路（同一份 context → JSON → 解析 → 校验），并且没有编造。
"""

from dataclasses import replace

import pytest

from app.llm.base import LLMRequest
from app.llm.mock import MockLLMClient
from app.marketing.generator import GenerateInput, build_request, fact_sheet_of, generate_copy

FACTS = GenerateInput(
    scene="moments",
    product_name="云朵芝士吐司",
    price="22 元/袋，会员价 19.8 元",
    highlights=("每袋 6 片", "含芝士"),
    offer="周末满 50 元减 8 元",
    period="2026 年 12 月 1 日至 12 月 31 日",
)


def in_scene(scene: str) -> GenerateInput:
    return replace(FACTS, scene=scene)


@pytest.mark.parametrize("scene", ["moments", "group", "video"])
def test_every_scene_produces_copy_that_passes(scene: str) -> None:
    result = generate_copy(in_scene(scene), MockLLMClient())

    assert result.status == "passed", result.issues
    assert result.copy
    assert result.repaired is False


def test_copy_contains_the_facts_and_nothing_made_up() -> None:
    result = generate_copy(FACTS, MockLLMClient())

    assert "云朵芝士吐司" in result.copy
    assert "22 元" in result.copy and "19.8 元" in result.copy
    assert "每袋 6 片" in result.copy
    assert "满 50 元减 8 元" in result.copy


def test_video_scene_is_written_as_shots() -> None:
    result = generate_copy(in_scene("video"), MockLLMClient())

    lines = [line for line in result.copy.splitlines() if line.strip()]
    assert len(lines) >= 3
    assert all(line.startswith(("画面", "口播", "字幕")) for line in lines)


def test_empty_optional_fields_are_not_mentioned() -> None:
    result = generate_copy(replace(FACTS, offer="", period="", highlights=()), MockLLMClient())

    assert "优惠" not in result.copy and "活动时间" not in result.copy
    assert result.status == "passed"


def test_hallucination_fault_adds_a_made_up_offer_which_is_repaired_away() -> None:
    """故障注入：第一次编造优惠 → 被校验发现 → 修正一次后通过。"""
    result = generate_copy(FACTS, MockLLMClient(fault="hallucination"))

    assert result.status == "passed"
    assert result.repaired is True
    assert "9.9" not in result.copy


def test_mock_output_is_json_with_a_copy_field() -> None:
    request: LLMRequest = build_request(FACTS, fact_sheet_of(FACTS))

    output = MockLLMClient().complete(request)

    assert '"copy"' in output


@pytest.mark.parametrize("scene", ["moments", "group", "video"])
def test_note_appears_in_generated_copy(scene: str) -> None:
    result = generate_copy(replace(in_scene(scene), note="只在下午三点出炉"), MockLLMClient())

    assert "只在下午三点出炉" in result.copy
    assert result.status == "passed"
