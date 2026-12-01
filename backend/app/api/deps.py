"""FastAPI 依赖：把模型客户端交给需要它的路由。

测试通过 app.dependency_overrides[get_llm_client] 换成脚本化的假模型，
业务代码本身不需要知道模型是怎么来的。
"""

from typing import Annotated, cast

from fastapi import Depends, Request

from app.llm.base import LLMClient


def get_llm_client(request: Request) -> LLMClient:
    return cast(LLMClient, request.app.state.llm)


LLMDependency = Annotated[LLMClient, Depends(get_llm_client)]
