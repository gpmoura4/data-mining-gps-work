-- ============================================================================
-- 01_terminals.sql — US2 / 5.4 — pontos finais (terminais) por linha
-- ----------------------------------------------------------------------------
-- Detecta sessões estacionárias (pings consecutivos dentro de TERMINAL_RAIO_M,
-- distância WGS84 via ST_DistanceSphere) com duração entre 10 e 30 min DENTRO da
-- janela operacional (parada de terminal; > 30 min fora da janela seria garagem,
-- R-13). Agrega os centróides por linha num grid (~200 m) e materializa os 2
-- clusters mais frequentes como os pontos finais.
--
-- Execução (OOM-safe; prefixe as constantes pois \i não resolve via docker exec):
--   { cat sql/verify/00_constants.sql; grep -vE '^\\i ' sql/routes/01_terminals.sql; } \
--     | docker exec -i gps_bus_postgres psql -U gps_user -d gps_bus_rio -v ON_ERROR_STOP=1 -f -
-- Corpus: ajuste \set CORPUS (gps.clean_sample p/ dev, gps.gps_clean p/ final).
-- ============================================================================
\i sql/verify/00_constants.sql
\set CORPUS gps.clean_sample

SET work_mem='256MB'; SET max_parallel_workers_per_gather=0; SET jit=off;

DROP TABLE IF EXISTS gps.line_terminal;
CREATE TABLE gps.line_terminal (
  linha        text                  NOT NULL,
  terminal_id  smallint              NOT NULL,
  geom         geometry(Point,4326)  NOT NULL,
  n_paradas    int                   NOT NULL,
  cobertura_ok boolean               NOT NULL
);

INSERT INTO gps.line_terminal
WITH posicoes AS (
  SELECT ordem, linha, datahoraservidor AS ts, geom,
         CASE WHEN ST_DistanceSphere(geom, LAG(geom) OVER w) < :TERMINAL_RAIO_M
              THEN 1 ELSE 0 END AS parado,
         (EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
            BETWEEN :HORA_INICIO_OP AND :HORA_FIM_OP - 1) AS in_window
  FROM :CORPUS
  WHERE geom IS NOT NULL AND datahoraservidor IS NOT NULL AND linha IS NOT NULL
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
),
grupos AS (
  SELECT ordem, linha, ts, geom, in_window,
         SUM(CASE WHEN parado = 0 THEN 1 ELSE 0 END) OVER (PARTITION BY ordem ORDER BY ts) AS grp
  FROM posicoes
),
sessoes AS (
  SELECT linha,
         ST_SetSRID(ST_MakePoint(avg(ST_X(geom)), avg(ST_Y(geom))), 4326) AS centro,
         MAX(ts) - MIN(ts) AS duracao,
         AVG(CASE WHEN in_window THEN 1 ELSE 0 END) AS frac_in
  FROM grupos GROUP BY ordem, linha, grp
),
paradas AS (
  SELECT linha, centro FROM sessoes
  WHERE duracao BETWEEN make_interval(secs => :TERMINAL_DWELL_MIN_S)
                    AND make_interval(secs => :TERMINAL_DWELL_MAX_S)
    AND frac_in > 0.5
),
celulas AS (
  SELECT linha, centro,
         floor(ST_Y(centro) / (:TERMINAL_GRID_M / 111320.0)) AS gy,
         floor(ST_X(centro) / (:TERMINAL_GRID_M / (111320.0 * cos(radians(-22.9))))) AS gx
  FROM paradas
),
clusters AS (
  SELECT linha, gx, gy, count(*) AS n_paradas,
         ST_SetSRID(ST_MakePoint(avg(ST_X(centro)), avg(ST_Y(centro))), 4326) AS geom
  FROM celulas GROUP BY linha, gx, gy
),
ranked AS (
  SELECT linha, geom, n_paradas,
         ROW_NUMBER() OVER (PARTITION BY linha ORDER BY n_paradas DESC) AS rk
  FROM clusters
)
SELECT linha,
       ROW_NUMBER() OVER (PARTITION BY linha ORDER BY ST_X(geom))::smallint AS terminal_id,
       geom, n_paradas,
       (n_paradas >= 3) AS cobertura_ok
FROM ranked
WHERE rk <= 2;

CREATE INDEX ix_line_terminal_linha ON gps.line_terminal (linha);
ANALYZE gps.line_terminal;

SELECT count(DISTINCT linha) AS linhas_com_terminal, count(*) AS terminais,
       count(*) FILTER (WHERE cobertura_ok) AS terminais_ok
FROM gps.line_terminal;
