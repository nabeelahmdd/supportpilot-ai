"""Shared settings and application errors."""

from supportpilot_ai.core.config import Settings, get_settings
from supportpilot_ai.core.exceptions import ApplicationError, ErrorCode

__all__ = ["ApplicationError", "ErrorCode", "Settings", "get_settings"]
