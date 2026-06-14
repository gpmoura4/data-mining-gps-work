"""Helper de conexão OOM-safe para a feature 006 (raw SQL, sem ORM).

Aplica o preâmbulo que evitou OOM/`/dev/shm` nas specs anteriores:
``work_mem`` moderado, sem paralelismo, ``jit=off``, e ``search_path=gps,public``.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg2

from src.config import db_config

# Preâmbulo aplicado a toda sessão (lições das specs 004/005).
_SESSION_PREAMBLE = (
    "SET work_mem='256MB';"
    "SET max_parallel_workers_per_gather=0;"
    "SET jit=off;"
    "SET search_path=gps,public;"
)


@contextmanager
def connect() -> Iterator["psycopg2.extensions.connection"]:
    """Abre uma conexão psycopg2 já configurada (OOM-safe) e a fecha ao final."""
    conn = psycopg2.connect(db_config.url)
    try:
        with conn.cursor() as cur:
            cur.execute(_SESSION_PREAMBLE)
        conn.commit()
        yield conn
    finally:
        conn.close()
