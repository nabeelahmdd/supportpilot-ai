from supportpilot_ai.core.exceptions import (
    ApplicationError,
    ErrorCode,
)


class LLMConfigurationError(ApplicationError):
    code = ErrorCode.LLM_CONFIGURATION_ERROR
    message = "AI service configuration is invalid."


class LLMTimeoutError(ApplicationError):
    code = ErrorCode.LLM_TIMEOUT
    message = "AI service timed out."


class LLMUnavailableError(ApplicationError):
    code = ErrorCode.LLM_UNAVAILABLE
    message = "AI service is temporarily unavailable."


class LLMRateLimitError(ApplicationError):
    code = ErrorCode.LLM_RATE_LIMIT
    message = "AI service is temporarily busy."


class LLMRefusalError(ApplicationError):
    code = ErrorCode.LLM_REFUSAL
    message = "The model declined this request."


class LLMInvalidRequestError(ApplicationError):
    code = ErrorCode.LLM_INVALID_REQUEST
    message = "The provider rejected the model request."
