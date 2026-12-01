"""Mock 的文案生成：把事实清单按场景的格式排列成文案。

Mock 不会写作。它的"文案"是把店员填写的事实原样拼起来，所以一定通得过校验——
这正好说明链路是通的：同一份 context → JSON → 解析 → 校验。
真实模型的语言能力要接入真实推理 API 才能体现。

`hallucinate` 为真时（且不是修正请求），Mock 会在文案后面加一句清单里没有的优惠，
用来演示"编造 → 被校验发现 → 修正一次"的流程。
"""

MADE_UP_OFFER = "今日特价 9.9 元，仅限今天！"


def marketing_copy(context: dict[str, object], *, hallucinate: bool) -> dict[str, object]:
    facts = _facts(context)
    repairing = context.get("repairing") is True
    copy = _compose(str(context.get("scene", "moments")), facts)
    if hallucinate and not repairing:
        copy = f"{copy}\n{MADE_UP_OFFER}"
    return {"copy": copy}


def _facts(context: dict[str, object]) -> dict[str, object]:
    value = context.get("facts", {})
    return dict(value) if isinstance(value, dict) else {}


def _text(facts: dict[str, object], key: str) -> str:
    value = facts.get(key, "")
    return value if isinstance(value, str) else ""


def _plain(line: str) -> str:
    """去掉明细行的"标签："前缀，让文案读起来自然。"""
    label, separator, rest = line.partition("：")
    return rest if separator and len(label) <= 6 else line


def _highlights(facts: dict[str, object]) -> list[str]:
    value = facts.get("highlights", [])
    return (
        [item for item in value if isinstance(item, str) and item]
        if isinstance(value, list)
        else []
    )


def _compose(scene: str, facts: dict[str, object]) -> str:
    name = _text(facts, "product_name")
    highlights = _highlights(facts)
    price, offer, period, note = (_text(facts, key) for key in ("price", "offer", "period", "note"))

    about = (
        f"{name}，{'，'.join(_plain(item) for item in highlights)}。" if highlights else f"{name}。"
    )
    if scene == "video":
        return "\n".join(
            line
            for line in (
                f"画面：{name}刚出炉的特写。",
                f"口播：{about}{f'价格 {price}。' if price else ''}",
                f"字幕：{price}" if price else f"字幕：{name}",
                f"口播：{offer}，{period}。"
                if offer and period
                else (f"口播：{offer}。" if offer else ""),
                f"字幕：{offer}" if offer else "",
                f"字幕：{note}" if note else "",
            )
            if line
        )
    if scene == "group":
        return "\n".join(
            line
            for line in (
                "各位邻居早上好！",
                f"今天推荐 {about}",
                f"{price}。" if price else "",
                f"{offer}，{period}。" if offer else "",
                f"{note}。" if note else "",
                "到店记得跟店员说一声",
            )
            if line
        )
    return "\n".join(
        line
        for line in (
            f"{about}{price + '。' if price else ''}",
            f"{offer}，{period}。" if offer else "",
            f"{note}。" if note else "",
            "#糖大丹 #今日现烤",
        )
        if line
    )
