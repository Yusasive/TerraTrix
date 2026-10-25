"""RFC 9457 Problem Details for every error response (TRD §20.4)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings

PROBLEM_JSON = "application/problem+json"

log = structlog.get_logger(__name__)


class ErrorCode(StrEnum):
    MALFORMED_REQUEST = "malformed_request"
    INVALID_API_KEY = "invalid_api_key"
    UNAUTHENTICATED = "unauthenticated"
    INVALID_CREDENTIALS = "invalid_credentials"
    EMAIL_NOT_VERIFIED = "email_not_verified"
    INVALID_TOKEN = "invalid_token"  # noqa: S105 - an error code, not a secret
    WEAK_PASSWORD = "weak_password"  # noqa: S105 - an error code, not a secret
    INSUFFICIENT_SCOPE = "insufficient_scope"
    FORBIDDEN = "forbidden"
    DPA_REQUIRED = "dpa_required"
    SEASON_NOT_AVAILABLE = "season_not_available"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    VALIDATION_ERROR = "validation_error"
    LOCATION_OUT_OF_COVERAGE = "location_out_of_coverage"
    UNSUPPORTED_CROP = "unsupported_crop"
    PII_DETECTED = "pii_detected"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXCEEDED = "quota_exceeded"
    GONE = "gone"
    INTERNAL_ERROR = "internal_error"
    SERVICE_UNAVAILABLE = "service_unavailable"


_STATUS_FOR: dict[ErrorCode, int] = {
    ErrorCode.MALFORMED_REQUEST: 400,
    ErrorCode.INVALID_API_KEY: 401,
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.EMAIL_NOT_VERIFIED: 403,
    ErrorCode.INVALID_TOKEN: 400,
    ErrorCode.WEAK_PASSWORD: 422,
    ErrorCode.INSUFFICIENT_SCOPE: 403,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.DPA_REQUIRED: 403,
    ErrorCode.SEASON_NOT_AVAILABLE: 422,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.IDEMPOTENCY_CONFLICT: 409,
    ErrorCode.GONE: 410,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.LOCATION_OUT_OF_COVERAGE: 422,
    ErrorCode.UNSUPPORTED_CROP: 422,
    ErrorCode.PII_DETECTED: 422,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.QUOTA_EXCEEDED: 429,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
}

_HTTP_STATUS_CODE: dict[int, ErrorCode] = {
    400: ErrorCode.MALFORMED_REQUEST,
    401: ErrorCode.INVALID_API_KEY,
    403: ErrorCode.INSUFFICIENT_SCOPE,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
}


class ProblemError(Exception):
    """Raise anywhere in a request to return a Problem Details response."""

    def __init__(
        self,
        code: ErrorCode,
        detail: str,
        *,
        title: str | None = None,
        errors: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.status = _STATUS_FOR[code]
        self.title = title or code.value.replace("_", " ").capitalize()
        self.detail = detail
        self.errors = errors
        self.headers = headers or {}


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


def problem_response(
    request: Request,
    *,
    code: ErrorCode,
    status: int,
    title: str,
    detail: str,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"{get_settings().docs_base_url}/errors/{code.value.replace('_', '-')}",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "error_code": code.value,
        "request_id": _request_id(request),
    }
    if errors:
        body["errors"] = errors
    return JSONResponse(body, status_code=status, headers=headers, media_type=PROBLEM_JSON)


def _validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    # Deliberately omit Pydantic's "input": it can contain coordinates or
    # identifiers, and error bodies end up in client logs and support tickets.
    out = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")]
        out.append(
            {"field": ".".join(loc) or None, "message": err.get("msg"), "type": err.get("type")}
        )
    return out


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def _problem(request: Request, exc: ProblemError) -> JSONResponse:
        return problem_response(
            request,
            code=exc.code,
            status=exc.status,
            title=exc.title,
            detail=exc.detail,
            errors=exc.errors,
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        if any(e.get("type") == "json_invalid" for e in exc.errors()):
            return problem_response(
                request,
                code=ErrorCode.MALFORMED_REQUEST,
                status=400,
                title="Malformed request",
                detail="The request body is not valid JSON.",
            )
        return problem_response(
            request,
            code=ErrorCode.VALIDATION_ERROR,
            status=422,
            title="Validation error",
            detail="One or more fields are invalid.",
            errors=_validation_errors(exc),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_STATUS_CODE.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
        return problem_response(
            request,
            code=code,
            status=exc.status_code,
            title=code.value.replace("_", " ").capitalize(),
            detail=str(exc.detail),
            headers=dict(exc.headers or {}),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=request.url.path)
        return problem_response(
            request,
            code=ErrorCode.INTERNAL_ERROR,
            status=500,
            title="Internal error",
            detail="An unexpected error occurred. Quote the request_id when contacting support.",
        )
