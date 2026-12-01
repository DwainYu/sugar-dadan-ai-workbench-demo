"""测试夹具：每个测试使用独立的应用实例、临时数据库，并隔离外部环境变量。"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture(autouse=True)
def isolated_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """测试不受开发者 shell 中同名环境变量影响，保证结果可复现。"""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)


def _isolated_settings(tmp_path: Path) -> Settings:
    """不读取 .env，数据库落在临时目录。"""
    return Settings(_env_file=None, database_path=tmp_path / "test.db")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return _isolated_settings(tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
