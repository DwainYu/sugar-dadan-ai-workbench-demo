"""接口层：文案助手的三条只读/生成接口（草稿的存取见 T06）。

默认 client 运行在 Mock 模式，这里走真实链路：真实的 Mock、真实的校验与修正。
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_llm_client
from tests.support import scripted

TOAST_ID = "product-yunduo-cheese-toast"


def generate(client: TestClient, **overrides: object) -> object:
    payload: dict[str, object] = {
        "scene": "moments",
        "product_name": "云朵芝士吐司",
        "price": "22 元/袋，会员价 19.8 元",
        "highlights": ["每袋 6 片"],
        "offer": "周末满 50 元减 8 元",
        "period": "2026 年 12 月 1 日至 12 月 31 日",
    }
    payload.update(overrides)
    response = client.post("/api/marketing/generate", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_scenes_list_the_three_channels(client: TestClient) -> None:
    response = client.get("/api/marketing/scenes")

    assert response.status_code == 200
    scenes = response.json()
    assert [scene["code"] for scene in scenes] == ["moments", "group", "video"]
    assert all({"code", "name", "suggested_length", "hint"} <= set(scene) for scene in scenes)


def test_catalog_comes_from_the_product_entries(client: TestClient) -> None:
    response = client.get("/api/marketing/catalog")

    assert response.status_code == 200
    items = response.json()
    assert len(items) == 12
    toast = next(item for item in items if item["document_id"] == TOAST_ID)
    assert toast["name"] == "云朵芝士吐司"
    assert toast["price"] == "22 元/袋，会员价 19.8 元"
    assert toast["highlights"]  # 卖点从条目里来
    assert all(item["source"].startswith("模拟") for item in items)


def test_generate_returns_copy_with_validation(client: TestClient) -> None:
    body = generate(client)

    assert body["status"] == "passed"
    assert body["repaired"] is False
    assert body["validation"]["status"] == "passed"
    assert body["validation"]["issues"] == []
    assert "云朵芝士吐司" in body["text"]
    assert "22 元" in body["text"]
    assert body["facts"]["product_name"] == "云朵芝士吐司"
    assert body["scene"] == "moments"


def test_repair_is_reported(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    made_up = '{"copy": "今日特价 9.9 元！"}'
    repaired = '{"copy": "云朵芝士吐司 22 元一袋。"}'
    app.dependency_overrides[get_llm_client] = lambda: scripted(made_up, repaired)

    body = generate(client, price="22 元/袋")

    assert body["status"] == "passed" and body["repaired"] is True
    assert body["text"] == "云朵芝士吐司 22 元一袋。"


def test_unrepairable_copy_is_marked_needs_review(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    made_up = '{"copy": "全场 5 折！"}'
    still_bad = '{"copy": "全场 6 折！"}'
    app.dependency_overrides[get_llm_client] = lambda: scripted(made_up, still_bad)

    body = generate(client)

    assert body["status"] == "needs_review"
    assert body["text"] == "全场 6 折！"
    assert body["validation"]["status"] == "needs_review"
    assert body["validation"]["issues"] == [
        {
            "kind": "unverified",
            "category": "折扣",
            "text": "6 折",
            "message": "折扣「6 折」不在你填写的信息里",
        }
    ]


def test_blank_product_name_is_rejected_with_the_field_name(client: TestClient) -> None:
    response = client.post(
        "/api/marketing/generate",
        json={"scene": "moments", "product_name": "   "},
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"] == [{"field": "product_name", "message": "请填写商品名称"}]


def test_unknown_enum_value_is_rejected_with_the_field_name(client: TestClient) -> None:
    response = client.post(
        "/api/marketing/generate",
        json={"scene": "poster", "product_name": "吐司", "tone": "funny", "length": "huge"},
    )

    assert response.status_code == 422
    fields = {detail["field"] for detail in response.json()["error"]["details"]}
    assert fields == {"scene", "tone", "length"}


def test_missing_product_name_is_rejected(client: TestClient) -> None:
    response = client.post("/api/marketing/generate", json={"scene": "moments"})

    assert response.status_code == 422
    details = response.json()["error"]["details"]
    assert details[0]["field"] == "product_name"


def test_overlong_fields_are_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/marketing/generate",
        json={"scene": "moments", "product_name": "吐司", "price": "9 元" * 61},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "price"


def test_list_item_error_points_at_the_list_field_not_the_index(client: TestClient) -> None:
    """列表字段的校验错误应落在 highlights 上，不能把数字下标暴露成字段名。"""
    response = client.post(
        "/api/marketing/generate",
        json={"scene": "moments", "product_name": "吐司", "highlights": [""]},
    )

    assert response.status_code == 422
    fields = {detail["field"] for detail in response.json()["error"]["details"]}
    assert fields == {"highlights"}


def test_model_failures_use_the_shared_error_format(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    from app.llm.errors import LLMTimeoutError

    app.dependency_overrides[get_llm_client] = lambda: scripted(LLMTimeoutError("超时"))

    response = client.post(
        "/api/marketing/generate", json={"scene": "moments", "product_name": "吐司"}
    )

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "llm_timeout"


def test_request_enums_cover_every_scene_tone_and_length() -> None:
    """契约里的枚举必须覆盖全部场景、语气、篇幅，否则某一项没法通过接口选到。"""
    from typing import get_args

    from app.api.marketing_schemas import GenerateRequest
    from app.marketing.generator import LENGTHS, SCENES, TONES

    fields = GenerateRequest.model_fields
    assert set(get_args(fields["scene"].annotation)) == {scene.code for scene in SCENES}
    assert set(get_args(fields["tone"].annotation)) == set(TONES)
    assert set(get_args(fields["length"].annotation)) == set(LENGTHS)
