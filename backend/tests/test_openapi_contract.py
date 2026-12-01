"""契约：仓库内的 openapi.json 必须与应用当前导出的一致。

修改接口后请重新导出：uv run python scripts/export_openapi.py
"""

from pathlib import Path

from scripts.export_openapi import build_openapi_document, render_openapi

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"


def test_committed_contract_matches_the_app() -> None:
    assert CONTRACT.exists(), "contracts/openapi.json 不存在，请先运行导出脚本"

    assert CONTRACT.read_text(encoding="utf-8") == render_openapi(build_openapi_document())
