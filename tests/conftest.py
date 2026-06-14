"""
conftest.py — fixtures compartilhadas para os testes da pipeline.

Convenções (constituição, Testing Standards):
- Testes de integração rodam contra o PostgreSQL + PostGIS real (Docker Compose).
- Quando o banco está inacessível, os testes de integração são SKIPPED (não falham),
  refletindo a semântica de erro de infraestrutura (exit code 2) da pipeline.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Garante que `import config`, `import processor`, etc. (estilo src/) funcionem nos testes.
_SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(_SRC))

from config import db_config  # noqa: E402


@pytest.fixture(scope="session")
def db_conn():
    """
    Conexão psycopg2 com o banco real. SKIP se indisponível.

    Uso exclusivo dos testes de integração.
    """
    psycopg2 = pytest.importorskip("psycopg2")
    try:
        conn = psycopg2.connect(db_config.dsn)
    except psycopg2.OperationalError as exc:
        pytest.skip(f"Banco indisponível (infra) — pulando integração: {exc}")
    conn.autocommit = False
    yield conn
    conn.rollback()
    conn.close()


# ── Registros mínimos por subpasta (espelham a estrutura real do dataset) ──
_REC_COM_TIMESTAMP = {
    "ordem": "A29024",
    "latitude": "-22,94613",
    "longitude": "-43,18253",
    "datahora": "1716065990000",
    "velocidade": "33",
    "linha": "472",
    "datahoraenvio": "1716066000000",
    "datahoraservidor": "1716066030000",
}
# A pasta `teste` traz registros sem timestamp/velocidade (alvo de previsão).
_REC_SEM_TIMESTAMP = {
    "id": 1,
    "ordem": "C13112",
    "linha": "878",
    "latitude": "-22,92365",
    "longitude": "-43,3614",
}

_FIXTURE_LAYOUT = {
    "teste": ("2024-05-11", "2024-05-11_08.json", [_REC_SEM_TIMESTAMP]),
    "testes sem resposta": ("2024-05-16", "2024-05-16_06.json", [_REC_COM_TIMESTAMP]),
    "treino": ("2024-04-25", "2024-04-25_00.json", [_REC_COM_TIMESTAMP]),
}


@pytest.fixture
def dataset_tmp(tmp_path: Path) -> Path:
    """
    Constrói um dataset mínimo em disco com as três subpastas
    (`teste`, `testes sem resposta`, `treino`), cada uma com um dia e um JSON válido.

    Retorna o diretório raiz do dataset temporário.
    """
    root = tmp_path / "dataset"
    for subfolder, (day, filename, records) in _FIXTURE_LAYOUT.items():
        day_dir = root / subfolder / day
        day_dir.mkdir(parents=True, exist_ok=True)
        (day_dir / filename).write_text(
            json.dumps(records, ensure_ascii=False), encoding="utf-8"
        )
    return root
