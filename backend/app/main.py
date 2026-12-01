"""应用装配：配置、中间件、错误处理、路由。

通过 `uvicorn app.main:create_app --factory` 启动，导入本模块不会产生任何副作用。
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import __version__
from .api import knowledge, marketing, meta
from .config import API_TITLE, Settings
from .errors import register_exception_handlers
from .knowledge.base import KnowledgeBase
from .knowledge.errors import KnowledgeBaseError
from .llm.errors import LLMConfigError
from .llm.factory import create_llm_client
from .marketing.repository import DraftRepository

SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
)


class SecurityHeadersMiddleware:
    """给所有响应加上基础安全头。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *SECURITY_HEADERS]
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield

    app = FastAPI(
        title=API_TITLE,
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.state.settings = settings
    # 在装配阶段构建模型客户端：配置不完整时应用根本起不来，而不是演示到一半才报错。
    app.state.llm = create_llm_client(settings)
    # 知识库同样在装配阶段校验并载入内存：文件有问题就不启动，并指出是哪一条。
    # 统一成配置类错误，调用方（启动命令、测试）只需要认识一种启动失败。
    try:
        app.state.knowledge = KnowledgeBase.load(settings.knowledge_dir)
    except KnowledgeBaseError as error:
        # 与模型配置共用一种启动失败类型，但消息要讲清楚是知识库的问题，
        # 免得排查时误以为密钥或模型名配错了。
        raise LLMConfigError(f"知识库加载失败：{error}") from error
    # 草稿仓库：启动时建表（目录不存在会自动创建）。数据库文件在 var/ 下，已在 .gitignore 中忽略。
    app.state.drafts = DraftRepository(settings.database_path)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    register_exception_handlers(app)
    app.include_router(meta.router, prefix="/api")
    app.include_router(knowledge.router, prefix="/api")
    app.include_router(marketing.router, prefix="/api")
    return app
