"""高置信度的密钥 / 凭证扫描。作为质量门禁的一步，防止明文密钥被提交。

只匹配"几乎不可能是正常文本"的令牌形态，避免误报；匹配到就以非零退出。
用法（在仓库根目录）：python scripts/scan_secrets.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "var",
    "__pycache__",
    ".venv",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".lock", ".db"}
TEXT_SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".md",
    ".css",
    ".html",
    ".yml",
    ".yaml",
    ".toml",
    ".sh",
    ".example",
    "",
}

# (名称, 模式)。只列高置信度的凭证形态。
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI/Anthropic 风格密钥", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub Token", re.compile(r"\bghp_[A-Za-z0-9]{30,}\b")),
    ("Slack Token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("私钥块", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
)


def iter_files() -> "list[Path]":
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        # 本地 .env 不进入扫描（已被 .gitignore 忽略），但 .env.example 要扫
        if path.name.startswith(".env") and path.name != ".env.example":
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        files.append(path)
    return files


def main() -> int:
    findings: list[str] = []
    for path in iter_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for name, pattern in PATTERNS:
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                rel = path.relative_to(ROOT).as_posix()
                findings.append(f"{rel}:{line} 疑似{name}：{match.group()[:8]}…")

    if findings:
        print("[失败] 发现疑似密钥 / 凭证：")
        for finding in findings:
            print(f"  - {finding}")
        return 1
    print("[通过] 未发现明文密钥 / 凭证")
    return 0


if __name__ == "__main__":
    sys.exit(main())
