-- ============================================================
-- 05_queries_examples.sql
-- Exemplos de queries geoespaciais e analíticas
-- Este arquivo é apenas REFERÊNCIA — não é executado na inicialização
-- ============================================================

-- ────────────────────────────────────────────────────────────
-- 1. VERIFICAÇÃO BÁSICA
-- ────────────────────────────────────────────────────────────

-- Total de registros no banco
SELECT COUNT(*) AS total FROM gps.bus_tracking;

-- Registros por tipo de arquivo
SELECT tipo_arquivo, COUNT(*) FROM gps.bus_tracking GROUP BY tipo_arquivo;

-- Primeiros 10 registros com geometria como texto
SELECT
    ordem, linha, latitude, longitude,
    ST_AsText(geom)         AS wkt,
    ST_AsGeoJSON(geom)      AS geojson,
    datahora,
    velocidade
FROM gps.bus_tracking
LIMIT 10;


-- ────────────────────────────────────────────────────────────
-- 2. QUERIES ESPACIAIS — RAIO DE DISTÂNCIA
-- ────────────────────────────────────────────────────────────

-- Ônibus dentro de 1km do Cristo Redentor (-22.9519, -43.2105)
-- ST_DWithin com geography faz cálculo geodésico (metros reais)
SELECT
    ordem,
    linha,
    velocidade,
    datahora,
    ROUND(
        ST_Distance(
            geom::geography,
            ST_SetSRID(ST_MakePoint(-43.2105, -22.9519), 4326)::geography
        )::numeric
    ) AS distancia_metros
FROM gps.bus_tracking
WHERE ST_DWithin(
    geom::geography,
    ST_SetSRID(ST_MakePoint(-43.2105, -22.9519), 4326)::geography,
    1000  -- metros
)
AND datahora IS NOT NULL
ORDER BY distancia_metros
LIMIT 20;


-- Ônibus dentro de 500m da Estação do Metrô Botafogo (-22.9442, -43.1856)
SELECT
    ordem, linha, velocidade, datahora,
    ROUND(
        ST_Distance(
            geom::geography,
            ST_SetSRID(ST_MakePoint(-43.1856, -22.9442), 4326)::geography
        )::numeric
    ) AS distancia_metros
FROM gps.bus_tracking
WHERE ST_DWithin(
    geom::geography,
    ST_SetSRID(ST_MakePoint(-43.1856, -22.9442), 4326)::geography,
    500
)
AND datahora IS NOT NULL
ORDER BY datahora DESC
LIMIT 20;


-- ────────────────────────────────────────────────────────────
-- 3. QUERIES ESPACIAIS — BOUNDING BOX / ÁREA
-- ────────────────────────────────────────────────────────────

-- Ônibus dentro de um retângulo (Zona Sul do Rio)
-- min_lon, min_lat, max_lon, max_lat
SELECT
    ordem, linha, latitude, longitude, datahora, velocidade
FROM gps.bus_tracking
WHERE geom && ST_MakeEnvelope(-43.25, -23.00, -43.10, -22.85, 4326)
AND datahora IS NOT NULL
LIMIT 50;


-- Ônibus dentro de um polígono arbitrário (WKT)
-- Exemplo: Ipanema / Leblon
SELECT COUNT(*) AS onibus_em_ipanema
FROM gps.bus_tracking
WHERE ST_Within(
    geom,
    ST_GeomFromText(
        'POLYGON((-43.205 -22.985, -43.190 -22.985, -43.190 -22.975,
                  -43.205 -22.975, -43.205 -22.985))',
        4326
    )
);


-- ────────────────────────────────────────────────────────────
-- 4. TRACKING DE VEÍCULO INDIVIDUAL
-- ────────────────────────────────────────────────────────────

-- Trajeto completo de um veículo em ordem cronológica
SELECT
    datahora,
    latitude,
    longitude,
    velocidade,
    ST_AsText(geom) AS posicao_wkt,
    -- Distância para o ponto anterior em metros
    ROUND(
        ST_Distance(
            geom::geography,
            LAG(geom) OVER (PARTITION BY ordem ORDER BY datahora)::geography
        )::numeric
    ) AS dist_ponto_anterior_m,
    -- Tempo desde ponto anterior
    datahora - LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS intervalo
FROM gps.bus_tracking
WHERE ordem = 'D87779'
  AND datahora IS NOT NULL
ORDER BY datahora;


-- Linha do trajeto de um veículo (LineString para visualização no QGIS/pgAdmin)
SELECT
    ordem,
    ST_MakeLine(geom ORDER BY datahora) AS trajeto_linestring,
    COUNT(*) AS pontos,
    MIN(datahora) AS inicio,
    MAX(datahora) AS fim
FROM gps.bus_tracking
WHERE ordem = 'D87779'
  AND datahora IS NOT NULL
GROUP BY ordem;


-- ────────────────────────────────────────────────────────────
-- 5. ANÁLISE DE LINHAS / ROTAS
-- ────────────────────────────────────────────────────────────

-- Top 10 linhas com mais registros
SELECT linha, COUNT(*) AS registros, COUNT(DISTINCT ordem) AS veiculos
FROM gps.bus_tracking
WHERE linha IS NOT NULL
GROUP BY linha
ORDER BY registros DESC
LIMIT 10;


-- Envelope geográfico (bounding box) de cada linha
SELECT
    linha,
    ST_AsText(ST_Envelope(ST_Collect(geom))) AS bbox,
    ST_XMin(ST_Collect(geom)) AS lon_min,
    ST_XMax(ST_Collect(geom)) AS lon_max,
    ST_YMin(ST_Collect(geom)) AS lat_min,
    ST_YMax(ST_Collect(geom)) AS lat_max
FROM gps.bus_tracking
WHERE linha IS NOT NULL
GROUP BY linha
ORDER BY linha;


-- Centróide (ponto central) de cada linha — útil para mapa de calor
SELECT
    linha,
    ST_AsGeoJSON(ST_Centroid(ST_Collect(geom)))::json AS centroide_geojson,
    ST_X(ST_Centroid(ST_Collect(geom))) AS lon_centro,
    ST_Y(ST_Centroid(ST_Collect(geom))) AS lat_centro
FROM gps.bus_tracking
WHERE linha IS NOT NULL
GROUP BY linha;


-- ────────────────────────────────────────────────────────────
-- 6. ANÁLISE TEMPORAL
-- ────────────────────────────────────────────────────────────

-- Distribuição de registros por hora do dia
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') AS hora,
    COUNT(*) AS registros,
    ROUND(AVG(velocidade), 1) AS velocidade_media
FROM gps.bus_tracking
WHERE datahora IS NOT NULL AND velocidade IS NOT NULL
GROUP BY 1
ORDER BY 1;


-- Registros por dia
SELECT
    DATE(datahora AT TIME ZONE 'America/Sao_Paulo') AS dia,
    COUNT(*) AS registros,
    COUNT(DISTINCT ordem) AS veiculos_distintos,
    COUNT(DISTINCT linha) AS linhas_distintas
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY 1
ORDER BY 1;


-- ────────────────────────────────────────────────────────────
-- 7. QUERIES DE PERFORMANCE / MANUTENÇÃO
-- ────────────────────────────────────────────────────────────

-- Verificar uso dos índices
SELECT
    schemaname,
    tablename,
    indexname,
    idx_scan        AS buscas_usando_indice,
    idx_tup_read    AS linhas_lidas_via_indice,
    idx_tup_fetch   AS linhas_retornadas_via_indice,
    pg_size_pretty(pg_relation_size(indexrelid)) AS tamanho_indice
FROM pg_stat_user_indexes
WHERE schemaname = 'gps'
ORDER BY idx_scan DESC;


-- Tamanho das tabelas e partições
SELECT
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS tamanho_total,
    pg_size_pretty(pg_relation_size(schemaname||'.'||tablename)) AS tamanho_dados,
    pg_size_pretty(
        pg_total_relation_size(schemaname||'.'||tablename) -
        pg_relation_size(schemaname||'.'||tablename)
    ) AS tamanho_indices
FROM pg_tables
WHERE schemaname = 'gps'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;


-- Verificar plano de execução de query espacial (EXPLAIN ANALYZE)
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT ordem, linha, datahora, velocidade
FROM gps.bus_tracking
WHERE ST_DWithin(
    geom::geography,
    ST_SetSRID(ST_MakePoint(-43.2105, -22.9519), 4326)::geography,
    500
)
AND datahora > NOW() - INTERVAL '1 day';


-- ────────────────────────────────────────────────────────────
-- 8. EXPORTAÇÃO PARA GeoJSON (para visualização no Leaflet/MapBox)
-- ────────────────────────────────────────────────────────────

-- Exportar FeatureCollection GeoJSON das últimas posições
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', json_agg(
        json_build_object(
            'type', 'Feature',
            'geometry', ST_AsGeoJSON(geom)::json,
            'properties', json_build_object(
                'ordem', ordem,
                'linha', linha,
                'velocidade', velocidade,
                'datahora', datahora
            )
        )
    )
) AS geojson_feature_collection
FROM gps.v_ultima_posicao
WHERE linha = '474';


-- ────────────────────────────────────────────────────────────
-- 9. CONECTAR VIA psql (linha de comando)
-- ────────────────────────────────────────────────────────────
-- psql -h localhost -p 5432 -U gps_user -d gps_bus_rio
-- Senha: gps_secure_pass_2024

-- ────────────────────────────────────────────────────────────
-- 10. DICAS DE VISUALIZAÇÃO
-- ────────────────────────────────────────────────────────────
-- QGIS: Adicione conexão PostGIS → schema gps → tabela bus_tracking
--       Configure estilo por velocidade ou linha
--       Use "Set CRS" = EPSG:4326
--
-- DBeaver: Conexão PostgreSQL → schema gps → visualização de geometry
--          na aba "Spatial Data" do resultado de queries
--
-- pgAdmin: Geometry viewer embutido ao clicar em valores geometry
