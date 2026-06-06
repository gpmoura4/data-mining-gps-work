#!/usr/bin/env bash
# ============================================================
# run_ingest.sh — Script de conveniência para executar a pipeline
#
# Uso:
#   ./scripts/run_ingest.sh              # Ingestão completa
#   ./scripts/run_ingest.sh --dry-run    # Validação sem inserção
#   ./scripts/run_ingest.sh --force      # Reprocessa tudo
#   ./scripts/run_ingest.sh --help       # Ajuda
# ============================================================

set -euo pipefail

# ── Diretório raiz do projeto ────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "${SCRIPT_DIR}")"
cd "${PROJECT_ROOT}"

echo "╔══════════════════════════════════════════════════════════╗"
echo "║     GPS Bus Rio de Janeiro — Pipeline de Ingestão        ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# ── Verifica .env ────────────────────────────────────────────
if [[ ! -f ".env" ]]; then
    echo "⚠️  Arquivo .env não encontrado. Criando a partir de .env.example..."
    if [[ -f ".env.example" ]]; then
        cp .env.example .env
        echo "   .env criado — ajuste as senhas antes de continuar!"
        echo ""
    else
        echo "❌ .env.example também não encontrado. Abortando."
        exit 1
    fi
fi

# ── Verifica virtualenv ──────────────────────────────────────
if [[ ! -d ".venv" ]]; then
    echo "🐍 Criando virtualenv Python..."
    python3 -m venv .venv
fi

# ── Ativa virtualenv ─────────────────────────────────────────
source .venv/bin/activate

# ── Instala dependências se necessário ───────────────────────
if ! python -c "import psycopg2, rich, click" 2>/dev/null; then
    echo "📦 Instalando dependências Python..."
    pip install --quiet -r requirements.txt
    echo "   ✅ Dependências instaladas"
fi

# ── Verifica Docker ──────────────────────────────────────────
if ! command -v docker &>/dev/null; then
    echo "❌ Docker não encontrado. Instale: https://docs.docker.com/get-docker/"
    exit 1
fi

# ── Inicia containers se não estiverem rodando ───────────────
POSTGRES_RUNNING=$(docker compose ps --quiet postgres 2>/dev/null | wc -l)

if [[ "${POSTGRES_RUNNING}" -eq 0 ]]; then
    echo "🐳 Iniciando containers Docker..."
    docker compose up -d
    echo ""
fi

# ── Aguarda banco estar pronto ───────────────────────────────
echo "🔌 Verificando conexão com banco de dados..."
bash "${SCRIPT_DIR}/wait_for_db.sh" 90
echo ""

# ── Executa a pipeline ───────────────────────────────────────
echo "🚀 Iniciando ingestão..."
echo ""

python src/ingest.py "$@"

EXIT_CODE=$?

if [[ ${EXIT_CODE} -eq 0 ]]; then
    echo ""
    echo "✅ Pipeline finalizada com sucesso!"
    echo ""
    echo "Para visualizar os dados:"
    echo "  docker exec -it gps_bus_postgres psql -U \${DB_USER:-gps_user} -d \${DB_NAME:-gps_bus_rio}"
    echo "  \\c gps_bus_rio"
    echo "  SELECT COUNT(*) FROM gps.bus_tracking;"
else
    echo ""
    echo "❌ Pipeline falhou com código ${EXIT_CODE}"
    echo "   Verifique os logs em: logs/"
    exit ${EXIT_CODE}
fi
