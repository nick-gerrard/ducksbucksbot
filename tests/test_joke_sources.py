"""Tests for ducksy.joke_sources, with the network faked out."""

from ducksy import joke_sources


def fake_site(monkeypatch, response):
    async def fake_fetch_json(url, params):
        return response

    monkeypatch.setattr(joke_sources, "fetch_json", fake_fetch_json)


async def test_dad_joke_picks_from_results(monkeypatch):
    fake_site(monkeypatch, {"results": [{"joke": "It quacked under the pressure."}]})
    assert await joke_sources.dad_joke("duck") == "It quacked under the pressure."


async def test_dad_joke_none_when_no_results_or_site_down(monkeypatch):
    fake_site(monkeypatch, {"results": []})
    assert await joke_sources.dad_joke("duck") is None
    fake_site(monkeypatch, None)
    assert await joke_sources.dad_joke("duck") is None
