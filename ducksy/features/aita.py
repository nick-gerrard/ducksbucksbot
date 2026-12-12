"""/aita: Duck$y posts a random r/AmItheAsshole story for the group to judge."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ducksy import reactions, reddit
from ducksy.storage import Store

log = logging.getLogger(__name__)

DUCK_YELLOW = 0xF1C40F
MAX_TITLE = 256
MAX_DESCRIPTION = 3500
MAX_SEEN_IDS = 200

VOTE_REACTIONS = ("🟢", "🔴", "🟡", "🔵")
VOTE_LABELS = {
    "🟢": "NTA",
    "🔴": "YTA",
    "🟡": "ESH",
    "🔵": "NAH",
}
FOOTER_TEXT = "🟢 NTA · 🔴 YTA · 🟡 ESH · 🔵 NAH  - vote below"
NO_POST = "Reddit won't talk to me right now. Go judge your friends instead. 🦆"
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
    "Not the A-hole": "🟢",
    "Asshole": "🔴",
    "Everyone Sucks": "🟡",
    "No A-holes Here": "🔵",
}


def truncate_title(title: str) -> str:
    if len(title) <= MAX_TITLE:
        return title
    return title[: MAX_TITLE - 1].rstrip() + "…"


def format_description(text: str, url: str) -> str:
    if len(text) <= MAX_DESCRIPTION:
        return text
    snippet = text[: MAX_DESCRIPTION - 1].rstrip() + "…"
    return f"{snippet}\n\n[Read the rest on Reddit]({url})"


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
    reddit_emoji = VERDICT_TO_EMOJI.get(label)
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
        self.store = Store("aita")

    @app_commands.command(
        name="aita",
        description="Duck$y finds a random Am I The Asshole post for you to judge",
    )
    async def aita(self, interaction: discord.Interaction):
        await interaction.response.defer()
        data = self.store.load()
        seen = [str(item) for item in data.get("seen", []) if isinstance(item, str)]
        post = await reddit.random_aita_post(set(seen))
        if post is None:
            await interaction.followup.send(NO_POST)
            return

        post_id = str(post["id"])
        seen = [item for item in seen if item != post_id]
        seen.append(post_id)
        data["seen"] = seen[-MAX_SEEN_IDS:]
        self.store.save(data)

        url = str(post["url"])
        embed = discord.Embed(
            title=truncate_title(str(post["title"])),
            url=url,
            description=format_description(str(post["text"]), url),
            color=DUCK_YELLOW,
        )
        embed.set_footer(text=FOOTER_TEXT)

        view = VerdictView(post.get("verdict"))
        message = await interaction.followup.send(embed=embed, view=view, wait=True)

        try:
            for emoji in VOTE_REACTIONS:
                await message.add_reaction(emoji)
        except discord.HTTPException as err:
            log.warning("aita: failed to add vote reactions: %s", err)


async def setup(bot: commands.Bot):
    await bot.add_cog(Aita(bot))
