"""仓库单元测试：版本号、JSON 往返、编辑、删除与清空。不经 HTTP。"""

from pathlib import Path

from app.marketing.repository import DraftRepository

FACTS = {
    "product_name": "云朵芝士吐司",
    "price": "22 元/袋",
    "highlights": ["每袋 6 片"],
    "offer": "",
    "period": "",
    "note": "",
}


def new_repo(tmp_path: Path) -> DraftRepository:
    return DraftRepository(tmp_path / "drafts.db")


def create(repo: DraftRepository, *, text: str = "初稿", lineage_id: str | None = None) -> int:
    record = repo.create(
        scene="moments",
        tone="friendly",
        length="standard",
        facts=FACTS,
        text=text,
        status="passed",
        issues=[],
        repaired=False,
        lineage_id=lineage_id,
    )
    return record.id


def test_new_draft_starts_a_lineage_at_version_one(tmp_path: Path) -> None:
    repo = new_repo(tmp_path)
    first = repo.get(create(repo))
    assert first is not None
    assert first.version == 1
    assert first.lineage_id
    assert first.facts == FACTS
    assert first.status == "passed"


def test_same_lineage_increments_version(tmp_path: Path) -> None:
    repo = new_repo(tmp_path)
    first_id = create(repo)
    first = repo.get(first_id)
    assert first is not None

    second = repo.create(
        scene="moments",
        tone="friendly",
        length="standard",
        facts=FACTS,
        text="第二版",
        status="passed",
        issues=[],
        repaired=False,
        lineage_id=first.lineage_id,
    )

    assert second.version == 2
    assert second.lineage_id == first.lineage_id
    versions = repo.history(first.lineage_id)
    assert [item.version for item in versions] == [2, 1]


def test_update_text_persists_status_and_issues(tmp_path: Path) -> None:
    repo = new_repo(tmp_path)
    first = repo.get(create(repo))
    assert first is not None
    issues = [{"kind": "unverified", "category": "折扣", "text": "5 折", "message": "无依据"}]

    updated = repo.update_text(
        first.id, text="全场 5 折！", status="needs_review", issues=issues, repaired=False
    )

    assert updated is not None
    reloaded = repo.get(first.id)
    assert reloaded is not None
    assert reloaded.text == "全场 5 折！"
    assert reloaded.status == "needs_review"
    assert reloaded.issues == issues


def test_update_missing_draft_returns_none(tmp_path: Path) -> None:
    repo = new_repo(tmp_path)
    assert repo.update_text(999, text="x", status="passed", issues=[], repaired=False) is None


def test_delete_and_clear(tmp_path: Path) -> None:
    repo = new_repo(tmp_path)
    first_id = create(repo, text="一")
    create(repo, text="二")

    assert repo.delete(first_id) is True
    assert repo.get(first_id) is None
    assert repo.delete(first_id) is False

    assert repo.clear() == 1
    assert repo.history() == []
