"""Result objects. Attribute names are snake_case; ``obj["camelCase"]`` still reads the raw API field."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

__all__ = ["Person", "RealtimeResult", "Quota", "BulkJob", "BulkResultItem", "BulkStatus", "SITUATIONS"]

#: Possible values of ``RealtimeResult.situation``.
SITUATIONS = (
    "REGULAR",
    "PENDENTE DE REGULARIZAÇÃO",
    "SUSPENSA",
    "CANCELADA",
    "NULA",
    "TITULAR FALECIDO",
)


class _Model:
    raw: Dict[str, Any]

    def __getitem__(self, key: str) -> Any:
        # Compatibility with 1.x, which returned the raw JSON envelope ({"success": ..., "data": {...}}).
        if key == "data":
            return self.raw
        if key == "success":
            return True
        return self.raw[key]

    def get(self, key: str, default: Any = None) -> Any:
        try:
            return self[key]
        except KeyError:
            return default

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.raw)


@dataclass(frozen=True)
class Person(_Model):
    """Consulta Simples result (GET /cpf/{cpf})."""

    cpf: str
    name: str
    name_upper: Optional[str]
    gender: Optional[str]
    birth_date: Optional[str]
    day: Optional[int]
    month: Optional[int]
    year: Optional[int]
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Person":
        return cls(
            cpf=d.get("cpf", ""),
            name=d.get("name", ""),
            name_upper=d.get("nameUpper"),
            gender=d.get("gender"),
            birth_date=d.get("birthDate"),
            day=d.get("day"),
            month=d.get("month"),
            year=d.get("year"),
            raw=dict(d),
        )


@dataclass(frozen=True)
class RealtimeResult(_Model):
    """Consulta em Tempo Real result (POST /cpf/realtime).

    ``death_year`` is always present: an int or None. **None is not proof of life.**
    ``validation_html_url`` is a public link to personal data: keep it server-side.
    """

    cpf: str
    name: str
    birth_date: str
    death_year: Optional[int]
    situation: str
    emission_date: Optional[str] = None
    emission_time: Optional[str] = None
    control_code: Optional[str] = None
    validation_url: Optional[str] = None
    validation_html_url: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def is_regular(self) -> bool:
        return self.situation == "REGULAR"

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RealtimeResult":
        return cls(
            cpf=d.get("cpf", ""),
            name=d.get("name", ""),
            birth_date=d.get("birthDate", ""),
            death_year=d.get("deathYear"),
            situation=d.get("situation", ""),
            emission_date=d.get("emissionDate"),
            emission_time=d.get("emissionTime"),
            control_code=d.get("controlCode"),
            validation_url=d.get("validationUrl"),
            validation_html_url=d.get("validationHtmlUrl"),
            raw=dict(d),
        )


@dataclass(frozen=True)
class Quota(_Model):
    """GET /quota result."""

    plan: str
    remaining_credits: int
    used_credits: float
    billing_status: str
    user_id: Optional[str]
    email: Optional[str]
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Quota":
        return cls(
            plan=d.get("plan", ""),
            remaining_credits=d.get("remainingCredits", 0),
            used_credits=d.get("usedCredits", 0),
            billing_status=d.get("billingStatus", ""),
            user_id=d.get("userId"),
            email=d.get("email"),
            raw=dict(d),
        )


@dataclass(frozen=True)
class BulkJob(_Model):
    """POST /cpf/bulk result (HTTP 202)."""

    job_id: str
    status: str
    total_records: int
    invalid: int
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "BulkJob":
        return cls(
            job_id=d.get("jobId", ""),
            status=d.get("status", ""),
            total_records=d.get("totalRecords", 0),
            invalid=d.get("invalid", 0),
            raw=dict(d),
        )


@dataclass(frozen=True)
class BulkResultItem(_Model):
    cpf: str
    found: bool
    name: Optional[str]
    name_upper: Optional[str]
    gender: Optional[str]
    birth_date: Optional[str]
    day: Optional[int]
    month: Optional[int]
    year: Optional[int]
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "BulkResultItem":
        return cls(
            cpf=d.get("cpf", ""),
            found=bool(d.get("found")),
            name=d.get("name"),
            name_upper=d.get("nameUpper"),
            gender=d.get("gender"),
            birth_date=d.get("birthDate"),
            day=d.get("day"),
            month=d.get("month"),
            year=d.get("year"),
            raw=dict(d),
        )


@dataclass(frozen=True)
class BulkStatus(_Model):
    """GET /cpf/bulk/{jobId} result."""

    id: str
    status: str
    total_records: int
    processed: int
    found: int
    not_found: int
    skipped: int
    error: Optional[str]
    file_name: Optional[str]
    created_at: Optional[str]
    updated_at: Optional[str]
    cpfs: List[BulkResultItem]
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def finished(self) -> bool:
        return self.status in ("done", "failed")

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "BulkStatus":
        return cls(
            id=d.get("id", ""),
            status=d.get("status", ""),
            total_records=d.get("total_records", 0),
            processed=d.get("processed", 0),
            found=d.get("found", 0),
            not_found=d.get("not_found", 0),
            skipped=d.get("skipped", 0),
            error=d.get("error"),
            file_name=d.get("file_name"),
            created_at=d.get("created_at"),
            updated_at=d.get("updated_at"),
            cpfs=[BulkResultItem.from_dict(x) for x in d.get("cpfs") or []],
            raw=dict(d),
        )
