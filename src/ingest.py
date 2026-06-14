#!/usr/bin/env python3
"""
ingest.py — Pipeline de ingestão GPS Bus Rio de Janeiro

Fluxo por arquivo:
    JSON → parse + validação → StringIO TSV → COPY staging → INSERT+geom → main

Uso:
    python src/ingest.py [--dataset-dir PATH] [--dry-run] [--force]

Flags:
    --dataset-dir   Diretório do dataset (default: $DATASET_DIR ou ./dataset)
    --dry-run       Processa arquivos mas NÃO insere no banco
    --force         Reprocessa arquivos já marcados como processados
    --file-filter   Filtro de nome (ex: "treino" para processar só treino)
    --workers       Número de arquivos processados em paralelo (default: 1)
"""

from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import click
from rich import box
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)

# Adiciona src/ ao path para imports relativos funcionarem
sys.path.insert(0, str(Path(__file__).parent))

from config import TIPO_ARQUIVO_LABELS, db_config, ingest_config
from db import DatabaseManager
from logger_setup import console, setup_logger
from processor import ProcessingResult, process_json_file

logger = setup_logger("ingest", ingest_config.logs_dir, ingest_config.log_level)


# ============================================================
# Descoberta de arquivos
# ============================================================
def discover_files(
    dataset_dir: Path,
    skip_prefixes: tuple[str, ...],
    file_filter: Optional[str],
) -> list[Path]:
    """
    Descobre recursivamente todos os arquivos JSON no dataset_dir.

    Aplica filtros:
    - Pula arquivos com prefixos em skip_prefixes
    - Aplica file_filter se fornecido (substring match)

    Returns:
        Lista ordenada de Paths
    """
    if not dataset_dir.exists():
        logger.error(f"Diretório do dataset não encontrado: {dataset_dir}")
        sys.exit(1)

    all_files = sorted(dataset_dir.rglob("*.json"))

    filtered: list[Path] = []
    skipped_prefix = 0
    skipped_filter = 0

    for fp in all_files:
        name = fp.name.lower()

        # Pula por prefixo
        if any(name.startswith(pfx.lower()) for pfx in skip_prefixes):
            skipped_prefix += 1
            continue

        # Pula por filtro de texto
        if file_filter and file_filter.lower() not in name:
            skipped_filter += 1
            continue

        filtered.append(fp)

    logger.info(
        f"Arquivos descobertos: {len(filtered)} processáveis "
        f"({skipped_prefix} pulados por prefixo, "
        f"{skipped_filter} pelo filtro de texto)"
    )
    return filtered


# ============================================================
# Derivação de tipo_arquivo a partir da subpasta de origem
# ============================================================
def derive_tipo_arquivo(file_path: Path, dataset_dir: Path) -> str:
    """
    Deriva o rótulo `tipo_arquivo` a partir da subpasta de TOPO do arquivo.

    Ex.: ``<dataset>/treino/2024-04-25/00.json`` → ``"treino"``.
    O rótulo é o nome EXATO da subpasta (espaços/acentos preservados), e é
    independente da profundidade das subpastas de dia.

    Raises:
        ValueError: se o arquivo não estiver sob uma das subpastas válidas
                    (``config.TIPO_ARQUIVO_LABELS``) ou estiver solto na raiz.
    """
    try:
        relative = file_path.relative_to(dataset_dir)
    except ValueError as exc:
        raise ValueError(
            f"Arquivo fora do dataset_dir {dataset_dir}: {file_path}"
        ) from exc

    if len(relative.parts) < 2:
        raise ValueError(
            f"Arquivo sem subpasta de tipo "
            f"(esperado <dataset>/<tipo>/.../*.json): {file_path}"
        )

    label = relative.parts[0]
    if label not in TIPO_ARQUIVO_LABELS:
        raise ValueError(
            f"Subpasta de tipo desconhecida {label!r} para {file_path}; "
            f"esperado um de {TIPO_ARQUIVO_LABELS}"
        )
    return label


# ============================================================
# Exibição de banner e sumário
# ============================================================
def print_banner(dataset_dir: Path, total_files: int, dry_run: bool) -> None:
    mode = "[bold red]DRY RUN[/bold red]" if dry_run else "[bold green]PRODUÇÃO[/bold green]"
    content = Text.assemble(
        ("GPS Bus Rio de Janeiro\n", "bold cyan"),
        ("Pipeline de Ingestão PostgreSQL + PostGIS\n\n", "dim"),
        ("Dataset:  ", "dim"), (str(dataset_dir), "yellow"), ("\n", ""),
        ("Arquivos: ", "dim"), (str(total_files), "bold white"), ("\n", ""),
        ("Banco:    ", "dim"), (f"{db_config.host}:{db_config.port}/{db_config.name}", "white"), ("\n", ""),
        ("Modo:     ", "dim"), (mode, ""),  ("\n", ""),
        ("Início:   ", "dim"), (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "dim green"),
    )
    console.print(
        Panel(content, box=box.DOUBLE_EDGE, border_style="cyan", expand=False)
    )
    console.print()


def print_summary(
    results: list[ProcessingResult],
    total_inserted: int,
    elapsed: float,
    dry_run: bool,
) -> None:
    total_records = sum(r.total_records for r in results)
    total_valid = sum(r.valid_records for r in results)
    total_invalid = sum(r.invalid_records for r in results)
    total_skipped = sum(r.skipped_records for r in results)
    files_with_errors = sum(1 for r in results if r.errors)
    rate = total_inserted / elapsed if elapsed > 0 and not dry_run else 0

    # ── Tabela de sumário ────────────────────────────────────
    table = Table(
        title="\n[bold]Sumário da Ingestão[/bold]",
        box=box.ROUNDED,
        border_style="green" if not dry_run else "yellow",
        show_header=True,
        header_style="bold magenta",
        min_width=55,
    )
    table.add_column("Métrica", style="cyan", min_width=35)
    table.add_column("Valor", style="bold white", justify="right")

    table.add_row("Arquivos processados",    str(len(results)))
    table.add_row("Arquivos com erros",      f"[red]{files_with_errors}[/red]" if files_with_errors else "0")
    table.add_row("─" * 35, "─" * 12)
    table.add_row("Registros lidos (total)", f"{total_records:,}")
    table.add_row("Registros válidos",       f"[green]{total_valid:,}[/green]")
    table.add_row("Registros inválidos",     f"[red]{total_invalid:,}[/red]")
    table.add_row("Registros pulados",       str(total_skipped))
    table.add_row("─" * 35, "─" * 12)

    if dry_run:
        table.add_row("Registros inseridos (DB)", "[yellow]0 — DRY RUN[/yellow]")
    else:
        table.add_row("Registros inseridos (DB)", f"[bold green]{total_inserted:,}[/bold green]")
        table.add_row("Taxa de inserção",         f"{rate:,.0f} reg/s")

    table.add_row("─" * 35, "─" * 12)
    table.add_row("Tempo total",             str(timedelta(seconds=int(elapsed))))

    if total_records > 0:
        pct = total_valid / total_records * 100
        table.add_row("Taxa de aproveitamento",   f"{pct:.1f}%")

    console.print(table)

    # ── Detalhes de erros (primeiros 10 arquivos com problema) ─
    errored = [r for r in results if r.errors][:10]
    if errored:
        console.print(
            f"\n[bold red]Arquivos com problemas ({len(errored)} amostras):[/bold red]"
        )
        for r in errored:
            console.print(f"  [yellow]{r.file_path.name}[/yellow]")
            for err in r.errors[:3]:
                console.print(f"    [dim red]→ {err}[/dim red]")


# ============================================================
# Processamento de um único arquivo
# ============================================================
def process_single_file(
    file_path: Path,
    arquivo_relativo: str,
    tipo_arquivo: str,
    db_manager: DatabaseManager,
    conn,
    dry_run: bool,
    skip_processed: bool,
) -> tuple[ProcessingResult, int]:
    """
    Orquestra o processamento completo de um arquivo:
    1. Verifica se já foi processado (se skip_processed)
    2. parse JSON → buffer TSV
    3. COPY buffer → staging (se não dry_run)
    4. INSERT staging → main (se não dry_run)
    5. Registra na tabela de controle

    Returns:
        (ProcessingResult, registros_inseridos_no_banco)
    """
    t0 = time.monotonic()

    # ── Verifica idempotência (só quando há conexão real) ────
    if conn is not None and skip_processed and db_manager.is_file_processed(conn, arquivo_relativo):
        logger.debug(f"Pulando (já processado): {file_path.name}")
        return ProcessingResult(file_path=file_path, file_type="skipped"), 0

    # ── Processamento JSON → TSV ─────────────────────────────
    buffer, result = process_json_file(file_path, arquivo_relativo, tipo_arquivo)
    result.elapsed_ms = int((time.monotonic() - t0) * 1000)

    inserted_count = 0

    if not dry_run and result.valid_records > 0:
        try:
            inserted_count = db_manager.ingest_buffer(conn, buffer)
        except Exception as exc:
            # Rollback e log do erro — NÃO aborta a pipeline inteira
            conn.rollback()
            result.add_error(f"Erro no banco: {exc}")
            logger.error(
                f"Erro ao inserir {file_path.name}: {exc}",
                exc_info=True
            )
            # Tenta limpar a staging
            try:
                db_manager.truncate_staging(conn)
                conn.commit()
            except Exception:
                pass
            return result, 0

        # ── Registra arquivo processado ──────────────────────
        try:
            db_manager.register_processed_file(
                conn=conn,
                arquivo_relativo=arquivo_relativo,
                arquivo_nome=file_path.name,
                tipo_arquivo=result.file_type,
                registros_total=result.total_records,
                registros_validos=result.valid_records,
                registros_inseridos=inserted_count,
                registros_invalidos=result.invalid_records,
                erros_lista=result.errors,
                tempo_ms=int((time.monotonic() - t0) * 1000),
            )
            conn.commit()
        except Exception as exc:
            logger.warning(f"Falha ao registrar arquivo processado: {exc}")
            # Não falha por isso — os dados já foram inseridos

    result.elapsed_ms = int((time.monotonic() - t0) * 1000)
    return result, inserted_count


# ============================================================
# Pipeline principal
# ============================================================
def run_pipeline(
    dataset_dir: Path,
    db_manager: DatabaseManager,
    dry_run: bool,
    force: bool,
    file_filter: Optional[str],
) -> int:
    """
    Orquestra o processamento completo de todos os arquivos.

    Returns:
        Número de arquivos pulados por subpasta de tipo inválida (0 = tudo ok).
    """

    skip_prefixes = ingest_config.skip_file_prefixes
    skip_processed = ingest_config.skip_processed and not force

    # ── Descoberta de arquivos ───────────────────────────────
    files = discover_files(dataset_dir, skip_prefixes, file_filter)

    if not files:
        logger.warning(
            f"Nenhum arquivo JSON encontrado em {dataset_dir} "
            f"(prefixos pulados: {skip_prefixes})"
        )
        return 0

    print_banner(dataset_dir, len(files), dry_run)

    # ── Verifica conexão ─────────────────────────────────────
    if not dry_run:
        if not db_manager.test_connection():
            logger.error(
                "Não foi possível conectar ao banco. "
                "Verifique se o Docker está rodando: docker compose up -d"
            )
            sys.exit(1)

    results: list[ProcessingResult] = []
    total_inserted = 0
    invalid_folder_count = 0
    t_start = time.monotonic()

    # ── Progress bar ─────────────────────────────────────────
    progress = Progress(
        SpinnerColumn(spinner_name="dots"),
        TextColumn("[bold blue]{task.description}", justify="left"),
        BarColumn(bar_width=35),
        TaskProgressColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        TimeRemainingColumn(),
        TextColumn("[dim]{task.fields[extra]}", justify="right"),
        console=console,
        refresh_per_second=6,
        expand=False,
    )

    def _run_with_connection(conn) -> None:
        """Inner loop — recebe conn real ou None (dry-run)."""
        nonlocal total_inserted, invalid_folder_count

        if conn is not None:
            db_manager.set_session_performance_params(conn)
            db_manager.ensure_staging_table(conn)

        with progress:
            task_id = progress.add_task(
                "[cyan]Iniciando...",
                total=len(files),
                extra="",
            )

            for i, file_path in enumerate(files, 1):
                # Caminho relativo para identificar o arquivo na pipeline
                try:
                    arquivo_relativo = str(
                        file_path.relative_to(dataset_dir)
                    )
                except ValueError:
                    arquivo_relativo = file_path.name

                # Rótulo tipo_arquivo derivado da subpasta de topo
                try:
                    tipo_arquivo = derive_tipo_arquivo(file_path, dataset_dir)
                except ValueError as exc:
                    invalid_folder_count += 1
                    logger.error(f"Pulando arquivo com subpasta inválida: {exc}")
                    progress.update(task_id, advance=1)
                    continue

                # Atualiza descrição com arquivo atual
                short_name = file_path.name[:45]
                progress.update(
                    task_id,
                    description=f"[cyan]{short_name}",
                )

                t_file = time.monotonic()
                result, inserted = process_single_file(
                    file_path=file_path,
                    arquivo_relativo=arquivo_relativo,
                    tipo_arquivo=tipo_arquivo,
                    db_manager=db_manager,
                    conn=conn,
                    dry_run=dry_run,
                    skip_processed=skip_processed,
                )
                results.append(result)
                total_inserted += inserted
                file_ms = int((time.monotonic() - t_file) * 1000)

                # Taxa global
                elapsed_total = time.monotonic() - t_start
                rate = total_inserted / elapsed_total if elapsed_total > 0 else 0

                # Log estruturado por arquivo
                log_parts = [
                    f"[{i:>{len(str(len(files)))}}/{len(files)}]",
                    f"{file_path.name}",
                    f"tipo={result.file_type}",
                    f"válidos={result.valid_records:,}",
                ]
                if not dry_run:
                    log_parts.append(f"inseridos={inserted:,}")
                log_parts.append(f"({file_ms}ms)")
                if result.invalid_records:
                    log_parts.append(f"[WARN: {result.invalid_records} inválidos]")

                logger.info(" | ".join(log_parts))

                progress.update(
                    task_id,
                    advance=1,
                    extra=(
                        f"{rate:,.0f} reg/s  total={total_inserted:,}"
                        if not dry_run
                        else f"válidos={sum(r.valid_records for r in results):,}"
                    ),
                )

    # ── Executa com ou sem conexão ao banco ──────────────────
    if dry_run:
        # Dry-run: sem nenhuma conexão ao banco
        _run_with_connection(None)
    else:
        with db_manager.connection() as conn:
            _run_with_connection(conn)

    # ── Sumário final ────────────────────────────────────────
    elapsed = time.monotonic() - t_start
    print_summary(results, total_inserted, elapsed, dry_run)

    if not dry_run:
        console.print(
            f"\n[bold green]✓ Ingestão concluída:[/bold green] "
            f"[white]{total_inserted:,}[/white] registros inseridos em "
            f"[white]{timedelta(seconds=int(elapsed))}[/white]\n"
        )
    else:
        console.print(
            f"\n[bold yellow]✓ Dry run concluído:[/bold yellow] "
            f"[white]{sum(r.valid_records for r in results):,}[/white] "
            f"registros seriam inseridos\n"
        )

    if invalid_folder_count:
        logger.error(
            f"{invalid_folder_count} arquivo(s) pulado(s) por subpasta de tipo inválida "
            f"(esperado um de {TIPO_ARQUIVO_LABELS})"
        )

    return invalid_folder_count


# ============================================================
# CLI via Click
# ============================================================
@click.command()
@click.option(
    "--dataset-dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Diretório raiz do dataset (default: $DATASET_DIR ou ./dataset)",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Processa e valida arquivos SEM inserir no banco de dados",
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="Reprocessa arquivos já marcados como processados",
)
@click.option(
    "--file-filter",
    default=None,
    help="Filtra arquivos por substring no nome (ex: 'treino', '2024-04-26')",
)
def main(
    dataset_dir: Optional[Path],
    dry_run: bool,
    force: bool,
    file_filter: Optional[str],
) -> None:
    """
    \b
    GPS Bus Rio de Janeiro — Pipeline de Ingestão
    ─────────────────────────────────────────────
    Lê arquivos JSON de GPS, processa e insere no PostgreSQL + PostGIS.

    \b
    Exemplos:
      python src/ingest.py
      python src/ingest.py --dry-run
      python src/ingest.py --force --file-filter treino
      python src/ingest.py --dataset-dir /data/gps
    """
    resolved_dir = dataset_dir or ingest_config.dataset_dir

    db_manager = DatabaseManager(db_config)

    try:
        invalid_folder_count = run_pipeline(
            dataset_dir=resolved_dir,
            db_manager=db_manager,
            dry_run=dry_run,
            force=force,
            file_filter=file_filter,
        )
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Interrompido pelo usuário (Ctrl+C)[/bold yellow]")
        sys.exit(130)
    except Exception as exc:
        logger.critical(f"Erro fatal na pipeline: {exc}", exc_info=True)
        console.print(f"\n[bold red]ERRO FATAL: {exc}[/bold red]")
        sys.exit(1)

    # Erro de dados (subpastas inválidas) → exit code 1
    if invalid_folder_count:
        sys.exit(1)


if __name__ == "__main__":
    main()
