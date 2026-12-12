"""Tests for ducksy.joke_sources, with the network faked out."""

from ducksy import joke_sources


def fake_site(monkeypatch, response):
    async def fake_fetch_json(url, params):
        return response

    monkeypatch.setattr(joke_sources, "fetch_json", fake_fetch_json)


def jokeapi_joke(nsfw, **fields):
    flags = {"nsfw": nsfw, "explicit": False}
    return {"type": "single", "joke": "A joke.", "flags": flags, **fields}


async def test_dad_joke_picks_from_results(monkeypatch):
    fake_site(monkeypatch, {"results": [{"joke": "It quacked under the pressure."}]})
    assert await joke_sources.dad_joke("duck") == "It quacked under the pressure."


async def test_dad_joke_none_when_no_results_or_site_down(monkeypatch):
    fake_site(monkeypatch, {"results": []})
    assert await joke_sources.dad_joke("duck") is None
    fake_site(monkeypatch, None)
    assert await joke_sources.dad_joke("duck") is None


async def test_dirty_joke_keeps_only_nsfw_jokes(monkeypatch):
    clean = jokeapi_joke(False, joke="Clean.")
    dirty = jokeapi_joke(True, joke="Dirty.")
    fake_site(monkeypatch, {"jokes": [clean, dirty, clean]})
    assert await joke_sources.dirty_joke() == "Dirty."
    fake_site(monkeypatch, {"jokes": [clean]})
    assert await joke_sources.dirty_joke() is None
    fake_site(monkeypatch, None)
    assert await joke_sources.dirty_joke() is None


def test_format_jokeapi_spoilers_the_punchline():
    two_part = {"type": "twopart", "setup": "Why?", "delivery": "Because."}
    assert joke_sources.format_jokeapi(two_part) == "Why?\n||Because.||"
    assert joke_sources.format_jokeapi({"type": "single", "joke": "Ha."}) == "Ha."
