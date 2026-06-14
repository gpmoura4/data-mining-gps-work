"""
Integração (PostGIS real) — rótulos por pasta + paridade de campos.

Exercita o caminho REAL staging → bus_tracking (COPY + INSERT com geom) usando
os métodos de baixo nível do DatabaseManager, dentro de UMA transação revertida
no final (rollback). Filtra por `arquivo_origem LIKE 'PYTEST/%'`, então não
depende de esvaziar a tabela real nem deixa resíduo.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("psycopg2")

_SRC = Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(_SRC))

from config import db_config  # noqa: E402
from db import DatabaseManager  # noqa: E402
from ingest import derive_tipo_arquivo  # noqa: E402
from processor import process_json_file  # noqa: E402

# NOT VALID: enforça o CHECK nos INSERTs novos sem revalidar as 55M linhas
# legadas pré-existentes (que ainda têm rótulos antigos). Mantém o teste
# isolado — a tabela real não é esvaziada; tudo é revertido no rollback.
_NEW_CONSTRAINT = (
    "ALTER TABLE gps.bus_tracking DROP CONSTRAINT IF EXISTS chk_tipo; "
    "ALTER TABLE gps.bus_tracking ADD CONSTRAINT chk_tipo "
    "CHECK (tipo_arquivo IN ('teste', 'testes sem resposta', 'treino')) NOT VALID;"
)


def test_reingest_labels_and_field_parity(db_conn, dataset_tmp) -> None:
    db_conn.rollback()
    dbm = DatabaseManager(db_config)
    try:
        # Domínio novo da constraint apenas no escopo desta transação
        with db_conn.cursor() as cur:
            cur.execute(_NEW_CONSTRAINT)

        dbm.ensure_staging_table(db_conn)

        # Ingestão real (staging → main) de cada arquivo do fixture
        for fp in sorted(dataset_tmp.rglob("*.json")):
            label = derive_tipo_arquivo(fp, dataset_tmp)
            rel = "PYTEST/" + str(fp.relative_to(dataset_tmp))
            buffer, result = process_json_file(fp, rel, label)
            assert result.valid_records > 0, f"sem registros válidos em {fp}"
            dbm.copy_buffer_to_staging(db_conn, buffer)
            dbm.flush_staging_to_main(db_conn)
            dbm.truncate_staging(db_conn)

        with db_conn.cursor() as cur:
            # (a) exatamente os três rótulos, nada mais
            cur.execute(
                "SELECT DISTINCT tipo_arquivo FROM gps.bus_tracking "
                "WHERE arquivo_origem LIKE 'PYTEST/%' ORDER BY 1"
            )
            assert [r[0] for r in cur.fetchall()] == [
                "teste",
                "testes sem resposta",
                "treino",
            ]

            # (b) sem nulos / sem rótulos legados entre os carregados
            cur.execute(
                "SELECT COUNT(*) FROM gps.bus_tracking WHERE arquivo_origem LIKE 'PYTEST/%' "
                "AND (tipo_arquivo IS NULL OR tipo_arquivo IN "
                "('full','training','sem_resposta'))"
            )
            assert cur.fetchone()[0] == 0

            # (c) SC-003: rótulo bate com a subpasta de origem
            cur.execute(
                "SELECT COUNT(*) FROM gps.bus_tracking "
                "WHERE arquivo_origem LIKE 'PYTEST/treino/%' AND tipo_arquivo <> 'treino'"
            )
            assert cur.fetchone()[0] == 0

            # (d) paridade de campos — registro treino (completo): geom 4326 + timestamp
            cur.execute(
                "SELECT ST_SRID(geom), datahora IS NOT NULL "
                "FROM gps.bus_tracking WHERE arquivo_origem LIKE 'PYTEST/treino/%' LIMIT 1"
            )
            srid, has_datahora = cur.fetchone()
            assert srid == 4326
            assert has_datahora is True

            # (e) registro teste (alvo de previsão): sem timestamp, geom válida
            cur.execute(
                "SELECT ST_SRID(geom), datahora "
                "FROM gps.bus_tracking WHERE arquivo_origem LIKE 'PYTEST/teste/%' LIMIT 1"
            )
            srid_t, datahora_t = cur.fetchone()
            assert srid_t == 4326
            assert datahora_t is None
    finally:
        db_conn.rollback()
