"""
PZ-Admin — Punto de entrada del Bot de Discord (Simplificado)
Inicializa la base de datos, carga servicios y cogs RCON, y arranca la conexión.
"""
import asyncio
import logging
import sys
from pathlib import Path
import discord
from discord import app_commands
from discord.ext import commands

from bot.config import get_config
from bot.database import init_db, get_db
from bot.services.discord_notifier import init_notifier

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(Path(__file__).parent.parent / "logs" / "pzadmin.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("pzadmin.main")


class PZAdminBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        
        super().__init__(command_prefix="pz!", intents=intents)
        self.cfg = get_config()

    def db_conn(self):
        """Retorna una conexión async a la base de datos (helper para cogs)."""
        return get_db()

    async def setup_hook(self):
        """Inicializaciones asíncronas antes de conectar a Discord."""
        # 1. Asegurar directorios de logs y DB
        Path(__file__).parent.parent.joinpath("logs").mkdir(exist_ok=True)
        Path(__file__).parent.parent.joinpath("data").mkdir(exist_ok=True)

        # 2. Inicializar base de datos
        await init_db()

        # 3. Inicializar Notificador global de Discord
        init_notifier(self)

        # 4. Cargar extensiones (servicios y cogs)
        await self.load_extension("bot.services.scheduler")
        logger.info("Servicio Scheduler cargado.")

        cogs = [
            "bot.cogs.wars",
            "bot.cogs.migrations",
            "bot.cogs.events_rp",
            "bot.cogs.server_admin",
            "bot.services.log_scanner",   # Escáner de logs PvP (automático)
        ]

        for cog in cogs:
            await self.load_extension(cog)
            logger.info(f"Cog {cog} cargado.")

    async def close(self):
        """Cierre limpio de recursos al detener el bot."""
        logger.info("Deteniendo servicios...")
        await super().close()
        logger.info("Bot desconectado exitosamente.")


bot = PZAdminBot()


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    """Manejador global de errores para comandos slash."""
    # Si el check de permisos falló y ya se respondió, ignorar
    if isinstance(error, app_commands.CheckFailure):
        if not interaction.response.is_done():
            await interaction.response.send_message(
                "❌ No tienes permisos para usar este comando.", ephemeral=True
            )
        return

    # Para cualquier otro error, responder con mensaje genérico y logear
    logger.error(f"Error en comando '{interaction.command.name if interaction.command else 'unknown'}': {error}", exc_info=error)
    mensaje = f"❌ Ocurrió un error inesperado: `{error}`"
    try:
        if interaction.response.is_done():
            await interaction.followup.send(mensaje, ephemeral=True)
        else:
            await interaction.response.send_message(mensaje, ephemeral=True)
    except Exception:
        pass


@bot.event
async def on_ready():
    logger.info(f"Bot conectado como {bot.user} (ID: {bot.user.id})")

    # Sincronizar árbol de comandos slash
    guild_id = bot.cfg["discord"]["guild_id"]
    if guild_id and guild_id > 0:
        try:
            guild = discord.Object(id=guild_id)
            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)
            logger.info(f"Sincronizados {len(synced)} comandos en servidor ID {guild_id}")
        except Exception as e:
            logger.error(f"Fallo al sincronizar comandos: {e}")
    else:
        try:
            synced = await bot.tree.sync()
            logger.info(f"Sincronizados {len(synced)} comandos globalmente.")
        except Exception as e:
            logger.error(f"Fallo al sincronizar comandos globalmente: {e}")


def main():
    token = bot.cfg["discord"]["token"]
    if token == "CAMBIAR":
        logger.critical("El token de Discord no está configurado en config.yaml.")
        sys.exit(1)
        
    try:
        asyncio.run(bot.start(token))
    except KeyboardInterrupt:
        logger.info("Interrupción recibida, apagando...")
    except Exception as e:
        logger.exception(f"Fallo fatal en ejecución del bot: {e}")


if __name__ == "__main__":
    main()
