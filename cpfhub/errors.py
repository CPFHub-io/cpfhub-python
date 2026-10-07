"""Typed errors raised by the CPFHub SDK."""

from typing import Any, Optional

__all__ = [
    "CPFHubError",
    "BadRequestError",
    "AuthenticationError",
    "ForbiddenError",
    "NotFoundError",
    "UnprocessableEntityError",
    "RateLimitError",
    "ServerError",
    "APITimeoutError",
    "APIConnectionError",
    "error_for_status",
    "error_message",
]


class CPFHubError(Exception):
    """Base error. ``status`` is the HTTP status (0 for timeouts and network errors)."""

    def __init__(
        self,
        message: str,
        status: int = 0,
        *,
        retry_after: Optional[int] = None,
        body: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.retry_after = retry_after
        self.body = body

    def __repr__(self) -> str:
        return f"{type(self).__name__}(status={self.status!r}, message={self.message!r})"


class BadRequestError(CPFHubError):
    """400: invalid input (CPF without 11 digits, invalid birth date, batch over 10,000)."""


class AuthenticationError(CPFHubError):
    """401: missing, invalid or inactive API key."""


class ForbiddenError(CPFHubError):
    """403: out of credits on a plan without overage (e.g. Free), or account inactive/blocked."""


class NotFoundError(CPFHubError):
    """404: CPF (or bulk job) not found. Not billed."""


class UnprocessableEntityError(CPFHubError):
    """422: wrong check digit, or Receita Federal refused the real-time lookup (e.g. birth date mismatch). Not billed."""


class RateLimitError(CPFHubError):
    """429: per-minute rate limit exceeded. Wait ``retry_after`` seconds. Not billed."""


class ServerError(CPFHubError):
    """5xx: temporary failure (on real time, 502/503 mean Receita Federal is slow or busy). Not billed."""


class APITimeoutError(CPFHubError):
    """The request did not finish in time.

    On a real-time lookup the call may have completed and been billed: do not retry blindly.
    """


class APIConnectionError(CPFHubError):
    """Network failure before a response was received."""


_BY_STATUS = {
    400: BadRequestError,
    401: AuthenticationError,
    403: ForbiddenError,
    404: NotFoundError,
    422: UnprocessableEntityError,
    429: RateLimitError,
}


def error_message(body: Any, status: int) -> str:
    """Reads the message from both API error formats."""
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict) and isinstance(err.get("message"), str):
            return err["message"]
        if isinstance(body.get("message"), str):
            return body["message"]
        if isinstance(err, str):
            return err
    return f"CPFHub API returned HTTP {status}"


def error_for_status(status: int, body: Any, retry_after: Optional[int] = None) -> CPFHubError:
    cls = _BY_STATUS.get(status) or (ServerError if status >= 500 else CPFHubError)
    return cls(error_message(body, status), status, retry_after=retry_after, body=body)
