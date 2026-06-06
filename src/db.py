"""
db.py — Gerenciador de conexão e operações com PostgreSQL

Responsabilidades:
- Gerenciar conexões via psycopg2
- Criar tabela staging temporária
- Executar COPY FROM para bulk insert
- Fazer flush da staging para a tabela principal (com construção da geometria)
- Registrar arquivos processados para idempotência
"""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from io import StringIO
from typing import Generator, Optional

import psycopg2
import psycopg2.extras
import psycopg2.extensions

from config import DatabaseConfig, TABLE_MAIN, TABLE_PROCESSED

logger = logging.getLogger("db")

# ============================================================
# Columns da staging table (ordem fixa — usada no COPY)
# ============================================================
STAGING_COLUMNS = (
    "ordem",
    "linha",
    "latitude",
    "longitude",
    "datahora_ms",
    "velocidade_raw",
    "datahoraenvio_ms",
    "datahoraservidor_ms",
    "arquivo_origem",
    "tipo_arquivo",
)

# DDL da staging table temporária
_STAGING_DDL = """
CREATE TEMP TABLE IF NOT EXISTS gps_staging (
    ordem               VARCHAR(20),
    linha               VARCHAR(20),
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    datahora_ms         BIGINT,
    velocidade_raw      INTEGER,
    datahoraenvio_ms    BIGINT,
    datahoraservidor_ms BIGINT,
    arquivo_origem      VARCHAR(512),
    tipo_arquivo        VARCHAR(20)
)
"""

# SQL de flush: staging → tabela principal com construção da geometria
_FLUSH_SQL = f"""
INSERT INTO {TABLE_MAIN} (
    ordem,
    linha,
    latitude,
    longitude,
    geom,
    datahora,
    velocidade,
    datahoraenvio,
    datahoraservidor,
    arquivo_origem,
    tipo_arquivo
)
SELECT
    ordem,
    NULLIF(linha, ''),
    latitude,
    longitude,
    -- Geometria espacial: PONTO em WGS84
    -- MakePoint(longitude, latitude) — X=lon, Y=lat (convenção GIS)
    ST_SetSRID(ST_MakePoint(longitude, latitude), 4326),
    -- Conversão de Unix Epoch ms → TIMESTAMPTZ UTC
    CASE
        WHEN datahora_ms IS NOT NULL
        THEN TO_TIMESTAMP(datahora_ms / 1000.0) AT TIME ZONE 'UTC'
        ELSE NULL
    END,
    -- Velocidade: NULL se não informada
    CASE WHEN velocidade_raw < 0 THEN NULL ELSE velocidade_raw END,
    CASE
        WHEN datahoraenvio_ms IS NOT NULL
        THEN TO_TIMESTAMP(datahoraenvio_ms / 1000.0) AT TIME ZONE 'UTC'
        ELSE NULL
    END,
    CASE
        WHEN datahoraservidor_ms IS NOT NULL
        THEN TO_TIMESTAMP(datahoraservidor_ms / 1000.0) AT TIME ZONE 'UTC'
        ELSE NULL
    END,
    arquivo_origem,
    tipo_arquivo
FROM gps_staging
WHERE latitude  IS NOT NULL
  AND longitude IS NOT NULL
  AND latitude  BETWEEN -90  AND 90
  AND longitude BETWEEN -180 AND 180
"""

# SQL para registrar arquivo processado com upsert (idempotente)
_REGISTER_FILE_SQL = f"""
INSERT INTO {TABLE_PROCESSED} (
    arquivo_relativo,
    arquivo_nome,
    tipo_arquivo,
    registros_total,
    registros_validos,
    registros_inseridos,
    registros_invalidos,
    erros_lista,
    tempo_processamento_ms
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (arquivo_relativo) DO UPDATE SET
    registros_total     = EXCLUDED.registros_total,
    registros_validos   = EXCLUDED.registros_validos,
    registros_inseridos = EXCLUDED.registros_inseridos,
    registros_invalidos = EXCLUDED.registros_invalidos,
    erros_lista         = EXCLUDED.erros_lista,
    tempo_processamento_ms = EXCLUDED.tempo_processamento_ms,
    processado_em       = NOW()
"""


# ============================================================
# DatabaseManager
# ============================================================
class DatabaseManager:
    """Encapsula todas as operações de banco de dados da pipeline."""

    def __init__(self, config: DatabaseConfig) -> None:
        self.config = config
        self._staging_created: bool = False

    # ─────────────────────────────────────────────────────────
    # Conexão
    # ─────────────────────────────────────────────────────────
    def _make_connection(self) -> psycopg2.extensions.connection:
        """Cria e retorna uma nova conexão psycopg2."""
        try:
            conn = psycopg2.connect(self.config.dsn)
            conn.autocommit = False
            # Garante que decimais são retornados como float Python
            psycopg2.extensions.register_type(psycopg2.extensions.UNICODE, conn)
            return conn
        except psycopg2.OperationalError as exc:
            logger.error(
                f"Falha ao conectar ao banco: {self.config.host}:{self.config.port} "
                f"— {exc}"
            )
            raise

    @contextmanager
    def connection(self) -> Generator[psycopg2.extensions.connection, None, None]:
        """
        Context manager para conexão com commit/rollback automático.

        Uso:
            with db_manager.connection() as conn:
                # operações...
        """
        conn = self._make_connection()
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ─────────────────────────────────────────────────────────
    # Diagnóstico e configuração de sessão
    # ─────────────────────────────────────────────────────────
    def test_connection(self) -> bool:
        """Verifica conexão e versões do PostgreSQL e PostGIS."""
        try:
            with self.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT version(), PostGIS_lib_version(), "
                        "current_database(), pg_postmaster_start_time()"
                    )
                    row = cur.fetchone()
                    pg_full, postgis_ver, db_name, start_time = row
                    pg_ver = pg_full.split(",")[0]

                    logger.info(f"PostgreSQL: {pg_ver}")
                    logger.info(f"PostGIS:    {postgis_ver}")
                    logger.info(f"Database:   {db_name}")
                    logger.info(f"Uptime:     desde {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
            return True
        except Exception as exc:
            logger.error(f"Teste de conexão falhou: {exc}")
            return False

    def set_session_performance_params(self, conn: psycopg2.extensions.connection) -> None:
        """
        Configura parâmetros de sessão para máxima performance de ingestão.

        Estas configurações são locais à sessão — não afetam outros clientes.
        """
        params = {
            # Desabilita fsync por transação — dados vão para disco de forma
            # assíncrona. Risco: perde últimas transações em crash de OS.
            # Aceitável em pipeline de ingestão onde dados vêm de arquivos.
            "synchronous_commit": "off",

            # Memória disponível para operações de sort/hash por query
            "work_mem": "256MB",

            # Memória para operações de manutenção (CREATE INDEX, VACUUM)
            "maintenance_work_mem": "512MB",

            # Desativa lock timeout para operações longas de ingestão
            "lock_timeout": "0",

            # Desativa statement timeout para COPY de arquivos grandes
            "statement_timeout": "0",
        }

        with conn.cursor() as cur:
            for param, value in params.items():
                cur.execute(f"SET {param} = %s", (value,))
        conn.commit()
        logger.debug(f"Parâmetros de sessão configurados: {params}")

    # ─────────────────────────────────────────────────────────
    # Staging Table
    # ─────────────────────────────────────────────────────────
    def ensure_staging_table(self, conn: psycopg2.extensions.connection) -> None:
        """Cria a tabela staging temporária se não existir na sessão."""
        with conn.cursor() as cur:
            cur.execute(_STAGING_DDL)
        conn.commit()
        self._staging_created = True
        logger.debug("Staging table gps_staging criada/confirmada")

    def truncate_staging(self, conn: psycopg2.extensions.connection) -> None:
        """Limpa a staging table para o próximo arquivo."""
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE gps_staging")
        # Não fazemos commit aqui — deixa para o chamador controlar a transação

    # ─────────────────────────────────────────────────────────
    # Bulk Insert via COPY
    # ─────────────────────────────────────────────────────────
    def copy_buffer_to_staging(
        self,
        conn: psycopg2.extensions.connection,
        buffer: StringIO,
    ) -> None:
        """
        Executa COPY FROM para inserir dados do StringIO na staging table.

        COPY é a forma mais rápida de inserção em massa no PostgreSQL:
        - Bypassa o parser SQL para cada linha
        - Usa protocolo binário interno
        - 10-100x mais rápido que INSERT VALUES individuais

        Args:
            conn:   Conexão ativa
            buffer: StringIO com dados TSV (tab-separated, \\N para NULL)
        """
        buffer.seek(0)
        with conn.cursor() as cur:
            cur.copy_from(
                file=buffer,
                table="gps_staging",
                sep="\t",
                null="\\N",
                columns=STAGING_COLUMNS,
            )
        logger.debug("COPY FROM buffer → gps_staging concluído")

    def flush_staging_to_main(
        self,
        conn: psycopg2.extensions.connection,
    ) -> int:
        """
        Transfere dados da staging para a tabela principal com:
        - Construção da geometria via ST_SetSRID(ST_MakePoint(lon, lat), 4326)
        - Conversão de Unix Epoch ms → TIMESTAMPTZ
        - Filtragem de coordenadas inválidas

        Returns:
            Número de linhas inseridas na tabela principal
        """
        with conn.cursor() as cur:
            cur.execute(_FLUSH_SQL)
            inserted_count = cur.rowcount

        logger.debug(f"Flush staging → {TABLE_MAIN}: {inserted_count:,} linhas inseridas")
        return inserted_count

    # ─────────────────────────────────────────────────────────
    # Controle de idempotência
    # ─────────────────────────────────────────────────────────
    def is_file_processed(
        self,
        conn: psycopg2.extensions.connection,
        arquivo_relativo: str,
    ) -> bool:
        """Verifica se o arquivo já foi processado com sucesso."""
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT 1 FROM {TABLE_PROCESSED} WHERE arquivo_relativo = %s",
                (arquivo_relativo,),
            )
            return cur.fetchone() is not None

    def register_processed_file(
        self,
        conn: psycopg2.extensions.connection,
        arquivo_relativo: str,
        arquivo_nome: str,
        tipo_arquivo: str,
        registros_total: int,
        registros_validos: int,
        registros_inseridos: int,
        registros_invalidos: int,
        erros_lista: list[str],
        tempo_ms: int,
    ) -> None:
        """Registra um arquivo como processado (upsert — idempotente)."""
        with conn.cursor() as cur:
            cur.execute(
                _REGISTER_FILE_SQL,
                (
                    arquivo_relativo,
                    arquivo_nome,
                    tipo_arquivo,
                    registros_total,
                    registros_validos,
                    registros_inseridos,
                    registros_invalidos,
                    erros_lista[:50] if erros_lista else None,  # Limita lista de erros
                    tempo_ms,
                ),
            )
        logger.debug(f"Arquivo registrado: {arquivo_relativo}")

    # ─────────────────────────────────────────────────────────
    # Operação completa por arquivo (orquestra staging → main)
    # ─────────────────────────────────────────────────────────
    def ingest_buffer(
        self,
        conn: psycopg2.extensions.connection,
        buffer: StringIO,
    ) -> int:
        """
        Pipeline completo de ingestão de um buffer CSV:
        1. COPY buffer → staging
        2. INSERT staging → main (com geom)
        3. TRUNCATE staging
        4. COMMIT

        Returns:
            Número de linhas inseridas na tabela principal
        """
        start = time.monotonic()

        self.copy_buffer_to_staging(conn, buffer)
        inserted = self.flush_staging_to_main(conn)
        self.truncate_staging(conn)
        conn.commit()

        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.debug(f"ingest_buffer: {inserted:,} registros em {elapsed_ms}ms")
        return inserted

    def get_table_count(
        self,
        conn: psycopg2.extensions.connection,
        table: Optional[str] = None,
    ) -> int:
        """Retorna contagem aproximada de linhas (via pg_class — instantâneo)."""
        target = table or TABLE_MAIN
        schema, tname = target.split(".", 1)
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT reltuples::bigint
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s AND c.relname = %s
                """,
                (schema, tname),
            )
            row = cur.fetchone()
            return row[0] if row else 0
