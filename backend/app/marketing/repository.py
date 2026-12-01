"""草稿的持久化：SQLite 存储。只用标准库 `sqlite3`，一条草稿一行。

版本模型：

- 每次生成得到一份草稿：`version = 1`，并分配一个新的 `lineage_id`。
- 同一份事实清单下重新生成，会在同一 `lineage_id` 下产生下一个版本。
- 编辑保存只改当前版本的正文并重新校验，不新增版本——编辑是"改这一版"，不是"再写一版"。

草稿是这份项目里唯一需要持久化、可修改的数据（知识库是只读的 JSON 文件）。
连接按操作打开、用完即关：演示规模下足够，也避免跨线程共享连接的问题。
"""

import json
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.marketing.validator import ValidationStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS marketing_drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lineage_id  TEXT    NOT NULL,
    version     INTEGER NOT NULL,
    scene       TEXT    NOT NULL,
    tone        TEXT    NOT NULL,
    length      TEXT    NOT NULL,
    facts       TEXT    NOT NULL,
    text        TEXT    NOT NULL,
    status      TEXT    NOT NULL,
    issues      TEXT    NOT NULL,
    repaired    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL,
    UNIQUE (lineage_id, version)
);
CREATE INDEX IF NOT EXISTS idx_marketing_drafts_lineage
    ON marketing_drafts (lineage_id, version DESC);
"""


@dataclass(frozen=True)
class DraftRecord:
    """一行草稿。facts 与 issues 已经从 JSON 还原成 Python 结构。"""

    id: int
    lineage_id: str
    version: int
    scene: str
    tone: str
    length: str
    facts: dict[str, Any]
    text: str
    status: ValidationStatus
    issues: list[dict[str, Any]]
    repaired: bool
    created_at: str
    updated_at: str


def _now() -> str:
    # 秒级精度足够；同秒内多条按 id 再排序
    return datetime.now(UTC).isoformat(timespec="seconds")


class DraftRepository:
    """草稿的增删改查。构造时建表；数据库文件所在目录不存在会自动创建。"""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            connection.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def create(
        self,
        *,
        scene: str,
        tone: str,
        length: str,
        facts: dict[str, Any],
        text: str,
        status: ValidationStatus,
        issues: list[dict[str, Any]],
        repaired: bool,
        lineage_id: str | None = None,
    ) -> DraftRecord:
        """新建一份草稿。给了 lineage_id 就作为它的下一个版本，否则开一条新的。"""
        now = _now()
        with closing(self._connect()) as connection, connection:
            # 取 MAX(version)+1 再插入要在一个写锁内完成，否则并发重建版本号会撞 UNIQUE。
            connection.execute("BEGIN IMMEDIATE")
            version = 1
            if lineage_id is None:
                lineage_id = uuid.uuid4().hex
            else:
                row = connection.execute(
                    "SELECT COALESCE(MAX(version), 0) AS v FROM marketing_drafts "
                    "WHERE lineage_id = ?",
                    (lineage_id,),
                ).fetchone()
                version = int(row["v"]) + 1
            cursor = connection.execute(
                "INSERT INTO marketing_drafts "
                "(lineage_id, version, scene, tone, length, facts, text, status, issues, "
                " repaired, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    lineage_id,
                    version,
                    scene,
                    tone,
                    length,
                    json.dumps(facts, ensure_ascii=False),
                    text,
                    status,
                    json.dumps(issues, ensure_ascii=False),
                    1 if repaired else 0,
                    now,
                    now,
                ),
            )
            draft_id = cursor.lastrowid
            assert draft_id is not None
        record = self.get(int(draft_id))
        assert record is not None
        return record

    def get(self, draft_id: int) -> DraftRecord | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM marketing_drafts WHERE id = ?", (draft_id,)
            ).fetchone()
        return _to_record(row) if row is not None else None

    def history(self, lineage_id: str | None = None) -> list[DraftRecord]:
        """草稿历史。整库时新→旧；给了 lineage_id 时只列同一血脉的版本（新版本在前）。"""
        with closing(self._connect()) as connection:
            if lineage_id is None:
                rows = connection.execute(
                    "SELECT * FROM marketing_drafts ORDER BY updated_at DESC, id DESC"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM marketing_drafts WHERE lineage_id = ? "
                    "ORDER BY version DESC, id DESC",
                    (lineage_id,),
                ).fetchall()
        return [_to_record(row) for row in rows]

    def update_text(
        self,
        draft_id: int,
        *,
        text: str,
        status: ValidationStatus,
        issues: list[dict[str, Any]],
        repaired: bool,
    ) -> DraftRecord | None:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute(
                "UPDATE marketing_drafts SET text = ?, status = ?, issues = ?, repaired = ?, "
                "updated_at = ? WHERE id = ?",
                (
                    text,
                    status,
                    json.dumps(issues, ensure_ascii=False),
                    1 if repaired else 0,
                    _now(),
                    draft_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
        return self.get(draft_id)

    def delete(self, draft_id: int) -> bool:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("DELETE FROM marketing_drafts WHERE id = ?", (draft_id,))
            return cursor.rowcount > 0

    def clear(self) -> int:
        with closing(self._connect()) as connection, connection:
            cursor = connection.execute("DELETE FROM marketing_drafts")
            return cursor.rowcount


def _to_record(row: sqlite3.Row) -> DraftRecord:
    return DraftRecord(
        id=int(row["id"]),
        lineage_id=str(row["lineage_id"]),
        version=int(row["version"]),
        scene=str(row["scene"]),
        tone=str(row["tone"]),
        length=str(row["length"]),
        facts=json.loads(row["facts"]),
        text=str(row["text"]),
        status=row["status"],
        issues=json.loads(row["issues"]),
        repaired=bool(row["repaired"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )
