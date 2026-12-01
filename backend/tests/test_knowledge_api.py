"""接口层：知识库的分类浏览、搜索与条目详情。"""

from fastapi.testclient import TestClient

CATEGORY_CODES = {"products", "promotions", "operations", "service", "safety", "hr"}


def test_documents_can_be_listed_without_filters(client: TestClient) -> None:
    body = client.get("/api/knowledge/documents").json()

    assert body["category"] is None and body["q"] is None
    assert body["total"] == len(body["items"]) >= 40
    assert {item["category"] for item in body["items"]} == CATEGORY_CODES
    assert set(body["items"][0]) == {
        "id",
        "title",
        "category",
        "category_name",
        "kind",
        "keywords",
        "summary",
        "source",
        "updated_at",
        "matched_terms",
    }


def test_documents_can_be_filtered_by_category(client: TestClient) -> None:
    body = client.get("/api/knowledge/documents", params={"category": "safety"}).json()

    assert body["category"] == "safety"
    assert body["items"]
    assert {item["category"] for item in body["items"]} == {"safety"}


def test_unknown_category_is_a_validation_error(client: TestClient) -> None:
    response = client.get("/api/knowledge/documents", params={"category": "recipes"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"][0]["field"] == "category"


def test_documents_can_be_searched_and_explain_the_match(client: TestClient) -> None:
    body = client.get("/api/knowledge/documents", params={"q": "打烊"}).json()

    assert body["q"] == "打烊"
    assert body["items"][0]["title"] == "闭店检查流程"
    assert body["items"][0]["matched_terms"] == ["打烊", "闭店"]


def test_overlong_search_text_is_a_validation_error(client: TestClient) -> None:
    response = client.get("/api/knowledge/documents", params={"q": "吐" * 101})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "q"


def test_document_detail_returns_the_full_text(client: TestClient) -> None:
    response = client.get("/api/knowledge/documents/product-egg-tart")

    assert response.status_code == 200
    document = response.json()
    assert document["title"] == "葡式蛋挞"
    assert document["category_name"] == "商品信息"
    assert "价格：5 元/个，2 个 10 元" in document["details"]


def test_unknown_document_returns_not_found(client: TestClient) -> None:
    response = client.get("/api/knowledge/documents/not-a-document")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"]


def test_meta_reports_knowledge_counts_per_category(client: TestClient) -> None:
    knowledge = client.get("/api/meta").json()["knowledge"]

    counts = {item["code"]: item["count"] for item in knowledge["categories"]}
    assert set(counts) == CATEGORY_CODES
    assert knowledge["document_count"] == sum(counts.values()) >= 40
