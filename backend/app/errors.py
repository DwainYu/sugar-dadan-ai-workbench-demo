"""领域错误与统一的 HTTP 错误结构。

所有非 2xx 响应都是 {"error": {"code", "message", "details"}}，
其中 message 面向使用者、可以直接展示；内部细节只写日志。
"""

import logging
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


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
    field = ".".join(str(part) for part in error.get("loc", ()) if part != "body")
    template = _VALIDATION_MESSAGES.get(error.get("type", ""))
    message = (
        template.format(**error.get("ctx", {})) if template else error.get("msg", "取值不合法")
    )
    return {"field": field, "message": message}


# Starlette 要求处理器的第二个参数类型是 Exception，这里按注册的类型收窄。
async def _handle_api_error(_: Request, exc: Exception) -> JSONResponse:
    return cast(ApiError, exc).to_response()


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    details = [
        _describe_validation_error(error) for error in cast(RequestValidationError, exc).errors()
    ]
    return ApiError("提交的内容有误，请检查后重试", details=details).to_response()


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


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(Exception, _handle_unexpected)
