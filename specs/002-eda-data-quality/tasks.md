# Tasks: Análise Exploratória e Auditoria de Qualidade dos Dados GPS

**Feature**: `002-eda-data-quality` | **Branch**: `002-eda-data-quality`

**Input**: Design documents from `specs/002-eda-data-quality/`

**Prerequisites**: `plan.md` ✅ | `spec.md` ✅ | `research.md` ✅ | `data-model.md` ✅ | `quickstart.md` ✅

**Tests**: Not requested — notebook is not production code. Manual validation per `quickstart.md`.

**Deliverable**: `notebooks/eda_data_quality.ipynb` → `docs/eda-report-{DATASET_TYPE}.md`

---

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (independent cells/queries, no cross-dependency)
- **[Story]**: User story from `spec.md` (US1–US4)
- All implementation tasks target `notebooks/eda_data_quality.ipynb` unless stated otherwise

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create project skeleton and install dependencies before any notebook work begins.

- [X] T001 Create `notebooks/` directory and initial empty notebook file `notebooks/eda_data_quality.ipynb` with notebook metadata (kernelspec: python3, language: python)
- [X] T002 Update `requirements.txt` adding new dependencies: `jupyter>=1.1.0`, `ipykernel>=6.29`, `pandas>=2.2.0`, `matplotlib>=3.9.0`, `seaborn>=0.13.0`, `folium>=0.17.0`, `geopandas>=1.0.0`, `shapely>=2.0.0`, `sqlalchemy>=2.0.0`, `nbconvert>=7.16`

**Checkpoint**: `notebooks/` directory exists, `requirements.txt` updated, `uv pip install -r requirements.txt` runs without errors.

---

## Phase 2: Foundational — Seção 0: Configuração (Blocking Prerequisites)

**Purpose**: Implement the configuration cell that ALL other sections depend on. No user story section can run without a working connection and validated DATASET_TYPE.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T003 Implement Section 0 — imports cell: `os`, `sys`, `pandas`, `numpy`, `matplotlib.pyplot`, `seaborn`, `folium`, `sqlalchemy.create_engine`, `psycopg2`, `dotenv.load_dotenv`, `rich` in `notebooks/eda_data_quality.ipynb`
- [X] T004 Implement Section 0 — named constants cell with all thresholds from `data-model.md`: `BBOX`, `VEL_SUSPEITA_KMH=80`, `VEL_ANOMALA_KMH=100`, `VEL_INVALIDA_KMH=120`, `VEL_IMPLICITA_MS=40`, `GAP_SIGNIFICATIVO_S=300`, `GAP_CRITICO_S=1800`, `TUNEL_DIST_MIN_M=300`, `TUNEL_DIST_MAX_M=3000`, `TUNEL_INTERVALO_S=30`, `SALTO_DIST_M=5000`, `SALTO_INTERVALO_S=60`, `HORA_INICIO_OP=8`, `HORA_FIM_OP=22`, `GRID_RESOLUCAO=0.01`, `OUTLIER_ROTA_THRESHOLD=0.05`, `MUDANCA_LINHA_JANELA_H=2`, `MUDANCA_LINHA_MAX=3`, `MAP_SAMPLE_SIZE=50000`, `DESVIO_TEMPORAL_LEVE_S=60`, `DESVIO_TEMPORAL_SIGNIFICATIVO_S=300`, `DESVIO_TEMPORAL_GRAVE_S=3600`, `DISCREPANCIA_VEL_KMH=30` in `notebooks/eda_data_quality.ipynb`
- [X] T005 Implement Section 0 — DATASET_TYPE validation cell: `os.getenv("DATASET_TYPE", "train")`, build `DATASET_FILTER` dict, raise `ValueError` with descriptive message if value is not `"train"` or `"test"`, print resolved filter to confirm in `notebooks/eda_data_quality.ipynb`
- [X] T006 Implement Section 0 — SQLAlchemy engine creation using `src/config.py` → `DatabaseConfig.url` (load `.env` via `python-dotenv`), validate connection with `SELECT COUNT(*) FROM gps.bus_tracking WHERE {DATASET_FILTER}`, print total records available in `notebooks/eda_data_quality.ipynb`

**Checkpoint**: Cells 1–4 run without error. `DATASET_TYPE=invalid` raises `ValueError`. `DATASET_TYPE=train` prints record count > 0.

---

## Phase 3: User Story 1 — Auditoria de Ruído por Conjunto (Priority: P1) 🎯 MVP

**Goal**: Guarantee dataset segmentation by `DATASET_TYPE` is working end-to-end, and provide a high-level overview of the selected dataset.

**Independent Test**: Run notebook with `DATASET_TYPE=train`; Section 1 table shows only `tipo_arquivo = 'training'` records. Switch to `DATASET_TYPE=test`; Section 1 shows only `full`/`sem_resposta` records.

- [X] T007 [US1] Implement Section 1 — overview query: `COUNT(*)`, `COUNT(DISTINCT ordem)`, `COUNT(DISTINCT linha)`, `MIN/MAX(datahoraservidor)`, `COUNT(DISTINCT DATE(datahoraservidor))` filtered by `DATASET_FILTER` in `notebooks/eda_data_quality.ipynb`
- [X] T008 [US1] Implement Section 1 — pipeline ingestion stats query from `gps.pipeline_processed_files`: records total, inserted, invalid per `tipo_arquivo` (join to understand data quality at ingestion level) in `notebooks/eda_data_quality.ipynb`
- [X] T009 [US1] Implement Section 1 — display summary as formatted pandas DataFrame table + bar chart of record count by `tipo_arquivo` using `matplotlib` in `notebooks/eda_data_quality.ipynb`
- [X] T010 [US1] Implement Section 1 — empty dataset guard: if `COUNT(*) = 0` for selected `DATASET_TYPE`, print descriptive message and `raise SystemExit("Nenhum registro encontrado para DATASET_TYPE={DATASET_TYPE}")` to halt execution cleanly in `notebooks/eda_data_quality.ipynb`

**Checkpoint**: Section 1 completes without error. Total records, vehicle count, line count, and date range are displayed and match `quickstart.md` Cenário 2 reference query.

---

## Phase 4: User Story 2 — Identificação e Quantificação de Ruídos (Priority: P1)

**Goal**: Quantify all 12 mandatory noise categories using `datahoraservidor` as primary time field, and build `df_noise_by_vehicle` for downstream ranking.

**Independent Test**: Each of the 12 noise category cells returns a non-negative count. `df_noise_by_vehicle` has one row per vehicle, `noise_score >= 0` for all, sorted DESC.

### Section 2: Temporal Analysis

- [X] T011 [US2] Implement Section 2 — hourly distribution query: `EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')` GROUP BY hour, filtered by `DATASET_FILTER` in `notebooks/eda_data_quality.ipynb`
- [X] T012 [P] [US2] Implement Section 2 — day-of-week distribution query: `EXTRACT(DOW FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')` GROUP BY dow in `notebooks/eda_data_quality.ipynb`
- [X] T013 [P] [US2] Implement Section 2 — monthly distribution query: `DATE_TRUNC('month', datahoraservidor)` GROUP BY month in `notebooks/eda_data_quality.ipynb`
- [X] T014 [US2] Implement Section 2 — consecutive gap analysis: CTE with `LAG(datahoraservidor) OVER (PARTITION BY ordem ORDER BY datahoraservidor)`, compute `EXTRACT(EPOCH FROM (datahoraservidor - dhs_ant))`, return percentiles (p25, p50, p75, p95, p99) in `notebooks/eda_data_quality.ipynb`
- [X] T015 [US2] Implement Section 2 — temporal visualizations: hourly line chart, day-of-week bar chart, gap histogram (log scale), all with titles and axis labels in `notebooks/eda_data_quality.ipynb`

### Section 4: Noise Detection — 12 Categories

- [X] T016 [US2] Implement Section 4.1 — null coordinate detection: `COUNT(*) WHERE latitude IS NULL OR longitude IS NULL` + `COUNT(*) WHERE geom IS NULL`, display count and percentage in `notebooks/eda_data_quality.ipynb`
- [X] T017 [P] [US2] Implement Section 4.2 — zero latitude detection: `COUNT(*) WHERE latitude = 0`, display count, percentage, and 3 example rows in `notebooks/eda_data_quality.ipynb`
- [X] T018 [P] [US2] Implement Section 4.3 — outside bbox detection: `COUNT(*) WHERE latitude NOT BETWEEN -23.50 AND -20.50 OR longitude NOT BETWEEN -45.00 AND -40.50` (using `BBOX` constant), display count and example rows in `notebooks/eda_data_quality.ipynb`
- [X] T019 [P] [US2] Implement Section 4.4 — temporal deviation analysis: `ABS(EXTRACT(EPOCH FROM (datahora - datahoraservidor)))` classified into 4 bands (`< DESVIO_TEMPORAL_LEVE_S`, `< DESVIO_TEMPORAL_SIGNIFICATIVO_S`, `< DESVIO_TEMPORAL_GRAVE_S`, `>= DESVIO_TEMPORAL_GRAVE_S`), plus NULL count, display bar chart in `notebooks/eda_data_quality.ipynb`
- [X] T020 [P] [US2] Implement Section 4.5 — outside operational window detection: `EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo') NOT BETWEEN HORA_INICIO_OP AND HORA_FIM_OP`, count and percentage in `notebooks/eda_data_quality.ipynb`
- [X] T021 [P] [US2] Implement Section 4.6 — night service vehicle detection: per `ordem`, compute `pct_fora_janela = COUNT(fora_janela) / COUNT(*)`; flag vehicles where `pct_fora_janela > 0.30` (using `HAVING`), return count of such vehicles in `notebooks/eda_data_quality.ipynb`
- [X] T022 [US2] Implement Section 4.7 — suspicious line change detection using RANGE window CTE (see `research.md §7`): `COUNT(DISTINCT linha) OVER (PARTITION BY ordem ORDER BY datahoraservidor RANGE BETWEEN INTERVAL '2 hours' PRECEDING AND CURRENT ROW) > MUDANCA_LINHA_MAX`, aggregate to count events per vehicle in `notebooks/eda_data_quality.ipynb`
- [X] T023 [P] [US2] Implement Section 4.8 — high registered velocity detection: `COUNT(*) WHERE velocidade > VEL_INVALIDA_KMH`, plus distribution by bands `[0, VEL_SUSPEITA_KMH, VEL_ANOMALA_KMH, VEL_INVALIDA_KMH, ∞]` in `notebooks/eda_data_quality.ipynb`
- [X] T024 [US2] Implement Section 4.9 — implicit velocity calculation: CTE `consecutivos` with `LAG(datahoraservidor)` and `LAG(geom)` OVER `(PARTITION BY ordem ORDER BY datahoraservidor)`, compute `ST_Distance(geom::geography, geom_ant::geography) / EXTRACT(EPOCH FROM (datahoraservidor - dhs_ant))` as `vel_implicita_ms`, filter `vel_implicita_ms > VEL_IMPLICITA_MS`, display count in `notebooks/eda_data_quality.ipynb`
- [X] T025 [US2] Implement Section 4.10 — velocity discrepancy detection: extend `consecutivos` CTE to compute `ABS(velocidade - vel_implicita_ms * 3.6) > DISCREPANCIA_VEL_KMH`, display count and top 5 examples in `notebooks/eda_data_quality.ipynb`
- [X] T026 [US2] Implement Section 4.11 — geographic jump detection: from `consecutivos` CTE filter `ST_Distance(geom::geography, geom_ant::geography) > SALTO_DIST_M AND EXTRACT(EPOCH FROM ...) < SALTO_INTERVALO_S`, aggregate count per vehicle in `notebooks/eda_data_quality.ipynb`
- [X] T027 [US2] Implement Section 4.12 — tunnel heuristic detection: from `consecutivos` CTE filter distance BETWEEN `TUNEL_DIST_MIN_M` AND `TUNEL_DIST_MAX_M` AND elapsed < `TUNEL_INTERVALO_S` AND velocidade < `TUNEL_VEL_MAX_KMH`, count candidates in `notebooks/eda_data_quality.ipynb`
- [X] T028 [US2] Build `df_noise_by_vehicle` DataFrame: JOIN all 12 category counts per `ordem` (using subquery or multi-CTE), compute `noise_score = SUM(peso * count_categoria) / total_registros * 1000` using weights from `research.md §9`, sort DESC by `noise_score` in `notebooks/eda_data_quality.ipynb`

**Checkpoint**: All 12 category cells return counts. `df_noise_by_vehicle` has columns: `ordem`, `total_registros`, `cat_*` × 12, `noise_score`. `assert df_noise_by_vehicle['noise_score'].min() >= 0` passes.

---

## Phase 5: User Story 3 — Detecção de Outliers via Grid Espacial (Priority: P2)

**Goal**: Build spatial vehicle route profiles using `ST_SnapToGrid` and identify rare grid cells as outlier candidates. Produce `df_grid_profile`.

**Independent Test**: For a test vehicle, cells with `pct_of_vehicle < 0.05` are marked `is_outlier = True`. Weekday and weekend profiles are computed separately.

### Section 3: Spatial Analysis

- [X] T029 [US3] Implement Section 3 — dynamic TABLESAMPLE calculation: query total count, compute `p = LEAST(100.0, MAP_SAMPLE_SIZE / total * 100)`, execute `TABLESAMPLE SYSTEM(p) LIMIT MAP_SAMPLE_SIZE` to build `df_sample_positions` in `notebooks/eda_data_quality.ipynb`
- [X] T030 [P] [US3] Implement Section 3 — density grid query: `ST_X(ST_SnapToGrid(geom, GRID_RESOLUCAO))` and `ST_Y(...)` GROUP BY grid cell with COUNT(*), filtered by `DATASET_FILTER` and one-month window `2024-04-01` to `2024-05-01` in `notebooks/eda_data_quality.ipynb`
- [X] T031 [US3] Implement Section 3 — folium scatter map: plot `df_sample_positions` points, color-coded by `is_noise` flag (blue = normal, red = anomalous), centered on RJ bbox midpoint in `notebooks/eda_data_quality.ipynb`
- [X] T032 [US3] Implement Section 3 — seaborn error density heatmap: 2D grid using `ST_SnapToGrid` aggregation of noise events (from categories 4.1, 4.3, 4.11), pivot to matrix and plot `seaborn.heatmap()` in `notebooks/eda_data_quality.ipynb`

### Section 5: Outlier Detection

- [X] T033 [US3] Implement Section 5 — vehicle route profile query: `ST_X(ST_SnapToGrid(geom, GRID_RESOLUCAO))`, `ST_Y(...)`, `COUNT(*)` GROUP BY `(ordem, grid_x, grid_y)`, also compute `total_per_vehicle` via window `COUNT(*) OVER (PARTITION BY ordem)` in `notebooks/eda_data_quality.ipynb`
- [X] T034 [US3] Build `df_grid_profile` DataFrame: add `pct_of_vehicle = count / total_per_vehicle`, add `is_outlier = pct_of_vehicle < OUTLIER_ROTA_THRESHOLD` flag in `notebooks/eda_data_quality.ipynb`
- [X] T035 [US3] Implement Section 5 — weekday vs. weekend separation: extend route profile query to include `CASE WHEN EXTRACT(DOW FROM datahoraservidor) IN (0,6) THEN 'weekend' ELSE 'weekday' END AS dia_tipo` GROUP BY `(ordem, grid_x, grid_y, dia_tipo)` in `notebooks/eda_data_quality.ipynb`
- [X] T036 [US3] Implement Section 5 — outlier map: folium map showing grid cells for Top 5 vehicles with highest `noise_score` (from `df_noise_by_vehicle`), normal cells in blue, outlier cells in red in `notebooks/eda_data_quality.ipynb`
- [X] T037 [US3] Implement Section 5 — suspicious vehicle detection: query vehicles with `COUNT(*) < 50` across period OR vehicles appearing in `>= 3` distinct bbox quadrants without connecting trajectory, display results table in `notebooks/eda_data_quality.ipynb`

**Checkpoint**: `df_grid_profile` exists with columns `ordem`, `grid_x`, `grid_y`, `count`, `pct_of_vehicle`, `is_outlier`. Outlier map renders in Jupyter without error.

---

## Phase 6: User Story 4 — Visualizações e Relatório Executivo (Priority: P2)

**Goal**: Generate rankings (Section 6), cleaning recommendations (Section 7), executive summary (Section 8), and export full Markdown report via nbconvert.

**Independent Test**: Exported `docs/eda-report-train.md` exists, is > 10 KB, contains headings for all 9 sections, and at least 8 image references.

### Section 6: Rankings (depends on df_noise_by_vehicle + df_grid_profile)

- [X] T038 [US4] Implement Section 6 — Top 10 vehicles by noise score: display `df_noise_by_vehicle.head(10)` as table + horizontal bar chart with `noise_score` on x-axis in `notebooks/eda_data_quality.ipynb`
- [X] T039 [US4] Implement Section 6 — Top 10 lines by noise score: aggregate `df_noise_by_vehicle` by `linha`, sum weighted category counts, recompute line-level `noise_score`, display table + bar chart in `notebooks/eda_data_quality.ipynb`
- [X] T040 [US4] Implement Section 6 — highest-noise hours ranking: query `EXTRACT(HOUR FROM datahoraservidor)` paired with noise event flags, compute `pct_noise_per_hour = SUM(is_any_noise) / COUNT(*) * 100`, display sorted bar chart in `notebooks/eda_data_quality.ipynb`

### Section 7: Cleaning Recommendations

- [X] T041 [US4] Implement Section 7 — Markdown table cell with per-category cleaning recommendations (discard / correct / impute) for all 12 noise categories, referencing specific threshold constants (e.g., `VEL_INVALIDA_KMH`, `SALTO_DIST_M`) in `notebooks/eda_data_quality.ipynb`

### Section 8: Executive Summary

- [X] T042 [US4] Implement Section 8 — Executive Summary: compute top 3 noise categories by absolute count, overall `pct_noise = total_noisy_records / total_records * 100`, display as summary table with impact notes per category (bias type introduced to model) in `notebooks/eda_data_quality.ipynb`

### Export

- [X] T043 [US4] Validate full notebook end-to-end execution with `DATASET_TYPE=train`: run all cells sequentially (`Run All`), confirm no exceptions, confirm all 8+ visualizations render, confirm all DataFrames are populated
- [X] T044 [US4] Generate `docs/eda-report-train.md` via nbconvert: `DATASET_TYPE=train jupyter nbconvert --to markdown --execute --output ../docs/eda-report-train.md --ExecutePreprocessor.timeout=600 notebooks/eda_data_quality.ipynb`, verify output file exists and is > 10 KB

**Checkpoint**: `docs/eda-report-train.md` created. File contains sections for all 9 notebook sections. At least 8 figure references. `DATASET_TYPE=test` run also generates `docs/eda-report-test.md` without errors.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Finish line improvements across all sections.

- [X] T045 [P] Verify all matplotlib/seaborn figures have `plt.title()`, axis labels, and `plt.tight_layout()` in `notebooks/eda_data_quality.ipynb`
- [X] T046 [P] Add section header print statements using `rich.print()` at the start of each section (e.g., `[bold blue]Seção 4: Detecção de Ruídos[/bold blue]`) for execution feedback in `notebooks/eda_data_quality.ipynb`
- [X] T047 Validate `quickstart.md` Cenário 4 (ST_SnapToGrid) and Cenário 5 (TABLESAMPLE) against actual notebook execution — update troubleshooting notes if behaviour differs in `specs/002-eda-data-quality/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — start immediately
- **Foundational (Phase 2)**: Depends on Phase 1 — **BLOCKS all user stories**
- **US1 (Phase 3)**: Depends on Phase 2 — no dependency on US2/US3/US4
- **US2 (Phase 4)**: Depends on Phase 2 — no dependency on US1 (but logically flows after US1 in the notebook)
- **US3 (Phase 5)**: Depends on Phase 2 — no dependency on US1/US2 in terms of queries, but `df_grid_profile` is needed by Phase 6
- **US4 (Phase 6)**: **DEPENDS on US2 (`df_noise_by_vehicle`) AND US3 (`df_grid_profile`)** — must run last
- **Polish (Phase 7)**: Depends on all phases complete

### User Story Dependencies (Notebook Section Order)

```
Phase 2 (Seção 0: Configuração)
    │
    ├──► Phase 3 (US1 — Seção 1: Overview)
    │
    ├──► Phase 4 (US2 — Seções 2 + 4: Temporal + Noise)
    │       └── output: df_noise_by_vehicle ──────────────┐
    │                                                      │
    ├──► Phase 5 (US3 — Seções 3 + 5: Spatial + Outlier)  │
    │       └── output: df_grid_profile ──────────────────┐│
    │                                                      ││
    └──► Phase 6 (US4 — Seções 6+7+8+export)  ◄──────────┘┘
```

### Within Phase 4 (Noise Detection)

- T011–T015 (Temporal Analysis): sequential
- T016–T027 (Categories 4.1–4.12): categories 4.1–4.7 (T016–T022) are independent of each other — marked [P] where applicable; categories 4.9–4.12 (T024–T027) share the `consecutivos` CTE pattern — implement sequentially
- T028 (build `df_noise_by_vehicle`): must come after T016–T027 all complete

### Parallel Opportunities

```bash
# Phase 4: Independent noise categories (implement simultaneously)
T017 [P] Section 4.2 — zero latitude
T018 [P] Section 4.3 — outside bbox
T019 [P] Section 4.4 — temporal deviation
T020 [P] Section 4.5 — outside operational window
T021 [P] Section 4.6 — night service vehicles
T023 [P] Section 4.8 — high registered velocity

# Phase 5: Spatial queries (run simultaneously)
T030 [P] Section 3 — density grid
T031 + T032 — maps (different visualization libraries)

# Phase 7: Polish (purely additive)
T045 [P] Figure formatting
T046 [P] Rich section headers
```

---

## Implementation Strategy

### MVP First (US1 + US2)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (Seção 0)
3. Complete Phase 3: US1 (Seção 1 — dataset overview + DATASET_TYPE validation)
4. **VALIDATE**: Run notebook through Section 1, confirm filter works for both `train` and `test`
5. Complete Phase 4: US2 (Seções 2 + 4 — noise detection)
6. **VALIDATE**: `df_noise_by_vehicle` populated, all 12 categories quantified

### Full Delivery

7. Complete Phase 5: US3 (Seções 3 + 5 — spatial + outlier)
8. Complete Phase 6: US4 (Seções 6+7+8 + export)
9. Complete Phase 7: Polish
10. **FINAL VALIDATE**: Full notebook run + `docs/eda-report-train.md` generated

---

## Notes

- [P] tasks = independent cells/queries, no cross-dependency at the data level
- All implementation tasks target a single file: `notebooks/eda_data_quality.ipynb`
- Prefer CTEs over subqueries for all multi-step SQL queries (see `plan.md` SQL patterns)
- Never use `ORDER BY RANDOM()` for sampling — always use `TABLESAMPLE SYSTEM(p)` (see `research.md §4`)
- `datahora` is used ONLY in T019 (Section 4.4 deviation analysis) — all other temporal queries use `datahoraservidor`
- Validate against `quickstart.md` scenarios after completing each Phase checkpoint
- Commit after each phase using `/speckit-git-commit`
