# Changelog

## 2.0.0 (unreleased)

Breaking release. 1.0.0 returned raw dicts and `get_quota()` called a wrong endpoint.

- New: `lookup_realtime(cpf, birth_date)`, Consulta em Tempo Real at Receita Federal (`POST /cpf/realtime`): `situation`, `death_year`, optional proof fields. 60 s default timeout, never retried automatically.
- New: `bulk_submit`, `bulk_status`, `bulk_wait` (`POST /cpf/bulk`, `GET /cpf/bulk/{jobId}`, up to 10,000 CPFs).
- New: `AsyncCPFHub` with the same methods.
- New: typed results (`Person`, `RealtimeResult`, `Quota`, `BulkJob`, `BulkStatus`). `obj["camelCaseField"]` and `result["data"][...]` keep working.
- New: typed errors (`BadRequestError`, `AuthenticationError`, `ForbiddenError`, `NotFoundError`, `UnprocessableEntityError`, `RateLimitError` with `retry_after`, `ServerError`, `APITimeoutError`, `APIConnectionError`).
- Fixed: `quota()` (alias `get_quota()`) now calls `GET /quota`.
- Privacy: the CPF no longer reaches the `httpx` log or network error messages. Redirects are not followed, so the API key is never sent to another host.
- Changed: `birth_date` can be `None`.
- Removed the unused `requests` dependency. Python 3.9+.

## 1.0.0

- Initial release (`lookup`).
