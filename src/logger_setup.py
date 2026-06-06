"""
logger_setup.py — Configuração de logging estruturado

Combina:
- RichHandler: saída colorida e formatada no terminal
- FileHandler: logs detalhados em arquivo (DEBUG level)
- Formatação JSON opcional para integração com sistemas de monitoramento
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.theme import Theme

# Tema personalizado para o console
_THEME = Theme(
    {
        "logging.level.debug": "dim cyan",
        "logging.level.info": "bright_green",
        "logging.level.warning": "bright_yellow",
        "logging.level.error": "bright_red",
        "logging.level.critical": "bold bright_red on white",
        "repr.number": "bold cyan",
        "repr.string": "green",
    }
)

# Console global — importado por outros módulos para exibir painéis e tabelas
console = Console(theme=_THEME, highlight=True)


def setup_logger(
    name: str,
    logs_dir: Path,
    level: str = "INFO",
) -> logging.Logger:
    """
    Configura e retorna um logger com dois handlers:

    1. RichHandler  → terminal formatado (nível = level)
    2. FileHandler  → arquivo .log completo (nível = DEBUG)

    Args:
        name:     Nome do logger (ex: "ingest", "processor")
        logs_dir: Diretório onde o arquivo de log será criado
        level:    Nível mínimo para o terminal (default: INFO)

    Returns:
        logging.Logger configurado
    """
    logs_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = logs_dir / f"{name}_{timestamp}.log"

    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)  # Captura tudo; handlers filtram por nível

    # Evita duplicação se setup_logger for chamado múltiplas vezes
    if logger.handlers:
        return logger

    # ────────────────────────────────────────────────────────
    # Handler 1: Terminal via Rich
    # ────────────────────────────────────────────────────────
    rich_handler = RichHandler(
        console=console,
        level=getattr(logging, level, logging.INFO),
        show_time=True,
        show_level=True,
        show_path=False,        # Não mostra caminho do arquivo fonte
        rich_tracebacks=True,   # Tracebacks formatados com syntax highlight
        tracebacks_show_locals=False,
        markup=True,            # Permite tags [bold], [red] etc. nas msgs
        log_time_format="[%H:%M:%S]",
    )
    logger.addHandler(rich_handler)

    # ────────────────────────────────────────────────────────
    # Handler 2: Arquivo de log completo (DEBUG)
    # ────────────────────────────────────────────────────────
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)-12s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    # Evita propagação para o root logger (previne duplicação)
    logger.propagate = False

    logger.debug(f"Logger '{name}' inicializado. Arquivo: {log_file}")
    return logger
