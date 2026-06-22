"""
PZ-Admin — Cog de Eventos RP
Comandos para planificar y anunciar eventos RP. Solo en #eventos-rp.
"""
import discord
from discord import app_commands
from discord.ext import commands
import aiosqlite
from datetime import datetime
import pytz

from bot.database import DB_PATH
from bot.utils import admin_only, channel_only, format_chile_time
from bot.services.discord_notifier import get_notifier
from bot.config import get_config


class EventsRP(commands.GroupCog, name="evento"):
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()

    @app_commands.command(name="crear", description="Crea un nuevo evento RP en el servidor (Admin)")
    @admin_only()
    @channel_only("events")
    async def crear(
        self,
        interaction: discord.Interaction,
        titulo: str,
        descripcion: str,
        tipo: str = "general",
        fecha_hora_chile: str = None
    ):
        chile_tz = pytz.timezone("America/Santiago")
        scheduled_at_utc = None

        if fecha_hora_chile:
            try:
                naive_dt = datetime.strptime(fecha_hora_chile, "%Y-%m-%d %H:%M")
                local_dt = chile_tz.localize(naive_dt)
                scheduled_at_utc = local_dt.astimezone(pytz.utc).replace(tzinfo=None)
            except ValueError:
                await interaction.response.send_message("❌ Formato de fecha incorrecto. Debe ser `AAAA-MM-DD HH:MM` (ej: `2026-06-15 20:00`).", ephemeral=True)
                return

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """INSERT INTO events (title, description, scheduled_at, status)
                   VALUES (?, ?, ?, 'created')""",
                (
                    titulo, descripcion,
                    scheduled_at_utc.isoformat() if scheduled_at_utc else None
                )
            )
            event_id = cur.lastrowid
            await db.commit()

        notifier = get_notifier()
        channel = notifier.get_channel("events")

        if channel:
            embed = discord.Embed(
                title=f"📅 NUEVO EVENTO RP: {titulo} (ID: #{event_id})",
                description=descripcion,
                color=0xF4A261,
                timestamp=datetime.utcnow()
            )
            embed.add_field(name="🏷️ Tipo", value=tipo.capitalize(), inline=True)

            if scheduled_at_utc:
                ts = int(scheduled_at_utc.timestamp())
                embed.add_field(name="🕒 Programado para", value=f"<t:{ts}:F> (<t:{ts}:R>)", inline=True)
            else:
                embed.add_field(name="🕒 Horario", value="Por confirmar", inline=True)

            embed.set_footer(text=f"Creado por {interaction.user.display_name}")
            await channel.send(embed=embed)

        await interaction.response.send_message(f"✅ Evento RP #{event_id} creado y publicado.", ephemeral=True)

    @app_commands.command(name="iniciar", description="Da inicio a un evento RP programado (Admin)")
    @admin_only()
    @channel_only("events")
    async def iniciar(self, interaction: discord.Interaction, id: int):
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM events WHERE id = ?", (id,)) as cur:
                event = await cur.fetchone()

        if not event:
            await interaction.response.send_message(f"❌ No se encontró el evento con ID #{id}.", ephemeral=True)
            return

        if event["status"] != "created":
            await interaction.response.send_message(f"❌ El evento ya está activo o finalizado (Estado: {event['status']}).", ephemeral=True)
            return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE events SET status = 'active' WHERE id = ?", (id,))
            await db.commit()

        notifier = get_notifier()
        channel = notifier.get_channel("events")

        if channel:
            await channel.send(content=f"🚨 **@everyone ¡El evento RP '{event['title']}' ha comenzado!**")
            embed = discord.Embed(
                title=f"🟢 EVENTO RP EN CURSO: {event['title']}",
                description=event['description'],
                color=0x2B9348,
                timestamp=datetime.utcnow()
            )
            await channel.send(embed=embed)

        await interaction.response.send_message(f"✅ Evento RP #{id} marcado como iniciado.", ephemeral=True)

    @app_commands.command(name="finalizar", description="Finaliza un evento RP activo (Admin)")
    @admin_only()
    @channel_only("events")
    async def finalizar(self, interaction: discord.Interaction, id: int):
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM events WHERE id = ?", (id,)) as cur:
                event = await cur.fetchone()

        if not event:
            await interaction.response.send_message(f"❌ No se encontró el evento con ID #{id}.", ephemeral=True)
            return

        if event["status"] != "active":
            await interaction.response.send_message("❌ Solo se pueden finalizar eventos que estén actualmente en curso.", ephemeral=True)
            return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE events SET status = 'ended' WHERE id = ?", (id,))
            await db.commit()

        notifier = get_notifier()
        channel = notifier.get_channel("events")

        if channel:
            await channel.send(f"🕊️ El evento RP **{event['title']}** ha finalizado. ¡Gracias a todos por participar!")

        await interaction.response.send_message(f"✅ Evento RP #{id} marcado como finalizado.", ephemeral=True)

    @app_commands.command(name="lista", description="Muestra todos los eventos RP activos y programados")
    @channel_only("events")
    async def lista(self, interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM events WHERE status IN ('created', 'active') ORDER BY scheduled_at ASC"
            ) as cur:
                events = await cur.fetchall()

        if not events:
            await interaction.response.send_message("No hay eventos RP activos ni programados en este momento.")
            return

        embed = discord.Embed(
            title="📅 PRÓXIMOS EVENTOS RP",
            description="Eventos organizados para la comunidad.",
            color=0xF4A261
        )

        for e in events:
            status_lbl = "⏳ Programado" if e["status"] == "created" else "🟢 En Curso"

            time_str = "Por confirmar"
            if e["scheduled_at"]:
                ts = int(datetime.fromisoformat(e["scheduled_at"]).timestamp())
                time_str = f"<t:{ts}:F> (<t:{ts}:R>)"

            embed.add_field(
                name=f"[{status_lbl}] #{e['id']}: {e['title']}",
                value=f"**Fecha:** {time_str}\n**Descripción:** {e['description']}",
                inline=False
            )

        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(EventsRP(bot))
