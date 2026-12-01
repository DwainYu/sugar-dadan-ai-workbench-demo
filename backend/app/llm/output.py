"""模型输出解析：把一段文本解析成 JSON 对象。

只做最常见的宽容处理（去掉代码块围栏、忽略 JSON 前后的说明文字），不修补 JSON 本身：
模型输出格式不对时，应该让上层明确知道并处理，而不是悄悄猜出一个结果。
"""

import json
import re

from app.llm.errors import LLMBadOutputError

_CODE_FENCE = re.compile(r"^```[a-zA-Z]*[ \t]*\r?\n(?P<body>.*?)\r?\n```[ \t]*$", re.DOTALL)


def parse_json_object(text: str) -> dict[str, object]:
    stripped = text.strip()
    fenced = _CODE_FENCE.match(stripped)
    candidate = fenced.group("body") if fenced else stripped

    value = _load(candidate)
    if value is None and not candidate.lstrip().startswith("{"):
        # 模型在 JSON 前后加了说明文字：取最外层的大括号之间的部分再试一次
        start, end = candidate.find("{"), candidate.rfind("}")
        if 0 <= start < end:
            value = _load(candidate[start : end + 1])

    if not isinstance(value, dict):
        raise LLMBadOutputError("模型输出不是 JSON 对象")
    return value


def _load(candidate: str) -> object | None:
    try:
        value: object = json.loads(candidate)
    except json.JSONDecodeError:
        return None
    return value
