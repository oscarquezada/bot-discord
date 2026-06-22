"""
PZ-Admin — Cliente RCON para Project Zomboid
Wrapper asíncrono para mcrcon.
"""
import asyncio
import logging
from mcrcon import MCRcon
from bot.config import get_config

logger = logging.getLogger("pzadmin.rcon")

class RCONClient:
    def __init__(self):
        cfg = get_config()
        self.host = cfg["pz_server"]["rcon_host"]
        self.port = int(cfg["pz_server"]["rcon_port"])
        self.password = cfg["pz_server"]["rcon_password"]

    def _send_sync(self, command: str) -> str:
        """Envía un comando de forma síncrona usando MCRcon."""
        try:
            with MCRcon(self.host, self.password, port=self.port, timeout=10) as rcon:
                response = rcon.command(command)
                return response
        except Exception as e:
            logger.error(f"Error en comando RCON '{command}': {e}")
            raise e

    async def send(self, command: str) -> str:
        """Envía un comando RCON asíncronamente ejecutando el bloqueo en un hilo secundario."""
        try:
            # Ejecuta la llamada síncrona en un pool de hilos para no bloquear el loop de asyncio
            response = await asyncio.to_thread(self._send_sync, command)
            return response
        except Exception as e:
            logger.error(f"Fallo al enviar comando RCON '{command}': {e}")
            raise e

    async def check_connection(self) -> bool:
        """Verifica si el puerto RCON responde y acepta la contraseña."""
        try:
            await self.send("players")
            return True
        except Exception:
            return False
