from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError as PydanticValidationError
import structlog

from app.core.errors.exceptions import AppError, OAuthError, RateLimitedError

log = structlog.get_logger()


def _is_oauth_route(request: Request) -> bool:
    return request.url.path.startswith("/connect/")


def _problem(request: Request, exc: AppError) -> JSONResponse:
    body = {
        "type": f"urn:auth-server:error:{exc.code}",
        "title": exc.code.replace("_", " ").title(),
        "status": exc.status_code,
        "detail": exc.message,
        "instance": str(request.url.path),
    }
    rid = request.headers.get("x-request-id")
    if rid:
        body["request_id"] = rid
    headers: dict[str, str] = {}
    if isinstance(exc, RateLimitedError):
        headers["Retry-After"] = str(exc.retry_after)
    return JSONResponse(
        body,
        status_code=exc.status_code,
        media_type="application/problem+json",
        headers=headers,
    )


def _oauth_body(exc: AppError) -> JSONResponse:
    body: dict[str, str] = {"error": exc.code}
    if exc.message:
        body["error_description"] = exc.message
    return JSONResponse(body, status_code=exc.status_code)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        log.warning("app_error", code=exc.code, status=exc.status_code, detail=exc.message)
        if isinstance(exc, OAuthError) or _is_oauth_route(request):
            return _oauth_body(exc)
        return _problem(request, exc)

    @app.exception_handler(PydanticValidationError)
    async def pydantic_handler(request: Request, exc: PydanticValidationError) -> JSONResponse:
        log.warning("validation_error", errors=exc.errors())
        if _is_oauth_route(request):
            return JSONResponse(
                {"error": "invalid_request", "error_description": str(exc)},
                status_code=400,
            )
        return JSONResponse(
            {
                "type": "urn:auth-server:error:validation",
                "title": "Validation Error",
                "status": 422,
                "detail": exc.errors(),
                "instance": str(request.url.path),
            },
            status_code=422,
            media_type="application/problem+json",
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error")
        return JSONResponse({"error": "server_error"}, status_code=500)
