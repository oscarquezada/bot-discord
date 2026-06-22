"""
PZ-Admin — Carga y validación de configuración
"""
import yaml
import sys
from pathlib import Path


CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"


def load_config() -> dict:
    """Carga el config.yaml y valida campos críticos."""
    if not CONFIG_PATH.exists():
        print(f"[ERROR] No se encontró config.yaml en {CONFIG_PATH}")
        print("Edita el config.yaml y completa todos los valores marcados con CAMBIAR.")
        sys.exit(1)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    _validate(cfg)
    return cfg


def _validate(cfg: dict):
    """Valida que los campos críticos estén configurados."""
    errores = []

    if cfg["discord"]["token"] == "CAMBIAR" or not cfg["discord"]["token"]:
        errores.append("discord.token no configurado")

    if cfg["discord"]["guild_id"] == 0:
        errores.append("discord.guild_id no configurado")

    if cfg["pz_server"]["host"] == "192.168.1.X":
        errores.append("pz_server.host no configurado")

    if cfg["pz_server"]["rcon_password"] == "CAMBIAR":
        errores.append("pz_server.rcon_password no configurado")

    if errores:
        print("\n[ERROR] Faltan configuraciones críticas en config.yaml:")
        for e in errores:
            print(f"  ❌ {e}")
        print("\nEdita config.yaml y completa los valores marcados.\n")
        sys.exit(1)


# Instancia global
_config: dict | None = None


def get_config() -> dict:
    global _config
    if _config is None:
        _config = load_config()
    return _config
