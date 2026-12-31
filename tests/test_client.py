"""Unit tests with a mocked HTTP transport (httpx.MockTransport). No network, no credits."""

import asyncio
import json

import httpx
import pytest

import cpfhub
from cpfhub import (
    APIConnectionError,
    APITimeoutError,
    AsyncCPFHub,
    AuthenticationError,
    BadRequestError,
    CPFHub,
    CPFHubError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ServerError,
    UnprocessableEntityError,
)

PERSON = {
    "cpf": "12345678909",
    "name": "Fulano de Tal",
    "nameUpper": "FULANO DE TAL",
    "gender": "M",
    "birthDate": "15/06/1990",
    "day": 15,
    "month": 6,
    "year": 1990,
}


class Recorder:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def ok(data, status=200):
    return httpx.Response(status, json={"success": True, "data": data})


def make(*responses, **kwargs):
    rec = Recorder(*responses)
    client = CPFHub("test-key", http_client=httpx.Client(transport=httpx.MockTransport(rec)), **kwargs)
    return client, rec


def test_requires_api_key():
    with pytest.raises(ValueError):
        CPFHub("")


def test_lookup_get_with_x_api_key_and_unwraps_data():
    client, rec = make(ok(PERSON))
    p = client.lookup("123.456.789-09")
    req = rec.requests[0]
    assert req.method == "GET"
    assert str(req.url) == "https://api.cpfhub.io/cpf/12345678909"
    assert req.headers["x-api-key"] == "test-key"
    assert "authorization" not in req.headers
    assert req.headers["user-agent"] == f"cpfhub-python/{cpfhub.__version__}"
    assert p.name == "Fulano de Tal"
    assert p.gender == "M"
    assert p.birth_date == "15/06/1990"
    # raw access and 1.x-style envelope access still work
    assert p["birthDate"] == "15/06/1990"
    assert p["data"]["name"] == "Fulano de Tal"


def test_lookup_invalid_cpf_raises_locally():
    client, rec = make()
    with pytest.raises(ValueError):
        client.lookup("123")
    assert rec.requests == []


@pytest.mark.parametrize(
    "status,body,cls",
    [
        (400, {"success": False, "data": None, "error": {"message": "CPF inválido. Deve conter 11 dígitos."}}, BadRequestError),
        (401, {"success": False, "error": "API Key inválida"}, AuthenticationError),
        (403, {"success": False, "error": "Limite de créditos excedido"}, ForbiddenError),
        (404, {"success": False, "data": None, "error": {"message": "CPF não encontrado na base de dados"}}, NotFoundError),
        (422, {"success": False, "data": None, "error": {"message": "CPF inválido. Dígito verificador incorreto."}}, UnprocessableEntityError),
        (500, {"success": False, "error": "Erro ao validar assinatura"}, ServerError),
        (503, {"success": False, "error": "usage_unavailable", "message": "Não foi possível verificar o saldo de créditos. Tente novamente."}, ServerError),
    ],
)
def test_error_mapping(status, body, cls):
    client, _ = make(httpx.Response(status, json=body))
    with pytest.raises(cls) as exc:
        client.lookup("12345678909")
    err = exc.value
    assert isinstance(err, CPFHubError)
    assert err.status == status
    expected = body["error"]["message"] if isinstance(body["error"], dict) else body.get("message", body["error"])
    assert err.message == expected


def test_rate_limit_retry_after_and_no_retry():
    resp = httpx.Response(429, headers={"Retry-After": "12"}, json={"success": False, "data": None, "error": {"message": "Limite"}})
    client, rec = make(resp, ok(PERSON))
    with pytest.raises(RateLimitError) as exc:
        client.lookup("12345678909")
    assert exc.value.retry_after == 12
    assert len(rec.requests) == 1


def test_lookup_realtime_body_and_fields():
    data = {
        "cpf": "12345678909",
        "name": "FULANO DE TAL",
        "birthDate": "15/06/1990",
        "deathYear": None,
        "situation": "REGULAR",
        "controlCode": "A1B2.C3D4.E5F6.7890",
        "validationUrl": "https://servicos.receita.fazenda.gov.br/x",
    }
    client, rec = make(ok(data))
    r = client.lookup_realtime("123.456.789-09", birth_date="15061990")
    req = rec.requests[0]
    assert req.method == "POST"
    assert str(req.url) == "https://api.cpfhub.io/cpf/realtime"
    assert json.loads(req.content) == {"cpf": "12345678909", "birthDate": "15/06/1990"}
    assert r.situation == "REGULAR" and r.is_regular
    assert r.death_year is None
    assert r.control_code == "A1B2.C3D4.E5F6.7890"
    assert r.validation_html_url is None
    assert r.emission_date is None


def test_lookup_realtime_accepts_date_and_iso():
    import datetime

    client, rec = make(ok({"situation": "TITULAR FALECIDO", "deathYear": 2020}), ok({"situation": "REGULAR", "deathYear": None}))
    r = client.lookup_realtime("12345678909", datetime.date(1950, 1, 2))
    assert json.loads(rec.requests[0].content)["birthDate"] == "02/01/1950"
    assert r.death_year == 2020
    client.lookup_realtime("12345678909", "1950-01-02")
    assert json.loads(rec.requests[1].content)["birthDate"] == "02/01/1950"


def test_lookup_realtime_invalid_birth_date_raises_locally():
    client, rec = make()
    with pytest.raises(ValueError):
        client.lookup_realtime("12345678909", "1990/06/15")
    assert rec.requests == []


def test_realtime_default_timeout_at_least_60s():
    assert CPFHub("k").realtime_timeout >= 60
    assert cpfhub.DEFAULT_REALTIME_TIMEOUT >= 60


def test_realtime_timeout_passed_to_httpx():
    seen = {}

    def handler(request):
        seen["timeout"] = request.extensions.get("timeout")
        return ok({"situation": "REGULAR", "deathYear": None})

    client = CPFHub("k", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    client.lookup_realtime("12345678909", "15/06/1990")
    assert seen["timeout"]["read"] == 60.0


@pytest.mark.parametrize("status,cls", [(422, UnprocessableEntityError), (502, ServerError), (503, ServerError)])
def test_realtime_errors_not_retried(status, cls):
    client, rec = make(httpx.Response(status, json={"success": False, "data": None, "error": {"message": "x"}}), ok({}))
    with pytest.raises(cls):
        client.lookup_realtime("12345678909", "15/06/1990")
    assert len(rec.requests) == 1


def test_realtime_timeout_not_retried():
    client, rec = make(httpx.ReadTimeout("timed out"), ok({}))
    with pytest.raises(APITimeoutError) as exc:
        client.lookup_realtime("12345678909", "15/06/1990")
    assert "do not retry" in str(exc.value)
    assert len(rec.requests) == 1


def test_connection_error():
    client, _ = make(httpx.ConnectError("boom"))
    with pytest.raises(APIConnectionError):
        client.lookup("12345678909")


def test_quota_uses_get_quota_endpoint():
    q = {"plan": "Básico", "remainingCredits": 750, "usedCredits": 250.5, "billingStatus": "active", "userId": "u", "email": "e@x.com"}
    client, rec = make(ok(q), ok(q))
    res = client.quota()
    assert str(rec.requests[0].url) == "https://api.cpfhub.io/quota"
    assert res.remaining_credits == 750 and res.used_credits == 250.5 and res.plan == "Básico"
    assert client.get_quota().plan == "Básico"  # 1.x alias


def test_bulk_submit_status_wait():
    job = {"jobId": "job-1", "status": "processing", "totalRecords": 2, "invalid": 0}
    done = {"id": "job-1", "status": "done", "found": 1, "not_found": 1, "cpfs": [{"cpf": "11144477735", "found": True, "name": "Ana"}]}
    client, rec = make(ok(job, 202), ok({"id": "job-1", "status": "processing", "cpfs": []}), ok(done))
    j = client.bulk_submit(["111.444.777-35", "52998224725"], file_name="x.csv")
    assert j.job_id == "job-1"
    assert json.loads(rec.requests[0].content) == {"cpfs": ["111.444.777-35", "52998224725"], "fileName": "x.csv"}
    s = client.bulk_wait("job-1", interval=0.001)
    assert s.status == "done" and s.found == 1
    assert s.cpfs[0].name == "Ana"
    assert str(rec.requests[2].url) == "https://api.cpfhub.io/cpf/bulk/job-1"


def test_bulk_limits_local():
    client, rec = make()
    with pytest.raises(ValueError):
        client.bulk_submit([])
    with pytest.raises(ValueError):
        client.bulk_submit(["12345678909"] * 10_001)
    assert rec.requests == []


def test_helpers():
    assert cpfhub.is_valid_cpf("529.982.247-25")
    assert not cpfhub.is_valid_cpf("11111111111")
    assert not cpfhub.is_valid_cpf("52998224724")


def test_async_client():
    async def run():
        rec = Recorder(ok(PERSON), ok({"situation": "REGULAR", "deathYear": None}), httpx.Response(404, json={"success": False, "data": None, "error": {"message": "nf"}}))
        async with AsyncCPFHub("k", http_client=httpx.AsyncClient(transport=httpx.MockTransport(rec))) as client:
            p = await client.lookup("12345678909")
            assert p.name == "Fulano de Tal"
            r = await client.lookup_realtime("12345678909", "15/06/1990")
            assert r.death_year is None
            with pytest.raises(NotFoundError):
                await client.lookup("12345678909")
        assert rec.requests[1].method == "POST"

    asyncio.run(run())


def test_cpf_stays_out_of_httpx_log(caplog):
    client, _ = make(ok(PERSON))
    with caplog.at_level("INFO", logger="httpx"):
        client.lookup("12345678909")
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200))).get("https://example.com/")
    assert "12345678909" not in caplog.text
    assert "example.com" in caplog.text  # other clients keep logging


def test_async_cpf_stays_out_of_httpx_log(caplog):
    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: ok(PERSON)))
        await AsyncCPFHub("test-key", http_client=http).lookup("12345678909")

    with caplog.at_level("INFO", logger="httpx"):
        asyncio.run(run())
    assert "12345678909" not in caplog.text


def test_network_error_does_not_expose_cpf():
    client, _ = make(httpx.ConnectError("failed https://api.cpfhub.io/cpf/12345678909"))
    with pytest.raises(APIConnectionError) as info:
        client.lookup("12345678909")
    assert "12345678909" not in str(info.value)
    assert info.value.__suppress_context__


def test_redirect_is_an_error_and_is_not_followed():
    rec = Recorder(httpx.Response(302, headers={"location": "https://example.com/"}))
    http = httpx.Client(transport=httpx.MockTransport(rec), follow_redirects=True)
    with pytest.raises(CPFHubError) as info:
        CPFHub("test-key", http_client=http).lookup("12345678909")
    assert info.value.status == 302
    assert len(rec.requests) == 1
