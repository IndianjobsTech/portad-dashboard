from fastapi import Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from portad_backend.database import (
    DatabaseConfigurationError,
    DatabaseUnavailableError,
)
from portad_backend.health import ReadinessError


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def _error_response(
    request: Request,
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = _request_id(request)

    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
            }
        },
        headers={
            **(headers or {}),
            "X-Request-ID": request_id,
        },
    )


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    error_codes = {
        400: ("BAD_REQUEST", "Bad request"),
        401: ("UNAUTHORIZED", "Authentication required"),
        403: ("FORBIDDEN", "Access denied"),
        404: ("NOT_FOUND", "Resource not found"),
        405: ("METHOD_NOT_ALLOWED", "Method not allowed"),
        409: ("CONFLICT", "Request conflicts with current state"),
        413: ("PAYLOAD_TOO_LARGE", "Package is too large"),
        429: ("RATE_LIMITED", "Too many requests"),
        503: ("SERVICE_UNAVAILABLE", "Service temporarily unavailable"),
    }

    code, message = error_codes.get(
        exc.status_code,
        ("HTTP_ERROR", "Request could not be completed"),
    )
    if isinstance(exc.detail, str) and exc.detail:
        message = exc.detail

    return _error_response(
        request,
        exc.status_code,
        code,
        message,
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return _error_response(
        request,
        422,
        "VALIDATION_ERROR",
        "Request validation failed",
    )


async def database_configuration_exception_handler(
    request: Request,
    exc: DatabaseConfigurationError,
) -> JSONResponse:
    return _error_response(
        request,
        503,
        "DATABASE_NOT_CONFIGURED",
        "Database is not configured",
    )


async def database_unavailable_exception_handler(
    request: Request,
    exc: DatabaseUnavailableError,
) -> JSONResponse:
    return _error_response(
        request,
        503,
        "DATABASE_UNAVAILABLE",
        "Database temporarily unavailable",
    )


async def readiness_exception_handler(
    request: Request,
    exc: ReadinessError,
) -> JSONResponse:
    return _error_response(
        request,
        503,
        exc.code,
        exc.message,
    )


async def database_exception_handler(
    request: Request,
    exc: SQLAlchemyError,
) -> JSONResponse:
    return _error_response(
        request,
        503,
        "DATABASE_UNAVAILABLE",
        "Database temporarily unavailable",
    )


async def unexpected_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    return _error_response(
        request,
        500,
        "INTERNAL_SERVER_ERROR",
        "An unexpected server error occurred",
    )


def register_exception_handlers(app) -> None:
    app.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,
    )
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
    app.add_exception_handler(
        DatabaseConfigurationError,
        database_configuration_exception_handler,
    )
    app.add_exception_handler(
        DatabaseUnavailableError,
        database_unavailable_exception_handler,
    )
    app.add_exception_handler(
        SQLAlchemyError,
        database_exception_handler,
    )
    app.add_exception_handler(
        ReadinessError,
        readiness_exception_handler,
    )
    app.add_exception_handler(
        Exception,
        unexpected_exception_handler,
    )
