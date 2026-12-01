"""草稿接口：生成即存档、编辑重新校验、重新生成新版本、删除与清空、跨进程仍在。

默认 client 走真实链路（真实 Mock、真实校验），数据库落在临时目录。
"""

from fastapi.testclient import TestClient

TOAST = "云朵芝士吐司"
PRICE = "22 元/袋，会员价 19.8 元"


def make_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "scene": "moments",
        "product_name": TOAST,
        "price": PRICE,
        "highlights": ["每袋 6 片"],
        "offer": "周末满 50 元减 8 元",
        "period": "2026 年 12 月 1 日至 12 月 31 日",
    }
    payload.update(overrides)
    return payload


def generate(client: TestClient, **overrides: object) -> dict[str, object]:
    response = client.post("/api/marketing/generate", json=make_payload(**overrides))
    assert response.status_code == 200, response.text
    return response.json()


def test_generate_saves_a_first_version_draft(client: TestClient) -> None:
    body = generate(client)

    assert body["version"] == 1
    assert body["lineage_id"]
    assert body["status"] == "passed"
    assert body["facts"]["product_name"] == TOAST

    drafts = client.get("/api/marketing/drafts").json()
    assert [item["id"] for item in drafts] == [body["id"]]

    detail = client.get(f"/api/marketing/drafts/{body['id']}").json()
    assert detail["id"] == body["id"]
    assert detail["text"] == body["text"]


def test_drafts_survive_a_new_app_instance(client: TestClient, settings: object) -> None:
    """同一条数据库路径下重新装配应用，草稿还在——对应"进程重启后仍可找回"。"""
    from app.config import Settings
    from app.main import create_app

    assert isinstance(settings, Settings)
    body = generate(client)

    with TestClient(create_app(settings)) as reopened:
        drafts = reopened.get("/api/marketing/drafts").json()
        assert [item["id"] for item in drafts] == [body["id"]]
        assert reopened.get(f"/api/marketing/drafts/{body['id']}").status_code == 200


def test_editing_into_an_unverified_offer_marks_needs_review(client: TestClient) -> None:
    draft = generate(client)

    response = client.patch(
        f"/api/marketing/drafts/{draft['id']}", json={"text": "全场 5 折，欢迎到店！"}
    )

    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["status"] == "needs_review"
    assert saved["validation"]["status"] == "needs_review"
    assert saved["validation"]["issues"] == [
        {
            "kind": "unverified",
            "category": "折扣",
            "text": "5 折",
            "message": "折扣「5 折」不在你填写的信息里",
        }
    ]
    # 重新校验的结果跟着草稿一起持久化
    assert client.get(f"/api/marketing/drafts/{draft['id']}").json()["status"] == "needs_review"


def test_editing_back_to_grounded_copy_passes_again(client: TestClient) -> None:
    draft = generate(client)
    client.patch(f"/api/marketing/drafts/{draft['id']}", json={"text": "全场 5 折！"})

    saved = client.patch(
        f"/api/marketing/drafts/{draft['id']}",
        json={"text": f"{TOAST}，每袋 6 片，22 元/袋。"},
    ).json()

    assert saved["status"] == "passed"
    assert saved["validation"]["issues"] == []


def test_edit_does_not_create_a_new_version(client: TestClient) -> None:
    draft = generate(client)

    saved = client.patch(
        f"/api/marketing/drafts/{draft['id']}", json={"text": f"{TOAST} 22 元/袋。"}
    ).json()

    assert saved["version"] == 1
    assert saved["lineage_id"] == draft["lineage_id"]
    assert len(client.get("/api/marketing/drafts").json()) == 1


def test_editing_resets_the_repaired_flag(client: TestClient) -> None:
    """手改过的正文不再算"模型自动修正的结果"。"""
    draft = generate(client)
    saved = client.patch(
        f"/api/marketing/drafts/{draft['id']}", json={"text": f"{TOAST} 22 元/袋。"}
    ).json()
    assert saved["repaired"] is False


def test_regenerate_creates_the_next_version_in_the_same_lineage(client: TestClient) -> None:
    first = generate(client)

    response = client.post(f"/api/marketing/drafts/{first['id']}/regenerate")
    assert response.status_code == 200, response.text
    second = response.json()

    assert second["id"] != first["id"]
    assert second["lineage_id"] == first["lineage_id"]
    assert second["version"] == 2
    # 沿用同一份事实清单
    assert second["facts"] == first["facts"]

    versions = client.get(f"/api/marketing/drafts?lineage_id={first['lineage_id']}").json()
    assert [item["version"] for item in versions] == [2, 1]


def test_delete_a_draft(client: TestClient) -> None:
    draft = generate(client)

    response = client.delete(f"/api/marketing/drafts/{draft['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/marketing/drafts/{draft['id']}").status_code == 404
    assert client.get("/api/marketing/drafts").json() == []


def test_clear_all_drafts(client: TestClient) -> None:
    generate(client)
    generate(client, product_name="海盐泡芙")
    assert len(client.get("/api/marketing/drafts").json()) == 2

    response = client.delete("/api/marketing/drafts")

    assert response.status_code == 204
    assert client.get("/api/marketing/drafts").json() == []


def test_history_is_newest_first(client: TestClient) -> None:
    first = generate(client)
    second = generate(client, product_name="海盐泡芙")

    drafts = client.get("/api/marketing/drafts").json()

    assert [item["id"] for item in drafts] == [second["id"], first["id"]]
    assert drafts[0]["preview"]


def test_missing_draft_returns_404_everywhere(client: TestClient) -> None:
    responses = {
        "GET": client.get("/api/marketing/drafts/9999"),
        "PATCH": client.patch("/api/marketing/drafts/9999", json={"text": "随便写"}),
        "POST": client.post("/api/marketing/drafts/9999/regenerate"),
        "DELETE": client.delete("/api/marketing/drafts/9999"),
    }
    for method, response in responses.items():
        assert response.status_code == 404, f"{method} → {response.status_code}"
        assert response.json()["error"]["code"] == "not_found"


def test_blank_edit_is_rejected_with_the_field_name(client: TestClient) -> None:
    draft = generate(client)

    response = client.patch(f"/api/marketing/drafts/{draft['id']}", json={"text": "   "})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "text"


def test_summary_previews_long_text(client: TestClient) -> None:
    draft = generate(client)
    long_text = "云朵芝士吐司，每袋 6 片，22 元/袋。" * 10
    client.patch(f"/api/marketing/drafts/{draft['id']}", json={"text": long_text})

    summary = client.get("/api/marketing/drafts").json()[0]

    assert summary["preview"].endswith("…")
    assert len(summary["preview"]) <= 41
