"""
PZ-Admin — Gestor de Guerras (Simplificado)
Lógica de guerras y cooldowns usando nombres en texto plano.
"""
import logging
from datetime import datetime, timedelta
import pytz
import aiosqlite
from bot.config import get_config
from bot.database import DB_PATH, get_war_by_id
from bot.services.discord_notifier import get_notifier

logger = logging.getLogger("pzadmin.war_manager")

class WarManager:
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()
        self.timezone = pytz.timezone(self.cfg["general"]["timezone"])
        
        # Parámetros desde config.yaml
        self.prep_hours = int(self.cfg["wars"]["prep_hours"])
        self.war_duration_hours = int(self.cfg["wars"]["war_duration_hours"])
        self.cooldown_days = int(self.cfg["wars"]["attacker_cooldown_days"])

    async def get_cooldown_until(self, faction_name: str) -> datetime | None:
        """Verifica si la facción declarante tiene cooldown por una guerra reciente."""
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            # Buscar la última guerra donde esta facción fue atacante y terminó
            async with db.execute(
                """SELECT war_end_at FROM wars 
                   WHERE LOWER(attacker_name) = LOWER(?) AND status = 'ended' 
                   ORDER BY war_end_at DESC LIMIT 1""",
                (faction_name,)
            ) as cur:
                row = await cur.fetchone()
                if row:
                    end_dt = datetime.fromisoformat(row["war_end_at"])
                    cooldown_until = end_dt + timedelta(days=self.cooldown_days)
                    if cooldown_until > datetime.utcnow():
                        return cooldown_until
        return None

    async def declare_war(self, attacker_name: str, defender_name: str, reason: str, declared_by_id: str) -> dict:
        """Declara una guerra entre dos nombres de facción en texto plano."""
        attacker_clean = attacker_name.strip()
        defender_clean = defender_name.strip()

        if attacker_clean.lower() == defender_clean.lower():
            raise ValueError("No puedes declarar la guerra a tu propia facción.")

        # Verificar si hay una guerra activa o en preparación entre ambas facciones
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT id FROM wars
                   WHERE status IN ('preparing', 'active')
                   AND (
                       (LOWER(attacker_name) = LOWER(?) AND LOWER(defender_name) = LOWER(?))
                       OR
                       (LOWER(attacker_name) = LOWER(?) AND LOWER(defender_name) = LOWER(?))
                   )""",
                (attacker_clean, defender_clean, defender_clean, attacker_clean)
            ) as cur:
                active_war = await cur.fetchone()
                if active_war:
                    raise ValueError(f"Ya existe una guerra en curso o preparación (Guerra #{active_war['id']}) entre estas facciones.")

        # Verificar cooldown del atacante
        cooldown_until = await self.get_cooldown_until(attacker_clean)
        if cooldown_until:
            chile_tz = pytz.timezone("America/Santiago")
            until_chile = cooldown_until.replace(tzinfo=pytz.utc).astimezone(chile_tz)
            raise ValueError(f"Tu facción tiene cooldown activo. No puedes declarar guerras hasta el {until_chile.strftime('%d/%m/%Y %H:%M:%S')} (Hora Chile).")

        # Calcular tiempos
        now = datetime.utcnow()
        prep_end = now + timedelta(hours=self.prep_hours)
        war_end = prep_end + timedelta(hours=self.war_duration_hours)

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """INSERT INTO wars (
                    attacker_name, defender_name, reason,
                    declared_by_discord_id, declared_at,
                    prep_end_at, war_end_at, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    attacker_clean, defender_clean, reason,
                    declared_by_id, now.isoformat(),
                    prep_end.isoformat(), war_end.isoformat(),
                    "preparing"
                )
            )
            war_id = cur.lastrowid
            await db.commit()

        # Enviar notificación a Discord
        notifier = get_notifier()
        await notifier.notify_war_declaration(
            war_id, attacker_clean, defender_clean, reason, prep_end, war_end
        )

        # Programar tareas en el scheduler
        scheduler_cog = self.bot.get_cog("Scheduler")
        if scheduler_cog:
            scheduler_cog.schedule_war_tasks(war_id, prep_end, war_end)

        return {
            "war_id": war_id,
            "attacker_name": attacker_clean,
            "defender_name": defender_clean,
            "prep_end": prep_end,
            "war_end": war_end
        }

    async def check_and_transition_wars(self):
        """Escanea guerras y realiza la transición de estados si corresponde."""
        now = datetime.utcnow()
        notifier = get_notifier()

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            
            # 1. De 'preparing' a 'active'
            async with db.execute(
                "SELECT * FROM wars WHERE status = 'preparing'"
            ) as cur:
                preparing_wars = await cur.fetchall()

            for war in preparing_wars:
                prep_end = datetime.fromisoformat(war["prep_end_at"])
                if now >= prep_end:
                    logger.info(f"Iniciando conflicto activo para Guerra #{war['id']}")
                    await db.execute("UPDATE wars SET status = 'active' WHERE id = ?", (war["id"],))
                    await db.commit()
                    await notifier.notify_war_active(
                        war["id"], war["attacker_name"], war["defender_name"], datetime.fromisoformat(war["war_end_at"])
                    )

            # 2. De 'active' a 'ended'
            async with db.execute(
                "SELECT * FROM wars WHERE status = 'active'"
            ) as cur:
                active_wars = await cur.fetchall()

            for war in active_wars:
                war_end = datetime.fromisoformat(war["war_end_at"])
                if now >= war_end:
                    logger.info(f"Finalizando conflicto para Guerra #{war['id']}.")
                    await db.execute("UPDATE wars SET status = 'ended' WHERE id = ?", (war["id"],))
                    await db.commit()
                    
                    # Calcular fecha de cooldown
                    cooldown_end = war_end + timedelta(days=self.cooldown_days)
                    await notifier.notify_war_ended(
                        war["id"], war["attacker_name"], war["defender_name"], cooldown_end
                    )

    async def register_faction_member(self, username: str, faction_name: str):
        """Asocia un nombre de personaje in-game a una facción en la base de datos."""
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO faction_members (username, faction_name) VALUES (?, ?)
                   ON CONFLICT(username) DO UPDATE SET faction_name=excluded.faction_name""",
                (username.strip(), faction_name.strip())
            )
            await db.commit()
            logger.info(f"Jugador '{username}' registrado en la facción '{faction_name}'")

    async def get_player_faction(self, username: str) -> str | None:
        """Obtiene el nombre de la facción de un jugador."""
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT faction_name FROM faction_members WHERE LOWER(username) = LOWER(?)",
                (username.strip(),)
            ) as cur:
                row = await cur.fetchone()
                return row["faction_name"] if row else None

    async def is_war_active(self, faction_a: str, faction_b: str) -> bool:
        """Verifica si existe un estado de guerra activo entre dos facciones."""
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT id FROM wars 
                   WHERE status = 'active'
                   AND (
                       (LOWER(attacker_name) = LOWER(?) AND LOWER(defender_name) = LOWER(?))
                       OR
                       (LOWER(attacker_name) = LOWER(?) AND LOWER(defender_name) = LOWER(?))
                   ) LIMIT 1""",
                (faction_a, faction_b, faction_b, faction_a)
            ) as cur:
                row = await cur.fetchone()
                return row is not None
