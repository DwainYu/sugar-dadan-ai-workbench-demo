"""模型调用的统一接口。业务代码只依赖这里，不依赖任何具体服务商。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, Protocol

TaskKind = Literal["knowledge_answer", "marketing_copy"]


@dataclass(frozen=True)
class LLMRequest:
    """一次模型调用。

    真实模型只看 system 与 user 两段提示词。context 是同一份信息的结构化形式，
    只有 Mock 用它来生成结果，这样 Mock 的输出能和真实模型遵守同一份 JSON 约定。
    """

    system: str
    user: str
    task: TaskKind
    context: Mapping[str, object] = field(default_factory=dict)


class LLMClient(Protocol):
    """所有模型实现（Mock、OpenAI 兼容、Anthropic）满足的同一接口。"""

    provider: str
    model: str

    @property
    def is_mock(self) -> bool:
        """是否为 Mock 模型。界面据此显示模式标识，并提醒这不是真实模型的能力。"""
        ...

    def complete(self, request: LLMRequest) -> str:
        """返回模型的原始文本输出（约定为一段 JSON），失败时抛出 LLMError 的子类。"""
        ...
