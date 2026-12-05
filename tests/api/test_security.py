"""Security behaviour: headers, CORS, rate limits, body limits, input validation, safe errors."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from vayuwise import api

HOSTILE = [
    "<script>alert(1)</script>",
    "delhi' OR '1'='1",
    "delhi; DROP TABLE cities;--",
    "../../etc/passwd",
    "DELHI",
    "",
]


def test_every_security_header_on_pages_and_api(client: TestClient) -> None:
    for path in ("/", "/api/v1/health", "/css/app.css", "/no-such-page"):
        h = client.get(path).headers
        csp = h["content-security-policy"]
        for directive in (
            "default-src 'self'",
            "script-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "frame-ancestors 'none'",
        ):
            assert directive in csp, (path, directive)
        assert "unsafe-inline" not in csp and "unsafe-eval" not in csp
        assert h["strict-transport-security"].startswith("max-age=31536000")
        assert h["x-content-type-options"] == "nosniff"
        assert h["referrer-policy"] == "no-referrer"
        assert "geolocation=()" in h["permissions-policy"]
        assert h["x-frame-options"] == "DENY"
        assert h["cross-origin-opener-policy"] == "same-origin"


def test_cross_origin_requests_get_no_cors_grant(client: TestClient) -> None:
    pre = client.options(
        "/api/v1/forecast",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in pre.headers
    r = client.get("/api/v1/cities", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


@pytest.fixture
def fresh_limits() -> Iterator[None]:
    api.limiter.reset()
    yield
    api.limiter.reset()


def test_rate_limit_returns_429(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, fresh_limits: None
) -> None:
    async def probe(_client):  # type: ignore[no-untyped-def]
        return {"open_meteo": "ok"}

    monkeypatch.setattr(api, "probe_upstreams", probe)
    codes = [client.get("/api/v1/health/upstreams").status_code for _ in range(7)]
    assert codes[:6] == [200] * 6
    assert codes[6] == 429


def test_oversized_body_is_rejected_before_parsing(client: TestClient) -> None:
    big = b'{"city": "delhi", "pad": "' + b"x" * (api.MAX_BODY_BYTES + 1) + b'"}'
    r = client.post("/api/v1/forecast", content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413
    assert r.json()["detail"] == "Request body is too large."


def test_body_without_length_is_rejected(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        yield b'{"city": "delhi"}'

    r = client.post(
        "/api/v1/forecast", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 411


@pytest.mark.parametrize("city", HOSTILE)
def test_hostile_city_values_are_rejected_without_echo(client: TestClient, city: str) -> None:
    for path in ("/api/v1/forecast", "/api/v1/explain", "/api/v1/plan"):
        r = client.post(path, json={"city": city})
        assert r.status_code == 422, path
        body = r.text
        assert body.startswith('{"detail":"Invalid input.')
        if city:
            assert city not in body  # the submitted value is never reflected back
    q = client.get("/api/v1/track-record", params={"city": city})
    assert q.status_code == 422
    assert "<script>" not in q.text


@pytest.mark.parametrize(
    "value", [0, 0.5, 501, -1, 1e9, "abc", "1; DROP TABLE x", True, [], {"x": 1}, "NaN"]
)
def test_reading_out_of_range_or_wrong_type(client: TestClient, value: object) -> None:
    r = client.post("/api/v1/forecast", json={"city": "delhi", "current_aqi": value})
    assert r.status_code == 422
    assert "current_aqi" in r.json()["detail"]


@pytest.mark.parametrize("value", [1, 500, 250.5])
def test_reading_boundaries_accepted(client: TestClient, value: float) -> None:
    assert (
        client.post("/api/v1/forecast", json={"city": "delhi", "current_aqi": value}).status_code
        == 200
    )


@pytest.mark.parametrize(
    "extra",
    [
        {"lang": "fr"},
        {"lang": "<b>hi</b>"},
        {"hour": "not-a-time"},
        {"profile": "astronaut"},
        {"duration_minutes": 5},
    ],
)
def test_bad_language_hour_and_profile_are_rejected(
    client: TestClient, extra: dict[str, object]
) -> None:
    path = "/api/v1/explain" if "hour" in extra else "/api/v1/forecast"
    r = client.post(path, json={"city": "delhi", **extra})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "activity",
    [
        {"activity": "run", "start": "25:00", "minutes": 60},
        {"activity": "run", "start": "07:00", "minutes": 0},
        {"activity": "run", "start": "07:00", "minutes": 601},
        {"activity": "teleport", "start": "07:00", "minutes": 60},
        {"activity": "run", "start": "07:00<script>", "minutes": 60},
        {"activity": "run", "start": "07:00"},
    ],
)
def test_bad_activities_are_rejected(client: TestClient, activity: dict[str, object]) -> None:
    r = client.post(
        "/api/v1/plan", json={"city": "delhi", "day": "tomorrow", "activities": [activity]}
    )
    assert r.status_code == 422


def test_malformed_json_is_a_friendly_422(client: TestClient) -> None:
    r = client.post(
        "/api/v1/forecast", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Invalid input.")


def test_internal_errors_hide_details(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("C:/secret/path token=abc123")

    monkeypatch.setattr(api, "compute_forecast", boom)
    quiet = TestClient(api.app, raise_server_exceptions=False)
    r = quiet.post("/api/v1/forecast", json={"city": "delhi"})
    assert r.status_code == 500
    assert r.json() == {"detail": "Something went wrong on our side."}
    assert "Traceback" not in r.text and "secret" not in r.text


def test_api_docs_do_not_expose_server_paths(client: TestClient) -> None:
    spec = client.get("/api/openapi.json").text
    assert "C:\\\\" not in spec and "/home/" not in spec


def test_client_code_contains_no_secrets() -> None:
    import re

    pattern = re.compile(r"(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{8,}", re.I)
    for f in api.WEB_DIR.rglob("*"):
        if f.suffix in {".js", ".html", ".json", ".webmanifest"}:
            assert not pattern.search(f.read_text(encoding="utf-8")), f


def test_cache_policy(client: TestClient) -> None:
    font = next(api.WEB_DIR.joinpath("fonts").glob("*.woff2")).name
    assert "immutable" in client.get(f"/fonts/{font}").headers["cache-control"]
    assert client.get("/js/app.js").headers["cache-control"] == "no-cache"
    assert client.get("/api/v1/cities").headers["cache-control"] == "no-store"
    big = client.get("/js/app.js", headers={"Accept-Encoding": "gzip"})
    assert big.headers.get("content-encoding") == "gzip"
