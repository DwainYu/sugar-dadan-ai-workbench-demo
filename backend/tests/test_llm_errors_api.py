"""接口层：模型调用失败时的返回——状态码、错误码，以及不泄露内部细节。"""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import LLMDependency, get_llm_client
from app.config import Settings
from app.llm.base import LLMRequest
from app.llm.errors import LLMBadOutputError, LLMProviderError, LLMTimeoutError
from app.main import create_app
from tests.support import scripted

REQUEST = LLMRequest(system="系统提示词", user="用户提示词", task="knowledge_answer")


@pytest.fixture
def app_calling_the_model(settings: Settings) -> Iterator[FastAPI]:
    """在真实应用上挂一个会调用模型的路由，只用来验证"模型失败 → HTTP 响应"的映射。"""
    app = create_app(settings)

    @app.get("/api/_test/ask")
    def ask(llm: LLMDependency) -> dict[str, str]:
        return {"text": llm.complete(REQUEST)}

    yield app


@pytest.mark.parametrize(
    ("failure", "status_code", "code", "internal_detail"),
    [
        (LLMTimeoutError("connect timed out at 10.0.0.5"), 504, "llm_timeout", "10.0.0.5"),
        (
            LLMProviderError("模型服务返回 HTTP 401", status_code=401),
            502,
            "llm_provider_error",
            "401",
        ),
        (LLMBadOutputError("模型输出不是 JSON 对象"), 502, "llm_bad_output", "JSON"),
    ],
)
def test_model_failures_map_to_documented_errors(
    app_calling_the_model: FastAPI,
    failure: Exception,
    status_code: int,
    code: str,
    internal_detail: str,
) -> None:
    app_calling_the_model.dependency_overrides[get_llm_client] = lambda: scripted(failure)

    with TestClient(app_calling_the_model) as client:
        response = client.get("/api/_test/ask")

    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert internal_detail not in response.text


def test_model_output_is_returned_as_is_when_it_succeeds(
    app_calling_the_model: FastAPI,
) -> None:
    app_calling_the_model.dependency_overrides[get_llm_client] = lambda: scripted(
        '{"answerable": true}'
    )

    with TestClient(app_calling_the_model) as client:
        response = client.get("/api/_test/ask")

    assert response.json() == {"text": '{"answerable": true}'}
