"""/ask: ask Duck$y anything (powered by ducksy.ai)."""

import discord
from discord import app_commands
from discord.ext import commands

from ducksy import ai


class Ask(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ask", description="Ask Duck$y anything (AI)")
    @app_commands.describe(question="What do you want to ask Duck$y?")
    async def ask(
        self,
        interaction: discord.Interaction,
        question: app_commands.Range[str, 1, 300],
    ):
        await interaction.response.defer()
        answer = await ai.ask(question, user_id=interaction.user.id)
        if answer is None:
            await interaction.followup.send(ai.limits_message())
            return
        await interaction.followup.send(f"**Q:** {question}\n{answer}"[:2000])


async def setup(bot: commands.Bot):
    await bot.add_cog(Ask(bot))
