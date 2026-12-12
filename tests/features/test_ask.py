"""Tests for /ask with ducksy.ai.ask faked out."""

from ducksy import ai
from ducksy.features.ask import Ask
from tests.fakes import FakeInteraction, FakeUser, call


async def test_ask_replies_with_question_and_answer(monkeypatch):
    seen: list[tuple[str, int]] = []

    async def fake_ask(prompt: str, *, user_id: int, instructions: str = "") -> str | None:
        seen.append((prompt, user_id))
        return "Bet the over, quack!"

    monkeypatch.setattr(ai, "ask", fake_ask)

    cog = Ask(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction(user=FakeUser(id=555))
    await call(cog.ask, i, "Should I parlay?")

    assert i.deferred
    assert seen == [("Should I parlay?", 555)]
    assert i.text == "**Q:** Should I parlay?\nBet the over, quack!"


async def test_ask_uses_limits_message_when_ai_returns_none(monkeypatch):
    async def fake_ask(prompt: str, *, user_id: int, instructions: str = "") -> str | None:
        return None

    monkeypatch.setattr(ai, "ask", fake_ask)

    cog = Ask(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()
    await call(cog.ask, i, "Hello?")

    assert i.deferred
    assert i.text == ai.limits_message()
