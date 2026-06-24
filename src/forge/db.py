import os
import psycopg
from psycopg.rows import dict_row

def _dsn() -> str:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is not set (see .env.example)")
    return dsn

def connect():
    """Open a Postgres connection with dict rows. Commits on clean exit, rolls back on error."""
    return psycopg.connect(_dsn(), row_factory=dict_row)
