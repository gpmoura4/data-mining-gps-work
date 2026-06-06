-- ============================================================
-- 04_views.sql
-- Views para consulta e análise dos dados GPS
-- ============================================================

-- ────────────────────────────────────────────────────────────
-- View: Última posição conhecida de cada veículo
-- DISTINCT ON = PostgreSQL específico, muito eficiente com índice
-- ────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW gps.v_ultima_posicao AS
SELECT DISTINCT ON (ordem)
    id,
    ordem,
    linha,
    latitude,
    longitude,
    ST_AsGeoJSON(geom)::json AS geojson,
    datahora,
    velocidade,
    arquivo_origem,
    inserted_at
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
ORDER BY ordem, datahora DESC;

COMMENT ON VIEW gps.v_ultima_posicao IS
    'Última posição GPS conhecida de cada veículo (1 linha por ônibus)';

-- ────────────────────────────────────────────────────────────
-- View: Resumo estatístico por linha
-- ────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW gps.v_resumo_por_linha AS
SELECT
    linha,
    COUNT(*)                            AS total_registros,
    COUNT(DISTINCT ordem)               AS total_onibus,
    MIN(datahora)                       AS primeira_leitura,
    MAX(datahora)                       AS ultima_leitura,
    MAX(datahora) - MIN(datahora)       AS janela_temporal,
    ROUND(AVG(velocidade)::numeric, 1)  AS velocidade_media_kmh,
    MAX(velocidade)                     AS velocidade_maxima_kmh,
    COUNT(*) FILTER (WHERE velocidade = 0)  AS registros_parado,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE velocidade = 0) / COUNT(*), 1
    )                                   AS pct_tempo_parado
FROM gps.bus_tracking
WHERE linha IS NOT NULL AND datahora IS NOT NULL
GROUP BY linha
ORDER BY total_registros DESC;

COMMENT ON VIEW gps.v_resumo_por_linha IS
    'Estatísticas operacionais por linha de ônibus';

-- ────────────────────────────────────────────────────────────
-- View: Resumo por veículo
-- ────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW gps.v_resumo_por_veiculo AS
SELECT
    ordem,
    COUNT(DISTINCT linha)               AS linhas_distintas,
    COUNT(*)                            AS total_registros,
    MIN(datahora)                       AS primeira_leitura,
    MAX(datahora)                       AS ultima_leitura,
    ROUND(AVG(velocidade)::numeric, 1)  AS velocidade_media,
    MAX(velocidade)                     AS velocidade_maxima,
    -- Distância total percorrida (aproximada — soma de segmentos consecutivos)
    -- Nota: ST_Length com ::geography retorna metros
    COUNT(*) FILTER (WHERE velocidade > 0) AS registros_em_movimento
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY ordem
ORDER BY total_registros DESC;

COMMENT ON VIEW gps.v_resumo_por_veiculo IS
    'Estatísticas por veículo individual';

-- ────────────────────────────────────────────────────────────
-- View: Status da pipeline de ingestão
-- ────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW gps.v_pipeline_status AS
SELECT
    tipo_arquivo,
    COUNT(*)                            AS arquivos_processados,
    SUM(registros_total)                AS registros_lidos,
    SUM(registros_inseridos)            AS registros_inseridos,
    SUM(registros_invalidos)            AS registros_invalidos,
    ROUND(
        100.0 * SUM(registros_inseridos) / NULLIF(SUM(registros_total), 0), 2
    )                                   AS taxa_sucesso_pct,
    MIN(processado_em)                  AS inicio_processamento,
    MAX(processado_em)                  AS fim_processamento,
    ROUND(
        SUM(tempo_processamento_ms) / 1000.0, 1
    )                                   AS tempo_total_segundos
FROM gps.pipeline_processed_files
GROUP BY tipo_arquivo
ORDER BY tipo_arquivo;

COMMENT ON VIEW gps.v_pipeline_status IS
    'Status consolidado da pipeline de ingestão de dados';

-- ────────────────────────────────────────────────────────────
-- View: Contagem de registros por partição
-- ────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW gps.v_particoes AS
SELECT
    child.relname                       AS particao,
    pg_size_pretty(pg_relation_size(child.oid)) AS tamanho,
    pg_relation_size(child.oid)         AS tamanho_bytes,
    (SELECT reltuples::bigint FROM pg_class WHERE oid = child.oid) AS linhas_estimadas
FROM pg_inherits
JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
JOIN pg_class child  ON pg_inherits.inhrelid  = child.oid
JOIN pg_namespace ns ON parent.relnamespace   = ns.oid
WHERE ns.nspname = 'gps' AND parent.relname = 'bus_tracking'
ORDER BY child.relname;

COMMENT ON VIEW gps.v_particoes IS
    'Tamanho e linhas estimadas por partição da tabela bus_tracking';

DO $$
BEGIN
    RAISE NOTICE '✓ Views do schema gps criadas com sucesso';
END;
$$;
