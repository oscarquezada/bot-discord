"""
PZ-Admin — Notificador de Discord (Simplificado)
Genera embeds premium y envía notificaciones a canales específicos de Discord.
"""
import discord
from datetime import datetime
from bot.config import get_config

# Colores premium en formato hexadecimal
COLORS = {
    "war_prep": 0xFFB703,      # Amarillo / Oro para preparación
    "war_active": 0xD62828,    # Rojo oscuro / Carmesí para guerra activa
    "war_ended": 0x457B9D,     # Azul acero para finalizado
    "migration": 0x2A9D8F,     # Verde azulado / Turquesa para migración
    "system_ok": 0x2B9348,     # Verde para online/reinicio exitoso
    "system_warning": 0xFCBF49,# Amarillo para advertencias de reinicio
    "info": 0x1D3557           # Azul marino oscuro para información general
}


class DiscordNotifier:
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()

    def get_channel(self, name_key: str) -> discord.TextChannel | None:
        """Obtiene un canal de Discord usando la clave del config.yaml, con fallback si es 0."""
        channel_id = self.cfg["channels"].get(name_key)
        
        # Si está configurado y es válido, usarlo
        if channel_id and channel_id > 0:
            ch = self.bot.get_channel(channel_id)
            if ch:
                return ch

        # Fallback: buscar cualquier canal en el guild
        guild_id = self.cfg["discord"]["guild_id"]
        guild = self.bot.get_guild(guild_id)
        if guild:
            # Buscar si el usuario configuró algún otro canal que sí sea válido
            for key, ch_id in self.cfg["channels"].items():
                if ch_id and ch_id > 0:
                    ch = guild.get_channel(ch_id)
                    if ch:
                        return ch
            # Si no hay ninguno configurado, enviar al primer canal de texto disponible
            for channel in guild.text_channels:
                if channel.permissions_for(guild.me).send_messages:
                    return channel
        return None

    async def send_embed(self, channel_key: str, embed: discord.Embed) -> discord.Message | None:
        """Envía un embed a un canal específico."""
        channel = self.get_channel(channel_key)
        if channel:
            try:
                return await channel.send(embed=embed)
            except Exception:
                pass
        return None

    async def notify_war_declaration(self, war_id: int, attacker_name: str, defender_name: str, reason: str, prep_end: datetime, war_end: datetime) -> discord.Message | None:
        """Publica la declaración de guerra en #guerras."""
        embed = discord.Embed(
            title=f"🏴 DECLARACIÓN DE GUERRA #{war_id}",
            description=f"Se ha declarado un estado de hostilidad formal.",
            color=COLORS["war_prep"],
            timestamp=datetime.utcnow()
        )
        embed.add_field(name="⚔️ Atacante", value=f"**{attacker_name}**", inline=True)
        embed.add_field(name="🛡️ Defensor", value=f"**{defender_name}**", inline=True)
        embed.add_field(name="📝 Casus Belli (Motivo)", value=reason, inline=False)
        
        prep_ts = int(prep_end.timestamp())
        war_ts = int(war_end.timestamp())
        
        embed.add_field(name="⏳ Período de Preparación", value=f"Termina el <t:{prep_ts}:f> (<t:{prep_ts}:R>)", inline=False)
        embed.add_field(name="🔥 Conflicto Activo", value=f"Del <t:{prep_ts}:f> al <t:{war_ts}:f>", inline=False)
        embed.set_footer(text="Project Zomboid RP Admin — Sistema de Facciones")
        
        return await self.send_embed("wars", embed)

    async def notify_war_active(self, war_id: int, attacker_name: str, defender_name: str, war_end: datetime) -> discord.Message | None:
        """Notifica el inicio activo de una guerra."""
        war_ts = int(war_end.timestamp())
        
        embed = discord.Embed(
            title=f"⚔️ ¡LA GUERRA HA COMENZADO! — Conflicto #{war_id}",
            description=f"El período de preparación ha terminado. Las hostilidades entre **{attacker_name}** y **{defender_name}** están activas.",
            color=COLORS["war_active"],
            timestamp=datetime.utcnow()
        )
        embed.add_field(name="🔥 Estado", value="**CONFLITCO EN CURSO** (Kills PvP permitidos)", inline=False)
        embed.add_field(name="⏳ Finalización", value=f"La guerra concluye el <t:{war_ts}:f> (<t:{war_ts}:R>)", inline=False)
        embed.set_footer(text="¡Buena suerte a ambos bandos!")
        
        channel = self.get_channel("wars")
        if channel:
            await channel.send(content="⚠️ **@everyone ¡La guerra está activa!**")
            return await channel.send(embed=embed)
        return None

    async def notify_war_ended(self, war_id: int, attacker_name: str, defender_name: str, cooldown_end: datetime) -> discord.Message | None:
        """Notifica la conclusión de una guerra y el inicio del cooldown."""
        cooldown_ts = int(cooldown_end.timestamp())
        
        embed = discord.Embed(
            title=f"🕊️ LA GUERRA HA CONCLUIDO — Guerra #{war_id}",
            description=f"El tratado de paz forzado ha entrado en vigor. Las hostilidades entre **{attacker_name}** y **{defender_name}** han terminado.",
            color=COLORS["war_ended"],
            timestamp=datetime.utcnow()
        )
        embed.add_field(name="🚫 Cooldown de Guerra", value=f"La facción atacante (**{attacker_name}**) entra en cooldown y no podrá declarar guerras hasta el <t:{cooldown_ts}:f> (<t:{cooldown_ts}:R>).", inline=False)
        embed.set_footer(text="PZ-Admin — Registro de Paz")
        
        return await self.send_embed("wars", embed)

    async def notify_migration_warning(self, number: int, scheduled_at: datetime, hours_left: float, warning_type: str) -> discord.Message | None:
        """Envía avisos de migración inminente en Discord."""
        ts = int(scheduled_at.timestamp())
        
        embed = discord.Embed(
            title=f"🧟 ALERTA DE MIGRACIÓN DE HORDA #{number}",
            description=f"Nuestros analistas reportan movimientos masivos de infectados.",
            color=COLORS["migration"],
            timestamp=datetime.utcnow()
        )

        # Formatear el aviso con la equivalencia de tiempo in-game
        if warning_type == "10days":
            time_str = "Quedan **10 días in-game** (20 horas reales)"
        elif warning_type == "1day":
            time_str = "Queda **1 día in-game** (2 horas reales)"
        elif warning_type == "1hour":
            time_str = "Queda **1 hora in-game** (5 minutos reales)"
        else:
            time_str = f"Quedan **{hours_left} horas reales**"

        embed.add_field(name="⏳ Tiempo Restante", value=f"{time_str} (<t:{ts}:R>)", inline=False)
        embed.add_field(name="📅 Fecha Estimada de Impacto", value=f"<t:{ts}:f>", inline=False)
        embed.add_field(name="⚠️ Detalles", value="La horda cruzará el mapa principal. Fortifiquen sus bases, mantengan silencio y reúnan suministros.", inline=False)
        embed.set_footer(text="Project Zomboid RP — Evento Climático/Lore")

        channel = self.get_channel("migrations")
        if channel:
            if warning_type in ["1day", "1hour"]:
                await channel.send(content="⚠️ **@everyone ¡La migración de horda se acerca rápidamente!**")
            return await channel.send(embed=embed)
        return None

    async def notify_migration_started(self, number: int) -> discord.Message | None:
        """Notifica que la migración ha comenzado."""
        embed = discord.Embed(
            title=f"🚨 ¡MIGRACIÓN DE HORDA #{number} ACTIVA! 🚨",
            description="Las hordas están atravesando el territorio. El peligro es extremo.",
            color=COLORS["war_active"],
            timestamp=datetime.utcnow()
        )
        embed.add_field(name="🧟 Estado", value="**MIGRACIÓN EN CURSO** (Duración: 1 día in-game / 2 horas reales)", inline=False)
        embed.add_field(name="💀 Peligro", value="Los infectados se moverán en grandes grupos por carreteras y pueblos principales. Se recomienda mantenerse resguardado.", inline=False)
        
        channel = self.get_channel("migrations")
        if channel:
            await channel.send(content="🚨 **@everyone ¡LA MIGRACIÓN HA COMENZADO!**")
            return await channel.send(embed=embed)
        return None

    async def notify_migration_ended(self, number: int) -> discord.Message | None:
        """Notifica que la migración ha terminado."""
        embed = discord.Embed(
            title=f"🟢 MIGRACIÓN DE HORDA #{number} FINALIZADA",
            description="La gran masa de infectados se ha dispersado o ha cruzado el territorio. Es seguro salir, con precaución.",
            color=COLORS["migration"],
            timestamp=datetime.utcnow()
        )
        embed.set_footer(text="Project Zomboid RP — Retorno a la normalidad")
        return await self.send_embed("migrations", embed)

    async def notify_server_restart_warning(self, minutes_left: int) -> discord.Message | None:
        """Notifica una advertencia de reinicio del servidor."""
        embed = discord.Embed(
            title=f"🔄 REINICIO PROGRAMADO DEL SERVIDOR",
            description=f"El servidor de Project Zomboid se reiniciará en **{minutes_left} minuto(s)** para mantenimiento diario.",
            color=COLORS["system_warning"],
            timestamp=datetime.utcnow()
        )
        embed.add_field(name="🕒 Hora del reinicio", value="00:00 (Hora Chile)", inline=True)
        embed.add_field(name="⚠️ Acción requerida", value="Por favor, busquen un lugar seguro y desconéctense antes de que el servidor se apague para evitar pérdida de datos.", inline=False)
        
        channel = self.get_channel("announcements")
        if channel:
            if minutes_left <= 5:
                await channel.send(content=f"⚠️ **@everyone El servidor se reinicia en {minutes_left} minuto(s)!**")
            return await channel.send(embed=embed)
        return None

    async def notify_server_offline(self) -> discord.Message | None:
        """Notifica que el servidor se está apagando."""
        embed = discord.Embed(
            title="🔄 SERVIDOR APAGÁNDOSE",
            description="El servidor ha sido apagado de manera limpia para reiniciar.",
            color=COLORS["war_prep"],
            timestamp=datetime.utcnow()
        )
        return await self.send_embed("announcements", embed)

    async def notify_server_online(self) -> discord.Message | None:
        """Notifica que el servidor está nuevamente en línea."""
        embed = discord.Embed(
            title="🟢 SERVIDOR ONLINE",
            description="¡El servidor de Project Zomboid está de vuelta! RCON responde con éxito.",
            color=COLORS["system_ok"],
            timestamp=datetime.utcnow()
        )
        embed.add_field(name="✅ Estado", value="Online y listo para jugar", inline=True)
        embed.set_footer(text="¡Buenas noches y buena suerte sobrevivientes!")
        return await self.send_embed("announcements", embed)

    async def notify_pvp_infraction(self, killer: str, killer_faction: str | None, victim: str, victim_faction: str | None, weapon: str) -> discord.Message | None:
        """Notifica una infracción de PvP (muerte sin guerra activa) en el canal de administración."""
        embed = discord.Embed(
            title="🚨 INFRACCIÓN: PVP NO AUTORIZADO DETECTADO",
            description="Se ha registrado un asesinato fuera de los parámetros de guerra formal.",
            color=COLORS["war_active"],
            timestamp=datetime.utcnow()
        )
        fac_k = f"**{killer_faction}**" if killer_faction else "*Sin Facción*"
        fac_v = f"**{victim_faction}**" if victim_faction else "*Sin Facción*"
        
        embed.add_field(name="🗡️ Asesino", value=f"{killer} (Facción: {fac_k})", inline=True)
        embed.add_field(name="💀 Víctima", value=f"{victim} (Facción: {fac_v})", inline=True)
        embed.add_field(name="🛠️ Arma", value=weapon, inline=False)
        embed.add_field(name="⚠️ Razón", value="Las facciones de estos jugadores no se encuentran en un estado de guerra activo.", inline=False)
        embed.set_footer(text="Project Zomboid RP — Sistema de Infracciones Automático")
        
        # Enviar aviso directo a administración
        return await self.send_embed("admin", embed)


_notifier_instance = None

def init_notifier(bot) -> DiscordNotifier:
    global _notifier_instance
    _notifier_instance = DiscordNotifier(bot)
    return _notifier_instance

def get_notifier() -> DiscordNotifier:
    global _notifier_instance
    if _notifier_instance is None:
        raise ValueError("Notifier not initialized. Call init_notifier(bot) first.")
    return _notifier_instance
