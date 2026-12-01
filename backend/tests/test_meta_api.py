"""接口层：运行信息、安全头与统一错误结构。"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.errors import LLMConfigError
from app.main import create_app


def test_health_reports_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_meta_declares_demo_environment_and_mock_mode(client: TestClient) -> None:
    meta = client.get("/api/meta").json()

    assert meta["environment"] == "demo"
    assert meta["llm"] == {"provider": "mock", "model": "mock-simulator-v1", "is_mock": True}
    assert "虚构" in meta["disclaimer"]
    assert isinstance(meta["knowledge"]["document_count"], int)


def test_meta_reports_the_configured_real_model_and_never_its_key(tmp_path: Path) -> None:
    key = "sk-live-SECRET-KEY-should-not-leak"
    settings = Settings(
        _env_file=None,
        database_path=tmp_path / "test.db",
        llm_provider="anthropic",
        llm_api_key=key,
        llm_model="claude-opus-5-5",
    )

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/meta")

    assert response.status_code == 200
    assert response.json()["llm"] == {
        "provider": "anthropic",
        "model": "claude-opus-5-5",
        "is_mock": False,
    }
    assert key not in response.text


def test_app_refuses_to_start_with_incomplete_model_config(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        database_path=tmp_path / "test.db",
        llm_provider="anthropic",
        llm_model="some-model",
    )

    # 选了真实模型却没有密钥：装配阶段就失败，而不是悄悄回退到 Mock
    with pytest.raises(LLMConfigError, match="LLM_API_KEY"):
        create_app(settings)


def test_responses_carry_security_headers(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_unknown_route_returns_unified_error_shape(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"]


def test_unexpected_error_hides_internals(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/api/_test-boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail /srv/app/private.py")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/_test-boom")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "secret" not in response.text
    assert "Traceback" not in response.text
