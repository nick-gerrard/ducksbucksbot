"""/joke: Duck$y tells a dad joke fetched from a free joke site."""

import random

import discord
from discord import app_commands
from discord.ext import commands

from ducksy import joke_sources

# /joke searches the dad joke site for one of these words, so the jokes stay on-brand.
KEYWORDS = ["duck", "bird", "bet", "money"]
NO_JOKE = "Come up with your own damn jokes. 🦆"


class Jokes(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="joke", description="Duck$y tells a dad joke")
    async def joke(self, interaction: discord.Interaction):
        await interaction.response.defer()  # the joke site can take a moment
        text = await joke_sources.dad_joke(random.choice(KEYWORDS))
        await interaction.followup.send(text or NO_JOKE)


async def setup(bot: commands.Bot):
    await bot.add_cog(Jokes(bot))
