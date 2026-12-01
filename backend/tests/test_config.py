"""配置解析：相对路径以仓库根目录为基准，保证从任何目录启动后端结果一致。"""

from pathlib import Path

from app.config import REPO_ROOT, Settings


def test_relative_storage_paths_resolve_against_repo_root(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    settings = Settings(
        _env_file=None,
        database_path="var/demo.db",
        knowledge_dir="backend/data/knowledge",
    )

    assert settings.database_path == REPO_ROOT / "var" / "demo.db"
    assert settings.knowledge_dir == REPO_ROOT / "backend" / "data" / "knowledge"


def test_absolute_storage_paths_are_kept(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        database_path=tmp_path / "app.db",
        knowledge_dir=tmp_path / "knowledge",
    )

    assert settings.database_path == tmp_path / "app.db"
    assert settings.knowledge_dir == tmp_path / "knowledge"
