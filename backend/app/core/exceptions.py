"""Custom exceptions for backend API and LLM orchestration."""
from __future__ import annotations


class AppError(Exception):
    """Base application error with HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ProviderError(Exception):
    """Sanitized error raised by an LLM provider adapter."""

    def __init__(self, provider: str, category: str, message: str) -> None:
        super().__init__(message)
        self.provider = provider
        self.category = category
        self.message = message
