"""
processor.py — Processamento e validação dos dados GPS

Responsabilidades:
- Detectar o tipo de arquivo JSON (full, training, sem_resposta)
- Parsear e validar cada registro
- Converter tipos (vírgula → float, epoch ms → mantido como int para SQL)
- Gerar buffer TSV (StringIO) otimizado para COPY
- Retornar estatísticas detalhadas de processamento
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Optional

from config import ingest_config, rio_bbox

logger = logging.getLogger("processor")

# Separador de colunas para COPY (tab)
_SEP = "\t"
# Representação de NULL para COPY
_NULL = "\\N"

# ============================================================
# Resultado do processamento de um arquivo
# ============================================================
@dataclass
class ProcessingResult:
    file_path: Path
    file_type: str = "unknown"
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    skipped_records: int = 0  # Fora do bbox do Rio, etc.
    errors: list[str] = field(default_factory=list)
    elapsed_ms: int = 0

    @property
    def success_rate(self) -> float:
        if self.total_records == 0:
            return 0.0
        return self.valid_records / self.total_records * 100

    def add_error(self, msg: str, limit: int = 100) -> None:
        """Adiciona erro à lista com limite para evitar listas gigantes."""
        if len(self.errors) < limit:
            self.errors.append(msg)

    def __repr__(self) -> str:
        return (
            f"ProcessingResult(file={self.file_path.name!r}, "
            f"type={self.file_type!r}, "
            f"total={self.total_records}, valid={self.valid_records}, "
            f"invalid={self.invalid_records})"
        )


# ============================================================
# Funções de parsing/validação (baixo nível)
# ============================================================
def parse_float_br(value: object) -> Optional[float]:
    """
    Converte string com separador decimal BR (vírgula) para float.

    Exemplos:
        "-22,84753" → -22.84753
        "-43.2474"  → -43.2474   (já com ponto)
        None        → None
        ""          → None
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def parse_int_safe(value: object) -> Optional[int]:
    """Converte para int de forma segura, retorna None em caso de falha."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        # Suporta floats como "64.0"
        return int(float(s))
    except (ValueError, TypeError):
        return None


def parse_epoch_ms(value: object) -> Optional[int]:
    """
    Valida e retorna timestamp em Unix Epoch milliseconds.

    Range válido: 2000-01-01 a 2100-01-01
    Qualquer valor fora do range é considerado corrompido.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        ts = int(float(s))
        # 2000-01-01: 946684800000 ms
        # 2100-01-01: 4102444800000 ms
        if not (946_684_800_000 <= ts <= 4_102_444_800_000):
            return None
        return ts
    except (ValueError, TypeError):
        return None


def is_coordinate_valid(lat: float, lon: float) -> bool:
    """Valida coordenadas dentro do bounding box configurado."""
    if ingest_config.validate_rio_bbox:
        return rio_bbox.contains(lat, lon)
    # Validação global mínima
    return -90 <= lat <= 90 and -180 <= lon <= 180


# ============================================================
# Detecção de tipo de arquivo
# ============================================================
def detect_file_type(filename: str, sample: dict) -> str:
    """
    Detecta o tipo do arquivo com base no nome e nos campos disponíveis.

    Tipos:
    - 'full':         Arquivo completo com GPS (ordem, lat, lon, datahora, velocidade)
    - 'training':     Arquivo de treino — tem coordenadas, pode ter ou não datahora
    - 'sem_resposta': Arquivo de teste sem resposta (mesmo estrutura que full)
    - 'resposta':     Apenas ids e datahora — sem coordenadas (SKIP)
    - 'sem_coords':   Tem ordem/linha/datahora mas sem coordenadas (SKIP)
    - 'unknown':      Estrutura não reconhecida
    """
    lower = filename.lower()
    has_coords = "latitude" in sample and "longitude" in sample
    has_datahora = "datahora" in sample
    has_velocidade = "velocidade" in sample
    has_ordem = "ordem" in sample

    # Arquivos de resposta: nunca têm coordenadas, só ids e timestamps
    if lower.startswith("resposta-"):
        return "resposta"

    # Sem coordenadas e sem velocidade — não tem dados espaciais úteis
    if not has_coords:
        return "sem_coords"

    # Com coordenadas: determina subtipo
    if has_coords and has_datahora and has_velocidade:
        return "full"

    if has_coords and not has_datahora:
        return "training"  # Dados de treino: só coords + identificação

    if has_coords and has_datahora and not has_velocidade:
        return "training"  # Variante com timestamp mas sem velocidade

    return "unknown"


# ============================================================
# Escrita de uma linha no buffer TSV
# ============================================================
def _write_row(buffer: StringIO, fields: list[str]) -> None:
    """Escreve uma linha tab-separated no buffer."""
    buffer.write(_SEP.join(fields))
    buffer.write("\n")


def _to_col(value: Optional[object]) -> str:
    """Converte valor para string de coluna TSV (\\N para NULL)."""
    if value is None:
        return _NULL
    return str(value)


# ============================================================
# Processamento principal do arquivo JSON
# ============================================================
def process_json_file(
    file_path: Path,
    arquivo_relativo: str,
    tipo_arquivo: str,
) -> tuple[StringIO, ProcessingResult]:
    """
    Lê um arquivo JSON de GPS, valida e transforma os registros,
    retornando um buffer TSV pronto para COPY e estatísticas.

    O buffer segue a ordem das colunas de STAGING_COLUMNS:
        ordem, linha, latitude, longitude, datahora_ms,
        velocidade_raw, datahoraenvio_ms, datahoraservidor_ms,
        arquivo_origem, tipo_arquivo

    Args:
        file_path:         Caminho absoluto do arquivo JSON
        arquivo_relativo:  Caminho relativo para usar como ID na pipeline
        tipo_arquivo:      Rótulo derivado da subpasta de origem (ex.: "treino").
                           É gravado verbatim na coluna `tipo_arquivo`. A detecção
                           por conteúdo (`detect_file_type`) é usada apenas para
                           decidir pular arquivos sem coordenadas.

    Returns:
        Tuple (StringIO buffer TSV, ProcessingResult com estatísticas)
    """
    result = ProcessingResult(file_path=file_path)
    buffer = StringIO()

    # ── 1. Leitura do arquivo ────────────────────────────────
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            raw = json.load(fh)
    except json.JSONDecodeError as exc:
        result.add_error(f"JSON inválido: {exc}")
        logger.warning(f"JSON inválido: {file_path.name} — {exc}")
        return buffer, result
    except OSError as exc:
        result.add_error(f"Erro de leitura: {exc}")
        logger.error(f"Erro ao ler arquivo: {file_path} — {exc}")
        return buffer, result

    # ── 2. Valida estrutura raiz ─────────────────────────────
    if not isinstance(raw, list):
        result.add_error("JSON raiz não é uma lista")
        logger.warning(f"Estrutura inesperada em {file_path.name}: raiz não é lista")
        return buffer, result

    if not raw:
        logger.debug(f"Arquivo vazio (lista sem registros): {file_path.name}")
        return buffer, result

    # ── 3. Rótulo vem da subpasta; detecção por conteúdo só decide o skip ──
    first_record = raw[0] if isinstance(raw[0], dict) else {}
    content_type = detect_file_type(file_path.name, first_record)
    result.file_type = tipo_arquivo  # rótulo armazenado = subpasta de origem

    # Arquivos sem dados espaciais — pular graciosamente (validação preservada)
    if content_type in ("resposta", "sem_coords"):
        logger.debug(
            f"Pulando arquivo sem coordenadas ({content_type}): {file_path.name}"
        )
        result.skipped_records = len(raw)
        return buffer, result

    result.total_records = len(raw)

    # ── 4. Processa cada registro ────────────────────────────
    for idx, record in enumerate(raw):
        if not isinstance(record, dict):
            result.invalid_records += 1
            result.add_error(f"Row {idx}: não é um dict — tipo={type(record).__name__}")
            continue

        # Campos obrigatórios: ordem, latitude, longitude
        ordem_raw = record.get("ordem", "")
        ordem = str(ordem_raw).strip()[:20] if ordem_raw else ""

        if not ordem:
            result.invalid_records += 1
            result.add_error(f"Row {idx}: campo 'ordem' vazio")
            continue

        lat = parse_float_br(record.get("latitude"))
        lon = parse_float_br(record.get("longitude"))

        if lat is None or lon is None:
            result.invalid_records += 1
            result.add_error(
                f"Row {idx} ({ordem}): coordenadas inválidas "
                f"lat={record.get('latitude')!r} lon={record.get('longitude')!r}"
            )
            continue

        if not is_coordinate_valid(lat, lon):
            result.invalid_records += 1
            result.add_error(
                f"Row {idx} ({ordem}): fora do bounding box "
                f"[{lat:.5f}, {lon:.5f}]"
            )
            continue

        # Campos opcionais
        linha_raw = record.get("linha")
        linha = str(linha_raw).strip()[:20] if linha_raw else None

        datahora_ms = parse_epoch_ms(record.get("datahora"))
        velocidade = parse_int_safe(record.get("velocidade"))

        # Validação básica de velocidade (ônibus não andam a >200 km/h)
        if velocidade is not None and velocidade > 200:
            result.add_error(
                f"Row {idx} ({ordem}): velocidade suspeita={velocidade} km/h "
                f"(mantida no banco mas sinalizada)"
            )

        datahoraenvio_ms = parse_epoch_ms(record.get("datahoraenvio"))
        datahoraservidor_ms = parse_epoch_ms(record.get("datahoraservidor"))

        # ── Escreve linha no buffer TSV ──────────────────────
        _write_row(buffer, [
            ordem,
            _to_col(linha),
            str(lat),
            str(lon),
            _to_col(datahora_ms),
            _to_col(velocidade),
            _to_col(datahoraenvio_ms),
            _to_col(datahoraservidor_ms),
            arquivo_relativo,
            tipo_arquivo,
        ])
        result.valid_records += 1

    # ── 5. Posiciona buffer no início para leitura ───────────
    buffer.seek(0)

    if result.invalid_records > 0:
        logger.debug(
            f"{file_path.name}: {result.invalid_records} registros inválidos "
            f"({result.success_rate:.1f}% taxa de sucesso)"
        )

    return buffer, result
