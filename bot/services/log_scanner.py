"""
PZ-Admin — Escáner de Logs del Servidor (Log Scanner)
Lee el DebugLog-server.txt y el console.txt del servidor PZ en tiempo real
para detectar muertes PvP y activar alertas automáticas de infracciones.

Formato detectado (AnnounceDeath=true en servertest.ini):
  - 'Kill: "atacante" killed "victima"'  (via chat del servidor)
  - 'user "jugador" disconnected player'  (desconexión)
"""
import asyncio
import logging
import os
import re
import glob
from datetime import datetime
from pathlib import Path
from discord.ext import commands

from bot.config import get_config

logger = logging.getLogger("pzadmin.log_scanner")

# Patrones de detección de muertes PvP en los logs del servidor
# Funciona con AnnounceDeath=true en servertest.ini
KILL_PATTERNS = [
    # Formato del broadcast del servidor en el chat
    re.compile(r'Kill:\s+"(.+?)"\s+killed\s+"(.+?)"'),
    # Formato alternativo del servidor en consola
    re.compile(r'player\s+"(.+?)"\s+killed\s+by\s+"(.+?)"'),
    # Formato de DebugLog: player killed
    re.compile(r'"(.+?)"\s+was\s+killed\s+by\s+"(.+?)"'),
]


class LogScanner(commands.Cog):
    """Servicio que monitorea los logs del servidor PZ en tiempo real."""

    def __init__(self, bot):
        self.bot = bot
        self.cfg = get_config()
        self._scan_task = None
        self._current_log_file = None
        self._file_position = 0

        # Ruta base de logs del servidor (configurable en config.yaml)
        raw_path = self.cfg.get("pz_server", {}).get("logs_path", "")
        self.logs_path = Path(raw_path) if raw_path else None

    async def cog_load(self):
        """Inicia el escaneo en background al cargar el cog."""
        if not self.logs_path:
            logger.warning(
                "pz_server.logs_path no configurado en config.yaml. "
                "El escáner de logs está desactivado. "
                "Agrega la ruta a los logs del servidor para activar "
                "la detección automática de PvP."
            )
            return

        if not self.logs_path.exists():
            logger.warning(
                f"La ruta de logs '{self.logs_path}' no existe. "
                "Verifica pz_server.logs_path en config.yaml."
            )
            return

        logger.info(f"Escáner de logs iniciado. Monitoreando: {self.logs_path}")
        self._scan_task = self.bot.loop.create_task(self._scan_loop())

    async def cog_unload(self):
        """Detiene el escaneo al descargar el cog."""
        if self._scan_task:
            self._scan_task.cancel()
            logger.info("Escáner de logs detenido.")

    # -------------------------------------------------------------------------
    # Loop principal de escaneo
    # -------------------------------------------------------------------------

    async def _scan_loop(self):
        """Loop asíncrono que revisa el log del servidor cada 5 segundos."""
        await self.bot.wait_until_ready()
        logger.info("Log scanner listo y monitoreando muertes PvP.")

        while True:
            try:
                await asyncio.sleep(5)

                # Buscar el archivo de log más reciente del servidor
                log_file = self._find_latest_server_log()
                if not log_file:
                    continue

                # Si cambió el archivo, reiniciar posición
                if log_file != self._current_log_file:
                    self._current_log_file = log_file
                    self._file_position = 0
                    logger.info(f"Nuevo archivo de log detectado: {log_file.name}")

                # Leer líneas nuevas desde la última posición
                new_lines = await asyncio.to_thread(
                    self._read_new_lines, log_file
                )

                # Procesar cada línea nueva
                for line in new_lines:
                    await self._process_line(line)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error en el loop de escaneo de logs: {e}")
                await asyncio.sleep(30)

    def _find_latest_server_log(self) -> Path | None:
        """
        Encuentra el archivo de log del servidor más reciente.
        Busca en subcarpetas 'logs_*' el DebugLog-server.txt más reciente,
        o directamente en la carpeta raíz (console.txt / server-console.txt).
        """
        candidates = []

        # Opción 1: Buscar DebugLog-server.txt en subdirectorios logs_*
        for pattern in ["logs_*/*DebugLog-server.txt", "*DebugLog-server.txt"]:
            files = glob.glob(str(self.logs_path / pattern))
            candidates.extend(files)

        # Opción 2: Buscar console.txt o server-console.txt en la raíz
        for fname in ["server-console.txt", "console.txt"]:
            p = self.logs_path / fname
            if p.exists():
                candidates.append(str(p))

        if not candidates:
            return None

        # Retornar el archivo modificado más recientemente
        latest = max(candidates, key=os.path.getmtime)
        return Path(latest)

    def _read_new_lines(self, log_file: Path) -> list[str]:
        """Lee líneas nuevas del archivo desde la última posición conocida."""
        try:
            file_size = log_file.stat().st_size

            # Si el archivo fue truncado (reinicio del servidor), reiniciar
            if file_size < self._file_position:
                self._file_position = 0

            if file_size == self._file_position:
                return []

            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                f.seek(self._file_position)
                new_content = f.read()
                self._file_position = f.tell()

            return new_content.splitlines()
        except Exception as e:
            logger.error(f"Error leyendo archivo de log '{log_file}': {e}")
            return []

    # -------------------------------------------------------------------------
    # Procesamiento de líneas
    # -------------------------------------------------------------------------

    async def _process_line(self, line: str):
        """Procesa una línea del log y detecta muertes PvP."""
        for pattern in KILL_PATTERNS:
            match = pattern.search(line)
            if match:
                killer = match.group(1).strip()
                victim = match.group(2).strip()
                logger.info(f"[PvP Detectado] {killer} mató a {victim}")
                await self._handle_pvp_kill(killer, victim, line)
                return  # Una línea solo puede tener un match

    async def _handle_pvp_kill(self, killer: str, victim: str, raw_line: str):
        """
        Evalúa si la muerte PvP fue legítima (guerra activa) o una infracción.
        """
        from bot.services.war_manager import WarManager
        from bot.services.discord_notifier import get_notifier

        # Ignorar auto-kills (suicidios o muertes por entorno)
        if killer.lower() == victim.lower():
            return

        wm = WarManager(self.bot)

        # Obtener las facciones de ambos jugadores
        killer_faction = await wm.get_player_faction(killer)
        victim_faction = await wm.get_player_faction(victim)

        # Determinar si hay guerra activa entre sus facciones
        war_active = False
        if killer_faction and victim_faction:
            war_active = await wm.is_war_active(killer_faction, victim_faction)

        if war_active:
            # Muerte dentro de una guerra legítima — solo logear
            logger.info(
                f"[PvP Legítimo] {killer} ({killer_faction}) → "
                f"{victim} ({victim_faction}). Guerra activa."
            )
        else:
            # ⚠️ INFRACCIÓN — muerte sin guerra activa
            logger.warning(
                f"[INFRACCIÓN PvP] {killer} ({killer_faction or 'Sin Facción'}) "
                f"mató a {victim} ({victim_faction or 'Sin Facción'}) sin guerra activa."
            )

            # Intentar extraer el arma del log (si está disponible)
            arma = self._extract_weapon(raw_line)

            # Notificar en Discord
            notifier = get_notifier()
            await notifier.notify_pvp_infraction(
                killer=killer,
                killer_faction=killer_faction,
                victim=victim,
                victim_faction=victim_faction,
                weapon=arma
            )

    def _extract_weapon(self, line: str) -> str:
        """Intenta extraer el arma usada de la línea del log."""
        # Patrones posibles: 'with a Base.Axe' o 'weapon=Axe' etc.
        weapon_patterns = [
            re.compile(r'with\s+(?:a\s+)?([A-Za-z0-9_\.]+(?:Axe|Knife|Gun|Pistol|Rifle|Bat|Hammer|Spear|Machete|Shotgun|Sword|Blade|Crowbar|Fists?))', re.IGNORECASE),
            re.compile(r'weapon[=:]\s*"?([A-Za-z0-9_\.]+)"?', re.IGNORECASE),
            re.compile(r'using\s+"?([A-Za-z0-9_\. ]+)"?', re.IGNORECASE),
        ]
        for pattern in weapon_patterns:
            m = pattern.search(line)
            if m:
                return m.group(1).strip()
        return "Desconocida"


async def setup(bot):
    await bot.add_cog(LogScanner(bot))
