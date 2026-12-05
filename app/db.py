from contextlib import contextmanager
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

_pool: ConnectionPool | None = None
SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def init_db() -> None:
    """Idempotent: create extension + tables. Must run before the pool registers the vector type."""
    with psycopg.connect(settings.database_url, autocommit=True) as c:
        c.execute(SCHEMA.read_text())


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
    conn.commit()


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            settings.database_url, min_size=1, max_size=10, open=True,
            kwargs={"row_factory": dict_row}, configure=_configure,
        )
    return _pool


@contextmanager
def conn():
    with pool().connection() as c:
        yield c
