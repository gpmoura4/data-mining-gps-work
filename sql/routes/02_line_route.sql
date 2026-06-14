-- ============================================================================
-- 02_line_route.sql — US1 / 5.3 — trajeto aproximado ida/volta por linha
-- ----------------------------------------------------------------------------
-- Usa os dois terminais (gps.line_terminal) como âncoras. Para cada ping calcula
-- o "progresso" p = d1/(d1+d2), com d1,d2 = distância WGS84 (ST_DistanceSphere)
-- aos terminais 1 e 2 — um eixo 1D entre os terminais (≈0 em T1, ≈1 em T2). O
-- sentido vem do sinal da variação de p por veículo (crescente = ida). Para cada
-- sentido, bina p em ROTA_FRAC_BINS faixas e toma a MEDIANA de lat/lon por faixa,
-- montando a polilinha ordenada (robusta a ruído residual). Comprimento em WGS84.
--
-- Pré-requisito: sql/routes/01_terminals.sql (gps.line_terminal).
-- Execução: igual ao 01 (prefixe constantes; ajuste \set CORPUS).
-- ============================================================================
\i sql/verify/00_constants.sql
\set CORPUS gps.clean_sample

SET work_mem='256MB'; SET max_parallel_workers_per_gather=0; SET jit=off;

DROP TABLE IF EXISTS gps.line_route;
CREATE TABLE gps.line_route (
  linha        text                       NOT NULL,
  sentido      text                       NOT NULL,
  geom         geometry(LineString,4326)  NOT NULL,
  comprimento_m double precision          NOT NULL,
  n_pontos     int                        NOT NULL,
  cobertura_ok boolean                    NOT NULL
);

INSERT INTO gps.line_route
WITH base AS (
  SELECT c.linha, c.ordem, c.datahoraservidor AS ts, c.geom,
         ST_DistanceSphere(c.geom, t1.geom) AS d1,
         ST_DistanceSphere(c.geom, t2.geom) AS d2
  FROM :CORPUS c
  JOIN gps.line_terminal t1 ON t1.linha = c.linha AND t1.terminal_id = 1
  JOIN gps.line_terminal t2 ON t2.linha = c.linha AND t2.terminal_id = 2
  WHERE c.geom IS NOT NULL AND c.datahoraservidor IS NOT NULL
),
prog AS (
  SELECT linha, ordem, ts, geom, d1 / NULLIF(d1 + d2, 0) AS p
  FROM base
),
dir AS (
  SELECT linha, geom, p,
         CASE WHEN p >= LAG(p) OVER (PARTITION BY ordem, linha ORDER BY ts)
              THEN 'ida' ELSE 'volta' END AS sentido
  FROM prog
),
binned AS (
  SELECT linha, sentido,
         width_bucket(p, 0, 1, :ROTA_FRAC_BINS) AS b,
         ST_X(geom) AS x, ST_Y(geom) AS y
  FROM dir
  WHERE p IS NOT NULL AND p BETWEEN 0 AND 1
),
medians AS (
  SELECT linha, sentido, b,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY x) AS mx,
         percentile_cont(0.5) WITHIN GROUP (ORDER BY y) AS my,
         count(*) AS n
  FROM binned GROUP BY linha, sentido, b
),
agg AS (
  SELECT linha, sentido,
         ST_MakeLine(ST_SetSRID(ST_MakePoint(mx, my), 4326) ORDER BY b) AS geom,
         SUM(n)::int AS n_pontos
  FROM medians GROUP BY linha, sentido
)
SELECT linha, sentido, geom,
       ST_Length(geom::geography) AS comprimento_m,
       n_pontos,
       (ST_NPoints(geom) >= 10 AND n_pontos >= :MIN_PONTOS_ROTA) AS cobertura_ok
FROM agg
WHERE ST_NPoints(geom) >= 2;

CREATE INDEX ix_line_route_linha ON gps.line_route (linha);
ANALYZE gps.line_route;

SELECT count(DISTINCT linha) AS linhas_com_rota, count(*) AS rotas,
       count(*) FILTER (WHERE cobertura_ok) AS rotas_ok,
       round(avg(comprimento_m)) AS comprimento_medio_m
FROM gps.line_route;
