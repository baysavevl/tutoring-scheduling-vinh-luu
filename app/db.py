"""Where the database is, and what time the tool thinks it is."""
import os
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://postgres@localhost:54329/brightpath")
SCHEMA = Path(__file__).with_name("schema.sql")


def now() -> datetime:
    """Pinned inside the export's week, one hour after Friday became final."""
    return datetime.fromisoformat(os.environ.get("BRIGHTPATH_NOW", "2026-03-05T17:00"))


def connect(url: str | None = None) -> psycopg.Connection:
    # autocommit: each `with conn.transaction()` commits as it ends, so the API
    # never answers "saved" before the database has agreed.
    return psycopg.connect(url or DATABASE_URL, autocommit=True, row_factory=dict_row, connect_timeout=5)


def recreate(conn: psycopg.Connection) -> None:
    """Drop everything and build an empty register."""
    with conn.transaction():
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        conn.execute(SCHEMA.read_text())
        conn.execute("INSERT INTO rooms SELECT 'R' || n FROM generate_series(1, 6) n")
