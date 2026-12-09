import discord
from discord import app_commands
from discord.ext import commands

from discord_bot.api_client import ApiClient
from discord_bot.views.reco_view import RecoView, reco_embed


class WaifuCog(commands.Cog):
    def __init__(self, bot: commands.Bot, api: ApiClient):
        self.bot, self.api = bot, api

    async def _find(self, interaction, name: str):
        found = await self.api.call("GET", "/characters", interaction.user.id, params={"q": name, "limit": 5})
        return found[0] if found else None

    @app_commands.command(name="reco", description="Tes recommandations de waifus")
    @app_commands.describe(nombre="Nombre de suggestions (1-20)")
    async def reco(self, interaction: discord.Interaction, nombre: app_commands.Range[int, 1, 20] = 10):
        await interaction.response.defer(ephemeral=True)
        data = await self.api.call("GET", "/recommendations", interaction.user.id, params={"limit": nombre})
        if not data["items"]:
            return await interaction.followup.send("Aucune suggestion pour l'instant : ajoute quelques favoris avec /favori.")
        view = RecoView(self.api, interaction.user.id, data["items"])
        await interaction.followup.send(embed=reco_embed(data["items"][0], 0, len(data["items"])), view=view)

    @app_commands.command(name="favori", description="Ajouter un personnage à tes favoris")
    async def favori(self, interaction: discord.Interaction, nom: str):
        await interaction.response.defer(ephemeral=True)
        ch = await self._find(interaction, nom)
        if not ch:
            return await interaction.followup.send("Personnage introuvable.")
        await self.api.call("POST", f"/favorites/{ch['id']}", interaction.user.id)
        await interaction.followup.send(f"❤️ **{ch['name']}** ajouté à tes favoris.")

    @app_commands.command(name="note", description="Noter un personnage de 1 à 10")
    async def note(self, interaction: discord.Interaction, nom: str, note: app_commands.Range[int, 1, 10]):
        await interaction.response.defer(ephemeral=True)
        ch = await self._find(interaction, nom)
        if not ch:
            return await interaction.followup.send("Personnage introuvable.")
        await self.api.call("POST", f"/ratings/{ch['id']}", interaction.user.id, json={"score": note})
        await interaction.followup.send(f"**{ch['name']}** : {note}/10 enregistré.")

    @app_commands.command(name="profil", description="Ce que le moteur a appris de tes goûts")
    async def profil(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        p = await self.api.call("GET", "/preferences/profile", interaction.user.id)
        top = ", ".join(t["trait"].split(":")[1].replace("_", " ") for t in p["top_traits"][:6]) or "pas encore assez de données"
        e = discord.Embed(title="Ton profil de goûts", color=0x8B5CF6)
        e.add_field(name="Signaux", value=str(p["n_signals"]))
        e.add_field(name="Maturité", value=f"{p['maturity'] * 100:.0f} %")
        e.add_field(name="Traits appréciés", value=top, inline=False)
        await interaction.followup.send(embed=e)
