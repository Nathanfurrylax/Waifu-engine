import discord

from discord_bot.api_client import ApiClient

COLORS = {"direct": 0x3B82F6, "similar_discovery": 0x22C55E, "free_exploration": 0xF97316}
LABELS = {"direct": "Très proche de tes goûts", "similar_discovery": "Découverte voisine", "free_exploration": "Exploration libre"}


def reco_embed(item: dict, index: int, total: int) -> discord.Embed:
    ch = item["character"]
    e = discord.Embed(title=ch["name"], description=(ch.get("description") or "")[:300],
                      color=COLORS.get(item["category"], 0x888888))
    e.add_field(name="Compatibilité", value=f"{item['compatibility']:.0f} %")
    e.add_field(name="Confiance", value=f"{item['confidence']:.0f} %")
    e.add_field(name="Type", value=LABELS.get(item["category"], item["category"]))
    if item.get("text"):
        e.add_field(name="Pourquoi ?", value="\n".join("• " + t for t in item["text"][:4]), inline=False)
    if ch.get("image_url"):
        e.set_thumbnail(url=ch["image_url"])
    e.set_footer(text=f"{index + 1}/{total}")
    return e


class RecoView(discord.ui.View):
    """Navigation + actions. Seul l'utilisateur qui a lancé la commande peut cliquer."""

    def __init__(self, api: ApiClient, owner_id: int, items: list):
        super().__init__(timeout=600)
        self.api, self.owner_id, self.items, self.i = api, owner_id, items, 0

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Ces boutons sont réservés à l'auteur de la commande.", ephemeral=True)
            return False
        return True

    def current(self) -> dict:
        return self.items[self.i]

    async def _show(self, interaction: discord.Interaction):
        await interaction.response.edit_message(embed=reco_embed(self.current(), self.i, len(self.items)), view=self)

    async def _act(self, interaction, method, path, **kw):
        try:
            await self.api.call(method, path, interaction.user.id, **kw)
        except Exception as exc:
            return await interaction.response.send_message(f"Erreur : {exc}", ephemeral=True)
        self.items.pop(self.i)
        if not self.items:
            self.stop()
            return await interaction.response.edit_message(content="Plus de suggestions : relance /reco.", embed=None, view=None)
        self.i %= len(self.items)
        await self._show(interaction)

    @discord.ui.button(label="Favori", emoji="❤️", style=discord.ButtonStyle.success)
    async def fav(self, interaction, _):
        await self._act(interaction, "POST", f"/favorites/{self.current()['character_id']}")

    @discord.ui.button(label="J'aime", emoji="👍", style=discord.ButtonStyle.primary)
    async def like(self, interaction, _):
        await self._act(interaction, "POST", f"/feedback/{self.current()['character_id']}", json={"value": "like"})

    @discord.ui.button(label="Pas intéressé", emoji="🚫", style=discord.ButtonStyle.danger)
    async def skip(self, interaction, _):
        await self._act(interaction, "POST", f"/feedback/{self.current()['character_id']}", json={"value": "not_interested"})

    @discord.ui.button(label="Suivant", emoji="➡️", style=discord.ButtonStyle.secondary)
    async def nxt(self, interaction, _):
        self.i = (self.i + 1) % len(self.items)
        await self._show(interaction)
