"""Tests for /joke and /dirtyjoke, with the joke sites faked out."""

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


async def test_jokes_fall_back_when_the_site_fails(monkeypatch):
    async def no_joke(*args):
        return None

    monkeypatch.setattr(joke_sources, "dad_joke", no_joke)
    monkeypatch.setattr(joke_sources, "dirty_joke", no_joke)
    cog = Jokes(bot=None)  # type: ignore[arg-type]
    for command in (cog.joke, cog.dirtyjoke):
        i = FakeInteraction()
        await call(command, i)
        assert i.text == NO_JOKE


def test_dirtyjoke_is_age_restricted():
    assert Jokes.dirtyjoke.nsfw
    assert not Jokes.joke.nsfw
