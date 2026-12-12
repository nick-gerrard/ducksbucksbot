"""/aita: Duck$y posts a random r/AmItheAsshole story for the group to judge."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ducksy import reddit
from ducksy.storage import Store

log = logging.getLogger(__name__)

DUCK_YELLOW = 0xF1C40F
MAX_TITLE = 256
MAX_DESCRIPTION = 3500
MAX_SEEN_IDS = 200
VIEW_TIMEOUT = 30 * 60

VOTE_REACTIONS = ("🟢", "🔴", "🟡", "🔵")
FOOTER_TEXT = "🟢 NTA · 🔴 YTA · 🟡 ESH · 🔵 NAH  - vote below"
NO_POST = "Reddit won't talk to me right now. Go judge your friends instead. 🦆"
NO_VERDICT = "Reddit hasn't ruled yet. You're the jury. 🦆"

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


def truncate_title(title: str) -> str:
    if len(title) <= MAX_TITLE:
        return title
    return title[: MAX_TITLE - 1].rstrip() + "…"


def format_description(text: str, url: str) -> str:
    if len(text) <= MAX_DESCRIPTION:
        return text
    snippet = text[: MAX_DESCRIPTION - 1].rstrip() + "…"
    return f"{snippet}\n\n[Read the rest on Reddit]({url})"


def format_verdict(verdict: str | None) -> str:
    if not verdict or not verdict.strip():
        return NO_VERDICT
    # Unjudged posts can carry other flairs (e.g. "TL;DR", "Update"); those aren't verdicts.
    label = VERDICT_LABELS.get(verdict.strip().lower())
    if label is None:
        return NO_VERDICT
    return f"Reddit's verdict: **{label}** 🦆"


class VerdictView(discord.ui.View):
    def __init__(self, verdict: str | None):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.verdict = verdict
        self.message: discord.WebhookMessage | None = None

    @discord.ui.button(label="Reveal Reddit's verdict", style=discord.ButtonStyle.secondary)
    async def reveal(self, interaction: discord.Interaction, button: discord.ui.Button):
        button.disabled = True
        await interaction.response.send_message(format_verdict(self.verdict))
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException as err:
                log.warning("aita: failed to disable verdict button: %s", err)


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
        view.message = message

        try:
            for emoji in VOTE_REACTIONS:
                await message.add_reaction(emoji)
        except discord.HTTPException as err:
            log.warning("aita: failed to add vote reactions: %s", err)


async def setup(bot: commands.Bot):
    await bot.add_cog(Aita(bot))
