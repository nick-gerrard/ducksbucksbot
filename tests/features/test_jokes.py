"""Tests for /joke, covering the curated list and the faked-out joke site."""

from ducksy import joke_sources
from ducksy.features import jokes
from ducksy.features.jokes import JOKES, KEYWORDS, Jokes
from tests.fakes import FakeInteraction, call


def test_jokes_list_size_and_format():
    assert len(JOKES) >= 200
    assert len(set(JOKES)) == len(JOKES)
    for j in JOKES:
        assert isinstance(j, str)
        assert j.strip()
        assert len(j) < 300


async def test_joke_uses_list_on_list_path(monkeypatch):
    called = False

    async def fake_dad_joke(term):
        nonlocal called
        called = True
        return "Should not be fetched."

    monkeypatch.setattr(jokes.random, "random", lambda: 0.1)
    monkeypatch.setattr(joke_sources, "dad_joke", fake_dad_joke)
    i = FakeInteraction()
    await call(Jokes(bot=None).joke, i)  # type: ignore[arg-type]
    assert i.deferred
    assert not called
    assert i.text in JOKES


async def test_joke_fetches_from_site_on_fetch_path(monkeypatch):
    searched = []

    async def fake_dad_joke(term):
        searched.append(term)
        return "Quacks in the pavement."

    monkeypatch.setattr(jokes.random, "random", lambda: 0.9)
    monkeypatch.setattr(joke_sources, "dad_joke", fake_dad_joke)
    i = FakeInteraction()
    await call(Jokes(bot=None).joke, i)  # type: ignore[arg-type]
    assert i.deferred
    assert i.text == "Quacks in the pavement."
    assert searched[0] in KEYWORDS


async def test_joke_falls_back_to_list_when_site_returns_none(monkeypatch):
    async def no_joke(term):
        return None

    monkeypatch.setattr(jokes.random, "random", lambda: 0.9)
    monkeypatch.setattr(joke_sources, "dad_joke", no_joke)
    i = FakeInteraction()
    await call(Jokes(bot=None).joke, i)  # type: ignore[arg-type]
    assert i.deferred
    assert i.text in JOKES
