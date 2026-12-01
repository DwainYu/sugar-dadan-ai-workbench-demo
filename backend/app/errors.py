"""领域错误与统一的 HTTP 错误结构。

所有非 2xx 响应都是 {"error": {"code", "message", "details"}}，
其中 message 面向使用者、可以直接展示；内部细节只写日志。
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.llm.errors import LLMBadOutputError, LLMProviderError, LLMTimeoutError

logger = logging.getLogger("app.errors")

ExceptionHandler = Callable[[Request, Exception], Awaitable[JSONResponse]]


class ApiError(Exception):
    """可以直接映射为 HTTP 响应的领域错误。"""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []

    def to_response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status_code,
            content={
                "error": {"code": self.code, "message": self.message, "details": self.details}
            },
        )


class NotFoundError(ApiError):
    status_code = 404
    code = "not_found"


class InvalidInputError(ApiError):
    """请求本身不合法：字段校验失败，或引用了不存在的东西（例如知识库分类）。"""

    status_code = 422
    code = "validation_error"


_VALIDATION_MESSAGES: dict[str, str] = {
    "missing": "此项为必填",
    "string_too_short": "至少需要 {min_length} 个字符",
    "string_too_long": "最多 {max_length} 个字符",
    "enum": "取值不合法",
    "string_type": "格式不正确",
}
_HTTP_CODES = {404: "not_found", 405: "method_not_allowed", 415: "unsupported_media_type"}


def _describe_validation_error(error: dict[str, Any]) -> dict[str, str]:
    """把校验器的英文提示翻译成使用者能看懂的一句话，并指出是哪个字段。"""
    # FastAPI 把查询参数记在 "query" 下面；列表字段会附带数字下标（如 highlights.0），
    # 前端只需要字段名本身，所以把这两类都去掉。
    location = [
        part
        for part in error.get("loc", ())
        if part not in ("body", "query") and not isinstance(part, int)
    ]
    field = ".".join(str(part) for part in location)
    template = _VALIDATION_MESSAGES.get(error.get("type", ""))
    if template:
        return {"field": field, "message": template.format(**error.get("ctx", {}))}
    # 自定义校验器写的说明（“Value error, 请输入问题”）：去掉 pydantic 加的英文前缀
    message = str(error.get("msg", "取值不合法")).removeprefix("Value error, ")
    return {"field": field, "message": message}


# Starlette 要求处理器的第二个参数类型是 Exception，这里按注册的类型收窄。
async def _handle_api_error(_: Request, exc: Exception) -> JSONResponse:
    return cast(ApiError, exc).to_response()


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    details = [
        _describe_validation_error(error) for error in cast(RequestValidationError, exc).errors()
    ]
    return InvalidInputError("提交的内容有误，请检查后重试", details=details).to_response()


async def _handle_http_error(_: Request, exc: Exception) -> JSONResponse:
    error = cast(StarletteHTTPException, exc)
    code = _HTTP_CODES.get(error.status_code, "http_error")
    return JSONResponse(
        status_code=error.status_code,
        content={"error": {"code": code, "message": error.detail or "请求无法处理", "details": []}},
    )


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    # 细节只进日志，不返回给调用方
    logger.exception("unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return ApiError("服务出现未预期的错误，请稍后重试").to_response()


def _llm_error_handler(status_code: int, code: str, message: str) -> ExceptionHandler:
    """模型调用失败：给使用者一句能看懂的话和明确的下一步，技术细节只进日志。"""

    async def handler(_: Request, exc: Exception) -> JSONResponse:
        logger.warning("模型调用失败：%s", exc)
        return JSONResponse(
            status_code=status_code,
            content={"error": {"code": code, "message": message, "details": []}},
        )

    return handler


_LLM_ERROR_HANDLERS: tuple[tuple[type[Exception], ExceptionHandler], ...] = (
    (LLMTimeoutError, _llm_error_handler(504, "llm_timeout", "模型服务响应超时，请稍后重试")),
    (
        LLMProviderError,
        _llm_error_handler(502, "llm_provider_error", "模型服务返回异常，请稍后重试"),
    ),
    (
        LLMBadOutputError,
        _llm_error_handler(502, "llm_bad_output", "模型返回的内容无法解析，请重试一次"),
    ),
)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    for error_type, handler in _LLM_ERROR_HANDLERS:
        app.add_exception_handler(error_type, handler)
    app.add_exception_handler(Exception, _handle_unexpected)
