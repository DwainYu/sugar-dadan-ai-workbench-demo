"""冒烟测试：按文档里的启动命令拉起一个真实的后端进程，并走通关键接口。

与 pytest 的分工：pytest 在进程内用 TestClient 调用应用；这里验证的是
「后端真的能启动，并且关键流程在真实进程里可用」。
质量检查脚本的最后一步会运行它，CI 也一样。

用法（在 backend 目录）：uv run python scripts/smoke.py
固定使用 Mock 模型和临时数据库：不联网、不需要密钥，也不会碰本地数据。
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
STARTUP_TIMEOUT_SECONDS = 30.0
REQUEST_TIMEOUT_SECONDS = 10.0


class SmokeFailure(AssertionError):
    """一项检查没有通过。"""


def expect(condition: object, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def pick(payload: object, *path: str | int) -> object:
    """按路径从 JSON 响应里取值；路径不存在时报出缺的是哪个字段。整数表示列表下标。"""
    current = payload
    for key in path:
        if isinstance(current, list) and isinstance(key, int):
            if not -len(current) <= key < len(current):
                raise SmokeFailure(f"响应里下标 {key} 超出范围：{payload!r}")
            current = current[key]
        elif isinstance(current, dict) and key in current:
            current = current[key]
        else:
            shown = ".".join(str(part) for part in path)
            raise SmokeFailure(f"响应里没有字段 {shown!r}：{payload!r}")
    return current


class Api:
    """只依赖标准库的最小 HTTP 客户端：非 2xx 响应也返回状态码和响应体。"""

    def __init__(self, base_url: str) -> None:
        self._base_url = base_url

    def call(
        self, method: str, path: str, body: dict[str, object] | None = None
    ) -> tuple[int, object]:
        data = None
        headers = {"Accept": "application/json"}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self._base_url + path, data=data, method=method, headers=headers
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                return response.status, _decode(response.read())
        except urllib.error.HTTPError as error:
            return error.code, _decode(error.read())


def _decode(payload: bytes) -> object:
    return json.loads(payload) if payload else None


def check_health(api: Api) -> None:
    status, payload = api.call("GET", "/api/health")
    expect(status == 200, f"GET /api/health 返回 {status}：{payload!r}")
    expect(pick(payload, "status") == "ok", f"健康检查状态异常：{payload!r}")


def check_meta(api: Api) -> None:
    status, payload = api.call("GET", "/api/meta")
    expect(status == 200, f"GET /api/meta 返回 {status}：{payload!r}")
    expect(pick(payload, "environment") == "demo", f"环境标识应为 demo：{payload!r}")
    expect(pick(payload, "llm", "is_mock") is True, f"未配置密钥时应运行在 Mock 模式：{payload!r}")
    expect(bool(pick(payload, "disclaimer")), f"缺少数据虚构声明：{payload!r}")


def check_unknown_route(api: Api) -> None:
    status, payload = api.call("GET", "/api/not-a-real-route")
    expect(status == 404, f"未知路由应返回 404，实际 {status}")
    expect(pick(payload, "error", "code") == "not_found", f"错误响应格式不符：{payload!r}")


def check_knowledge_documents(api: Api) -> None:
    status, payload = api.call("GET", "/api/knowledge/documents")
    expect(status == 200, f"GET /api/knowledge/documents 返回 {status}：{payload!r}")
    items = pick(payload, "items")
    expect(isinstance(items, list) and len(items) >= 40, f"知识库条目过少：{payload!r}")
    first_id = pick(payload, "items", 0, "id")
    expect(isinstance(first_id, str) and first_id, f"条目缺少 id：{items!r}")
    first_source = pick(payload, "items", 0, "source")
    expect(
        isinstance(first_source, str) and first_source.startswith("模拟"),
        f"条目来源应注明模拟：{items!r}",
    )

    status, payload = api.call("GET", f"/api/knowledge/documents/{first_id}")
    expect(status == 200, f"读取条目全文返回 {status}：{payload!r}")
    expect(bool(pick(payload, "details")), f"条目全文缺少明细：{payload!r}")

    status, payload = api.call("GET", "/api/knowledge/documents?category=not-a-category")
    expect(status == 422, f"不存在的分类应返回 422，实际 {status}：{payload!r}")
    expect(pick(payload, "error", "code") == "validation_error", f"错误响应格式不符：{payload!r}")


def check_knowledge_answer(api: Api) -> None:
    def ask(question: str) -> tuple[int, object]:
        return api.call("POST", "/api/knowledge/ask", {"question": question})

    status, payload = ask("云朵芝士吐司多少钱")
    expect(status == 200, f"POST /api/knowledge/ask 返回 {status}：{payload!r}")
    expect(pick(payload, "status") == "answered", f"应当能回答：{payload!r}")
    answer = pick(payload, "answer")
    quote = pick(payload, "sources", 0, "quote")
    expect(isinstance(answer, str) and "[1]" in answer, f"回答缺少引用标记：{payload!r}")
    # 引用的摘录必须是知识原文：逐字出现在该条目的全文里
    source_id = pick(payload, "sources", 0, "document", "id")
    _, document = api.call("GET", f"/api/knowledge/documents/{source_id}")
    details = pick(document, "details")
    expect(isinstance(details, list) and quote in details, f"摘录不是条目原文：{payload!r}")
    expect(str(pick(document, "source")).startswith("模拟"), f"来源应注明模拟：{document!r}")

    status, payload = ask("榴莲披萨多少钱")
    expect(status == 200 and pick(payload, "status") == "not_found", f"应当未收录：{payload!r}")
    expect(pick(payload, "answer") == "", f"未收录时不该有回答：{payload!r}")

    status, payload = ask("   ")
    expect(status == 422, f"空白问题应返回 422，实际 {status}：{payload!r}")

    status, payload = api.call("GET", "/api/knowledge/suggestions")
    expect(status == 200, f"GET /api/knowledge/suggestions 返回 {status}：{payload!r}")
    expect(isinstance(payload, list) and len(payload) >= 3, f"推荐问题过少：{payload!r}")


def check_marketing_generation(api: Api) -> None:
    status, payload = api.call("GET", "/api/marketing/scenes")
    expect(status == 200 and isinstance(payload, list) and len(payload) == 3, f"场景：{payload!r}")

    status, payload = api.call("GET", "/api/marketing/catalog")
    expect(status == 200 and isinstance(payload, list), f"商品目录：{payload!r}")
    product = pick(payload, 0)
    request = {
        "scene": "moments",
        "product_name": pick(product, "name"),
        "price": pick(product, "price"),
    }
    status, payload = api.call("POST", "/api/marketing/generate", request)
    expect(status == 200, f"POST /api/marketing/generate 返回 {status}：{payload!r}")
    expect(pick(payload, "status") == "passed", f"文案应通过校验：{payload!r}")
    text = pick(payload, "text")
    if not isinstance(text, str) or not text.strip():
        expect(False, f"文案为空：{payload!r}")
        return
    # 文案里的价格必须来自提交的事实清单
    price = pick(product, "price")
    if not isinstance(price, str):
        expect(False, f"商品目录缺少价格：{product!r}")
        return
    expect(
        all(part.strip() in text for part in price.split("，")),
        f"文案与事实不符：{payload!r}",
    )

    status, payload = api.call("POST", "/api/marketing/generate", {"scene": "moments"})
    expect(status == 422, f"缺少商品名应返回 422，实际 {status}：{payload!r}")
    request["scene"] = "poster"
    status, payload = api.call("POST", "/api/marketing/generate", request)
    expect(status == 422, f"未知场景应返回 422，实际 {status}：{payload!r}")


def check_marketing_drafts(api: Api) -> None:
    request: dict[str, object] = {
        "scene": "moments",
        "product_name": "云朵芝士吐司",
        "price": "22 元/袋",
    }
    status, draft = api.call("POST", "/api/marketing/generate", request)
    expect(status == 200, f"生成草稿返回 {status}：{draft!r}")
    draft_id = pick(draft, "id")
    expect(pick(draft, "version") == 1, f"新草稿应为第 1 版：{draft!r}")
    lineage = pick(draft, "lineage_id")

    # 编辑成没有依据的优惠 → 重新校验为 needs_review，并落库
    status, saved = api.call("PATCH", f"/api/marketing/drafts/{draft_id}", {"text": "全场 5 折！"})
    expect(status == 200, f"保存编辑返回 {status}：{saved!r}")
    expect(pick(saved, "status") == "needs_review", f"编辑后应需核对：{saved!r}")
    status, detail = api.call("GET", f"/api/marketing/drafts/{draft_id}")
    expect(status == 200 and pick(detail, "status") == "needs_review", f"草稿未持久化：{detail!r}")

    # 重新生成 → 同一血脉的第 2 版
    status, second = api.call("POST", f"/api/marketing/drafts/{draft_id}/regenerate")
    expect(status == 200, f"重新生成返回 {status}：{second!r}")
    expect(pick(second, "version") == 2, f"重新生成应为第 2 版：{second!r}")
    expect(pick(second, "lineage_id") == lineage, f"版本应属于同一血脉：{second!r}")

    status, drafts = api.call("GET", f"/api/marketing/drafts?lineage_id={lineage}")
    expect(
        status == 200 and isinstance(drafts, list) and len(drafts) == 2,
        f"历史版本应为 2 个：{drafts!r}",
    )

    status, missing = api.call("GET", "/api/marketing/drafts/999999")
    expect(status == 404, f"不存在的草稿应返回 404，实际 {status}：{missing!r}")

    status, _ = api.call("DELETE", "/api/marketing/drafts")
    expect(status == 204, f"清空草稿返回 {status}")
    status, drafts = api.call("GET", "/api/marketing/drafts")
    expect(status == 200 and drafts == [], f"清空后应为空：{drafts!r}")


CHECKS: list[tuple[str, Callable[[Api], None]]] = [
    ("健康检查", check_health),
    ("运行信息：演示环境、Mock 模式、数据虚构声明", check_meta),
    ("未知路由返回统一的错误格式", check_unknown_route),
    ("知识库：列表、全文与非法分类的报错", check_knowledge_documents),
    ("知识问答：回答带原文引用、未收录、空白问题报错", check_knowledge_answer),
    ("文案生成：三种场景、商品目录、生成并校验、非法输入报错", check_marketing_generation),
    ("草稿：编辑重新校验、版本、持久化、清空", check_marketing_drafts),
]


def _reserve_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


def _wait_until_ready(base_url: str, process: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SmokeFailure(f"后端进程启动后即退出（退出码 {process.returncode}）")
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=2) as response:
                if response.status == 200:
                    return
        except OSError as error:  # 连接被拒绝、超时都属于这一类
            last_error = error
        time.sleep(0.2)
    raise SmokeFailure(f"后端在 {STARTUP_TIMEOUT_SECONDS:.0f} 秒内没有就绪（{last_error}）")


def _stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def _server_environment(database_path: Path) -> dict[str, str]:
    # 显式覆盖为 Mock：即使开发者本地 .env 配了真实模型，冒烟也不会联网、不产生费用。
    return {
        **os.environ,
        "LLM_PROVIDER": "mock",
        "LLM_MOCK_FAULT": "none",
        "DATABASE_PATH": str(database_path),
    }


def run(workspace: Path) -> None:
    """在临时数据库上完成全部检查；失败时抛出 SmokeFailure。"""
    port = _reserve_port()
    base_url = f"http://{HOST}:{port}"
    api = Api(base_url)
    log_path = workspace / "server.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:create_app",
                "--factory",
                "--host",
                HOST,
                "--port",
                str(port),
            ],
            cwd=BACKEND,
            env=_server_environment(workspace / "smoke.db"),
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_until_ready(base_url, process)
            for name, check in CHECKS:
                check(api)
                print(f"[通过] 冒烟 {name}")
        finally:
            _stop(process)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="workbench-smoke-") as tmp:
        workspace = Path(tmp)
        try:
            run(workspace)
        except SmokeFailure as failure:
            print(f"[失败] 冒烟 {failure}")
            print("--- 后端日志（最后 40 行）---")
            log = (workspace / "server.log").read_text(encoding="utf-8", errors="replace")
            print("\n".join(log.splitlines()[-40:]))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
