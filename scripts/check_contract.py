"""检查前端类型文件是否与 OpenAPI 契约一致。

把 contracts/openapi.json 重新生成到临时文件，再与 src/shared/api/schema.d.ts 逐字节比较。
在 frontend 目录下运行（scripts/check.py 负责切换目录）。

不一致时退出码为 1，并提示重新生成的命令。
"""

import subprocess
import sys
import tempfile
from pathlib import Path

FRONTEND = Path.cwd()
CONTRACT = FRONTEND.parent / "contracts" / "openapi.json"
TARGET = FRONTEND / "src" / "shared" / "api" / "schema.d.ts"
NPX = "npx.cmd" if sys.platform == "win32" else "npx"


def main() -> int:
    if not TARGET.is_file():
        print(f"找不到 {TARGET}，请按 README 重新生成前端类型")
        return 1
    with tempfile.TemporaryDirectory() as folder:
        generated = Path(folder) / "schema.d.ts"
        subprocess.run(
            [NPX, "openapi-typescript", str(CONTRACT), "-o", str(generated)],
            cwd=FRONTEND,
            check=True,
        )
        if generated.read_bytes() == TARGET.read_bytes():
            print("前端类型与 OpenAPI 契约一致")
            return 0
    print("前端类型与 OpenAPI 契约不一致。请在 frontend 目录执行：")
    print("  npx openapi-typescript ../contracts/openapi.json -o src/shared/api/schema.d.ts")
    return 1


if __name__ == "__main__":
    sys.exit(main())
