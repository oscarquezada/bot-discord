"""
PZ-Admin — Cog de Administración del Servidor (Simplificado)
Comandos RCON de estado, mensajes broadcast y reinicio.
"""
import discord
from discord import app_commands
from discord.ext import commands
import aiosqlite
import re
from datetime import datetime

from bot.database import DB_PATH
from bot.services.rcon_client import RCONClient
from bot.utils import admin_only, channel_only, format_chile_time
from bot.config import get_config


class ServerAdmin(commands.GroupCog, name="servidor"):
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()
        self.rcon = RCONClient()


    @app_commands.command(name="estado", description="Consulta el estado actual del servidor PZ y RCON (Admin)")
    @admin_only()
    @channel_only("admin")
    async def estado(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        is_online = await self.rcon.check_connection()
        
        embed = discord.Embed(
            title="🖥️ ESTADO DEL SERVIDOR",
            color=0x2B9348 if is_online else 0xD62828,
            timestamp=datetime.utcnow()
        )

        embed.add_field(name="IP / Host", value=f"`{self.cfg['pz_server']['host']}`", inline=True)
        embed.add_field(name="Puerto RCON", value=f"`{self.cfg['pz_server']['rcon_port']}`", inline=True)
        embed.add_field(name="RCON Status", value="🟢 **Online**" if is_online else "🔴 **Offline / Inaccesible**", inline=False)

        if is_online:
            try:
                players_resp = await self.rcon.send("players")
                match = re.search(r"Players connected \((\d+)\)", players_resp)
                count = match.group(1) if match else "?"
                embed.add_field(name="👥 Jugadores Online", value=f"**{count}** conectados", inline=True)
            except Exception:
                embed.add_field(name="👥 Jugadores Online", value="Error al obtener", inline=True)

            # Obtener último reinicio
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                async with db.execute(
                    "SELECT executed_at FROM server_restarts WHERE success = 1 ORDER BY executed_at DESC LIMIT 1"
                ) as cur:
                    row = await cur.fetchone()
                    if row:
                        restart_dt = datetime.fromisoformat(row["executed_at"])
                        now = datetime.utcnow()
                        uptime_diff = now - restart_dt
                        
                        days = uptime_diff.days
                        hours, remainder = divmod(uptime_diff.seconds, 3600)
                        minutes, seconds = divmod(remainder, 60)
                        
                        uptime_str = f"{hours}h {minutes}m"
                        if days > 0:
                            uptime_str = f"{days}d " + uptime_str
                            
                        embed.add_field(name="🕒 Uptime Estimado", value=uptime_str, inline=True)
                        embed.add_field(name="🔄 Último reinicio", value=format_chile_time(restart_dt), inline=False)
                    else:
                        embed.add_field(name="🕒 Uptime Estimado", value="Desconocido (sin registro en DB)", inline=True)
        else:
            embed.add_field(name="⚠️ Alerta", value="El bot no puede comunicarse con el servidor RCON de PZ. Verifica que el servidor del juego y RCON estén activos.", inline=False)

        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="jugadores", description="Lista detallada de los jugadores conectados in-game (Admin)")
    @admin_only()
    @channel_only("admin")
    async def jugadores(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            players_resp = await self.rcon.send("players")
            if not players_resp or "Players connected (0)" in players_resp:
                await interaction.followup.send("📭 No hay jugadores conectados in-game en este momento.", ephemeral=True)
                return

            # Formatear la lista de jugadores conectados desde el output de RCON
            lines = players_resp.splitlines()
            formatted_list = []
            
            for line in lines:
                if line.strip().startswith("-"):
                    player_username = line.strip().replace("-", "").strip()
                    formatted_list.append(f"• Cuenta PZ: `{player_username}`")

            if not formatted_list:
                # Si falló el formateo, mandamos la respuesta cruda de RCON
                await interaction.followup.send(f"```\n{players_resp}\n```", ephemeral=True)
                return

            embed = discord.Embed(
                title=f"👥 JUGADORES ONLINE IN-GAME",
                description="\n".join(formatted_list),
                color=0x457B9D,
                timestamp=datetime.utcnow()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)

        except Exception as e:
            await interaction.followup.send(f"❌ Error al consultar la lista in-game vía RCON: {e}", ephemeral=True)

    @app_commands.command(name="mensaje", description="Envía un aviso visible a todos los jugadores en el chat in-game de PZ (Admin)")
    @admin_only()
    @channel_only("admin")
    async def mensaje(self, interaction: discord.Interaction, texto: str):
        await interaction.response.defer(ephemeral=True)
        try:
            clean_text = texto.replace('"', "'")
            response = await self.rcon.send(f"servermsg \"{clean_text}\"")
            await interaction.followup.send(f"✅ Mensaje enviado al servidor PZ.\nRespuesta RCON: `{response}`", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Error al enviar mensaje vía RCON: {e}", ephemeral=True)

    @app_commands.command(name="reiniciar", description="Fuerza un apagado limpio y reinicio inmediato del servidor PZ (Admin)")
    @admin_only()
    @channel_only("admin")
    async def reiniciar(self, interaction: discord.Interaction):

        scheduler_cog = self.bot.get_cog("Scheduler")
        if not scheduler_cog:
            await interaction.response.send_message("❌ El módulo Scheduler no está cargado. No se puede ejecutar el reinicio.", ephemeral=True)
            return

        await interaction.response.send_message("🔄 Iniciando secuencia de reinicio inmediato...", ephemeral=True)
        
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO server_restarts (restart_type, executed_at, success) VALUES (?, ?, ?)",
                ("manual", datetime.utcnow().isoformat(), 1)
            )
            await db.commit()

        # Ejecutar el reinicio
        self.bot.loop.create_task(scheduler_cog._execute_server_restart())


async def setup(bot):
    await bot.add_cog(ServerAdmin(bot))
