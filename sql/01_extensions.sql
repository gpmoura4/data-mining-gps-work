-- ============================================================
-- 01_extensions.sql
-- Ativação das extensões PostgreSQL necessárias
-- Executado automaticamente pelo Docker na inicialização
-- ============================================================

-- PostGIS: suporte a dados geoespaciais (geometrias, índices GIST, funções ST_*)
CREATE EXTENSION IF NOT EXISTS postgis;

-- PostGIS Topology: topologia vetorial (opcional, habilita relações topológicas)
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- btree_gist: índices GIST para tipos escalares (int, timestamp) — necessário
-- para índices exclusivos multi-coluna com geometria
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- pg_stat_statements: monitoramento de queries (muito útil para tuning)
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- ────────────────────────────────────────────────────────────
-- Verificação (útil para debug pós-inicialização)
-- ────────────────────────────────────────────────────────────
DO $$
BEGIN
    RAISE NOTICE '✓ PostGIS versão: %', PostGIS_Full_Version();
END;
$$;
