"""
PZ-Admin — Utilidades y verificadores de permisos
"""
import discord
from discord import app_commands
import pytz
from datetime import datetime
from bot.config import get_config
from bot.database import get_db

async def is_admin(interaction: discord.Interaction) -> bool:
    """Verifica si el usuario es el administrador principal o tiene el rol Admin."""
    cfg = get_config()
    
    # Administrador del servidor de Discord (dueño o permisos de administrador general)
    if hasattr(interaction.user, "guild_permissions") and interaction.user.guild_permissions.administrator:
        return True

    # Admin principal configurado
    main_admin = cfg["discord"].get("main_admin_discord_id")
    if main_admin and int(main_admin) > 0 and interaction.user.id == int(main_admin):
        return True
    
    # Rol Admin
    admin_role_id = cfg["discord"].get("admin_role_id")
    if admin_role_id and int(admin_role_id) > 0:
        if any(role.id == int(admin_role_id) for role in interaction.user.roles):
            return True
        
    return False

def admin_only():
    """Decorador para restringir comandos slash a administradores."""
    async def predicate(interaction: discord.Interaction) -> bool:
        if await is_admin(interaction):
            return True
        await interaction.response.send_message("❌ No tienes permisos para usar este comando.", ephemeral=True)
        return False
    return app_commands.check(predicate)


def channel_only(channel_key: str):
    """Decorador que restringe un comando al canal configurado en config.yaml.
    channel_key debe ser uno de: 'announcements', 'wars', 'migrations', 'events', 'admin'
    """
    async def predicate(interaction: discord.Interaction) -> bool:
        cfg = get_config()
        channel_id = cfg.get("channels", {}).get(channel_key, 0)
        if not channel_id:
            return True  # Sin canal configurado, se permite en cualquier canal
        if interaction.channel_id == int(channel_id):
            return True
        canal = interaction.guild.get_channel(int(channel_id)) if interaction.guild else None
        nombre = canal.mention if canal else f"#{channel_key}"
        await interaction.response.send_message(
            f"❌ Este comando solo se puede usar en {nombre}.",
            ephemeral=True
        )
        return False
    return app_commands.check(predicate)

def admin_or_leader():
    """Decorador para permitir comandos a administradores o líderes de facción en Discord."""
    async def predicate(interaction: discord.Interaction) -> bool:
        if await is_admin(interaction):
            return True
            
        cfg = get_config()
        leader_role_id = cfg["discord"].get("faction_leader_role_id")
        if leader_role_id and int(leader_role_id) > 0:
            if any(role.id == int(leader_role_id) for role in interaction.user.roles):
                return True
            
        await interaction.response.send_message("❌ Solo administradores o líderes de facción autorizados pueden ejecutar este comando.", ephemeral=True)
        return False
    return app_commands.check(predicate)

def to_chile_time(utc_dt: datetime) -> datetime:
    """Convierte un datetime UTC a la zona horaria de Chile."""
    chile_tz = pytz.timezone("America/Santiago")
    if utc_dt.tzinfo is None:
        utc_dt = pytz.utc.localize(utc_dt)
    return utc_dt.astimezone(chile_tz)

def format_chile_time(dt: datetime) -> str:
    """Retorna la fecha formateada en horario de Chile."""
    return to_chile_time(dt).strftime("%d/%m/%Y %H:%M:%S")
