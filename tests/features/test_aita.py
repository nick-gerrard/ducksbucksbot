"""Tests for /aita, with ducksy.web faked out."""

from typing import Any

import discord
import pytest

from ducksy import web
from ducksy.features import aita
from ducksy.features.aita import (
    DATASET_URL,
    DUCK_YELLOW,
    FOOTER_TEXT,
    MAX_ATTEMPTS,
    MAX_DESCRIPTION,
    MAX_TITLE,
    NO_POST,
    NO_VERDICT,
    VERDICT_TO_EMOJI,
    VOTE_REACTIONS,
    Aita,
    VerdictView,
)
from tests.fakes import FakeInteraction, FakeReaction, FakeReactionMessage, FakeUser, call

GOOD_BODY = (
    "I promised the group chat I would play it safe this weekend, and then I put every single "
    "DucksBuck we had on a nine-leg parlay featuring three backup quarterbacks and a rain delay. "
    "Now everybody is mad at me even though it felt like an absolute lock at the time."
)


def sample_payload(
    title: str = "AITA for betting all our DucksBucks on a 9-leg parlay?",
    body: str = GOOD_BODY,
    label: str | None = "Asshole",
) -> dict[str, Any]:
    return {"rows": [{"row": {"title": title, "body": body, "label": label}}]}


async def test_aita_posts_embed_and_adds_reactions(monkeypatch):
    calls: list[tuple[str, dict[str, Any] | None]] = []

    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        calls.append((url, params))
        return sample_payload()

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert i.deferred
    assert len(calls) == 1
    assert calls[0][0] == DATASET_URL
    assert calls[0][1] is not None
    assert calls[0][1]["dataset"] == "awhall/aita_21-10_23-09"
    assert calls[0][1]["length"] == 1
    assert isinstance(calls[0][1]["offset"], int)

    sent = i.sent[-1]
    embed = sent.embed
    assert isinstance(embed, discord.Embed)
    assert embed.title == "AITA for betting all our DucksBucks on a 9-leg parlay?"
    assert embed.url is None
    assert embed.description == GOOD_BODY
    assert embed.color == discord.Color(DUCK_YELLOW)
    assert embed.footer.text == FOOTER_TEXT
    assert isinstance(sent.view, VerdictView)
    assert sent.message is not None
    assert sent.message.reactions == list(VOTE_REACTIONS)


async def test_aita_retries_bad_rows_and_uses_next_good_one(monkeypatch):
    responses: list[dict[str, Any] | None] = [
        sample_payload(body="[removed]"),
        sample_payload(title="AITA for watching PORN in the office?"),
        sample_payload(body="Too short."),
        sample_payload(title="AITA for eating the last slice?", label="Not the A-hole"),
    ]

    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        return responses.pop(0)

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert responses == []
    embed = i.sent[-1].embed
    assert isinstance(embed, discord.Embed)
    assert embed.title == "AITA for eating the last slice?"
    assert embed.description == GOOD_BODY


async def test_aita_retries_deleted_and_body_skip_word(monkeypatch):
    responses: list[dict[str, Any] | None] = [
        sample_payload(body="[deleted]"),
        sample_payload(body=GOOD_BODY + " Also something about a fetish."),
        sample_payload(title="AITA for keeping the trophy?"),
    ]

    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        return responses.pop(0)

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert responses == []
    embed = i.sent[-1].embed
    assert isinstance(embed, discord.Embed)
    assert embed.title == "AITA for keeping the trophy?"


def test_extract_story_uses_word_boundaries_for_skip_words():
    # "grape" contains "rape" as a substring, so word-boundary matching must allow it.
    story = aita.extract_story(
        sample_payload(title="AITA for eating the last grape?", body=GOOD_BODY)
    )
    assert story is not None
    assert story["title"] == "AITA for eating the last grape?"


async def test_aita_gives_up_after_four_none_responses(monkeypatch):
    attempts = 0

    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        nonlocal attempts
        attempts += 1
        return None

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert i.deferred
    assert attempts == MAX_ATTEMPTS
    assert i.text == NO_POST
    assert i.sent[-1].embed is None


async def test_aita_gives_up_after_four_bad_rows(monkeypatch):
    attempts = 0

    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        nonlocal attempts
        attempts += 1
        return sample_payload(body="[removed]")

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert i.deferred
    assert attempts == MAX_ATTEMPTS
    assert i.text == NO_POST
    assert i.sent[-1].embed is None


async def test_aita_truncates_long_title_and_description(monkeypatch):
    long_title = "A" * (MAX_TITLE + 40)
    long_body = "B" * (MAX_DESCRIPTION + 500)

    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        return sample_payload(title=long_title, body=long_body)

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    embed = i.sent[-1].embed
    assert embed.title is not None
    assert len(embed.title) == MAX_TITLE
    assert embed.title.endswith("…")
    assert embed.description is not None
    assert embed.description.endswith("…\n\n*(story trimmed)*")
    assert len(embed.description) <= 4096


@pytest.mark.parametrize(
    ("raw_label", "expected_label", "expected_emoji"),
    [
        ("Not the A-hole", "Not the A-hole", "🟢"),
        ("NOT THE A-HOLE", "Not the A-hole", "🟢"),
        ("Asshole", "Asshole", "🔴"),
        ("asshole", "Asshole", "🔴"),
        ("Everyone Sucks", "Everyone Sucks", "🟡"),
        ("everyone sucks", "Everyone Sucks", "🟡"),
        ("No A-holes here", "No A-holes Here", "🔵"),
        ("NO A-HOLES HERE", "No A-holes Here", "🔵"),
        ("Not enough info", "Not Enough Info", None),
        ("not enough info", "Not Enough Info", None),
    ],
)
def test_verdict_mapping_for_each_dataset_label(
    raw_label: str, expected_label: str, expected_emoji: str | None
):
    label = aita.verdict_label(raw_label)
    assert label == expected_label
    assert aita.format_verdict(raw_label) == f"Reddit's verdict: **{expected_label}** 🦆"
    assert VERDICT_TO_EMOJI.get(label.lower()) == expected_emoji


async def test_aita_verdict_button_reveals_and_disables(monkeypatch):
    async def fake_get_json(url: str, params: dict[str, Any] | None = None):
        return sample_payload(label="Not the A-hole")

    monkeypatch.setattr(web, "get_json", fake_get_json)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()
    await call(cog.aita, i)

    sent = i.sent[-1]
    view = sent.view
    assert isinstance(view, VerdictView)
    button = view.children[0]
    assert isinstance(button, discord.ui.Button)
    assert not button.disabled

    click = FakeInteraction()
    await view.reveal.callback(click)  # type: ignore[arg-type]

    assert "Not the A-hole" in click.text
    assert button.disabled
    assert click.sent[0].view is view  # the click edited its message to disable the button

    # Also verify None verdict fallback.
    none_view = VerdictView(None)
    click_none = FakeInteraction()
    await none_view.reveal.callback(click_none)  # type: ignore[arg-type]
    assert click_none.text == NO_VERDICT


def test_format_verdict_ignores_flairs_that_are_not_verdicts():
    assert aita.format_verdict("Not the A-hole") == "Reddit's verdict: **Not the A-hole** 🦆"
    assert aita.format_verdict("TL;DR") == aita.NO_VERDICT
    assert aita.format_verdict(None) == aita.NO_VERDICT


async def test_aita_reveal_tally_agreed_with_reddit():
    ducksy = FakeUser(id=9999, name="Duck$y", bot=True)
    humans = [FakeUser(id=n, name=f"P{n}", bot=False) for n in range(1, 5)]
    msg = FakeReactionMessage(
        reactions=[
            FakeReaction(emoji="🟢", reactors=[ducksy, humans[0], humans[1], humans[2]], me=True),
            FakeReaction(emoji="🔴", reactors=[ducksy, humans[3]], me=True),
            FakeReaction(emoji="🟡", reactors=[ducksy], me=True),
            FakeReaction(emoji="🔵", reactors=[ducksy], me=True),
        ]
    )
    view = VerdictView("Not the A-hole")
    click = FakeInteraction(message=msg)
    await view.reveal.callback(click)  # type: ignore[arg-type]

    assert "🟢 NTA 3 · 🔴 YTA 1 · 🟡 ESH 0 · 🔵 NAH 0" in click.text
    assert "**🟢 NTA** wins!" in click.text
    assert "Reddit's verdict: **Not the A-hole**" in click.text
    assert "agreed with Reddit" in click.text


async def test_aita_reveal_tally_disagreed_with_reddit():
    ducksy = FakeUser(id=9999, name="Duck$y", bot=True)
    humans = [FakeUser(id=n, name=f"P{n}", bot=False) for n in range(1, 4)]
    msg = FakeReactionMessage(
        reactions=[
            FakeReaction(emoji="🟢", reactors=[ducksy, humans[0], humans[1]], me=True),
            FakeReaction(emoji="🔴", reactors=[ducksy, humans[2]], me=True),
        ]
    )
    view = VerdictView("Asshole")
    click = FakeInteraction(message=msg)
    await view.reveal.callback(click)  # type: ignore[arg-type]

    assert "🟢 NTA 2 · 🔴 YTA 1 · 🟡 ESH 0 · 🔵 NAH 0" in click.text
    assert "Reddit's verdict: **Asshole**" in click.text
    assert "disagreed with Reddit" in click.text


async def test_aita_reveal_tally_no_votes():
    ducksy = FakeUser(id=9999, name="Duck$y", bot=True)
    msg = FakeReactionMessage(
        reactions=[FakeReaction(emoji=e, reactors=[ducksy], me=True) for e in VOTE_REACTIONS]
    )
    view = VerdictView("Asshole")
    click = FakeInteraction(message=msg)
    await view.reveal.callback(click)  # type: ignore[arg-type]

    assert "Nobody voted. Cowards. 🦆" in click.text
    assert "Reddit's verdict: **Asshole**" in click.text


async def test_aita_reveal_tally_no_verdict():
    ducksy = FakeUser(id=9999, name="Duck$y", bot=True)
    alice = FakeUser(id=1, name="Alice", bot=False)
    msg = FakeReactionMessage(
        reactions=[FakeReaction(emoji="🔴", reactors=[ducksy, alice], me=True)]
    )
    view = VerdictView(None)
    click = FakeInteraction(message=msg)
    await view.reveal.callback(click)  # type: ignore[arg-type]

    assert "🟢 NTA 0 · 🔴 YTA 1 · 🟡 ESH 0 · 🔵 NAH 0" in click.text
    assert "**🔴 YTA** wins!" in click.text
    assert NO_VERDICT in click.text
    assert "agreed with Reddit" not in click.text
    assert "disagreed with Reddit" not in click.text
