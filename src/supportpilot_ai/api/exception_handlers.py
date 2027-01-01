from fastapi import Request, status
from fastapi.responses import JSONResponse

from supportpilot_ai.core.exceptions import (
    ApplicationError,
    ErrorCode,
)

HTTP_STATUS_MAP = {
    ErrorCode.INTERNAL_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
    ErrorCode.LLM_CONFIGURATION_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
    ErrorCode.LLM_REFUSAL: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ErrorCode.LLM_INVALID_REQUEST: status.HTTP_502_BAD_GATEWAY,
    ErrorCode.LLM_TIMEOUT: status.HTTP_504_GATEWAY_TIMEOUT,
    ErrorCode.LLM_UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorCode.LLM_RATE_LIMIT: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorCode.CLASSIFICATION_CAPACITY: status.HTTP_503_SERVICE_UNAVAILABLE,
    ErrorCode.STREAM_CAPACITY: status.HTTP_503_SERVICE_UNAVAILABLE,
}


async def application_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    if not isinstance(exc, ApplicationError):
        raise exc

    return JSONResponse(
        status_code=HTTP_STATUS_MAP.get(exc.code, 500),
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": request.state.request_id,
            }
        },
    )
