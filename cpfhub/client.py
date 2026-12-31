"""Sync and async clients for the CPFHub.io API (https://api.cpfhub.io)."""

import asyncio
import datetime as _dt
import email.utils
import logging
import math
import re
import time
from contextvars import ContextVar
from typing import Any, Dict, Iterable, Optional, Union

import httpx

from ._version import __version__
from .errors import APIConnectionError, APITimeoutError, error_for_status
from .models import BulkJob, BulkStatus, Person, Quota, RealtimeResult

__all__ = [
    "CPFHub",
    "AsyncCPFHub",
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT",
    "DEFAULT_REALTIME_TIMEOUT",
    "MAX_BULK_CPFS",
    "normalize_cpf",
    "normalize_birth_date",
    "is_valid_cpf",
]

DEFAULT_BASE_URL = "https://api.cpfhub.io"
#: Seconds. Simple lookup, bulk and quota.
DEFAULT_TIMEOUT = 30.0
#: Seconds. Real-time lookup at Receita Federal (it depends on Receita).
DEFAULT_REALTIME_TIMEOUT = 60.0
MAX_BULK_CPFS = 10_000

BirthDate = Union[str, _dt.date]

_in_request: ContextVar[bool] = ContextVar("cpfhub_in_request", default=False)


class _HttpxLogFilter(logging.Filter):
    """httpx logs the full URL at INFO, and the URL has the CPF. Drops only the records of this SDK."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not _in_request.get()


logging.getLogger("httpx").addFilter(_HttpxLogFilter())


def normalize_cpf(cpf: Union[str, int]) -> str:
    """Strips the mask. Raises ValueError unless the result has 11 digits."""
    digits = re.sub(r"\D", "", str(cpf))
    if len(digits) != 11:
        raise ValueError("Invalid CPF: it must have 11 digits")
    return digits


def is_valid_cpf(cpf: Union[str, int]) -> bool:
    """Local check-digit validation (no API call, no credit)."""
    d = re.sub(r"\D", "", str(cpf))
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        total = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        check = (total * 10) % 11
        if (0 if check == 10 else check) != int(d[n]):
            return False
    return True


def normalize_birth_date(value: BirthDate) -> str:
    """Accepts DD/MM/AAAA, DDMMAAAA, AAAA-MM-DD or a ``datetime.date``; returns DD/MM/AAAA."""
    if isinstance(value, _dt.date):
        return value.strftime("%d/%m/%Y")
    s = str(value).strip()
    m = re.fullmatch(r"(\d{2})/?(\d{2})/?(\d{4})", s)
    if m:
        return f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    raise ValueError("Invalid birth_date: use DD/MM/AAAA")


def _retry_after(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    try:
        return max(0, math.ceil(float(value)))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
        return max(0, math.ceil(when.timestamp() - time.time()))
    except (TypeError, ValueError):
        return None


def _parse(response: httpx.Response) -> Any:
    try:
        body = response.json() if response.content else None
    except ValueError:
        body = response.text
    if not response.is_success:
        raise error_for_status(response.status_code, body, _retry_after(response.headers.get("retry-after")))
    if isinstance(body, dict) and "data" in body:
        return body["data"]
    return body


def _bulk_body(cpfs: Iterable[str], file_name: Optional[str], fmt: Optional[str]) -> Dict[str, Any]:
    items = [str(c) for c in cpfs]
    if not items:
        raise ValueError("cpfs must be a non-empty list")
    if len(items) > MAX_BULK_CPFS:
        raise ValueError(f"At most {MAX_BULK_CPFS} CPFs per bulk request")
    body: Dict[str, Any] = {"cpfs": items}
    if file_name:
        body["fileName"] = file_name
    if fmt:
        body["format"] = fmt
    return body


def _timeout_error(realtime: bool, timeout: float) -> APITimeoutError:
    if realtime:
        msg = (
            f"Real-time lookup timed out after {timeout:g}s. It may have completed and been billed: "
            "do not retry blindly (check quota() first)."
        )
    else:
        msg = f"Request timed out after {timeout:g}s"
    err = APITimeoutError(msg)
    return err


class _Base:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        realtime_timeout: float = DEFAULT_REALTIME_TIMEOUT,
    ) -> None:
        if not api_key:
            raise ValueError("api_key is required. Get a free key at https://app.cpfhub.io")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.realtime_timeout = realtime_timeout
        self._headers = {
            "x-api-key": api_key,
            "accept": "application/json",
            "user-agent": f"cpfhub-python/{__version__}",
        }


class CPFHub(_Base):
    """Synchronous client.

    >>> client = CPFHub(api_key="...")
    >>> client.lookup("123.456.789-09").name
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        realtime_timeout: float = DEFAULT_REALTIME_TIMEOUT,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        super().__init__(api_key, base_url=base_url, timeout=timeout, realtime_timeout=realtime_timeout)
        self._client = http_client or httpx.Client()
        self._owns_client = http_client is None

    def _request(self, method: str, path: str, *, json: Any = None, timeout: float, realtime: bool = False) -> Any:
        token = _in_request.set(True)
        try:
            response = self._client.request(
                method, self.base_url + path, json=json, headers=self._headers, timeout=timeout, follow_redirects=False
            )
        except httpx.TimeoutException:
            raise _timeout_error(realtime, timeout) from None
        except httpx.TransportError:
            raise APIConnectionError("Could not reach the CPFHub.io API") from None
        finally:
            _in_request.reset(token)
        return _parse(response)

    def lookup(self, cpf: Union[str, int], *, timeout: Optional[float] = None) -> Person:
        """Consulta Simples (GET /cpf/{cpf}): name, gender and birth date.

        1 credit when found; NotFoundError (404) is free.
        """
        data = self._request("GET", f"/cpf/{normalize_cpf(cpf)}", timeout=timeout or self.timeout)
        return Person.from_dict(data)

    def lookup_realtime(
        self, cpf: Union[str, int], birth_date: BirthDate, *, timeout: Optional[float] = None
    ) -> RealtimeResult:
        """Consulta em Tempo Real at Receita Federal (POST /cpf/realtime).

        Default timeout 60 s. 1.5 credits, only on HTTP 200.
        Never retried automatically: the POST is not idempotent.
        """
        body = {"cpf": normalize_cpf(cpf), "birthDate": normalize_birth_date(birth_date)}
        t = timeout or self.realtime_timeout
        data = self._request("POST", "/cpf/realtime", json=body, timeout=t, realtime=True)
        return RealtimeResult.from_dict(data)

    def quota(self, *, timeout: Optional[float] = None) -> Quota:
        """GET /quota: plan and credits. Free."""
        return Quota.from_dict(self._request("GET", "/quota", timeout=timeout or self.timeout))

    # Alias kept from 1.x.
    get_quota = quota

    def bulk_submit(
        self,
        cpfs: Iterable[str],
        *,
        file_name: Optional[str] = None,
        format: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> BulkJob:
        """POST /cpf/bulk: queue up to 10,000 CPFs (simple lookup; 1 credit per CPF found). Not idempotent."""
        body = _bulk_body(cpfs, file_name, format)
        return BulkJob.from_dict(self._request("POST", "/cpf/bulk", json=body, timeout=timeout or self.timeout))

    def bulk_status(self, job_id: str, *, timeout: Optional[float] = None) -> BulkStatus:
        """GET /cpf/bulk/{jobId}: progress and results. Free."""
        if not job_id:
            raise ValueError("job_id is required")
        return BulkStatus.from_dict(self._request("GET", f"/cpf/bulk/{job_id}", timeout=timeout or self.timeout))

    def bulk_wait(self, job_id: str, *, interval: float = 2.0, max_wait: float = 600.0) -> BulkStatus:
        """Polls bulk_status until the job is ``done`` or ``failed``."""
        deadline = time.monotonic() + max_wait
        while True:
            status = self.bulk_status(job_id)
            if status.finished:
                return status
            if time.monotonic() + interval > deadline:
                raise APITimeoutError(f"Bulk job {job_id} still processing after {max_wait:g}s")
            time.sleep(interval)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "CPFHub":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


class AsyncCPFHub(_Base):
    """Asynchronous client (``async with AsyncCPFHub(api_key=...) as client``)."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        realtime_timeout: float = DEFAULT_REALTIME_TIMEOUT,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        super().__init__(api_key, base_url=base_url, timeout=timeout, realtime_timeout=realtime_timeout)
        self._client = http_client or httpx.AsyncClient()
        self._owns_client = http_client is None

    async def _request(
        self, method: str, path: str, *, json: Any = None, timeout: float, realtime: bool = False
    ) -> Any:
        token = _in_request.set(True)
        try:
            response = await self._client.request(
                method, self.base_url + path, json=json, headers=self._headers, timeout=timeout, follow_redirects=False
            )
        except httpx.TimeoutException:
            raise _timeout_error(realtime, timeout) from None
        except httpx.TransportError:
            raise APIConnectionError("Could not reach the CPFHub.io API") from None
        finally:
            _in_request.reset(token)
        return _parse(response)

    async def lookup(self, cpf: Union[str, int], *, timeout: Optional[float] = None) -> Person:
        data = await self._request("GET", f"/cpf/{normalize_cpf(cpf)}", timeout=timeout or self.timeout)
        return Person.from_dict(data)

    async def lookup_realtime(
        self, cpf: Union[str, int], birth_date: BirthDate, *, timeout: Optional[float] = None
    ) -> RealtimeResult:
        body = {"cpf": normalize_cpf(cpf), "birthDate": normalize_birth_date(birth_date)}
        t = timeout or self.realtime_timeout
        data = await self._request("POST", "/cpf/realtime", json=body, timeout=t, realtime=True)
        return RealtimeResult.from_dict(data)

    async def quota(self, *, timeout: Optional[float] = None) -> Quota:
        return Quota.from_dict(await self._request("GET", "/quota", timeout=timeout or self.timeout))

    get_quota = quota

    async def bulk_submit(
        self,
        cpfs: Iterable[str],
        *,
        file_name: Optional[str] = None,
        format: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> BulkJob:
        body = _bulk_body(cpfs, file_name, format)
        return BulkJob.from_dict(
            await self._request("POST", "/cpf/bulk", json=body, timeout=timeout or self.timeout)
        )

    async def bulk_status(self, job_id: str, *, timeout: Optional[float] = None) -> BulkStatus:
        if not job_id:
            raise ValueError("job_id is required")
        return BulkStatus.from_dict(
            await self._request("GET", f"/cpf/bulk/{job_id}", timeout=timeout or self.timeout)
        )

    async def bulk_wait(self, job_id: str, *, interval: float = 2.0, max_wait: float = 600.0) -> BulkStatus:
        deadline = time.monotonic() + max_wait
        while True:
            status = await self.bulk_status(job_id)
            if status.finished:
                return status
            if time.monotonic() + interval > deadline:
                raise APITimeoutError(f"Bulk job {job_id} still processing after {max_wait:g}s")
            await asyncio.sleep(interval)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "AsyncCPFHub":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()
