from enum import Enum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.status import (
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
    HTTP_500_INTERNAL_SERVER_ERROR,
)


class IngestionErrorCode(str, Enum):
    NOT_FOUND = "not_found"
    AUTH = "auth"
    RATE_LIMITED = "rate_limited"
    INVALID_URL = "invalid_url"
    UNKNOWN = "unknown"
    START_FAILED = "start_failed"
    TIMEOUT = "timeout"
    INTERRUPTED = "interrupted"
    LEGACY = "legacy"


class AnalysisErrorCode(str, Enum):
    MALFORMED_OUTPUT = "malformed_output"
    TIMEOUT = "timeout"
    CLI_ERROR = "cli_error"
    SUMMARY_FAILED = "summary_failed"
    WORKTREE_FAILED = "worktree_failed"
    START_FAILED = "start_failed"
    INTERRUPTED = "interrupted"
    UNKNOWN = "unknown"
    LEGACY = "legacy"


NON_RETRYABLE_INGESTION_CODES = [
    IngestionErrorCode.NOT_FOUND.value,
    IngestionErrorCode.AUTH.value,
    IngestionErrorCode.RATE_LIMITED.value,
    IngestionErrorCode.INVALID_URL.value,
]


class ApplicationError(Exception):
    """An activity failure with a stable error code and retry hint."""

    def __init__(self, message: str, type: str = "unknown", non_retryable: bool = False):
        self.message = message
        self.type = type
        self.non_retryable = non_retryable
        super().__init__(message)


class ReviewPilotException(Exception):
    def __init__(self, message: str, status_code: int = HTTP_500_INTERNAL_SERVER_ERROR):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


class ValidationError(ReviewPilotException):
    def __init__(self, message: str):
        super().__init__(message, HTTP_400_BAD_REQUEST)


class NotFoundError(ReviewPilotException):
    def __init__(self, message: str):
        super().__init__(message, HTTP_404_NOT_FOUND)


class ServiceUnavailableError(ReviewPilotException):
    def __init__(self, message: str):
        super().__init__(message, 503)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ReviewPilotException)
    async def review_pilot_exception_handler(
        request: Request[Any], exc: ReviewPilotException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"status": exc.status_code, "message": exc.message},
        )

    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request[Any], exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "Internal server error",
            },
        )
