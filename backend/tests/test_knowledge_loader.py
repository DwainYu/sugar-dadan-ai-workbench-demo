"""知识库：文件的读取与校验。"""

from pathlib import Path

import pytest

from app.knowledge.base import KnowledgeBase
from app.knowledge.errors import KnowledgeBaseError
from tests.support import SIMULATED_PRODUCT, write_knowledge_base


def test_shipped_knowledge_base_loads_and_covers_every_category(
    real_knowledge_base: KnowledgeBase,
) -> None:
    assert len(real_knowledge_base.documents) >= 40
    assert [category.code for category, count in real_knowledge_base.counts() if count == 0] == []


def test_shipped_documents_are_all_marked_as_simulated(real_knowledge_base: KnowledgeBase) -> None:
    # 验收要求：每条知识都标注来源为“模拟”，不存在真实企业数据
    for document in real_knowledge_base.documents:
        assert document.source.startswith("模拟"), document.id
        assert "虚构" in document.source, document.id


def test_missing_file_names_the_file(tmp_path: Path) -> None:
    with pytest.raises(KnowledgeBaseError, match=r"categories.json"):
        KnowledgeBase.load(tmp_path)


def test_invalid_document_names_file_and_position(tmp_path: Path) -> None:
    directory = write_knowledge_base(
        tmp_path, {"products.json": [SIMULATED_PRODUCT, {**SIMULATED_PRODUCT, "details": []}]}
    )

    with pytest.raises(KnowledgeBaseError) as failure:
        KnowledgeBase.load(directory)

    message = str(failure.value)
    assert "products.json" in message
    assert "第 2 条" in message
    assert "details" in message


def test_source_without_simulated_marker_is_rejected(tmp_path: Path) -> None:
    directory = write_knowledge_base(
        tmp_path, {"products.json": [{**SIMULATED_PRODUCT, "source": "产品手册 v3"}]}
    )

    with pytest.raises(KnowledgeBaseError, match="模拟"):
        KnowledgeBase.load(directory)


def test_duplicate_ids_across_files_are_rejected(tmp_path: Path) -> None:
    directory = write_knowledge_base(
        tmp_path,
        {
            "categories.json": [
                {"code": "products", "name": "商品信息", "description": "虚构商品"},
                {"code": "hr", "name": "员工制度", "description": "虚构制度"},
            ],
            "hr.json": [SIMULATED_PRODUCT | {"category": "hr"}],
        },
    )

    with pytest.raises(KnowledgeBaseError, match="重复"):
        KnowledgeBase.load(directory)


def test_document_in_a_file_of_another_category_is_rejected(tmp_path: Path) -> None:
    directory = write_knowledge_base(
        tmp_path,
        {
            "categories.json": [
                {"code": "products", "name": "商品信息", "description": "虚构商品"},
                {"code": "hr", "name": "员工制度", "description": "虚构制度"},
            ],
            "hr.json": [SIMULATED_PRODUCT],
        },
    )

    with pytest.raises(KnowledgeBaseError, match=r"hr.json"):
        KnowledgeBase.load(directory)


def test_category_without_documents_is_rejected(tmp_path: Path) -> None:
    directory = write_knowledge_base(
        tmp_path,
        {
            "categories.json": [
                {"code": "products", "name": "商品信息", "description": "虚构商品"},
                {"code": "hr", "name": "员工制度", "description": "虚构制度"},
            ],
            "hr.json": [],
        },
    )

    with pytest.raises(KnowledgeBaseError, match="hr"):
        KnowledgeBase.load(directory)


def test_malformed_json_names_the_file(tmp_path: Path) -> None:
    directory = write_knowledge_base(tmp_path)
    (directory / "products.json").write_text("{ not json", encoding="utf-8")

    with pytest.raises(KnowledgeBaseError, match=r"products.json"):
        KnowledgeBase.load(directory)
