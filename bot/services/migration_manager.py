"""
PZ-Admin — Gestor de Migraciones (Determinista 24/7)
Ciclos de horda fijos en tiempo real de reloj continuo (sin pausar).
"""
import logging
from datetime import datetime, timedelta
import pytz
import aiosqlite
from bot.config import get_config
from bot.database import DB_PATH, get_active_migration, get_next_migration, get_last_migration_number
from bot.services.discord_notifier import get_notifier

logger = logging.getLogger("pzadmin.migration_manager")

class MigrationManager:
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()
        self.timezone = pytz.timezone(self.cfg["general"]["timezone"])
        
        # El ciclo corre 24/7 continuo de reloj real:
        # 1 día in-game = 2 horas reales.
        # Ciclo (30 días in-game) = 60 horas reales.
        # Duración horda (1 día in-game) = 2 horas reales.
        self.cycle_hours = 60
        self.duration_hours = 2

    async def schedule_migration(self, scheduled_at: datetime) -> int:
        """Programa la próxima migración."""
        async with aiosqlite.connect(DB_PATH) as db:
            # Borrar programaciones antiguas
            await db.execute("DELETE FROM migrations WHERE status = 'scheduled'")
            
            last_num = await get_last_migration_number()
            next_num = last_num + 1

            cur = await db.execute(
                "INSERT INTO migrations (migration_number, scheduled_at, status) VALUES (?, ?, 'scheduled')",
                (next_num, scheduled_at.isoformat())
            )
            migration_id = cur.lastrowid
            await db.commit()

        logger.info(f"Programada Horda #{next_num} para {scheduled_at.isoformat()} UTC")

        # Programar avisos y disparador en scheduler
        scheduler_cog = self.bot.get_cog("Scheduler")
        if scheduler_cog:
            scheduler_cog.schedule_migration_tasks(migration_id, scheduled_at)

        return migration_id

    async def start_migration(self, migration_id: int):
        """Inicia el impacto de la migración."""
        notifier = get_notifier()
        now = datetime.utcnow()

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM migrations WHERE id = ?", (migration_id,)) as cur:
                mig = await cur.fetchone()
                
            if mig and mig["status"] != "active":
                logger.info(f"Iniciando Migración de Horda #{mig['migration_number']}")
                await db.execute(
                    "UPDATE migrations SET status = 'active', started_at = ? WHERE id = ?",
                    (now.isoformat(), migration_id)
                )
                await db.commit()
                
                # Anunciar en Discord
                await notifier.notify_migration_started(mig["migration_number"])

                # Programar cierre automático de la horda dentro de 2 horas reales
                end_time = now + timedelta(hours=self.duration_hours)
                scheduler_cog = self.bot.get_cog("Scheduler")
                if scheduler_cog:
                    scheduler_cog.schedule_migration_end(migration_id, end_time)

    async def end_migration(self, migration_id: int):
        """Concluye la migración y programa automáticamente el siguiente ciclo (60 horas después)."""
        notifier = get_notifier()
        now = datetime.utcnow()

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM migrations WHERE id = ?", (migration_id,)) as cur:
                mig = await cur.fetchone()

            if mig and mig["status"] == "active":
                logger.info(f"Concluyendo Migración de Horda #{mig['migration_number']}")
                await db.execute(
                    "UPDATE migrations SET status = 'ended', ended_at = ? WHERE id = ?",
                    (now.isoformat(), migration_id)
                )
                await db.commit()

                # Anunciar fin en Discord
                await notifier.notify_migration_ended(mig["migration_number"])

                # Programar siguiente horda para dentro de 60 horas
                next_time = now + timedelta(hours=self.cycle_hours)
                await self.schedule_migration(next_time)

    async def initialize_scheduler_tasks(self):
        """Re-sincroniza tareas del planificador al encender el bot."""
        now = datetime.utcnow()

        # Solo re-sincroniza si había una horda activa antes del reinicio del bot
        active = await get_active_migration()
        scheduler_cog = self.bot.get_cog("Scheduler")

        if active:
            started_dt = datetime.fromisoformat(active["started_at"])
            end_time = started_dt + timedelta(hours=self.duration_hours)

            if now >= end_time:
                logger.info("Detectada migración activa expirada durante offline. Finalizando.")
                await self.end_migration(active["id"])
            else:
                logger.info(f"Re-programando cierre de migración activa para {end_time.isoformat()} UTC")
                if scheduler_cog:
                    scheduler_cog.schedule_migration_end(active["id"], end_time)

        scheduled = await get_next_migration()
        if scheduled:
            scheduled_at = datetime.fromisoformat(scheduled["scheduled_at"])
            if scheduled_at > now:
                logger.info(f"Cargando horda programada #{scheduled['migration_number']}")
                if scheduler_cog:
                    scheduler_cog.schedule_migration_tasks(scheduled["id"], scheduled_at)
            else:
                logger.warning("La horda debió arrancar durante offline. Iniciando de inmediato.")
                await self.start_migration(scheduled["id"])
        # Sin else — NO se programa ninguna horda automáticamente.
        # Todo es manual a través de /horda anunciar.
