"""Official Python SDK for CPFHub.io, the Brazilian CPF lookup API.

Docs: https://www.cpfhub.io/documentacao
"""

from ._version import __version__
from .client import (
    DEFAULT_BASE_URL,
    DEFAULT_REALTIME_TIMEOUT,
    DEFAULT_TIMEOUT,
    MAX_BULK_CPFS,
    AsyncCPFHub,
    CPFHub,
    is_valid_cpf,
    normalize_birth_date,
    normalize_cpf,
)
from .errors import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    CPFHubError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ServerError,
    UnprocessableEntityError,
)
from .models import SITUATIONS, BulkJob, BulkResultItem, BulkStatus, Person, Quota, RealtimeResult

__all__ = [
    "__version__",
    "CPFHub",
    "AsyncCPFHub",
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT",
    "DEFAULT_REALTIME_TIMEOUT",
    "MAX_BULK_CPFS",
    "normalize_cpf",
    "normalize_birth_date",
    "is_valid_cpf",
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
    "Person",
    "RealtimeResult",
    "Quota",
    "BulkJob",
    "BulkResultItem",
    "BulkStatus",
    "SITUATIONS",
]
