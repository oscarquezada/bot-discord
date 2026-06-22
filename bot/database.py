"""
PZ-Admin — Base de datos SQLite (async)
Inicialización de tablas y helpers simplificados.
"""
import aiosqlite
import logging
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).parent.parent / "data" / "pzadmin.db"
logger = logging.getLogger("pzadmin.database")

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS wars (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    attacker_name          TEXT NOT NULL,
    defender_name          TEXT NOT NULL,
    reason                 TEXT NOT NULL,
    declared_by_discord_id TEXT NOT NULL,
    declared_at            DATETIME NOT NULL,
    prep_end_at            DATETIME NOT NULL,
    war_end_at             DATETIME NOT NULL,
    status                 TEXT DEFAULT 'preparing' -- preparing, active, ended, cancelled
);

CREATE TABLE IF NOT EXISTS migrations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    migration_number INTEGER NOT NULL,
    scheduled_at     DATETIME NOT NULL,
    started_at       DATETIME,
    ended_at         DATETIME,
    status           TEXT DEFAULT 'scheduled' -- scheduled, active, ended
);

CREATE TABLE IF NOT EXISTS events (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    title              TEXT NOT NULL,
    description        TEXT,
    scheduled_at       DATETIME,
    status             TEXT DEFAULT 'created' -- created, active, ended
);

CREATE TABLE IF NOT EXISTS server_restarts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    restart_type TEXT NOT NULL,          -- scheduled / manual
    executed_at  DATETIME,
    success      INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS faction_members (
    username     TEXT PRIMARY KEY,       -- Nombre exacto del personaje in-game
    faction_name TEXT NOT NULL           -- Nombre de la facción a la que pertenece
);
"""


async def init_db():
    """Crea las tablas si no existen."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()
    logger.info(f"Base de datos inicializada en {DB_PATH}")


async def get_db() -> aiosqlite.Connection:
    """Retorna conexión async a la base de datos."""
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    return db


# ---------------------------------------------------------------------------
# Helpers — Guerras
# ---------------------------------------------------------------------------

async def get_active_wars() -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM wars WHERE status IN ('preparing', 'active') ORDER BY declared_at DESC"
        ) as cur:
            return await cur.fetchall()


async def get_war_by_id(war_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM wars WHERE id = ?", (war_id,)) as cur:
            return await cur.fetchone()


# ---------------------------------------------------------------------------
# Helpers — Migraciones
# ---------------------------------------------------------------------------

async def get_active_migration():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM migrations WHERE status = 'active' LIMIT 1"
        ) as cur:
            return await cur.fetchone()


async def get_next_migration():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM migrations WHERE status = 'scheduled' ORDER BY scheduled_at ASC LIMIT 1"
        ) as cur:
            return await cur.fetchone()


async def get_migration_history(limit: int = 10) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM migrations ORDER BY migration_number DESC LIMIT ?", (limit,)
        ) as cur:
            return await cur.fetchall()


async def get_last_migration_number() -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT MAX(migration_number) FROM migrations"
        ) as cur:
            row = await cur.fetchone()
            return row[0] or 0
