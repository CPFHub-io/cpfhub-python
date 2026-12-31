# cpfhub: Python SDK for the CPFHub.io Brazilian CPF lookup API

🇺🇸 English · [🇧🇷 Português](#-português)

[![PyPI](https://img.shields.io/pypi/v/cpfhub)](https://pypi.org/project/cpfhub/)
[![CI](https://github.com/CPFHub-io/cpfhub-python/actions/workflows/ci.yml/badge.svg)](https://github.com/CPFHub-io/cpfhub-python/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Official Python client for [CPFHub.io](https://www.cpfhub.io):

- **Simple lookup** (`GET /cpf/{cpf}`): name, gender and birth date for a Brazilian CPF. 1 credit per CPF found; not found is free.
- **Real-time Receita Federal check** (`POST /cpf/realtime`): situação cadastral (registration status), death year and official proof. 1.5 credits, only on success.
- **Bulk** (`POST /cpf/bulk`, up to 10,000 CPFs per job) and **quota** (`GET /quota`, free).

**10,000+ companies · 50M+ validations · Free plan: 50 credits/month, no credit card**

## Install

```bash
pip install cpfhub
```

> **Version 2.0.0, documented here, is not on PyPI yet.** In the published 1.0.0, only the CPF lookup works, and it returns a dict. Until the release, [call the API over HTTP](https://www.cpfhub.io/en/documentation/getting-started).

Python 3.9+. Sync and async clients, built on `httpx` (the only dependency).

## Quick start

```python
import os
from cpfhub import CPFHub

client = CPFHub(api_key=os.environ["CPFHUB_API_KEY"])

person = client.lookup("123.456.789-09")
print(person.name, person.gender, person.birth_date)   # Fulano de Tal M 15/06/1990
```

## Real-time check at Receita Federal

```python
result = client.lookup_realtime("12345678909", birth_date="15/06/1990")  # also "15061990", "1990-06-15" or a datetime.date

print(result.situation)     # "REGULAR"
print(result.death_year)    # None (None is NOT proof of life)
print(result.control_code)  # "A1B2.C3D4.E5F6.7890" (optional)
```

| `situation` | Meaning |
|---|---|
| `REGULAR` | In good standing (the only status with no pending issues) |
| `PENDENTE DE REGULARIZAÇÃO` | Missing tax return or registration update |
| `SUSPENSA` | Incorrect or incomplete registration |
| `CANCELADA` | Registration closed |
| `NULA` | Annulled |
| `TITULAR FALECIDO` | Death recorded |

- `death_year` is always present: an `int` or `None`. `None` is **not** proof of life.
- Proof fields (`emission_date`, `emission_time`, `control_code`, `validation_url`, `validation_html_url`) are optional. `validation_html_url` is a public link to personal data: keep it server-side.
- Default timeout for this call is 60 s (`realtime_timeout`). The SDK **never retries automatically**. `422` (e.g. birth date mismatch), `429`, `502` and `503` are not billed. Never retry a `422` with the same data. For `429`, `502` and `503`, wait the `Retry-After` seconds, or 2, 4 and 8 seconds, and stop after 3 attempts. After `APITimeoutError`, don't retry blindly: the POST is not idempotent and may already have been billed. Check `client.quota()` first.

## Async

```python
import asyncio, os
from cpfhub import AsyncCPFHub

async def main():
    async with AsyncCPFHub(api_key=os.environ["CPFHUB_API_KEY"]) as client:
        person = await client.lookup("12345678909")
        print(person.name)

asyncio.run(main())
```

## Bulk

```python
job = client.bulk_submit(["12345678909", "11144477735"], file_name="customers.csv")
status = client.bulk_wait(job.job_id)          # polls GET /cpf/bulk/{jobId}
for row in status.cpfs:
    print(row.cpf, row.found, row.name)
```

Bulk uses the simple lookup (1 credit per CPF found). This SDK has no method for the real-time batch yet: call `POST /cpf/bulk/realtime` over HTTP.

## Errors

```python
from cpfhub import CPFHubError, NotFoundError, RateLimitError

try:
    person = client.lookup("12345678909")
except NotFoundError:
    print("CPF not found (not billed)")
except RateLimitError as e:
    print(f"Wait {e.retry_after}s")
except CPFHubError as e:
    print(e.status, e.message)   # messages come in Portuguese; branch on status
```

| Status | Exception | Meaning | Billed? |
|---|---|---|---|
| 400 | `BadRequestError` | Invalid CPF or birth date | No |
| 401 | `AuthenticationError` | Missing or invalid API key | No |
| 403 | `ForbiddenError` | Out of credits (plan without overage, e.g. Free) or account inactive | No |
| 404 | `NotFoundError` | CPF not found | No |
| 422 | `UnprocessableEntityError` | Wrong check digit; on real time, Receita refused (e.g. birth date mismatch) | No |
| 429 | `RateLimitError` | Rate limit: by default 30/min for simple CPF and CNPJ lookups combined, and 5/min for real time. Also too many pending batches, or the same CPF looked up over and over. Wait `retry_after` seconds; if it is over 60 seconds, stop and look for a loop | No |
| 5xx | `ServerError` | Temporary failure | 502 and 503: no. 500 on a POST: maybe, check the quota |
| — | `APITimeoutError` / `APIConnectionError` | Timeout / network error (`status` 0) | Maybe: check the quota, or whether the batch exists, before trying again |

Invalid input (a CPF without 11 digits, an unknown date format, an empty or oversized batch) raises `ValueError` before any request.

## Quota

```python
q = client.quota()
print(q.plan, q.remaining_credits)
```

## Upgrading from 1.x

- Methods now return objects (`person.name`, `person.birth_date`). `person["birthDate"]` and the 1.x style `result["data"]["name"]` still work.
- `get_quota()` is now `quota()` (alias kept) and calls `GET /quota`.
- HTTP errors raise `CPFHubError` subclasses instead of `httpx.HTTPStatusError`.
- `requests` is no longer a dependency. Python 3.9+.

## Pricing

Free: 50 credits/month, no card (SLA 95%). Pro: monthly credit tiers, e.g. R$ 149/month for 1,000 credits (SLA 99%). Enterprise: custom (SLA 99.9%). Simple lookup = 1 credit, real time = 1.5 credits. [cpfhub.io/precos](https://www.cpfhub.io/precos)

## Links

[Free API key](https://app.cpfhub.io) · [Docs](https://www.cpfhub.io/documentacao) · [Real-time docs](https://www.cpfhub.io/documentacao/referencia/cpf-tempo-real) · [OpenAPI](https://www.cpfhub.io/openapi.yaml) · [MCP server for AI agents](https://github.com/CPFHub-io/cpfhub-mcp) · [Status](https://app.cpfhub.io/status) · [Changelog](CHANGELOG.md) · suporte@cpfhub.io

This package covers CPF only. For CNPJ lookup and identity verification, use the [REST API](https://www.cpfhub.io/en/documentation/getting-started) with the same key.

## License

MIT

---

## 🇧🇷 Português

SDK oficial em Python da [CPFHub.io](https://www.cpfhub.io).

```python
from cpfhub import CPFHub
client = CPFHub(api_key="SUA_API_KEY")

pessoa = client.lookup("123.456.789-09")              # Consulta Simples
print(pessoa.name, pessoa.birth_date)

r = client.lookup_realtime("12345678909", birth_date="15/06/1990")  # Tempo Real na Receita
print(r.situation, r.death_year)  # death_year None não prova que a pessoa está viva
```

- **Consulta Simples:** 1 crédito por CPF encontrado.
- **Consulta em Tempo Real:** 1,5 crédito só na resposta 200. Data de nascimento divergente (422) não é cobrada.
- O SDK não repete chamadas sozinho. Depois de um timeout, confira o saldo antes de tentar de novo: a consulta pode ter sido cobrada.

Plano grátis com 50 créditos por mês, sem cartão: [app.cpfhub.io](https://app.cpfhub.io).
