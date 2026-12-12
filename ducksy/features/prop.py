"""/prop: propose a custom bet using a Discord pop-up form."""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

log = logging.getLogger(__name__)

DUCK_YELLOW = 0xF1C40F
MODAL_TIMEOUT = 600  # 10 minutes
VOTE_REACTIONS = ("🟢", "🔴")
FOOTER_TEXT = "🟢 Take it · 🔴 Pass"


class PropModal(discord.ui.Modal, title="Propose a bet"):
    bet = discord.ui.TextInput(
        label="What's the bet?",
        style=discord.TextStyle.short,
        required=True,
        max_length=100,
    )
    stakes = discord.ui.TextInput(
        label="Odds or stakes",
        style=discord.TextStyle.short,
        required=True,
        max_length=50,
        placeholder="10 DucksBucks, 2 to 1",
    )
    details = discord.ui.TextInput(
        label="Details",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=500,
    )

    def __init__(self) -> None:
        super().__init__(timeout=MODAL_TIMEOUT)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        bet = self.bet.value.strip()
        stakes = self.stakes.value.strip()
        details = self.details.value.strip()

        embed = discord.Embed(
            title=f"🦆 New prop bet from {interaction.user.display_name}",
            color=DUCK_YELLOW,
        )
        embed.add_field(name="Bet", value=bet, inline=False)
        embed.add_field(name="Odds or stakes", value=stakes, inline=False)
        if details:
            embed.add_field(name="Details", value=details, inline=False)
        embed.set_footer(text=FOOTER_TEXT)

        await interaction.response.defer()
        message = await interaction.followup.send(embed=embed, wait=True)

        try:
            for emoji in VOTE_REACTIONS:
                await message.add_reaction(emoji)
        except discord.HTTPException as err:
            log.warning("prop: failed to add vote reactions: %s", err)


class Prop(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="prop", description="Propose a custom bet with a pop-up form")
    async def prop(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(PropModal())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Prop(bot))
