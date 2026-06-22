"""
PZ-Admin — Cog de Hordas (Inmersivo)
El admin escribe el mensaje tal como quiere que aparezca,
y el bot lo publica en el canal de hordas con su propio usuario.
Sin etiquetas, sin campos extra, sin meta-información.
"""
import discord
from discord import app_commands
from discord.ext import commands

from bot.utils import admin_only, channel_only
from bot.config import get_config
from bot.services.discord_notifier import get_notifier


class Migrations(commands.GroupCog, name="horda"):
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()

    @app_commands.command(
        name="anunciar",
        description="[Admin] El bot publica tu mensaje en el canal de hordas tal como lo escribiste."
    )
    @app_commands.describe(
        mensaje="El texto exacto que quieres que publique el bot."
    )
    @admin_only()
    @channel_only("admin")
    async def anunciar(self, interaction: discord.Interaction, mensaje: str):
        await interaction.response.defer(ephemeral=True)

        notifier = get_notifier()

        horde_channel_id = self.cfg.get("channels", {}).get("migrations", 0)
        canal = None
        if horde_channel_id:
            canal = self.bot.get_channel(int(horde_channel_id))
        if not canal:
            canal = await notifier._get_fallback_channel()

        if not canal:
            await interaction.followup.send(
                "❌ No se encontró el canal de hordas. Configura `channels.migrations` en config.yaml.",
                ephemeral=True
            )
            return

        await canal.send(mensaje)

        await interaction.followup.send(
            f"✅ Mensaje publicado en {canal.mention}.",
            ephemeral=True
        )


async def setup(bot):
    await bot.add_cog(Migrations(bot))
