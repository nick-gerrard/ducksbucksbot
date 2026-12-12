"""Tests for /prop."""

import discord

from ducksy.features.prop import (
    DUCK_YELLOW,
    FOOTER_TEXT,
    MODAL_TIMEOUT,
    VOTE_REACTIONS,
    Prop,
    PropModal,
)
from tests.fakes import FakeInteraction, FakeUser, call, submit_modal


async def test_prop_opens_modal_with_expected_fields():
    cog = Prop(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction()

    await call(cog.prop, i)

    assert i.response.is_done()
    assert isinstance(i.modal, PropModal)
    assert i.modal.title == "Propose a bet"
    assert i.modal.timeout == MODAL_TIMEOUT

    assert i.modal.bet.label == "What's the bet?"
    assert i.modal.bet.style == discord.TextStyle.short
    assert i.modal.bet.required is True
    assert i.modal.bet.max_length == 100

    assert i.modal.stakes.label == "Odds or stakes"
    assert i.modal.stakes.style == discord.TextStyle.short
    assert i.modal.stakes.required is True
    assert i.modal.stakes.max_length == 50
    assert i.modal.stakes.placeholder

    assert i.modal.details.label == "Details"
    assert i.modal.details.style == discord.TextStyle.paragraph
    assert i.modal.details.required is False
    assert i.modal.details.max_length == 500


async def test_prop_submit_posts_embed_and_adds_reactions():
    cog = Prop(bot=None)  # type: ignore[arg-type]
    open_interaction = FakeInteraction()
    await call(cog.prop, open_interaction)

    submit = FakeInteraction(user=FakeUser(display_name="Hammy"))
    await submit_modal(
        open_interaction.modal,
        submit,
        {
            "bet": "Ducks win by 10+",
            "stakes": "10 DucksBucks, 2 to 1",
            "details": "Regulation time only.",
        },
    )

    assert submit.deferred
    sent = submit.sent[-1]
    embed = sent.embed
    assert isinstance(embed, discord.Embed)
    assert embed.title == "🦆 New prop bet from Hammy"
    assert embed.color == discord.Color(DUCK_YELLOW)
    assert embed.footer.text == FOOTER_TEXT
    assert [(f.name, f.value) for f in embed.fields] == [
        ("Bet", "Ducks win by 10+"),
        ("Odds or stakes", "10 DucksBucks, 2 to 1"),
        ("Details", "Regulation time only."),
    ]
    assert sent.message is not None
    assert sent.message.reactions == list(VOTE_REACTIONS)


async def test_prop_submit_works_without_optional_details():
    cog = Prop(bot=None)  # type: ignore[arg-type]
    open_interaction = FakeInteraction()
    await call(cog.prop, open_interaction)

    submit = FakeInteraction(user=FakeUser(display_name="Churchy"))
    await submit_modal(
        open_interaction.modal,
        submit,
        bet="Over 50 points",
        stakes="5 DucksBucks",
    )

    sent = submit.sent[-1]
    embed = sent.embed
    assert isinstance(embed, discord.Embed)
    assert embed.title == "🦆 New prop bet from Churchy"
    assert [(f.name, f.value) for f in embed.fields] == [
        ("Bet", "Over 50 points"),
        ("Odds or stakes", "5 DucksBucks"),
    ]
    assert sent.message is not None
    assert sent.message.reactions == list(VOTE_REACTIONS)
