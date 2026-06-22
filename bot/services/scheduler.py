"""
PZ-Admin — Programador de Tareas (Scheduler Simplificado)
Maneja reinicios automáticos, avisos de horda y transiciones de guerra usando APScheduler.
"""
import asyncio
import logging
from datetime import datetime, timedelta
import pytz
import aiosqlite
from discord.ext import commands
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from bot.config import get_config
from bot.database import DB_PATH
from bot.services.rcon_client import RCONClient
from bot.services.discord_notifier import get_notifier

logger = logging.getLogger("pzadmin.scheduler")


class Scheduler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()
        self.timezone = pytz.timezone(self.cfg["general"]["timezone"])
        
        # Inicializar APScheduler
        self.scheduler = AsyncIOScheduler(timezone=self.timezone)
        self.rcon = RCONClient()
        self._restart_polling_task = None

    async def cog_load(self):
        """Se ejecuta cuando el cog se carga en el bot."""
        self.scheduler.start()
        logger.info("APScheduler iniciado.")
        
        # Configurar reinicios diarios
        self._setup_daily_restarts()
        
        # Cargar tareas persistentes tras el inicio del bot (guerras y hordas)
        self.bot.loop.create_task(self._load_pending_events())

    async def cog_unload(self):
        """Se ejecuta al descargar el cog."""
        self.scheduler.shutdown()
        if self._restart_polling_task:
            self._restart_polling_task.cancel()
        logger.info("APScheduler detenido.")

    def _setup_daily_restarts(self):
        """Programa el reinicio diario y sus advertencias previas."""
        if not self.cfg["restart"]["enabled"]:
            logger.info("Reinicios diarios deshabilitados en config.yaml.")
            return

        time_str = self.cfg["restart"]["daily_time"] # Ej: "00:00"
        hour, minute = map(int, time_str.split(":"))

        # Programar reinicio principal
        self.scheduler.add_job(
            self._execute_server_restart,
            CronTrigger(hour=hour, minute=minute),
            id="daily_restart_main",
            replace_existing=True
        )
        logger.info(f"Reinicio diario programado a las {time_str} ({self.timezone.zone})")

        # Programar advertencias (30, 10, 5, 1 mins antes)
        warning_minutes = self.cfg["restart"]["warning_minutes"]
        for mins in warning_minutes:
            # Calcular la hora de la advertencia
            dt = datetime.now(self.timezone).replace(hour=hour, minute=minute, second=0, microsecond=0)
            warning_time = dt - timedelta(minutes=mins)
            
            # Crear gatillo cron para que corra todos los días a esa hora
            self.scheduler.add_job(
                self._send_restart_warning,
                CronTrigger(hour=warning_time.hour, minute=warning_time.minute),
                args=[mins],
                id=f"daily_restart_warn_{mins}",
                replace_existing=True
            )
            logger.debug(f"Aviso de reinicio programado a las {warning_time.strftime('%H:%M')} ({mins} min antes)")

    async def _send_restart_warning(self, minutes_left: int):
        """Envía el anuncio de advertencia a Discord y al chat in-game vía RCON."""
        logger.info(f"Enviando advertencia de reinicio: quedan {minutes_left} minutos.")
        
        # Notificar Discord
        notifier = get_notifier()
        await notifier.notify_server_restart_warning(minutes_left)
        
        # Notificar in-game vía RCON (solo si el servidor responde)
        try:
            msg_p1 = "El servidor se reiniciara en"
            msg_p2 = "minutos. Busca un lugar seguro y desconectate."
            await self.rcon.send(f"servermsg \"⚠️ REINICIO: {msg_p1} {minutes_left} {msg_p2}\"")
        except Exception:
            logger.warning("No se pudo enviar mensaje in-game de reinicio (servidor offline o RCON inaccesible).")

    async def _execute_server_restart(self):
        """Ejecuta el comando save y quit vía RCON y espera a que el servidor vuelva a estar online."""
        logger.info("Iniciando secuencia de reinicio del servidor PZ.")
        notifier = get_notifier()
        
        try:
            # Registrar en base de datos
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "INSERT INTO server_restarts (restart_type, executed_at, success) VALUES (?, ?, ?)",
                    ("scheduled", datetime.utcnow().isoformat(), 1)
                )
                await db.commit()

            # Enviar aviso in-game final
            await self.rcon.send("servermsg \"🔄 REINICIANDO SERVIDOR AHORA...\"")
            await asyncio.sleep(2)
            
            # Guardar mapa y salir
            await self.rcon.send("save")
            await asyncio.sleep(3)
            await self.rcon.send("quit")
            logger.info("Comandos 'save' y 'quit' enviados con éxito.")
        except Exception as e:
            logger.error(f"Error al enviar comandos de reinicio vía RCON: {e}")
            # Registramos fallo en db
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "INSERT INTO server_restarts (restart_type, executed_at, success) VALUES (?, ?, ?)",
                    ("scheduled", datetime.utcnow().isoformat(), 0)
                )
                await db.commit()

        # Notificar Discord: servidor apagándose
        await notifier.notify_server_offline()

        # Iniciar sondeo en segundo plano para avisar cuando vuelva a estar online
        if self._restart_polling_task:
            self._restart_polling_task.cancel()
        self._restart_polling_task = self.bot.loop.create_task(self._poll_server_until_online())

    async def _poll_server_until_online(self):
        """Prueba RCON cada 15 segundos hasta que responda exitosamente."""
        logger.info("Iniciando sondeo para detectar servidor en línea...")
        await asyncio.sleep(90) # Esperar al menos 1.5 minutos antes de empezar a probar
        
        attempts = 0
        while True:
            attempts += 1
            logger.debug(f"Probando conexión RCON (intento {attempts})...")
            online = await self.rcon.check_connection()
            if online:
                logger.info("¡Servidor PZ detectado de vuelta en línea!")
                notifier = get_notifier()
                await notifier.notify_server_online()
                break
            await asyncio.sleep(15)

    # -------------------------------------------------------------------------
    # Programación dinámica de Guerras
    # -------------------------------------------------------------------------

    def schedule_war_tasks(self, war_id: int, prep_end: datetime, war_end: datetime):
        """Programa los eventos de cambio de estado de una guerra específica."""
        # Tarea 1: Activar la guerra al terminar preparación
        self.scheduler.add_job(
            self._trigger_war_transition,
            DateTrigger(run_date=prep_end, timezone=pytz.utc),
            id=f"war_active_{war_id}",
            replace_existing=True
        )
        logger.info(f"Programada activación de Guerra #{war_id} para {prep_end.isoformat()} UTC")

        # Tarea 2: Finalizar la guerra al cumplir duración
        self.scheduler.add_job(
            self._trigger_war_transition,
            DateTrigger(run_date=war_end, timezone=pytz.utc),
            id=f"war_ended_{war_id}",
            replace_existing=True
        )
        logger.info(f"Programada finalización de Guerra #{war_id} para {war_end.isoformat()} UTC")

    async def _trigger_war_transition(self):
        """Dispara la revisión y transición de estados de guerra en el WarManager."""
        from bot.services.war_manager import WarManager
        wm = WarManager(self.bot)
        await wm.check_and_transition_wars()

    # -------------------------------------------------------------------------
    # Programación dinámica de Migraciones (24/7 Determinista)
    # -------------------------------------------------------------------------

    def schedule_migration_tasks(self, migration_id: int, scheduled_at: datetime):
        """Programa las alertas y el inicio de una migración."""
        # Alertas de tiempo real continuo (1 día in-game = 2h real, 1h in-game = 5m real)
        warnings = [
            (20, "10 days before", "10days"),  # 10 días in-game = 20 horas reales
            (2, "1 day before", "1day"),       # 1 día in-game = 2 horas reales
            (5 / 60.0, "1 hour before", "1hour") # 1 hora in-game = 5 minutos reales
        ]
        
        now = datetime.utcnow()
        for hours_before, label, key in warnings:
            run_time = scheduled_at - timedelta(hours=hours_before)
            if run_time > now:
                self.scheduler.add_job(
                    self._send_migration_warning,
                    DateTrigger(run_date=run_time, timezone=pytz.utc),
                    args=[migration_id, hours_before, key],
                    id=f"migration_warn_{migration_id}_{key}",
                    replace_existing=True
                )
                logger.debug(f"Programada alerta '{label}' para Migración #{migration_id} a las {run_time.isoformat()} UTC")

        # Tarea: Iniciar migración
        if scheduled_at > now:
            self.scheduler.add_job(
                self._trigger_migration_start,
                DateTrigger(run_date=scheduled_at, timezone=pytz.utc),
                args=[migration_id],
                id=f"migration_start_{migration_id}",
                replace_existing=True
            )
            logger.info(f"Programado inicio de Migración #{migration_id} para {scheduled_at.isoformat()} UTC")

    def schedule_migration_end(self, migration_id: int, end_time: datetime):
        """Programa el cierre automático de la migración."""
        self.scheduler.add_job(
            self._trigger_migration_end,
            DateTrigger(run_date=end_time, timezone=pytz.utc),
            args=[migration_id],
            id=f"migration_end_{migration_id}",
            replace_existing=True
        )
        logger.info(f"Programada conclusión de Migración #{migration_id} para {end_time.isoformat()} UTC")

    async def _send_migration_warning(self, migration_id: int, hours_left: float, warning_type: str):
        """Llama al manager para publicar la alerta correspondiente."""
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM migrations WHERE id = ?", (migration_id,)) as cur:
                migration = await cur.fetchone()
                
        if migration and migration["status"] == "scheduled":
            notifier = get_notifier()
            scheduled_at = datetime.fromisoformat(migration["scheduled_at"])
            await notifier.notify_migration_warning(
                migration["migration_number"], scheduled_at, hours_left, warning_type
            )

    async def _trigger_migration_start(self, migration_id: int):
        """Dispara el inicio de la migración."""
        from bot.services.migration_manager import MigrationManager
        mm = MigrationManager(self.bot)
        await mm.start_migration(migration_id)

    async def _trigger_migration_end(self, migration_id: int):
        """Dispara la conclusión de la migración."""
        from bot.services.migration_manager import MigrationManager
        mm = MigrationManager(self.bot)
        await mm.end_migration(migration_id)

    # -------------------------------------------------------------------------
    # Inicialización en arranque
    # -------------------------------------------------------------------------

    async def _load_pending_events(self):
        """Espera a que el bot esté listo y recupera eventos de hordas y guerras pendientes."""
        await self.bot.wait_until_ready()
        logger.info("Cargando y programando eventos de guerras y hordas desde la base de datos...")

        # 1. Cargar Guerras en preparación o activas
        now = datetime.utcnow()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM wars WHERE status IN ('preparing', 'active')"
            ) as cur:
                wars = await cur.fetchall()

        for war in wars:
            prep_end = datetime.fromisoformat(war["prep_end_at"])
            war_end = datetime.fromisoformat(war["war_end_at"])
            
            if war_end > now:
                self.schedule_war_tasks(war["id"], prep_end, war_end)
            else:
                await self._trigger_war_transition()

        # 2. Cargar Migraciones programadas/activas
        from bot.services.migration_manager import MigrationManager
        mm = MigrationManager(self.bot)
        await mm.initialize_scheduler_tasks()


async def setup(bot):
    await bot.add_cog(Scheduler(bot))
