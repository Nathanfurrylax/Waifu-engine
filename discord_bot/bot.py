"""Bot Discord :  python -m discord_bot.bot   (variables : DISCORD_TOKEN, API_URL, BOT_API_KEY)"""
import os

import discord
from discord.ext import commands

from discord_bot.api_client import ApiClient
from discord_bot.commands.waifu import WaifuCog
from discord_bot.events.errors import on_app_command_error


class WaifuBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=commands.when_mentioned, intents=discord.Intents.default())
        self.api = ApiClient()

    async def setup_hook(self):
        await self.add_cog(WaifuCog(self, self.api))
        self.tree.on_error = on_app_command_error
        await self.tree.sync()

    async def close(self):
        await self.api.close()
        await super().close()


if __name__ == "__main__":
    WaifuBot().run(os.environ["DISCORD_TOKEN"])
