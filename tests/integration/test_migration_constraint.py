"""
Integração (PostGIS real) — migration 0001: truncate + troca de constraint.

ISOLAMENTO: tudo roda dentro de UMA transação revertida no final (rollback).
O TRUNCATE é transacional no PostgreSQL, então as 55M linhas reais são
restauradas no rollback — o teste nunca destrói dados permanentemente.
"""

from __future__ import annotations

from pathlib import Path

import pytest

psycopg2 = pytest.importorskip("psycopg2")
import psycopg2.errors  # noqa: E402

MIGRATION = (
    Path(__file__).resolve().parents[2] / "migrations" / "0001_relabel_tipo_arquivo.sql"
)


def _apply_migration(cur) -> None:
    cur.execute(MIGRATION.read_text(encoding="utf-8"))


def _insert_sql(label: str) -> str:
    return (
        "INSERT INTO gps.bus_tracking "
        "(ordem, latitude, longitude, geom, arquivo_origem, tipo_arquivo) VALUES "
        "('TEST01', -22.9, -43.2, ST_SetSRID(ST_MakePoint(-43.2, -22.9), 4326), "
        f"'PYTEST/x.json', '{label}')"
    )


def test_migration_truncates_and_swaps_constraint(db_conn) -> None:
    db_conn.rollback()  # parte de um estado limpo
    try:
        with db_conn.cursor() as cur:
            _apply_migration(cur)

            # (a) tabelas esvaziadas
            cur.execute("SELECT COUNT(*) FROM gps.bus_tracking")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT COUNT(*) FROM gps.pipeline_processed_files")
            assert cur.fetchone()[0] == 0

            # (b) rótulo novo é aceito
            cur.execute("SAVEPOINT sp")
            cur.execute(_insert_sql("treino"))
            cur.execute("RELEASE SAVEPOINT sp")

            # (c) rótulo legado é rejeitado pelo novo CHECK
            cur.execute("SAVEPOINT sp_bad")
            with pytest.raises(psycopg2.errors.CheckViolation):
                cur.execute(_insert_sql("full"))
            cur.execute("ROLLBACK TO SAVEPOINT sp_bad")

            # (d) idempotência: reaplicar a migration não falha e re-esvazia
            _apply_migration(cur)
            cur.execute("SELECT COUNT(*) FROM gps.bus_tracking")
            assert cur.fetchone()[0] == 0
    finally:
        db_conn.rollback()  # restaura os dados reais
