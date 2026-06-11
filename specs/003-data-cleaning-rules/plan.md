# Implementation Plan: Data Cleaning Rules Definition

**Branch**: `003-data-cleaning-rules` | **Date**: 2026-06-10 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-data-cleaning-rules/spec.md`

---

## Summary

Produce a Markdown catalog (`docs/cleaning_rules_catalog.md`) containing 12 formal data quality
rules — one per EDA noise category (Seções 4.1–4.12 of `eda_data_quality.ipynb`) — each with name,
description, quantified EDA evidence, SQL-expressible identification criterion, recommended action,
and classification (Remover / Corrigir / Manter com ressalva). Accompany the catalog with SQL
verification scripts (`sql/verify/`) that reproduce EDA counts when executed against
`gps.bus_tracking`. The catalog is the sole authoritative input to the `gps_clean` table
construction (spec `004-*`).

---

## Technical Context

**Language/Version**: SQL (primary); Python 3.10+ (optional validation runner)

**Primary Dependencies**: PostgreSQL 16 + PostGIS 3.4 (Docker Compose stack)

**Storage**: `gps.bus_tracking` — read-only during rule verification. No schema changes in this
feature.

**Testing**: SQL verification queries executed against the live Docker Compose database. Each query
must return a count within ±1% of the confirmed EDA figure (SC-002).

**Target Platform**: Linux (Docker Compose, same stack as the ingestion pipeline)

**Project Type**: Documentation artifact + SQL verification scripts

**Performance Goals**: Each verification SQL query completes in ≤ 10 minutes on the 51,976,464-row
table. Window-function queries (R-09 through R-12) partitioned by `ordem` are expected to take
3–8 minutes.

**Constraints**:
- All 12 rules derived exclusively from `eda_data_quality.ipynb` — no speculative rules
- Rule thresholds fixed at notebook Seção 0 constants — no re-calibration
- R-07 (MUDANCA_LINHA) count pending direct DB query; criterion is fully defined

**Scale/Scope**: 51,976,464 test records; 12 rules; 1 catalog document; 13 SQL files

---

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| I — Code Quality | PASS | All thresholds extracted to `sql/verify/00_constants.sql`; no magic numbers in rule scripts |
| II — Testing Standards | PASS | Verification queries run against real PostgreSQL+PostGIS — no mocking permitted |
| III — UX Consistency | N/A | No user-facing CLI or log output in this feature |
| IV — Performance | PASS | Spatial rule queries use `geom` GIST index; window queries partition by `ordem`; full-table scans acceptable in verify-only read scripts |

No violations.

---

## Project Structure

### Documentation (this feature)

```text
specs/003-data-cleaning-rules/
├── plan.md              # This file
├── research.md          # Phase 0: technical decisions
├── data-model.md        # Phase 1: CleaningRule entity schema and catalog structure
├── quickstart.md        # Phase 1: validation guide
├── checklists/
│   └── requirements.md  # Spec quality checklist (all items passing)
└── tasks.md             # Phase 2 output (/speckit-tasks command)
```

### Source Code (repository root)

```text
docs/
└── cleaning_rules_catalog.md     # Primary deliverable — 12-rule formal catalog

sql/
└── verify/
    ├── 00_constants.sql           # Threshold constants (VEL_INVALIDA_KMH=120, etc.)
    ├── r01_coord_nula.sql
    ├── r02_lat_zero.sql
    ├── r03_fora_bbox.sql
    ├── r04_desvio_temporal_grave.sql
    ├── r05_fora_janela_operacional.sql
    ├── r06_servico_noturno.sql
    ├── r07_mudanca_linha.sql
    ├── r08_vel_invalida.sql
    ├── r09_vel_implicita_impossivel.sql
    ├── r10_discrepancia_vel.sql
    ├── r11_salto_geografico.sql
    └── r12_tunel.sql
```

**Structure Decision**: Catalog as Markdown in `docs/` for human readability and version control.
SQL verification scripts in `sql/verify/` follow the existing `sql/` convention (01–05 DDL/DML
files). The catalog references each SQL file by rule ID so an engineer can navigate directly from
rule criterion to its verification query.

---

## Rule Registry

Summary of all 12 rules. Full criteria in `docs/cleaning_rules_catalog.md`.

| R-ID | Category | EDA Section | Count | % | Classification | Scope | Weight |
|------|----------|-------------|-------|---|----------------|-------|--------|
| R-01 | COORD_NULA | 4.1 | 0 | 0.000% | Remover | universal | 10 |
| R-02 | LAT_ZERO | 4.2 | 0 | 0.000% | Remover | universal | 10 |
| R-03 | FORA_BBOX | 4.3 | 0 | 0.000% | Remover | universal | 8 |
| R-04 | DESVIO_TEMPORAL_GRAVE | 4.4 | 100,114 | 0.193% | Remover | test-only | 6 |
| R-05 | FORA_JANELA_OPERACIONAL | 4.5 | 12,899,857 | 24.819% | Manter com ressalva | test-only | 4 |
| R-06 | SERVICO_NOTURNO | 4.6 | 448 vehicles | 10.679% fleet | Manter com ressalva | test-only | 4 |
| R-07 | MUDANCA_LINHA | 4.7 | pending | — | Remover | test-only | 5 |
| R-08 | VEL_INVALIDA | 4.8 | 38 | ~0% | Remover | universal | 6 |
| R-09 | VEL_IMPLICITA_IMPOSSIVEL | 4.9 | 1,250,619 | 2.406% | Remover | test-only | 7 |
| R-10 | DISCREPANCIA_VEL | 4.10 | 2,872,444 | 5.527% | Manter com ressalva | test-only | 3 |
| R-11 | SALTO_GEOGRAFICO | 4.11 | 42,276 | 0.081% | Remover | test-only | 7 |
| R-12 | TUNEL | 4.12 | 2,564,817 | 4.936% | Manter com ressalva | test-only | 2 |

---

## Implementation Phases

### Phase A — Catalog Document

Write `docs/cleaning_rules_catalog.md` with all 12 rules. Each rule section follows the template
defined in `specs/003-data-cleaning-rules/data-model.md`. Rules are ordered R-01 through R-12.

Criteria SQL for each rule (from notebook constants):

**R-01 COORD_NULA**
```sql
latitude IS NULL OR longitude IS NULL
```

**R-02 LAT_ZERO**
```sql
latitude = 0 OR longitude = 0
```

**R-03 FORA_BBOX**
```sql
-- Rio de Janeiro metropolitan bbox (WGS84)
latitude  NOT BETWEEN -23.1 AND -22.7
OR longitude NOT BETWEEN -43.8 AND -43.1
```

**R-04 DESVIO_TEMPORAL_GRAVE**
```sql
ABS(EXTRACT(EPOCH FROM (datahoraservidor - datahora))) > 3600
```

**R-05 FORA_JANELA_OPERACIONAL**
```sql
EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
    NOT BETWEEN 8 AND 21
-- Exempt: vehicles flagged by R-06 as SERVICO_NOTURNO
```

**R-06 SERVICO_NOTURNO** (vehicle-level, not record-level)
```sql
-- Vehicles where > 30% of pings fall outside 08:00–22:00
WITH pings AS (
  SELECT ordem,
         COUNT(*) AS total,
         COUNT(*) FILTER (
           WHERE EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
                 NOT BETWEEN 8 AND 21
         ) AS off_window
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  GROUP BY ordem
)
SELECT ordem FROM pings WHERE off_window::float / total > 0.30
```

**R-07 MUDANCA_LINHA**
```sql
-- Records where the vehicle changes line more than 3 times within a 2-hour window
WITH changes AS (
  SELECT id, ordem, linha, datahoraservidor,
         LAG(linha) OVER w AS prev_linha,
         datahoraservidor - INTERVAL '2 hours' AS window_start
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
),
change_counts AS (
  SELECT c1.id, COUNT(*) AS n_changes
  FROM changes c1
  JOIN changes c2
    ON c1.ordem = c2.ordem
   AND c2.datahoraservidor BETWEEN c1.window_start AND c1.datahoraservidor
   AND c2.prev_linha IS DISTINCT FROM c2.linha
  GROUP BY c1.id
)
SELECT id FROM change_counts WHERE n_changes > 3
```

**R-08 VEL_INVALIDA**
```sql
velocidade > 120
```

**R-09 VEL_IMPLICITA_IMPOSSIVEL**
```sql
-- Records where implied velocity to next ping exceeds 40 m/s (144 km/h)
WITH seq AS (
  SELECT id,
         ST_Distance(
           geom::geography,
           LEAD(geom) OVER w ::geography
         ) AS dist_m,
         EXTRACT(EPOCH FROM (
           LEAD(datahoraservidor) OVER w - datahoraservidor
         )) AS dt_s
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT id FROM seq
WHERE dt_s > 0 AND (dist_m / dt_s) > 40
```

**R-10 DISCREPANCIA_VEL**
```sql
-- Records where |reported velocity - implied velocity| > 30 km/h
WITH seq AS (
  SELECT id, velocidade,
         ST_Distance(
           geom::geography,
           LEAD(geom) OVER w ::geography
         ) / NULLIF(EXTRACT(EPOCH FROM (
           LEAD(datahoraservidor) OVER w - datahoraservidor
         )), 0) * 3.6 AS vel_implicita_kmh
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT id FROM seq
WHERE ABS(velocidade - vel_implicita_kmh) > 30
```

**R-11 SALTO_GEOGRAFICO**
```sql
-- Destination record of pairs where distance > 5000m AND interval < 60s
WITH seq AS (
  SELECT id,
         LAG(id)   OVER w AS prev_id,
         ST_Distance(
           LAG(geom) OVER w ::geography,
           geom::geography
         ) AS dist_m,
         EXTRACT(EPOCH FROM (
           datahoraservidor - LAG(datahoraservidor) OVER w
         )) AS dt_s
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT id FROM seq
WHERE dist_m > 5000 AND dt_s > 0 AND dt_s < 60
-- Drop destination record (current row); prev_id is retained
```

**R-12 TUNEL**
```sql
-- Records flagged by tunnel heuristic:
-- consecutive pings that disappear for 30–120s then reappear
-- with implied underground trajectory (no GPS signal gap + speed plausible)
WITH seq AS (
  SELECT id,
         EXTRACT(EPOCH FROM (
           datahoraservidor - LAG(datahoraservidor) OVER w
         )) AS gap_s,
         ST_Distance(
           LAG(geom) OVER w ::geography,
           geom::geography
         ) AS dist_m
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT id FROM seq
WHERE gap_s BETWEEN 30 AND 120
  AND (dist_m / NULLIF(gap_s, 0)) <= 40  -- speed plausible, not a jump
```

### Phase B — SQL Verification Scripts

Write `sql/verify/00_constants.sql` and one script per rule (R-01 through R-12). Each script:
1. Sets threshold via `\set` or uses the constants file
2. Runs the identification criterion against `gps.bus_tracking`
3. Returns a `COUNT(*)` with a label for easy comparison against the expected EDA value

### Phase C — Update `docs/database.md`

Add a reference section pointing to `docs/cleaning_rules_catalog.md` so users reading the database
docs discover the catalog.

---

## Complexity Tracking

No constitution violations. No complexity justification required.
