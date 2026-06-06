#!/usr/bin/env bash
# ============================================================
# wait_for_db.sh — Aguarda o PostgreSQL estar pronto para aceitar conexões
# Uso: ./scripts/wait_for_db.sh [timeout_segundos]
# ============================================================

set -euo pipefail

# Carrega variáveis do .env se existir
if [[ -f ".env" ]]; then
    set -a
    source .env
    set +a
fi

DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${DB_USER:-gps_user}"
DB_NAME="${DB_NAME:-gps_bus_rio}"
TIMEOUT="${1:-60}"  # Timeout padrão: 60 segundos

echo "⏳ Aguardando PostgreSQL em ${DB_HOST}:${DB_PORT}/${DB_NAME}..."

START=$(date +%s)

until pg_isready -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DB_NAME}" -q 2>/dev/null; do
    NOW=$(date +%s)
    ELAPSED=$(( NOW - START ))

    if [[ ${ELAPSED} -ge ${TIMEOUT} ]]; then
        echo "❌ Timeout após ${TIMEOUT}s: PostgreSQL não respondeu"
        echo "   Verifique: docker compose ps"
        echo "   Logs:      docker compose logs postgres"
        exit 1
    fi

    echo -n "."
    sleep 2
done

ELAPSED=$(( $(date +%s) - START ))
echo ""
echo "✅ PostgreSQL pronto! (${ELAPSED}s)"
