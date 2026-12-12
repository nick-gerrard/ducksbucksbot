"""Tests for /aita, with Reddit faked out."""

from typing import Any

import discord

from ducksy import reddit
from ducksy.features import aita
from ducksy.features.aita import (
    DUCK_YELLOW,
    FOOTER_TEXT,
    MAX_DESCRIPTION,
    MAX_SEEN_IDS,
    MAX_TITLE,
    NO_POST,
    NO_VERDICT,
    VOTE_REACTIONS,
    Aita,
    VerdictView,
)
from ducksy.storage import Store
from tests.fakes import FakeInteraction, FakeReaction, FakeReactionMessage, FakeUser, call


def sample_post(**overrides: Any) -> dict[str, Any]:
    post: dict[str, Any] = {
        "id": "post1",
        "title": "AITA for betting all our DucksBucks on a 9-leg parlay?",
        "text": "It felt like a lock.",
        "url": "https://www.reddit.com/r/AmItheAsshole/comments/post1/parlay/",
        "verdict": "Asshole",
    }
    post.update(overrides)
    return post


async def test_aita_posts_embed_and_adds_reactions(monkeypatch):
    async def fake_random(exclude: set[str]):
        return sample_post()

    monkeypatch.setattr(reddit, "random_aita_post", fake_random)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert i.deferred
    sent = i.sent[-1]
    embed = sent.embed
    assert isinstance(embed, discord.Embed)
    assert embed.title == "AITA for betting all our DucksBucks on a 9-leg parlay?"
    assert embed.url == "https://www.reddit.com/r/AmItheAsshole/comments/post1/parlay/"
    assert embed.description == "It felt like a lock."
    assert embed.color == discord.Color(DUCK_YELLOW)
    assert embed.footer.text == FOOTER_TEXT
    assert isinstance(sent.view, VerdictView)
    assert sent.message is not None
    assert sent.message.reactions == list(VOTE_REACTIONS)


async def test_aita_truncates_long_title_and_description(monkeypatch):
    long_title = "A" * (MAX_TITLE + 40)
    long_text = "B" * (MAX_DESCRIPTION + 500)
    url = "https://www.reddit.com/r/AmItheAsshole/comments/long1/story/"

    async def fake_random(exclude: set[str]):
        return sample_post(id="long1", title=long_title, text=long_text, url=url)

    monkeypatch.setattr(reddit, "random_aita_post", fake_random)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    embed = i.sent[-1].embed
    assert embed.title is not None
    assert len(embed.title) == MAX_TITLE
    assert embed.title.endswith("…")
    assert embed.description is not None
    assert embed.description.endswith(f"…\n\n[Read the rest on Reddit]({url})")
    assert len(embed.description) <= 4096


async def test_aita_handles_reddit_failure(monkeypatch):
    async def fake_random(exclude: set[str]):
        return None

    monkeypatch.setattr(reddit, "random_aita_post", fake_random)
    cog = Aita(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.aita, i)

    assert i.deferred
    assert i.text == NO_POST
    assert i.sent[-1].embed is None


async def test_aita_tracks_and_caps_exclude_ids(monkeypatch):
    seen_calls: list[set[str]] = []
    posts = [sample_post(id="p1"), sample_post(id="p2")]

    async def fake_random(exclude: set[str]):
        seen_calls.append(set(exclude))
        return posts.pop(0)

    monkeypatch.setattr(reddit, "random_aita_post", fake_random)
    cog = Aita(bot=None)  # type: ignore[arg-type]

    # Pre-seed MAX_SEEN_IDS old IDs to verify the cap.
    store = Store("aita")
    store.save({"seen": [f"old{n}" for n in range(MAX_SEEN_IDS)]})

    await call(cog.aita, FakeInteraction())
    await call(cog.aita, FakeInteraction())

    assert "old0" in seen_calls[0]
    assert "p1" not in seen_calls[0]
    assert "p1" in seen_calls[1]
    assert "old0" not in seen_calls[1]

    saved = store.load()["seen"]
    assert len(saved) == MAX_SEEN_IDS
    assert saved[-2:] == ["p1", "p2"]


async def test_aita_verdict_button_reveals_and_disables(monkeypatch):
    async def fake_random(exclude: set[str]):
        return sample_post(verdict="Not the A-hole")

    monkeypatch.setattr(reddit, "random_aita_post", fake_random)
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
