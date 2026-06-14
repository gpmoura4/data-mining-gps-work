"""
config.py — Configuração centralizada da pipeline

Todas as configurações são lidas de variáveis de ambiente (via .env).
Valores padrão sensatos para desenvolvimento local.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Carrega .env a partir da raiz do projeto (2 níveis acima de src/)
_PROJECT_ROOT = Path(__file__).parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


# ============================================================
# Configuração do Banco de Dados
# ============================================================
@dataclass(frozen=True)
class DatabaseConfig:
    host: str = os.getenv("DB_HOST", "localhost")
    port: int = int(os.getenv("DB_PORT", "5432"))
    name: str = os.getenv("DB_NAME", "gps_bus_rio")
    user: str = os.getenv("DB_USER", "gps_user")
    password: str = os.getenv("DB_PASSWORD", "gps_secure_pass_2024")
    schema: str = "gps"

    # Timeout de conexão em segundos
    connect_timeout: int = 15

    @property
    def dsn(self) -> str:
        """DSN para psycopg2.connect() via keyword arguments."""
        return (
            f"host={self.host} port={self.port} dbname={self.name} "
            f"user={self.user} password={self.password} "
            f"connect_timeout={self.connect_timeout} "
            f"options='-c search_path={self.schema},public'"
        )

    @property
    def url(self) -> str:
        """URL de conexão no formato SQLAlchemy/URI."""
        return (
            f"postgresql://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.name}"
        )

    def __repr__(self) -> str:
        # Não expõe senha em logs
        return (
            f"DatabaseConfig(host={self.host!r}, port={self.port}, "
            f"name={self.name!r}, user={self.user!r})"
        )


# ============================================================
# Domínio de rótulos de tipo_arquivo
# ============================================================
# Fonte autoritativa dos rótulos de `tipo_arquivo`, derivados da subpasta de
# origem do dataset. Compartilhado pela derivação por pasta (ingest.derive_tipo_arquivo)
# e pela constraint chk_tipo (migrations/0001_relabel_tipo_arquivo.sql e sql/02_schema.sql).
# Mantido sem "magic strings" espalhadas pelo código.
TIPO_ARQUIVO_LABELS: tuple[str, ...] = ("teste", "testes sem resposta", "treino")


# ============================================================
# Configuração da Pipeline de Ingestão
# ============================================================
@dataclass(frozen=True)
class IngestConfig:
    # Diretório raiz do dataset
    dataset_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("DATASET_DIR", str(_PROJECT_ROOT / "dataset"))
        )
    )

    # Diretório de logs
    logs_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("LOGS_DIR", str(_PROJECT_ROOT / "logs"))
        )
    )

    # Número máximo de registros por operação COPY
    # Aumentar = mais memória, menos operações. Reduzir = menos RAM pico.
    batch_size: int = int(os.getenv("BATCH_SIZE", "100000"))

    # Pular arquivos já registrados em pipeline_processed_files
    skip_processed: bool = os.getenv("SKIP_PROCESSED", "true").lower() == "true"

    # Validar coordenadas dentro do bounding box do Rio de Janeiro
    validate_rio_bbox: bool = (
        os.getenv("VALIDATE_RIO_BBOX", "true").lower() == "true"
    )

    # Prefixos de arquivo a ignorar (ex: "resposta-" não tem dados espaciais)
    skip_file_prefixes: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            p.strip()
            for p in os.getenv("SKIP_FILE_PREFIXES", "resposta-").split(",")
            if p.strip()
        )
    )

    # Nível de log
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

    def __post_init__(self) -> None:
        # Garante que os diretórios existem
        object.__setattr__(self, "dataset_dir", Path(self.dataset_dir))
        object.__setattr__(self, "logs_dir", Path(self.logs_dir))


# ============================================================
# Bounding Box do Rio de Janeiro (com margem generosa)
# ============================================================
@dataclass(frozen=True)
class RioBoundingBox:
    """Limites geográficos aproximados do estado do Rio de Janeiro."""
    lat_min: float = -23.50
    lat_max: float = -20.50
    lon_min: float = -45.00
    lon_max: float = -40.50

    def contains(self, lat: float, lon: float) -> bool:
        return (
            self.lat_min <= lat <= self.lat_max
            and self.lon_min <= lon <= self.lon_max
        )


# ============================================================
# Instâncias globais (importadas pelos demais módulos)
# ============================================================
db_config = DatabaseConfig()
ingest_config = IngestConfig()
rio_bbox = RioBoundingBox()

# Constantes de schema
TABLE_MAIN = f"{db_config.schema}.bus_tracking"
TABLE_PROCESSED = f"{db_config.schema}.pipeline_processed_files"
