"""
PZ-Admin — Cog de Guerras (Simplificado)
Comandos para declarar guerras en texto plano y consultar su estado.
"""
import discord
from discord import app_commands
from discord.ext import commands
import aiosqlite
from datetime import datetime
import pytz

from bot.database import DB_PATH, get_active_wars, get_war_by_id
from bot.services.war_manager import WarManager
from bot.utils import admin_only, admin_or_leader, channel_only, format_chile_time, to_chile_time, is_admin
from bot.config import get_config


class Wars(commands.GroupCog, name="guerra"):
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()

    @app_commands.command(name="registrar_miembro", description="Asocia un jugador del juego a una facción determinada (Admin)")
    @admin_only()
    @channel_only("admin")
    async def registrar_miembro(self, interaction: discord.Interaction, nombre_personaje: str, nombre_faccion: str):
        wm = WarManager(self.bot)
        await wm.register_faction_member(nombre_personaje, nombre_faccion)
        await interaction.response.send_message(f"✅ Registrado: Jugador **{nombre_personaje}** ahora pertenece a la facción **{nombre_faccion}**.", ephemeral=True)

    @app_commands.command(name="declarar", description="Declara una guerra entre dos facciones (Admin o Líder de Facción)")
    @admin_or_leader()
    @channel_only("wars")
    async def declarar(self, interaction: discord.Interaction, mi_faccion: str, faccion_enemiga: str, motivo: str):
        await interaction.response.defer(ephemeral=True)
        
        wm = WarManager(self.bot)
        try:
            res = await wm.declare_war(
                attacker_name=mi_faccion,
                defender_name=faccion_enemiga,
                reason=motivo,
                declared_by_id=str(interaction.user.id)
            )

            chile_tz = pytz.timezone("America/Santiago")
            prep_end_chile = res["prep_end"].replace(tzinfo=pytz.utc).astimezone(chile_tz)

            embed = discord.Embed(
                title="✅ Guerra Declarada",
                description="El estado de hostilidad ha sido registrado con éxito.",
                color=0x2B9348
            )
            embed.add_field(name="Atacante", value=res["attacker_name"], inline=True)
            embed.add_field(name="Defensor", value=res["defender_name"], inline=True)
            embed.add_field(name="Fin Preparación", value=prep_end_chile.strftime("%d/%m/%Y %H:%M (Chile)"), inline=False)

            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Error al declarar guerra: {e}", ephemeral=True)

    @app_commands.command(name="estado", description="Muestra las guerras activas o en preparación en este momento")
    @channel_only("wars")
    async def estado(self, interaction: discord.Interaction):
        wars = await get_active_wars()
        if not wars:
            await interaction.response.send_message("🕊️ No hay guerras activas ni en preparación en este momento.")
            return

        embed = discord.Embed(
            title="⚔️ ESTADO DE GUERRAS",
            description="Conflictos formales vigentes en el servidor.",
            color=0xD62828
        )

        for w in wars:
            status_label = "⏳ EN PREPARACIÓN" if w["status"] == "preparing" else "🔥 ACTIVA"
            end_time = datetime.fromisoformat(w["prep_end_at"] if w["status"] == "preparing" else w["war_end_at"])
            end_ts = int(end_time.timestamp())

            embed.add_field(
                name=f"Guerra #{w['id']}: {w['attacker_name']} vs {w['defender_name']}",
                value=f"**Estado:** {status_label}\n**Cambio de estado:** <t:{end_ts}:F> (<t:{end_ts}:R>)\n**Motivo:** {w['reason']}",
                inline=False
            )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="historial", description="Lista el historial de las últimas guerras finalizadas")
    @channel_only("wars")
    async def historial(self, interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM wars WHERE status IN ('ended', 'cancelled') ORDER BY declared_at DESC LIMIT 15"
            ) as cur:
                wars = await cur.fetchall()

        if not wars:
            await interaction.response.send_message("No hay registro histórico de guerras finalizadas.")
            return

        embed = discord.Embed(
            title="📜 HISTORIAL DE CONFLICTOS",
            description="Últimas guerras registradas finalizadas o canceladas.",
            color=0x457B9D
        )

        for w in wars:
            status_lbl = "🕊️ Finalizada" if w["status"] == "ended" else "❌ Cancelada"
            start_date = format_chile_time(datetime.fromisoformat(w["declared_at"]))

            embed.add_field(
                name=f"Guerra #{w['id']}: {w['attacker_name']} vs {w['defender_name']}",
                value=f"**Resultado:** {status_lbl}\n**Declarada el:** {start_date}\n**Motivo:** {w['reason']}",
                inline=False
            )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="cancelar", description="Cancela una guerra en fase de preparación (Admin)")
    @admin_only()
    @channel_only("wars")
    async def cancelar(self, interaction: discord.Interaction, id: int, notas: str = ""):
        war = await get_war_by_id(id)
        if not war:
            await interaction.response.send_message(f"❌ No se encontró la guerra con ID #{id}.", ephemeral=True)
            return

        if war["status"] != "preparing":
            await interaction.response.send_message("❌ Solo se pueden cancelar guerras que estén en fase de preparación.", ephemeral=True)
            return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE wars SET status = 'cancelled', reason = ? WHERE id = ?",
                (f"Cancelada: {notas}" if notas else "Cancelada por admin", id)
            )
            await db.commit()

        # Remover tareas del scheduler
        scheduler_cog = self.bot.get_cog("Scheduler")
        if scheduler_cog:
            try:
                scheduler_cog.scheduler.remove_job(f"war_active_{id}")
                scheduler_cog.scheduler.remove_job(f"war_ended_{id}")
            except Exception:
                pass

        await interaction.response.send_message(f"✅ La guerra #{id} ha sido cancelada exitosamente.")


async def setup(bot):
    await bot.add_cog(Wars(bot))
