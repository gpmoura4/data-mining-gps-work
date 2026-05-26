-- ============================================================
-- 03_indexes.sql
-- Estratégia de indexação para alto volume e queries geoespaciais
-- ============================================================
-- PRINCÍPIO GERAL:
-- Índices aceleram leituras mas penalizam escritas. Para uma pipeline
-- de ingestão, o ideal seria criar os índices APÓS o carregamento inicial.
-- Aqui criamos os índices na inicialização do container para que o banco
-- esteja pronto para queries assim que a ingestão terminar.
--
-- Para ingestão de MUITO grande volume (bilhões de registros), considere:
-- 1. DROP INDEX antes da ingestão
-- 2. Inserção bulk via COPY
-- 3. CREATE INDEX CONCURRENTLY após inserção
-- ============================================================

-- ────────────────────────────────────────────────────────────
-- ÍNDICE GIST ESPACIAL (o mais importante para PostGIS)
-- ────────────────────────────────────────────────────────────
-- Por quê GIST: é um índice de árvore generalizada que suporta
-- operadores espaciais como &&, ST_DWithin, ST_Intersects etc.
-- Sem ele, queries geoespaciais fazem full table scan.
-- Criado em cada partição automaticamente pelo PostgreSQL 11+
-- quando criado na tabela pai.
CREATE INDEX IF NOT EXISTS idx_bus_tracking_geom
    ON gps.bus_tracking USING GIST (geom);

-- ────────────────────────────────────────────────────────────
-- ÍNDICE TEMPORAL (segundo mais importante)
-- ────────────────────────────────────────────────────────────
-- DESC porque queries de "dados recentes" são mais comuns
-- e se beneficiam de varredura da primeira página do índice
CREATE INDEX IF NOT EXISTS idx_bus_tracking_datahora
    ON gps.bus_tracking (datahora DESC)
    WHERE datahora IS NOT NULL;

-- ────────────────────────────────────────────────────────────
-- ÍNDICE POR VEÍCULO (frequente em queries de rastreamento)
-- ────────────────────────────────────────────────────────────
-- Cenário: "Mostre todas as posições do ônibus D87779 hoje"
-- → WHERE ordem = 'D87779' AND datahora > NOW() - INTERVAL '24h'
CREATE INDEX IF NOT EXISTS idx_bus_tracking_ordem
    ON gps.bus_tracking (ordem);

-- Composto ordem + datahora para queries de tracking por veículo
CREATE INDEX IF NOT EXISTS idx_bus_tracking_ordem_datahora
    ON gps.bus_tracking (ordem, datahora DESC)
    WHERE datahora IS NOT NULL;

-- ────────────────────────────────────────────────────────────
-- ÍNDICE POR LINHA/ROTA (frequente em análises operacionais)
-- ────────────────────────────────────────────────────────────
-- Cenário: "Qual a posição de todos os ônibus da linha 474?"
CREATE INDEX IF NOT EXISTS idx_bus_tracking_linha
    ON gps.bus_tracking (linha)
    WHERE linha IS NOT NULL;

-- Composto linha + datahora para análises de headway e frequência
CREATE INDEX IF NOT EXISTS idx_bus_tracking_linha_datahora
    ON gps.bus_tracking (linha, datahora DESC)
    WHERE linha IS NOT NULL AND datahora IS NOT NULL;

-- ────────────────────────────────────────────────────────────
-- ÍNDICE DE ARQUIVO ORIGEM (para controle de ingestão)
-- ────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_bus_tracking_arquivo
    ON gps.bus_tracking (arquivo_origem);

-- ────────────────────────────────────────────────────────────
-- ÍNDICE GIST ESPACIOTEMPORAL (bounding box space-time)
-- ────────────────────────────────────────────────────────────
-- Necessita btree_gist extension (habilitada em 01_extensions.sql)
-- Permite queries do tipo: "Ônibus dentro desta área nas últimas 2 horas"
-- usando um único índice para condições espaciais E temporais
CREATE INDEX IF NOT EXISTS idx_bus_tracking_geom_datahora
    ON gps.bus_tracking USING GIST (geom, datahora)
    WHERE datahora IS NOT NULL;

-- ────────────────────────────────────────────────────────────
-- Verificação dos índices criados
-- ────────────────────────────────────────────────────────────
DO $$
DECLARE
    idx_count INTEGER;
BEGIN
    SELECT COUNT(*)
    INTO idx_count
    FROM pg_indexes
    WHERE schemaname = 'gps' AND tablename LIKE 'bus_tracking%';

    RAISE NOTICE '✓ % índices criados no schema gps', idx_count;
END;
$$;
