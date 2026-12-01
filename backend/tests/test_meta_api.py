"""接口层：运行信息、安全头与统一错误结构。"""

from fastapi.testclient import TestClient

from app.config import Settings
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
