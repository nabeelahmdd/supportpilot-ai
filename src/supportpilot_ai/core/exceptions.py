from enum import StrEnum


class ErrorCode(StrEnum):
    INTERNAL_ERROR = "internal_error"
    LLM_CONFIGURATION_ERROR = "llm_configuration_error"
    LLM_REFUSAL = "llm_refusal"
    LLM_INVALID_REQUEST = "llm_invalid_request"
    LLM_TIMEOUT = "llm_timeout"
    LLM_UNAVAILABLE = "llm_unavailable"
    LLM_RATE_LIMIT = "llm_rate_limit"
    CLASSIFICATION_CAPACITY = "classification_capacity"
    STREAM_CAPACITY = "stream_capacity"


class ApplicationError(Exception):
    code = ErrorCode.INTERNAL_ERROR
    message = "An unexpected error occurred."

    def __init__(self) -> None:
        super().__init__(self.message)
