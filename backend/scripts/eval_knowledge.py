"""知识问答的离线评测：一组标准问题，检查回答状态与引用是否站得住。

只跑 Mock，不联网、不需要密钥。用途：
- 改动检索、提示词或校验器后，快速看有没有把本来能答的问题弄坏；
- 面试演示时用数据说明"带引用的回答"不是嘴上说说。

用法（在 backend 目录）：uv run python scripts/eval_knowledge.py
全部用例通过退出码为 0，否则为 1（可直接用作质量门禁的一步）。
"""

import sys
from dataclasses import dataclass

from app.config import DEFAULT_KNOWLEDGE_DIR, Settings
from app.knowledge.answerer import answer_question
from app.knowledge.base import KnowledgeBase
from app.knowledge.guard import source_text
from app.llm.base import LLMClient
from app.llm.factory import create_llm_client


# 期望状态：answered（有依据的回答）或 not_found（知识库未收录）。
# source 是期望的来源文档 id；answered 用例会检查它出现在引用里，且摘录是原文子串。
@dataclass(frozen=True)
class Case:
    question: str
    expect: str
    source: str | None = None


CASES: tuple[Case, ...] = (
    Case("云朵芝士吐司多少钱", "answered", "product-yunduo-cheese-toast"),
    Case("葡式蛋挞的保质期是多久", "answered", "product-egg-tart"),
    Case("冷藏展示柜温度应该保持在多少", "answered", "safety-fridge-temperature"),
    Case("接触食品前要不要洗手", "answered", "safety-hand-hygiene"),
    Case("海盐泡芙卖多少钱", "answered", "product-sea-salt-puff"),
    Case("榴莲披萨多少钱", "not_found"),
    Case("店里的 WiFi 密码是多少", "not_found"),
)


def run_case(case: Case, knowledge: KnowledgeBase, llm: LLMClient) -> str:
    """返回空串表示通过，否则是失败原因。"""
    result = answer_question(case.question, knowledge, llm)
    if result.status != case.expect:
        return f"状态应为 {case.expect}，实际 {result.status}"
    if result.status != "answered":
        return ""

    if "[1]" not in result.answer:
        return "回答缺少引用标记 [1]"
    if case.source is not None:
        ids = [source.document.id for source in result.sources]
        if case.source not in ids:
            return f"来源里没有期望的条目 {case.source}（实际 {ids}）"
        picked = next(source for source in result.sources if source.document.id == case.source)
        if picked.quote not in source_text(picked.document):
            return "引用摘录不是条目的原文"
    return ""


def main() -> int:
    knowledge = KnowledgeBase.load(DEFAULT_KNOWLEDGE_DIR)
    # 固定 Mock：评测不受本机 .env 影响，也不产生任何费用。
    llm = create_llm_client(Settings(_env_file=None, llm_provider="mock"))

    failures = 0
    for case in CASES:
        reason = run_case(case, knowledge, llm)
        if reason:
            failures += 1
            print(f"[失败] {case.question} —— {reason}")
        else:
            print(f"[通过] {case.question}")

    total = len(CASES)
    print(f"\n知识问答评测：{total - failures}/{total} 通过")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
