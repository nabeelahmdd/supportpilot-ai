from langchain_core.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)
from langchain_core.runnables import Runnable

TRANSIENT_ERRORS = (
    ModelAPIError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)


def with_retry[Input, Output](
    model: Runnable[Input, Output],
) -> Runnable[Input, Output]:
    """One retry for transient model failures, inside the execution deadline."""
    return model.with_retry(
        retry_if_exception_type=TRANSIENT_ERRORS,
        stop_after_attempt=2,
        wait_exponential_jitter=True,
        exponential_jitter_params={"initial": 0.25, "max": 2.0, "jitter": 0.5},
    )
