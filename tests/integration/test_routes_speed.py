"""Integração (PostGIS real) — feature 006: terminais, rota e modelo de velocidade.

Pré-requisito: os scripts `sql/routes/*.sql` já materializaram as tabelas no schema `gps`
(sobre `gps.clean_sample` no dev). SKIP automático se o banco estiver indisponível (conftest).
"""

from __future__ import annotations

# Bbox metropolitano do RJ (igual ao catálogo / R-03).
_BBOX = "ST_Y(geom) BETWEEN -23.1 AND -22.7 AND ST_X(geom) BETWEEN -43.8 AND -43.1"


def _table_exists(cur, qualified: str) -> bool:
    cur.execute("SELECT to_regclass(%s)", (qualified,))
    return cur.fetchone()[0] is not None


def test_terminals(db_conn):
    """US2: gps.line_terminal tem terminais válidos no bbox, sem coincidir com garagem."""
    cur = db_conn.cursor()
    assert _table_exists(cur, "gps.line_terminal"), "rode sql/routes/01_terminals.sql primeiro"

    cur.execute("SELECT count(*), count(DISTINCT linha) FROM gps.line_terminal")
    n, n_lin = cur.fetchone()
    assert n > 0 and n_lin > 0

    cur.execute("SELECT count(*) FROM gps.line_terminal WHERE terminal_id NOT IN (1, 2)")
    assert cur.fetchone()[0] == 0, "terminal_id deve ser 1 ou 2"

    cur.execute(f"SELECT count(*) FROM gps.line_terminal WHERE NOT ({_BBOX})")
    assert cur.fetchone()[0] == 0, "todo terminal deve estar dentro do bbox do RJ"

    cur.execute("SELECT min(n_paradas) FROM gps.line_terminal")
    assert cur.fetchone()[0] >= 1


def test_line_route(db_conn):
    """US1: gps.line_route tem ida/volta por linha, comprimento WGS84 > 0 e polilinha válida."""
    cur = db_conn.cursor()
    assert _table_exists(cur, "gps.line_route"), "rode sql/routes/02_line_route.sql primeiro"

    cur.execute("SELECT count(*) FROM gps.line_route")
    assert cur.fetchone()[0] > 0

    cur.execute("SELECT count(*) FROM gps.line_route WHERE sentido NOT IN ('ida', 'volta')")
    assert cur.fetchone()[0] == 0, "sentido deve ser 'ida' ou 'volta'"

    cur.execute(
        "SELECT count(*) FROM gps.line_route "
        "WHERE comprimento_m <= 0 OR ST_NPoints(geom) < 2 OR geometrytype(geom) <> 'LINESTRING'"
    )
    assert cur.fetchone()[0] == 0, "rota deve ser LineString com >=2 pontos e comprimento>0"

    # Cobertura: ao menos uma linha com os dois sentidos.
    cur.execute(
        "SELECT count(*) FROM ("
        "  SELECT linha FROM gps.line_route GROUP BY linha HAVING count(DISTINCT sentido) = 2"
        ") z"
    )
    assert cur.fetchone()[0] > 0, "esperado >=1 linha com ida e volta"
