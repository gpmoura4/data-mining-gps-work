# Implementation Plan: Reconstrução de Trajetos, Pontos Finais, Sentido e Modelo de Velocidade

**Branch**: `006-route-trajectory-speed` | **Date**: 2026-06-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-route-trajectory-speed/spec.md`

## Summary

Reconstruir, a partir do corpus limpo (`gps.gps_clean` / amostra `gps.clean_sample`), o conhecimento de
rede que as heurísticas de previsão consumirão: (US1) o trajeto aproximado ida/volta de cada linha;
(US2) os pontos finais (paradas de 10–30 min); (US3) o sentido atual de cada veículo, alternado ao chegar
no terminal; (US4) um modelo de velocidade por segmento ao longo do trajeto (padrão 1 km), por sentido; e
(US5) a visualização das rotas e da limpeza em mapa.

Abordagem técnica: materializar pequenas tabelas de resultado no schema `gps` via SQL bruto + PostGIS
(distâncias em esferoide WGS84 com `geography`/`ST_DistanceSphere`, projeção sobre a rota com
`ST_LineLocatePoint`/`ST_LineSubstring`), com a lógica stateful de sentido em Python (pandas) por
(veículo, linha). Visualização em notebook (folium/matplotlib). Desenvolvimento iterativo sobre
`gps.clean_sample` (11,5M, clusterizada) e execução final sobre `gps.gps_clean`.

## Technical Context

**Language/Version**: Python 3.10+ (uv)

**Primary Dependencies**: PostgreSQL 16 + PostGIS 3.4 (raw SQL via psycopg2/SQLAlchemy), pandas, numpy,
folium, matplotlib (visualização em notebook). Sem ORM no hot path (constituição).

**Storage**: PostgreSQL/PostGIS. Entrada: view `gps.gps_clean` (123,6M) e amostra `gps.clean_sample`
(11,5M, clusterizada por `(ordem, datahoraservidor)`). Saída: novas tabelas pequenas no schema `gps`
(`line_route`, `line_terminal`, `vehicle_direction`, `speed_model`).

**Testing**: pytest. Integração contra o PostGIS real (constituição II) para as contagens/geometrias;
unitários puros para a máquina de estado de sentido e o binning por distância (sem DB).

**Target Platform**: Linux + Docker Compose (container `gps_bus_postgres`, 4 GiB RAM).

**Project Type**: pipeline de análise geoespacial (single project) + notebook de visualização.

**Performance Goals**: cada passada pesada sobre a amostra limpa (11,5M) deve fechar em poucos minutos;
execução final sobre `gps.gps_clean` em background. Distâncias sempre WGS84/esfera; uso de índice GIST e
do `(ordem, datahoraservidor)` clusterizado; OOM-safe (`work_mem` moderado, `max_parallel_workers_per_gather=0`,
`jit=off`) — lições das specs anteriores.

**Constraints**: disco ~28 GB livres → resultados materializados devem ser pequenos (tabelas de rota/
terminal/sentido/velocidade na casa de MB, não GB); container 4 GiB RAM (evitar OOM); coordenadas
geográficas tratadas como esferoide WGS84, nunca cartesiano (FR-008).

**Scale/Scope**: ~427 linhas e ~391 veículos na amostra; ~ milhares de linhas/veículos no corpus
completo. Segmento padrão 1 km; sentido binário ida/volta.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Princípio | Avaliação |
|-----------|-----------|
| **I. Code Quality** | ✅ SQL parametrizado/constantes nomeadas (limiares em `00_constants.sql` ou módulo de config); funções pequenas; type hints na máquina de estado de sentido. |
| **II. Testing Standards** | ✅ Integração contra PostGIS real (rota/terminal/velocidade); unitários puros para a máquina de estado de sentido e o binning por distância (sem DB). |
| **III. UX Consistency** | ✅ (advisory) Scripts emitem logs `[LEVEL] [component] msg`, exit codes significativos; o grosso é notebook. |
| **IV. Performance** | ✅ Distância WGS84 (`geography`/`ST_DistanceSphere`), índice GIST/`(ordem,datahora)`, sem varredura cartesiana; OOM-safe; resultados materializados pequenos. `COPY`/particionamento não se aplicam (não há ingest). |

**Resultado**: PASS, sem violações. Nenhuma entrada em Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/006-route-trajectory-speed/
├── plan.md              # Este arquivo
├── research.md          # Phase 0 — decisões de método
├── data-model.md        # Phase 1 — entidades e schemas de saída
├── quickstart.md        # Phase 1 — como rodar e validar
├── contracts/           # Phase 1 — contratos das tabelas e da API Python
│   └── route-speed-contracts.md
└── tasks.md             # Phase 2 (/speckit-tasks — não criado aqui)
```

### Source Code (repository root)

```text
sql/
└── routes/                       # NOVO — SQL de reconstrução (resultados materializados)
    ├── 01_terminals.sql          # US2 — detecção de pontos finais (10–30 min) por linha
    ├── 02_line_route.sql         # US1 — trajeto ida/volta por linha (LineString + dist. acumulada)
    └── 03_speed_model.sql        # US4 — velocidade por segmento (1 km) por linha/sentido

src/
└── routes/                       # NOVO — lógica Python
    ├── __init__.py
    ├── direction.py              # US3 — máquina de estado de sentido por (veículo, linha)
    └── config.py                 # constantes (dwell 10–30 min, segmento 1 km, raio terminal)

notebooks/
└── routes_speed.ipynb            # NOVO — US5 (mapas) + orquestração/validação das etapas

tests/
├── unit/
│   ├── test_direction_state.py   # máquina de sentido (puro, sem DB)
│   └── test_distance_binning.py  # binning por distância ao longo do trajeto (puro)
└── integration/
    └── test_routes_speed.py      # rota/terminal/velocidade contra PostGIS real
```

**Structure Decision**: single project, espelhando a convenção existente (`sql/`, `src/`, `notebooks/`,
`tests/`). SQL pesado/geoespacial fica em `sql/routes/` (resultados materializados pequenos); a lógica
stateful (sentido) e constantes em `src/routes/`; visualização e orquestração no notebook
`notebooks/routes_speed.ipynb`. Reusa `gps.gps_clean`/`gps.clean_sample` e `sql/verify/00_constants.sql`.

## Complexity Tracking

> Sem violações de constituição — seção não aplicável.
