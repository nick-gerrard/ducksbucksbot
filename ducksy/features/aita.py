"""/aita: Duck$y posts a random r/AmItheAsshole story for the group to judge."""

from __future__ import annotations

import logging
import random
import re
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from ducksy import reactions, web

log = logging.getLogger(__name__)

DATASET_URL = "https://datasets-server.huggingface.co/rows"
DATASET_PARAMS: dict[str, str | int | float] = {
    "dataset": "awhall/aita_21-10_23-09",
    "config": "default",
    "split": "train",
    "length": 1,
}
DATASET_ROWS = 210_151  # from num_rows_total; if the dataset grows we just miss the new rows
MAX_ATTEMPTS = 4
MIN_BODY_LENGTH = 200
REMOVED_BODIES = {"[removed]", "[deleted]"}

# The archive has no NSFW flag, so skip obviously sexual or graphic stories.
SKIP_WORDS = {
    "bdsm",
    "fetish",
    "genitals",
    "incest",
    "masturbate",
    "masturbating",
    "molest",
    "molested",
    "orgasm",
    "penis",
    "porn",
    "pornography",
    "rape",
    "raped",
    "vagina",
}
SKIP_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in sorted(SKIP_WORDS)) + r")\b",
    re.IGNORECASE,
)

DUCK_YELLOW = 0xF1C40F
MAX_TITLE = 256
MAX_DESCRIPTION = 3500

VOTE_REACTIONS = ("🟢", "🔴", "🟡", "🔵")
VOTE_LABELS = {
    "🟢": "NTA",
    "🔴": "YTA",
    "🟡": "ESH",
    "🔵": "NAH",
}
FOOTER_TEXT = "🟢 NTA · 🔴 YTA · 🟡 ESH · 🔵 NAH · from the r/AmItheAsshole archive (2021–23)"
NO_POST = "The story vault is jammed. Go judge your friends instead. 🦆"
NO_VERDICT = "Reddit hasn't ruled yet. You're the jury. 🦆"
NO_VOTES = "Nobody voted. Cowards. 🦆"

VERDICT_LABELS = {
    "nta": "Not the A-hole",
    "not the a-hole": "Not the A-hole",
    "yta": "Asshole",
    "asshole": "Asshole",
    "you're the a-hole": "Asshole",
    "esh": "Everyone Sucks",
    "everyone sucks": "Everyone Sucks",
    "everyone sucks here": "Everyone Sucks",
    "nah": "No A-holes Here",
    "no a-holes here": "No A-holes Here",
    "info": "Not Enough Info",
    "not enough info": "Not Enough Info",
}

VERDICT_TO_EMOJI = {
    "not the a-hole": "🟢",
    "asshole": "🔴",
    "everyone sucks": "🟡",
    "no a-holes here": "🔵",
}


def extract_story(payload: Any) -> dict[str, str | None] | None:
    """Return a clean story dict from a datasets-server response, or None if unusable."""
    if not isinstance(payload, dict):
        return None
    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        return None
    first = rows[0]
    row = first.get("row") if isinstance(first, dict) else None
    if not isinstance(row, dict):
        return None

    raw_title = row.get("title")
    raw_body = row.get("body")
    if not isinstance(raw_title, str) or not isinstance(raw_body, str):
        return None

    title = raw_title.strip()
    body = raw_body.strip()
    if not title or not body:
        return None
    if body.lower() in REMOVED_BODIES or len(body) < MIN_BODY_LENGTH:
        return None
    if SKIP_PATTERN.search(title) or SKIP_PATTERN.search(body):
        return None

    raw_label = row.get("label")
    verdict = raw_label.strip() if isinstance(raw_label, str) and raw_label.strip() else None
    return {"title": title, "body": body, "verdict": verdict}


async def fetch_story() -> dict[str, str | None] | None:
    """Try up to MAX_ATTEMPTS random rows from the archive and return the first usable story."""
    for _ in range(MAX_ATTEMPTS):
        offset = random.randrange(DATASET_ROWS)
        payload = await web.get_json(DATASET_URL, {**DATASET_PARAMS, "offset": offset})
        story = extract_story(payload)
        if story is not None:
            return story
    return None


def truncate_title(title: str) -> str:
    if len(title) <= MAX_TITLE:
        return title
    return title[: MAX_TITLE - 1].rstrip() + "…"


def format_description(text: str) -> str:
    if len(text) <= MAX_DESCRIPTION:
        return text
    return text[: MAX_DESCRIPTION - 1].rstrip() + "…\n\n*(story trimmed)*"


def verdict_label(verdict: str | None) -> str | None:
    if not verdict or not verdict.strip():
        return None
    # Unjudged posts can carry other flairs (e.g. "TL;DR", "Update"); those aren't verdicts.
    return VERDICT_LABELS.get(verdict.strip().lower())


def format_verdict(verdict: str | None) -> str:
    label = verdict_label(verdict)
    if label is None:
        return NO_VERDICT
    return f"Reddit's verdict: **{label}** 🦆"


def format_reveal(verdict: str | None, counts: dict[str, int] | None) -> str:
    if counts is None:
        return format_verdict(verdict)

    if sum(counts.values()) == 0:
        return f"{NO_VOTES}\n{format_verdict(verdict)}"

    tally_text = reactions.format_tally(counts, VOTE_LABELS)
    group_winner = reactions.winner(counts)
    if group_winner is not None:
        group_line = (
            f"The group's vote: {tally_text} — **{group_winner} {VOTE_LABELS[group_winner]}** wins!"
        )
    else:
        group_line = f"The group's vote: {tally_text} — **It's a tie!**"

    label = verdict_label(verdict)
    if label is None:
        return f"{group_line}\n{NO_VERDICT}"

    verdict_line = f"Reddit's verdict: **{label}**"
    reddit_emoji = VERDICT_TO_EMOJI.get(label.lower())
    if reddit_emoji is None:
        return f"{group_line}\n{verdict_line} 🦆"
    if group_winner is None:
        comparison = "The jury is hung — Reddit broke the tie. 🦆"
    elif group_winner == reddit_emoji:
        comparison = "The group agreed with Reddit! Great minds (and degenerates) think alike. 🦆"
    else:
        comparison = (
            "The group disagreed with Reddit! Duck$y trusts the crew over strangers on the "
            "internet. 🦆"
        )
    return f"{group_line}\n{verdict_line}\n{comparison}"


class VerdictView(discord.ui.View):
    def __init__(self, verdict: str | None):
        # No timeout: the button keeps working until the bot restarts (a timed-out button would
        # just say "interaction failed").
        super().__init__(timeout=None)
        self.verdict = verdict

    @discord.ui.button(label="Reveal Reddit's verdict", style=discord.ButtonStyle.secondary)
    async def reveal(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Disable the button through this click's own interaction: the original /aita
        # interaction's token expires after 15 minutes, so editing through it would fail.
        button.disabled = True
        await interaction.response.edit_message(view=self)

        counts: dict[str, int] | None = None
        if interaction.message is not None:
            try:
                fresh = await interaction.message.fetch()
                counts = await reactions.tally(fresh, VOTE_REACTIONS)
            except discord.HTTPException as err:
                log.warning("aita: failed to fetch message for tally: %s", err)

        await interaction.followup.send(format_reveal(self.verdict, counts))


class Aita(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="aita",
        description="Duck$y finds a random Am I The Asshole post for you to judge",
    )
    async def aita(self, interaction: discord.Interaction):
        await interaction.response.defer()
        story = await fetch_story()
        if story is None:
            await interaction.followup.send(NO_POST)
            return

        embed = discord.Embed(
            title=truncate_title(str(story["title"])),
            description=format_description(str(story["body"])),
            color=DUCK_YELLOW,
        )
        embed.set_footer(text=FOOTER_TEXT)

        view = VerdictView(story.get("verdict"))
        message = await interaction.followup.send(embed=embed, view=view, wait=True)

        try:
            for emoji in VOTE_REACTIONS:
                await message.add_reaction(emoji)
        except discord.HTTPException as err:
            log.warning("aita: failed to add vote reactions: %s", err)


async def setup(bot: commands.Bot):
    await bot.add_cog(Aita(bot))
