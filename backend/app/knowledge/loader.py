"""读取并校验知识库文件。

校验分两层：字段的形状由 `models` 里的 Pydantic 模型负责；
跨条目的规则（ID 唯一、分类与文件一致、每个分类都非空）在这里检查。
任何一处不合法都抛出 `KnowledgeBaseError`，消息里写明是哪个文件、第几条、哪个字段。
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import TypeAdapter, ValidationError
from pydantic_core import ErrorDetails

from app.knowledge.errors import KnowledgeBaseError
from app.knowledge.models import Category, KnowledgeDocument, SynonymGroup

CATEGORIES_FILE = "categories.json"
SYNONYMS_FILE = "synonyms.json"

T = TypeVar("T")

_CATEGORIES: TypeAdapter[list[Category]] = TypeAdapter(list[Category])
_DOCUMENTS: TypeAdapter[list[KnowledgeDocument]] = TypeAdapter(list[KnowledgeDocument])
_SYNONYM_GROUPS: TypeAdapter[list[SynonymGroup]] = TypeAdapter(list[SynonymGroup])


@dataclass(frozen=True)
class KnowledgeData:
    categories: tuple[Category, ...]
    documents: tuple[KnowledgeDocument, ...]
    synonyms: tuple[SynonymGroup, ...]


def read_knowledge_base(directory: Path) -> KnowledgeData:
    categories = _read(directory / CATEGORIES_FILE, _CATEGORIES)
    _reject_duplicates("分类", [(category.code, CATEGORIES_FILE) for category in categories])

    documents: list[KnowledgeDocument] = []
    for category in categories:
        file_name = f"{category.code}.json"
        category_documents = _read(directory / file_name, _DOCUMENTS)
        if not category_documents:
            raise KnowledgeBaseError(
                f"知识库文件 {file_name} 是空的：分类“{category.code}”至少需要一条知识"
            )
        documents.extend(
            _in_own_category(document, category.code, file_name) for document in category_documents
        )
    _reject_duplicates(
        "知识 ID", [(document.id, f"{document.category}.json") for document in documents]
    )

    groups = _read_synonyms(directory / SYNONYMS_FILE)
    _reject_duplicates("同义词组", [(group.canonical, SYNONYMS_FILE) for group in groups])
    return KnowledgeData(tuple(categories), tuple(documents), tuple(groups))


def _in_own_category(document: KnowledgeDocument, code: str, file_name: str) -> KnowledgeDocument:
    if document.category != code:
        raise KnowledgeBaseError(
            f"知识库文件 {file_name} 中的条目 {document.id} 把分类写成了 "
            f"“{document.category}”，与文件名不一致"
        )
    return document


def _reject_duplicates(what: str, entries: Iterable[tuple[str, str]]) -> None:
    first_seen: dict[str, str] = {}
    for value, file_name in entries:
        if value in first_seen:
            raise KnowledgeBaseError(
                f"{what}重复：“{value}”同时出现在 {first_seen[value]} 和 {file_name} 中"
            )
        first_seen[value] = file_name


def _read_synonyms(path: Path) -> list[SynonymGroup]:
    payload = _read_json(path)
    groups = payload.get("groups") if isinstance(payload, dict) else None
    return _validate(groups, path.name, _SYNONYM_GROUPS)


def _read(path: Path, adapter: TypeAdapter[T]) -> T:
    return _validate(_read_json(path), path.name, adapter)


def _read_json(path: Path) -> object:
    if not path.is_file():
        raise KnowledgeBaseError(f"缺少知识库文件 {path.name}（应在目录 {path.parent} 中）")
    try:
        # utf-8-sig：用记事本等编辑器保存时会带上 BOM，不应因此读不了
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise KnowledgeBaseError(f"知识库文件 {path.name} 不是合法的 JSON：{error}") from error


def _validate(payload: object, file_name: str, adapter: TypeAdapter[T]) -> T:
    try:
        return adapter.validate_python(payload)
    except ValidationError as error:
        problems = "".join(f"\n  - {_describe(problem)}" for problem in error.errors())
        raise KnowledgeBaseError(
            f"知识库文件 {file_name} 有 {error.error_count()} 处不合法：{problems}"
        ) from error


def _describe(problem: ErrorDetails) -> str:
    location = problem["loc"]
    index = next((part for part in location if isinstance(part, int)), None)
    where = f"第 {index + 1} 条 " if index is not None else ""
    field_path = ".".join(str(part) for part in location if not isinstance(part, int))
    return f"{where}{field_path}：{problem['msg']}"
