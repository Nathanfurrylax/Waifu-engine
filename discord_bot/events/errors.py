import discord
from discord import app_commands

from discord_bot.api_client import ApiError


async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    original = getattr(error, "original", error)
    msg = f"Erreur API ({original.status}) : {original.detail}" if isinstance(original, ApiError) \
        else "Une erreur est survenue, réessaie plus tard."
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)
