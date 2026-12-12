"""Tests for /joke, with the joke site faked out."""

from ducksy import joke_sources
from ducksy.features.jokes import KEYWORDS, NO_JOKE, Jokes
from tests.fakes import FakeInteraction, call


async def test_joke_searches_a_keyword(monkeypatch):
    searched = []

    async def fake_dad_joke(term):
        searched.append(term)
        return "Quacks in the pavement."

    monkeypatch.setattr(joke_sources, "dad_joke", fake_dad_joke)
    i = FakeInteraction()
    await call(Jokes(bot=None).joke, i)  # type: ignore[arg-type]
    assert i.deferred
    assert i.text == "Quacks in the pavement."
    assert searched[0] in KEYWORDS


async def test_joke_falls_back_when_the_site_fails(monkeypatch):
    async def no_joke(term):
        return None

    monkeypatch.setattr(joke_sources, "dad_joke", no_joke)
    i = FakeInteraction()
    await call(Jokes(bot=None).joke, i)  # type: ignore[arg-type]
    assert i.text == NO_JOKE

