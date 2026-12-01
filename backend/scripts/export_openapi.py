"""导出 OpenAPI 契约到 contracts/openapi.json。

它是前后端协作的唯一依据：前端类型由它生成，测试会检查它与应用是否一致。
用法（在 backend 目录下）：uv run python scripts/export_openapi.py
"""

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from app.config import Settings
from app.main import create_app

CONTRACT_PATH = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"


def build_openapi_document() -> dict[str, Any]:
    # 契约只描述接口形状，不读取 .env，避免本机配置影响导出结果
    app: FastAPI = create_app(Settings(_env_file=None))
    document = app.openapi()
    assert document is not None
    return document


def render_openapi(document: dict[str, Any]) -> str:
    # 键排序保证同样的接口总是产出同样的文本，便于审阅差异
    return json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_PATH.write_text(
        render_openapi(build_openapi_document()), encoding="utf-8", newline="\n"
    )
    print(f"已导出 {CONTRACT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
