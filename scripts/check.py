"""一键质量检查。本地与 CI 运行的是同一份脚本，避免两边检查项不一致。

用法（在仓库根目录）：uv run --project backend python scripts/check.py
任何一步失败都会立即停止并返回非零退出码。
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"

PY = sys.executable


def npx(*args: str) -> list[str]:
    npx_path = shutil.which("npx")
    if not npx_path:
        raise SystemExit("找不到 npx，请先安装 Node.js（20 及以上）")
    return [npx_path, *args]


# (名称, 工作目录, 依次执行的命令)。顺序即执行顺序：先快后慢，前面失败后面不再运行。
STEPS: list[tuple[str, Path, list[list[str]]]] = [
    ("后端 代码规范 ruff", BACKEND, [[PY, "-m", "ruff", "check", "."]]),
    ("后端 格式 ruff format", BACKEND, [[PY, "-m", "ruff", "format", "--check", "."]]),
    ("后端 类型检查 mypy", BACKEND, [[PY, "-m", "mypy"]]),
    ("后端 测试 pytest", BACKEND, [[PY, "-m", "pytest"]]),
    ("知识问答 离线评测（Mock）", BACKEND, [[PY, "scripts/eval_knowledge.py"]]),
    ("仓库 密钥与敏感信息扫描", ROOT, [[PY, str(ROOT / "scripts" / "scan_secrets.py")]]),
    ("前端 格式 prettier", FRONTEND, [npx("prettier", "--check", ".")]),
    ("前端 代码规范 oxlint", FRONTEND, [npx("oxlint")]),
    ("前端 类型检查 tsc", FRONTEND, [npx("tsc", "-b")]),
    ("前端 测试 vitest", FRONTEND, [npx("vitest", "run")]),
    ("前端 构建 vite build", FRONTEND, [npx("vite", "build")]),
    (
        # 重新生成到临时位置，再与磁盘上的类型文件比较：后端接口一变，前端类型必须跟着更新。
        # 比较的是文件内容而不是 git 差异，这样改动提交之前也能用来检查。
        "接口契约 前端类型与 OpenAPI 保持一致",
        FRONTEND,
        [[PY, str(ROOT / "scripts" / "check_contract.py")]],
    ),
    ("冒烟 真实进程启动并走通关键接口", BACKEND, [[PY, "scripts/smoke.py"]]),
]


def main() -> int:
    if not (FRONTEND / "node_modules").is_dir():
        raise SystemExit("前端依赖尚未安装，请先在 frontend 目录执行 npm install")

    failures: list[str] = []
    for name, cwd, commands in STEPS:
        print(f"\n==> {name}", flush=True)
        returncode = 0
        for command in commands:
            returncode = subprocess.run(command, cwd=cwd, check=False).returncode
            if returncode != 0:
                break
        if returncode != 0:
            print(f"[失败] {name}")
            failures.append(name)
            break
        print(f"[通过] {name}", flush=True)

    if failures:
        print(f"\n检查未通过：{failures[0]}")
        return returncode or 1
    print(f"\n全部 {len(STEPS)} 项检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
