"""Tests for ducksy.reactions."""

from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import discord

from ducksy import reactions
from tests.fakes import FakeRawReactionPayload, FakeReaction, FakeReactionMessage, FakeUser


def fake_bot(bot_id: int | None = 9999) -> Any:
    user = FakeUser(id=bot_id, name="Duck$y", bot=True) if bot_id is not None else None
    return SimpleNamespace(user=user)


def test_is_vote_on_duckys_message_cases():
    bot = fake_bot(9999)
    human = FakeUser(id=101, name="Hammy", bot=False)
    other_bot = FakeUser(id=202, name="OtherBot", bot=True)

    # Own message + human reactor -> True
    payload = FakeRawReactionPayload(user_id=human.id, message_author_id=9999, member=human)
    assert reactions.is_vote_on_duckys_message(payload, bot) is True  # type: ignore[arg-type]

    # Own message + member=None (e.g. uncached) + non-Duck$y user -> True
    payload_no_member = FakeRawReactionPayload(
        user_id=human.id, message_author_id=9999, member=None
    )
    assert reactions.is_vote_on_duckys_message(payload_no_member, bot) is True  # type: ignore[arg-type]

    # Message authored by someone else -> False
    other_msg = FakeRawReactionPayload(user_id=human.id, message_author_id=5555, member=human)
    assert reactions.is_vote_on_duckys_message(other_msg, bot) is False  # type: ignore[arg-type]

    # message_author_id is None (e.g. reaction_remove) -> False
    none_author = FakeRawReactionPayload(user_id=human.id, message_author_id=None, member=human)
    assert reactions.is_vote_on_duckys_message(none_author, bot) is False  # type: ignore[arg-type]

    # Bot reactor -> False
    bot_reactor = FakeRawReactionPayload(
        user_id=other_bot.id, message_author_id=9999, member=other_bot
    )
    assert reactions.is_vote_on_duckys_message(bot_reactor, bot) is False  # type: ignore[arg-type]

    # Duck$y itself -> False (even if member is None)
    self_reactor = FakeRawReactionPayload(user_id=9999, message_author_id=9999, member=None)
    assert reactions.is_vote_on_duckys_message(self_reactor, bot) is False  # type: ignore[arg-type]

    # Bot not logged in (bot.user is None) -> False
    assert reactions.is_vote_on_duckys_message(payload, fake_bot(None)) is False  # type: ignore[arg-type]


async def test_tally_excludes_bots_and_keeps_emoji_order():
    ducksy = FakeUser(id=9999, name="Duck$y", bot=True)
    other_bot = FakeUser(id=8888, name="HelperBot", bot=True)
    alice = FakeUser(id=1, name="Alice", bot=False)
    bob = FakeUser(id=2, name="Bob", bot=False)
    charlie = FakeUser(id=3, name="Charlie", bot=False)

    # Reactions on the message are in a different order than requested, with an extra emoji
    # and one requested emoji ("🔵") missing completely.
    message = FakeReactionMessage(
        reactions=[
            FakeReaction(emoji="🔴", reactors=[ducksy, alice], me=True),
            FakeReaction(emoji="🔥", reactors=[alice, bob], me=False),
            FakeReaction(emoji="🟢", reactors=[ducksy, other_bot, alice, bob, charlie], me=True),
            FakeReaction(emoji="🟡", reactors=[ducksy], me=True),
        ]
    )

    counts = await reactions.tally(message, ("🟢", "🔴", "🟡", "🔵"))  # type: ignore[arg-type]
    assert list(counts.keys()) == ["🟢", "🔴", "🟡", "🔵"]
    assert counts == {"🟢": 3, "🔴": 1, "🟡": 0, "🔵": 0}


async def test_tally_caps_users_per_emoji():
    many_humans = [FakeUser(id=i, name=f"User{i}", bot=False) for i in range(600)]
    message = FakeReactionMessage(reactions=[FakeReaction(emoji="🟢", reactors=many_humans)])

    counts = await reactions.tally(message, ["🟢"])  # type: ignore[arg-type]
    assert counts == {"🟢": reactions.MAX_USERS_PER_EMOJI}


async def test_tally_falls_back_on_http_exception():
    class BrokenReaction:
        def __init__(self, emoji: str, count: int, me: bool):
            self.emoji = emoji
            self.count = count
            self.me = me

        async def users(self, *, limit: int | None = None) -> AsyncIterator[FakeUser]:
            response = SimpleNamespace(status=429, reason="Too Many Requests")
            raise discord.HTTPException(response, "rate limited")  # type: ignore[arg-type]
            yield  # pragma: no cover

    message = SimpleNamespace(
        reactions=[
            BrokenReaction("🟢", count=4, me=True),
            BrokenReaction("🔴", count=2, me=False),
        ]
    )

    counts = await reactions.tally(message, ("🟢", "🔴", "🟡"))  # type: ignore[arg-type]
    assert counts == {"🟢": 3, "🔴": 2, "🟡": 0}


def test_format_tally():
    counts = {"🟢": 3, "🔴": 1, "🟡": 0, "🔵": 0}
    labels = {"🟢": "NTA", "🔴": "YTA", "🟡": "ESH", "🔵": "NAH"}
    assert reactions.format_tally(counts, labels) == "🟢 NTA 3 · 🔴 YTA 1 · 🟡 ESH 0 · 🔵 NAH 0"
    assert reactions.format_tally({"🔥": 5}, {}) == "🔥 5"


def test_winner():
    assert reactions.winner({"🟢": 3, "🔴": 1, "🟡": 0}) == "🟢"
    assert reactions.winner({"🟢": 2, "🔴": 2, "🟡": 0}) is None
    assert reactions.winner({"🟢": 0, "🔴": 0}) is None
    assert reactions.winner({}) is None
