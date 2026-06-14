# Quickstart — Reconstrução de Trajetos, Pontos Finais, Sentido e Velocidade

Guia de execução/validação da feature 006. Pré-requisitos já existentes das fases anteriores.

## Pré-requisitos

```bash
# Banco no ar e dados limpos prontos (specs 004/005/006-clean)
docker compose ps                       # gps_bus_postgres healthy
# view gps.gps_clean e amostra gps.clean_sample devem existir:
docker exec gps_bus_postgres psql -U gps_user -d gps_bus_rio -c \
  "SELECT count(*) FROM gps.clean_sample;"   # ~11,5M
```

Corpus: desenvolva sobre `gps.clean_sample` (rápido); rode o final sobre `gps.gps_clean`.
Execução OOM-safe: `SET work_mem='256MB'; SET max_parallel_workers_per_gather=0; SET jit=off;`

## Ordem de execução (segue as prioridades)

```bash
# US2 (P1) — pontos finais
psql ... -f sql/routes/01_terminals.sql        # -> gps.line_terminal
# US1 (P1) — trajeto ida/volta
psql ... -f sql/routes/02_line_route.sql       # -> gps.line_route
# US3 (P2) — sentido por veículo (Python stateful)
uv run python -m src.routes.direction          # -> gps.vehicle_direction
# US4 (P2) — modelo de velocidade por segmento
psql ... -f sql/routes/03_speed_model.sql      # -> gps.speed_model
# US5 (P3) — mapas
uv run jupyter nbconvert --to notebook --execute --inplace notebooks/routes_speed.ipynb
```

> Como o `\i sql/verify/00_constants.sql` não resolve via `docker exec`, prefixe as constantes:
> `{ cat sql/verify/00_constants.sql; grep -vE '^\\i ' sql/routes/02_line_route.sql; } | docker exec -i ...`

## Validação por user story

### US2 — pontos finais (5.4)
```sql
SELECT linha, COUNT(*) AS n_term, bool_and(cobertura_ok) FROM gps.line_terminal GROUP BY linha LIMIT 10;
```
Esperado: linhas radiais com 2 terminais; nenhum coincidindo com garagem.

### US1 — trajeto ida/volta (5.3)
```sql
SELECT linha, sentido, ST_NPoints(geom), round(comprimento_m) , n_viagens, cobertura_ok
FROM gps.line_route ORDER BY linha LIMIT 10;
```
Esperado: 2 linhas por `linha` (ida/volta), comprimento > 0; inspeção visual (US5) segue o corredor.

### US3 — sentido (5.5)
```sql
SELECT ordem, linha, sentido, ts_inicio, ts_fim
FROM gps.vehicle_direction WHERE ordem = :exemplo ORDER BY ts_inicio;
```
Esperado: `sentido` alterna a cada chegada de terminal, sem oscilação no meio.
Unitários: `uv run pytest tests/unit/test_direction_state.py -q`

### US4 — modelo de velocidade (5.6)
```sql
SELECT linha, sentido, seg_idx, round(vel_media_kmh,1), n_amostras, cobertura_ok
FROM gps.speed_model WHERE linha = :exemplo AND sentido='ida' ORDER BY seg_idx;
```
Esperado: velocidades plausíveis (0–120); Σ(comprimento_seg/vel) ≈ tempo real de viagem; distância
WGS84 (SC-005). Unitários: `uv run pytest tests/unit/test_distance_binning.py -q`

### US5 — mapa (5.2)
Abrir o mapa gerado no notebook: polilinha ida/volta + terminais marcados + contraste bruto vs. limpo.

## Critérios de aceite (resumo, ver spec SC-001..SC-007)
- ≥80% das linhas com histórico suficiente têm rota ida/volta plausível.
- Terminais coincidem com extremos do trajeto e paradas de 10–30 min.
- Sentido alterna corretamente para um veículo de exemplo.
- Modelo de velocidade cobre os segmentos (1 km) e aproxima o tempo de viagem.
- 100% das distâncias em WGS84/esfera.
- Linhas/segmentos sem dados → marcados como cobertura insuficiente.

## Testes
```bash
uv run pytest tests/unit/test_direction_state.py tests/unit/test_distance_binning.py -q   # sem DB
uv run pytest tests/integration/test_routes_speed.py -q                                    # PostGIS real
```
