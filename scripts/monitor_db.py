#!/usr/bin/env python3
"""
monitor_db.py — painel ao vivo de uma query pesada no PostgreSQL (container Docker).

Mostra, atualizando a cada N segundos:
  - Disco livre / % usado
  - Temp de sort EM USO agora (pgsql_tmp) + pico observado nesta sessão  (consumo transitório)
  - Query ativa + há quanto tempo roda
  - Memória do container

Sobre ETA: o PostgreSQL NÃO expõe progresso % para SELECT/window-function
(só para CREATE INDEX/VACUUM, via pg_stat_progress_*). Então aqui não há barra de %.
O sinal de progresso é: a query continua ativa e o "temp" cresce/estabiliza; quando
ela some da lista de ativas, terminou. Cada regra pesada leva tipicamente ~5–15 min.

Uso:
    python scripts/monitor_db.py            # atualiza a cada 3s
    python scripts/monitor_db.py 5          # atualiza a cada 5s
"""

from __future__ import annotations

import subprocess
import sys
import time

CONTAINER = "gps_bus_postgres"
DB_USER = "gps_user"
DB_NAME = "gps_bus_rio"


def sh(cmd: str) -> str:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


def psql(sql: str) -> str:
    return sh(
        f'docker exec {CONTAINER} psql -U {DB_USER} -d {DB_NAME} -t -A -F"|" -c "{sql}"'
    )


def main() -> None:
    interval = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    peak_mb = 0
    while True:
        disco = sh("df -h / | tail -1 | awk '{print $4\" livres / \"$5\" usado\"}'")
        temp_raw = sh(
            f"docker exec {CONTAINER} bash -lc "
            f"'du -sm \"$PGDATA\"/base/pgsql_tmp 2>/dev/null | cut -f1'"
        )
        try:
            temp_mb = int(temp_raw)
        except ValueError:
            temp_mb = 0
        peak_mb = max(peak_mb, temp_mb)

        ativa = psql(
            "SELECT to_char(now()-query_start,'MI:SS') || '  ' || "
            "left(regexp_replace(query, E'\\\\s+', ' ', 'g'), 60) "
            "FROM pg_stat_activity "
            "WHERE datname='" + DB_NAME + "' AND state='active' "
            "AND query LIKE '%bus_tracking%' AND query NOT LIKE '%pg_stat%' LIMIT 1"
        )
        mem = sh(
            f"docker stats {CONTAINER} --no-stream "
            f'--format "{{{{.MemUsage}}}} ({{{{.MemPerc}}}})"'
        )

        print("\033[2J\033[H", end="")  # limpa a tela
        print("──────── MONITOR DB (Ctrl+C para sair) ────────")
        print(f"Disco:       {disco}")
        print(f"Temp sort:   {temp_mb} MB agora   |   pico: {peak_mb} MB   (transitório, liberado no fim)")
        print(f"RAM cont.:   {mem}")
        print(f"Query ativa: {ativa if ativa else '(nenhuma — ocioso)'}")
        print(f"\natualizando a cada {interval}s…")
        time.sleep(interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nencerrado.")
