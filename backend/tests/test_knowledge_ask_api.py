"""接口层：知识问答（POST /api/knowledge/ask）与推荐问题。

默认的 client 运行在 Mock 模式，所以这里走的是真实链路：
真实的检索、真实的 Mock、真实的校验。需要模拟模型失败时，在 LLMClient 接缝替换。
"""

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from app.api.deps import get_llm_client
from app.llm.errors import LLMProviderError, LLMTimeoutError
from tests.support import scripted

TOAST_ID = "product-yunduo-cheese-toast"


def ask(client: TestClient, question: str) -> dict[str, object]:
    response = client.post("/api/knowledge/ask", json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()


def test_question_is_answered_with_grounded_sources(client: TestClient) -> None:
    body = ask(client, "云朵芝士吐司多少钱")

    assert body["status"] == "answered"
    assert body["answer"] == "价格：22 元/袋，会员价 19.8 元[1]。"
    assert body["reason"] == ""
    assert body["candidates"] == []
    assert body["sources"] == [
        {
            "n": 1,
            "document": {
                "id": TOAST_ID,
                "title": "云朵芝士吐司",
                "category": "products",
                "category_name": "商品信息",
                "source": "模拟产品手册（虚构数据）",
            },
            "quote": "价格：22 元/袋，会员价 19.8 元",
        }
    ]
    assert body["checked"]


def test_checked_documents_are_reported_for_every_question(client: TestClient) -> None:
    body = ask(client, "吐司多少钱")

    checked = body["checked"]
    assert isinstance(checked, list)
    assert all({"id", "title", "category_name"} <= set(item) for item in checked)


def test_question_outside_the_base_is_not_found_without_calling_the_model(
    client: TestClient, monkeypatch: MonkeyPatch
) -> None:
    model = scripted()
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_llm_client] = lambda: model

    body = ask(client, "榴莲披萨多少钱")

    assert body["status"] == "not_found"
    assert body["answer"] == "" and body["sources"] == []
    assert model.requests == []


def test_model_failure_surfaces_as_an_error(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_llm_client] = lambda: scripted(LLMTimeoutError("t"))

    response = client.post("/api/knowledge/ask", json={"question": "云朵芝士吐司多少钱"})

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "llm_timeout"


def test_provider_failure_surfaces_as_an_error(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_llm_client] = lambda: scripted(
        LLMProviderError("e", status_code=500)
    )

    response = client.post("/api/knowledge/ask", json={"question": "云朵芝士吐司多少钱"})

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "llm_provider_error"


def test_bad_output_surfaces_as_an_error(client: TestClient) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_llm_client] = lambda: scripted("抱歉，我无法回答。")

    response = client.post("/api/knowledge/ask", json={"question": "云朵芝士吐司多少钱"})

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "llm_bad_output"


def test_model_output_that_fails_verification_is_blocked(
    client: TestClient, monkeypatch: MonkeyPatch
) -> None:
    fabricated = json.dumps(
        {
            "answerable": True,
            "answer": "云朵芝士吐司 88 元一袋[1]。",
            "citations": [
                {"n": 1, "document_id": TOAST_ID, "quote": "价格：22 元/袋，会员价 19.8 元"}
            ],
        },
        ensure_ascii=False,
    )
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_llm_client] = lambda: scripted(fabricated)

    body = ask(client, "云朵芝士吐司多少钱")

    assert body["status"] == "blocked"
    # 模型的回答不下发，只给原因和候选条目
    assert body["answer"] == "" and body["sources"] == []
    assert "88" in body["reason"]
    assert [item["id"] for item in body["candidates"]] == [TOAST_ID]


def test_blank_question_is_rejected(client: TestClient) -> None:
    response = client.post("/api/knowledge/ask", json={"question": "   "})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    # 说明是可以直接展示给使用者的一句话，不带 pydantic 的英文前缀
    assert body["error"]["details"] == [{"field": "question", "message": "请输入问题"}]


def test_too_long_question_is_rejected(client: TestClient) -> None:
    response = client.post("/api/knowledge/ask", json={"question": "面" * 201})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "question"


def test_suggestions_work_in_mock_mode(client: TestClient) -> None:
    response = client.get("/api/knowledge/suggestions")

    assert response.status_code == 200
    suggestions = response.json()
    assert 3 <= len(suggestions) <= 8
    assert len({item["question"] for item in suggestions}) == len(suggestions)
    for item in suggestions:
        assert set(item) == {"question", "label"}
        # 点一个推荐问题就能看到对应的结果：标了未收录的那个确实未收录，其余都能答出来
        expected = "not_found" if "未收录" in item["label"] else "answered"
        assert ask(client, item["question"])["status"] == expected


def test_suggestions_cover_different_kinds_of_question(client: TestClient) -> None:
    """推荐问题要能演示出多种结果，不能全是“某某多少钱”。"""
    labels = [item["label"] for item in client.get("/api/knowledge/suggestions").json()]

    assert any("价格" in label for label in labels)
    assert any("未收录" in label for label in labels)
