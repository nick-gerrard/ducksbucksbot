"""Tests for ducksy.web (all offline, no network)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

import aiohttp
import pytest

from ducksy import web


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    web._request_times.clear()
    yield
    web._request_times.clear()


class _FakeContent:
    def __init__(self, chunks: list[bytes]):
        self._chunks = chunks
        self.chunks_read = 0

    async def iter_chunked(self, _n: int) -> AsyncIterator[bytes]:
        for chunk in self._chunks:
            self.chunks_read += 1
            yield chunk


class _FakeResponse:
    def __init__(self, status: int = 200, chunks: list[bytes] | None = None):
        self.status = status
        self.content = _FakeContent(chunks or [b"{}"])

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None


class _FakeSession:
    def __init__(self, response: _FakeResponse | Exception, calls: list[dict[str, Any]]):
        self._response = response
        self._calls = calls

    async def __aenter__(self) -> _FakeSession:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        self._calls.append({"url": url, **kwargs})
        if isinstance(self._response, Exception):
            raise self._response
        return self._response


def _patch_session(
    monkeypatch: pytest.MonkeyPatch,
    response: _FakeResponse | Exception,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    session_kwargs: list[dict[str, Any]] = []
    get_calls: list[dict[str, Any]] = []

    def factory(**kwargs: Any) -> _FakeSession:
        session_kwargs.append(kwargs)
        return _FakeSession(response, get_calls)

    monkeypatch.setattr(aiohttp, "ClientSession", factory)
    return session_kwargs, get_calls


@pytest.mark.parametrize(
    "url",
    [
        "https://icanhazdadjoke.com/",
        "https://ICANHAZDADJOKE.COM/search?term=duck",
        "https://api.open-meteo.com/v1/forecast?latitude=40.71&longitude=-74.01",
        "https://geocoding-api.open-meteo.com/v1/search",
        "https://opentdb.com/api.php?amount=1",
        "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
        "https://datasets-server.huggingface.co/rows?dataset=awhall/aita_21-10_23-09&config=default&split=train&offset=0&length=1",
        "https://icanhazdadjoke.com:443/",
    ],
)
def test_is_approved_allows_valid_urls(url: str):
    assert web.is_approved(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://icanhazdadjoke.com/",
        "ftp://icanhazdadjoke.com/",
        "https://example.com/",
        "https://evil-icanhazdadjoke.com/",
        "https://icanhazdadjoke.com.evil.com/",
        "https://sub.icanhazdadjoke.com/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://user@icanhazdadjoke.com/",
        "https://user:pass@icanhazdadjoke.com/",
        "https://@icanhazdadjoke.com/",
        "https://icanhazdadjoke.com:8443/",
        "https://icanhazdadjoke.com:80/",
        "https://icanhazdadjoke.com:notaport/",
        "",
        "https://icanhazdadjoke.com/\n",
    ],
)
def test_is_approved_rejects_disallowed_urls(url: str):
    assert web.is_approved(url) is False


async def test_get_json_disallowed_url_makes_no_request_and_logs_error(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    called = False

    async def fake_fetch(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal called
        called = True
        return {"ok": True}

    monkeypatch.setattr(web, "_fetch_json", fake_fetch)

    with caplog.at_level(logging.ERROR, logger="ducksy.web"):
        result = await web.get_json("https://example.com/secret")

    assert result is None
    assert called is False
    assert any(
        rec.levelno == logging.ERROR and "example.com" in rec.message for rec in caplog.records
    )


async def test_get_json_success_and_session_options(monkeypatch: pytest.MonkeyPatch):
    resp = _FakeResponse(status=200, chunks=[b'{"temp": ', b"72.5}"])
    session_kwargs, get_calls = _patch_session(monkeypatch, resp)

    data = await web.get_json(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": 40.71, "count": 1, "unit": "f"},
    )

    assert data == {"temp": 72.5}
    assert len(get_calls) == 1
    assert get_calls[0]["allow_redirects"] is False
    assert get_calls[0]["params"] == {"latitude": "40.71", "count": "1", "unit": "f"}
    assert isinstance(session_kwargs[0]["cookie_jar"], aiohttp.DummyCookieJar)
    assert session_kwargs[0]["headers"] == web.HEADERS


async def test_get_json_size_cap_stops_reading(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    # Three 512 KB chunks: total exceeds 1 MB on chunk 3, so chunk 4 must never be read.
    half_mb = b"a" * (512 * 1024)
    resp = _FakeResponse(status=200, chunks=[half_mb, half_mb, b"x", half_mb])
    _patch_session(monkeypatch, resp)

    with caplog.at_level(logging.WARNING, logger="ducksy.web"):
        result = await web.get_json("https://icanhazdadjoke.com/")

    assert result is None
    assert resp.content.chunks_read == 3
    assert any("exceeded" in rec.message for rec in caplog.records)


@pytest.mark.parametrize("status", [301, 302, 307, 308])
async def test_get_json_redirect_returns_none(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    status: int,
):
    _patch_session(monkeypatch, _FakeResponse(status=status))

    with caplog.at_level(logging.WARNING, logger="ducksy.web"):
        result = await web.get_json("https://icanhazdadjoke.com/")

    assert result is None
    assert any("redirected" in rec.message for rec in caplog.records)


async def test_get_json_http_error_and_timeout_and_bad_json(monkeypatch: pytest.MonkeyPatch):
    _patch_session(monkeypatch, _FakeResponse(status=503))
    assert await web.get_json("https://icanhazdadjoke.com/") is None

    _patch_session(monkeypatch, TimeoutError("timed out"))
    assert await web.get_json("https://icanhazdadjoke.com/") is None

    _patch_session(monkeypatch, _FakeResponse(status=200, chunks=[b"not json"]))
    assert await web.get_json("https://icanhazdadjoke.com/") is None


async def test_get_json_rate_limit_sliding_window(monkeypatch: pytest.MonkeyPatch):
    now = 1000.0
    monkeypatch.setattr(web.time, "monotonic", lambda: now)

    calls = 0

    async def fake_fetch(_url: str, _host: str, _params: dict[str, str] | None) -> Any:
        nonlocal calls
        calls += 1
        return {"n": calls}

    monkeypatch.setattr(web, "_fetch_json", fake_fetch)

    for i in range(web.MAX_REQUESTS_PER_MINUTE):
        assert await web.get_json("https://icanhazdadjoke.com/") == {"n": i + 1}

    # 31st request within the same minute is blocked without calling _fetch_json.
    assert await web.get_json("https://icanhazdadjoke.com/") is None
    assert calls == web.MAX_REQUESTS_PER_MINUTE

    # A different approved host has its own window.
    assert await web.get_json("https://opentdb.com/api.php") == {"n": calls}

    # Once the 60-second window passes, requests to the first host are allowed again.
    now += web.RATE_WINDOW_SECONDS + 1.0
    assert await web.get_json("https://icanhazdadjoke.com/") == {"n": calls}
