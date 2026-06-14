# Data Cleaning Rules Catalog

**Feature**: 003-data-cleaning-rules | **Re-baseline**: 005-rebaseline-new-data | **Dataset**: `gps.bus_tracking`
**Total records (full table)**: 174,509,911 — `teste` 17,042,297 · `testes sem resposta` 17,939,519 · `treino` 139,528,095
**Evidence corpus**: `treino` (139,528,095 records; leakage-safe — FR-005). Universal rules (R-01, R-02, R-03, R-08) are measured over the full table; all temporal rules over `treino`.
**Source**: `eda_data_quality.ipynb` Seções 4.1–4.12 (R-01–R-12) + `docs/data-audit.md` Seção 6.2 (R-13, amendment)

> **Re-baseline (spec 005, 2026-06-12)**: counts/percentages below were re-measured on the re-ingested
> dataset (`treino` corpus). Rule logic, criteria, classification, priority, and interactions are
> **unchanged** (FR-004) — only Evidence figures moved. Two figures shifted enough to flag:
> **R-03 FORA_BBOX** went 0 → 46,123 (the ingestion bbox differs slightly from the R-03 catalog bbox)
> and **R-12 TUNEL** went 4.9% → 69.9% (the new dataset samples positions far more sparsely, so the
> 30–120 s gap criterion now matches most consecutive pairs). Both are recorded as-is; recalibrating
> the gap-based thresholds (R-09/R-11/R-12) is out of scope here and belongs to a future rule spec.

This catalog is the authoritative source of data quality rules for constructing `gps_clean` (spec 004).
Rules R-01–R-12 are derived exclusively from EDA evidence (one per noise category, Seções 4.1–4.12).
Rule **R-13 (GARAGEM)** is a post-EDA amendment: it is sourced from `docs/data-audit.md` Seção 6.2
and quantified by a direct DB query (2026-06-11), because the garage-detection heuristic was not
formalized as an EDA noise category. No rule was created speculatively — R-13 carries its own
quantified evidence reference.

---

## Constants Reference

All numeric thresholds are sourced from the notebook Seção 0 constants and defined in
`sql/verify/00_constants.sql`.

| Constant | Value | Used By |
|----------|-------|---------|
| `VEL_INVALIDA_KMH` | 120 | R-08 |
| `VEL_IMPLICITA_MS` | 40 | R-09 |
| `SALTO_DIST_M` | 5000 | R-11 |
| `SALTO_INTERVALO_S` | 60 | R-11 |
| `DESVIO_TEMPORAL_GRAVE_S` | 3600 | R-04 |
| `DISCREPANCIA_VEL_KMH` | 30 | R-10 |
| `MUDANCA_LINHA_MAX` | 3 | R-07 |
| `MUDANCA_LINHA_JANELA_H` | 2 | R-07 |
| `HORA_INICIO_OP` | 8 | R-05, R-06, R-13 |
| `HORA_FIM_OP` | 22 | R-05, R-06, R-13 |
| `SERVICO_NOTURNO_PCTG` | 0.30 | R-06 |
| `GARAGEM_RAIO_M` | 200 | R-13 |
| `GARAGEM_DURACAO_MIN` | 30 | R-13 |
| `GARAGEM_FRAC_OFF` | 0.5 | R-13 |

> **Note**: `GARAGEM_*` constants are not from the EDA notebook Seção 0. They are sourced from the
> garage analysis in `docs/data-audit.md` Seção 6.2 and apply only to the R-13 amendment.

---

## Rules

---

### R-01 — COORD_NULA

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.1 |
| **Priority** | 1 (weight: 10) |
| **Classification** | Remover |
| **Dataset Scope** | universal |
| **Evidence** | 0 records (0.000% of full table) — Seção 4.1, re-medido spec 005 |
| **Verification** | `sql/verify/r01_coord_nula.sql` |

**Description**: Records where latitude or longitude is NULL. These records have no geographic
position and cannot contribute to any spatial analysis.

**Identification Criterion**:
```sql
latitude IS NULL OR longitude IS NULL
```

**Recommended Action**: Drop the record entirely.

**Interaction Notes**: None.

**Note**: EDA count = 0 — filtered at ingestion pipeline. Rule retained for auditability and future
re-validation after any ingestion pipeline change.

---

### R-02 — LAT_ZERO

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.2 |
| **Priority** | 2 (weight: 10) |
| **Classification** | Remover |
| **Dataset Scope** | universal |
| **Evidence** | 0 records (0.000% of full table) — Seção 4.2, re-medido spec 005 |
| **Verification** | `sql/verify/r02_lat_zero.sql` |

**Description**: Records where latitude or longitude is exactly zero. Zero coordinates are a
well-known GPS sentinel value indicating a failed acquisition, not a valid position in the
Rio de Janeiro area.

**Identification Criterion**:
```sql
latitude = 0 OR longitude = 0
```

**Recommended Action**: Drop the record entirely.

**Interaction Notes**: None.

**Note**: EDA count = 0 — filtered at ingestion pipeline. Rule retained for auditability and future
re-validation after any ingestion pipeline change.

---

### R-03 — FORA_BBOX

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.3 |
| **Priority** | 3 (weight: 8) |
| **Classification** | Remover |
| **Dataset Scope** | universal |
| **Evidence** | 46,123 records (0.026% of full table) — Seção 4.3, re-medido spec 005 ⚠️ |
| **Verification** | `sql/verify/r03_fora_bbox.sql` |

**Description**: Records whose coordinates fall outside the Rio de Janeiro metropolitan bounding box
(WGS84: latitude −23.1 to −22.7, longitude −43.8 to −43.1). These records do not represent
buses operating within the Rio network.

**Identification Criterion**:
```sql
-- Rio de Janeiro metropolitan bbox (WGS84)
latitude  NOT BETWEEN -23.1 AND -22.7
OR longitude NOT BETWEEN -43.8 AND -43.1
```

**Recommended Action**: Drop the record entirely.

**Interaction Notes**: None.

**Note**: ⚠️ **Re-baseline (spec 005)**: count moved from 0 to **46,123** (0.026% of the full table).
The ingestion pipeline still filters out-of-bbox records, but its bbox is marginally tighter/looser than
the R-03 catalog bbox (lat −23.1…−22.7, lon −43.8…−43.1), so a small residue now matches this rule.
The criterion is unchanged (FR-004); reconciling the two bboxes is a future ingestion/rule task.
Rule retained for auditability and future re-validation after any ingestion pipeline change.

---

### R-04 — DESVIO_TEMPORAL_GRAVE

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.4 |
| **Priority** | 6 (weight: 6) |
| **Classification** | Remover |
| **Dataset Scope** | test-only |
| **Evidence** | 1,805,416 records (1.294% of treino) — Seção 4.4, re-medido spec 005 |
| **Verification** | `sql/verify/r04_desvio_temporal_grave.sql` |

**Description**: Records where the absolute difference between the vehicle's on-board clock
(`datahora`) and the server receipt timestamp (`datahoraservidor`) exceeds 3600 seconds (1 hour).
This gap indicates a severe clock synchronisation failure — the record cannot be reliably placed in
time and is unsafe for trajectory reconstruction.

**Identification Criterion**:
```sql
ABS(EXTRACT(EPOCH FROM (datahoraservidor - datahora))) > 3600
```

**Recommended Action**: Drop the record entirely.

**Interaction Notes**: None.

---

### R-05 — FORA_JANELA_OPERACIONAL

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.5 |
| **Priority** | 9 (weight: 4) |
| **Classification** | Manter com ressalva |
| **Dataset Scope** | test-only |
| **Evidence** | 40,063,293 records (28.714% of treino) — Seção 4.5, re-medido spec 005 |
| **Verification** | `sql/verify/r05_fora_janela_operacional.sql` |

**Description**: Records transmitted outside the standard operating window (08:00–22:00 BRT).
The majority of the Rio bus network does not operate at night; pings outside this window typically
represent GPS units left powered-on in depots or off-route movement. These records are retained
with a flag rather than deleted because night-service vehicles (R-06) legitimately generate
off-window pings.

**Identification Criterion**:
```sql
EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
    NOT BETWEEN 8 AND 21
-- Vehicles flagged by R-06 as SERVICO_NOTURNO are exempt from this rule
```

**Recommended Action**: Flag the record with `is_fora_janela = true`; exclude from daytime
trajectory models. Do not remove — see R-06 exemption below.

**Interaction Notes**: Vehicles classified as SERVICO_NOTURNO by R-06 are **exempt** from this
rule. Apply R-06 first; skip R-05 for all records belonging to a noturno vehicle.
See also: R-06.

---

### R-06 — SERVICO_NOTURNO

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.6 |
| **Priority** | 10 (weight: 4) |
| **Classification** | Manter com ressalva |
| **Dataset Scope** | test-only |
| **Evidence** | 1,728 vehicles (41.418% of 4,172-vehicle treino fleet) — Seção 4.6, re-medido spec 005 |
| **Verification** | `sql/verify/r06_servico_noturno.sql` |

**Description**: Vehicles (identified by `ordem`) where more than 30% of their pings fall outside
the standard operating window (08:00–22:00 BRT). These are legitimate night-service buses whose
operational pattern is structurally off-window. The flag is vehicle-level, not record-level.

**Identification Criterion** (vehicle-level):
```sql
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

**Recommended Action**: Flag the vehicle as `is_noturno = true`. All records for a noturno vehicle
are exempt from R-05 removal.

**Interaction Notes**: R-06 exempts the vehicle from R-05. Evaluate R-06 first; skip R-05 for
all records of a vehicle classified as noturno. See also: R-05.

---

### R-07 — MUDANCA_LINHA

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.7 |
| **Priority** | 8 (weight: 5) |
| **Classification** | Remover |
| **Dataset Scope** | test-only |
| **Evidence** | count pending direct DB query (self-join too costly over 139.5M; deferred) — Seção 4.7 |
| **Verification** | `sql/verify/r07_mudanca_linha.sql` |

**Description**: Records belonging to vehicles that change their assigned line (`linha`) more than
3 times within any 2-hour rolling window. Rapid multi-line changes indicate GPS unit reassignment
events or data entry errors — not genuine route changes. The affected records are unreliable for
line-level trajectory analysis.

**Identification Criterion**:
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

**Recommended Action**: Drop the record entirely.

**Interaction Notes**: None.

**Note**: EDA count pending — direct DB query required. The `COUNT(DISTINCT) OVER` window function
is not supported in PostgreSQL; criterion is fully defined via notebook constants
`MUDANCA_LINHA_MAX=3` and `MUDANCA_LINHA_JANELA_H=2`.

---

### R-08 — VEL_INVALIDA

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.8 |
| **Priority** | 7 (weight: 6) |
| **Classification** | Remover |
| **Dataset Scope** | universal |
| **Evidence** | 137 records (~0.000% of full table) — Seção 4.8, re-medido spec 005 |
| **Verification** | `sql/verify/r08_vel_invalida.sql` |

**Description**: Records where the reported velocity field (`velocidade`) exceeds 120 km/h.
No Rio de Janeiro city bus operates above this speed; values above the threshold indicate
sensor malfunctions or data corruption.

**Identification Criterion**:
```sql
velocidade > 120
```

**Recommended Action**: Drop the record entirely.

**Interaction Notes**: None.

---

### R-09 — VEL_IMPLICITA_IMPOSSIVEL

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.9 |
| **Priority** | 4 (weight: 7) |
| **Classification** | Remover |
| **Dataset Scope** | test-only |
| **Evidence** | 3,582,270 records (2.567% of treino) — Seção 4.9, re-medido spec 005 |
| **Verification** | `sql/verify/r09_vel_implicita_impossivel.sql` |

**Description**: Records where the implied velocity to the next ping — calculated from the
GPS-derived displacement divided by the elapsed time — exceeds 40 m/s (144 km/h). This is
physically impossible for a city bus and indicates a position teleportation artefact. The
current record (origin of the jump) is flagged.

**Identification Criterion**:
```sql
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

**Recommended Action**: Drop the record (origin of the impossible-speed pair).

**Interaction Notes**: Can co-occur with R-11 (SALTO_GEOGRAFICO) on the same consecutive pair.
R-09 wins (higher weight = 7 vs 7, lower R-ID tie-break). Both rules produce the same action
(drop origin record). See also: R-11.

---

### R-10 — DISCREPANCIA_VEL

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.10 |
| **Priority** | 11 (weight: 3) |
| **Classification** | Manter com ressalva |
| **Dataset Scope** | test-only |
| **Evidence** | 8,144,819 records (5.837% of treino) — Seção 4.10, re-medido spec 005 |
| **Verification** | `sql/verify/r10_discrepancia_vel.sql` |

**Description**: Records where the absolute difference between the reported velocity
(`velocidade`, in km/h) and the implied velocity derived from consecutive GPS pings exceeds
30 km/h. This discrepancy may reflect odometer drift, GPS lag, or interpolation artefacts.
Records are retained because the position itself may be valid; only the velocity field is suspect.

**Identification Criterion**:
```sql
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

**Recommended Action**: Flag the record with `is_discrepancia_vel = true`; exclude
`velocidade` from velocity-dependent analyses. Retain the position.

**Interaction Notes**: None.

---

### R-11 — SALTO_GEOGRAFICO

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.11 |
| **Priority** | 5 (weight: 7) |
| **Classification** | Remover |
| **Dataset Scope** | test-only |
| **Evidence** | 44,582 records (0.032% of treino) — Seção 4.11, re-medido spec 005 |
| **Verification** | `sql/verify/r11_salto_geografico.sql` |

**Description**: Records that are the destination of a geographic jump pair: consecutive pings
from the same vehicle where the distance exceeds 5000 m and the elapsed time is less than 60
seconds. Such displacement rates are physically impossible for a city bus and indicate GPS
signal loss followed by re-acquisition at a distant location. The destination record (current
row) is the anomalous one.

**Identification Criterion**:
```sql
-- Destination record of pairs where distance > 5000m AND interval < 60s
WITH seq AS (
  SELECT id,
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
```

**Recommended Action**: Drop the destination record of the jump pair.

**Interaction Notes**: Can co-occur with R-09 (VEL_IMPLICITA_IMPOSSIVEL) — R-09 wins on same pair.
R-11 is overridden by R-12 (TUNEL): if the jump occurs within a known tunnel corridor with a
plausible underground speed, reclassify the record as Manter com ressalva instead of Remover.
See also: R-09, R-12.

---

### R-12 — TUNEL

| Field | Value |
|-------|-------|
| **EDA Section** | Seção 4.12 |
| **Priority** | 12 (weight: 2) |
| **Classification** | Manter com ressalva |
| **Dataset Scope** | test-only |
| **Evidence** | 97,510,441 records (69.886% of treino) — Seção 4.12, re-medido spec 005 ⚠️ |
| **Verification** | `sql/verify/r12_tunel.sql` |

**Description**: Records that follow a GPS signal gap of 30–120 seconds with a plausible implied
speed (≤ 40 m/s). This pattern is characteristic of buses emerging from tunnels — the GPS unit
loses signal underground and re-acquires at the exit. The re-acquisition ping is valid but
represents the tunnel exit position, not a continuous trajectory point.

**Identification Criterion**:
```sql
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

**Recommended Action**: Flag the record with `is_tunel = true`; retain but exclude from
continuous trajectory interpolation. The gap represents an underground segment, not a data error.

**Interaction Notes**: R-12 overrides R-11 (SALTO_GEOGRAFICO) for tunnel corridors — when a
spatial jump co-occurs with this tunnel pattern, reclassify the record from Remover to
Manter com ressalva. See also: R-11.

**Note**: ⚠️ **Re-baseline (spec 005)**: count moved from 2,564,817 (4.9%) to **97,510,441 (69.886% of
treino)**. The criterion (30–120 s gap with plausible implied speed) is unchanged (FR-004). The jump
reflects the new dataset's **sparser temporal sampling**: most consecutive pings are now 30–120 s
apart, so the gap window that once isolated tunnel exits now matches the bulk of normal pings. At this
prevalence the rule no longer discriminates tunnels — the gap thresholds (shared with R-09/R-11) need
recalibration for the new sampling cadence, which is a future rule spec, out of scope here.

---

### R-13 — GARAGEM

| Field | Value |
|-------|-------|
| **EDA Section** | — (amendment: `docs/data-audit.md` Seção 6.2) |
| **Priority** | 9 (weight: 5 — assigned by amendment; see note) |
| **Classification** | Remover |
| **Dataset Scope** | test-only |
| **Evidence** | 10,727,632 records (7.689% of treino) — direct DB query, re-medido spec 005 (2026-06-12) |
| **Verification** | `sql/verify/r13_garagem.sql` |

**Description**: Records belonging to a **prolonged stationary session** that occurs predominantly
outside the operational window — the signature of a bus parked in a garage or depot with the GPS
unit still powered on. A *stationary step* is a ping within 200 m (`GARAGEM_RAIO_M`) of the same
vehicle's previous ping; consecutive stationary steps form a session. Sessions lasting more than
30 minutes (`GARAGEM_DURACAO_MIN`) whose pings are majority off-window (`frac_off > 0.5`,
`GARAGEM_FRAC_OFF`) are classified as garage. These records describe a vehicle that is not in
revenue service and must not appear in `gps_clean`.

The "majority off-window" condition is what separates garage dwells (night/early-morning, when
the network is idle) from legitimate **daytime terminal stops** (in-window, operational), which
are retained. See `docs/data-audit.md` Seção 6.2 for the underlying analysis.

**Identification Criterion**:
```sql
-- Records in a >30-min stationary session (<200 m steps) that is majority off-window
WITH posicoes AS (
  SELECT id, ordem, datahoraservidor AS ts,
         CASE WHEN ST_Distance(geom::geography, LAG(geom) OVER w ::geography) < 200
              THEN 1 ELSE 0 END AS parado,
         (EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
            NOT BETWEEN 8 AND 21) AS off_window
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
    AND datahoraservidor IS NOT NULL AND geom IS NOT NULL
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
),
grupos AS (
  SELECT id, ordem, ts, off_window,
         SUM(CASE WHEN parado = 0 THEN 1 ELSE 0 END) OVER (PARTITION BY ordem ORDER BY ts) AS grp
  FROM posicoes
),
sessoes AS (
  SELECT ordem, grp,
         MAX(ts) - MIN(ts) AS duracao,
         AVG(CASE WHEN off_window THEN 1 ELSE 0 END) AS frac_off
  FROM grupos GROUP BY ordem, grp
)
SELECT g.id
FROM grupos g
JOIN sessoes s ON g.ordem = s.ordem AND g.grp = s.grp
WHERE s.duracao > INTERVAL '30 minutes' AND s.frac_off > 0.5
```

**Recommended Action**: Drop every record in the qualifying session.

**Interaction Notes**: R-13 **overrides R-05** (FORA_JANELA_OPERACIONAL): a garage ping is
off-window and would otherwise be merely flagged by R-05; R-13's Remover action takes precedence
(Remover beats Manter com ressalva). R-13 does **not** exempt R-06 noturno vehicles — the
stationary criterion (>30 min within 200 m) is what identifies a garage, and a bus genuinely in
night service is moving, so it does not match. See also: R-05, R-06.

**Note**: This rule is a **catalog amendment** — it is not one of the 12 EDA noise categories
(Seções 4.1–4.12) that scoped spec 003 (FR-001). Its evidence comes from `docs/data-audit.md`
Seção 6.2 plus a direct DB query against `gps.bus_tracking` (174,509,911 rows total; 139,528,095
`treino` rows) executed 2026-06-12 (re-baseline spec 005). The priority weight 5 is assigned by this amendment, not derived
from the notebook `NOISE_WEIGHTS` (which has no garage entry).

---

## Rule Interactions

#### Interaction A — R-06 exempts vehicles from R-05

Vehicles identified by R-06 (SERVICO_NOTURNO) operate legitimately outside 08:00–22:00.
These vehicles must be exempt from R-05 (FORA_JANELA_OPERACIONAL) removal.

**Application order**: Evaluate R-06 first on the full vehicle population. Build a set of
noturno `ordem` values. When applying R-05, filter out records belonging to noturno vehicles.

#### Interaction B — R-09 and R-11 co-occurrence

Both R-09 (VEL_IMPLICITA_IMPOSSIVEL) and R-11 (SALTO_GEOGRAFICO) can flag the same consecutive
ping pair. Both rules recommend dropping the destination record.

**Resolution**: R-09 wins (equal weight = 7, lower R-ID tie-break). The action is identical, so
the outcome is the same regardless of which rule is credited.

#### Interaction C — R-11 overridden by R-12 for tunnel corridors

A geographic jump (R-11) that also satisfies the tunnel gap heuristic (R-12) should be
reclassified: the record is Manter com ressalva, not Remover.

**Resolution**: R-12 acts as a reclassification override. Evaluate R-12 after R-11; if both
match, apply R-12's Manter com ressalva action.

#### Interaction D — R-13 overrides R-05 for garage dwells

A garage ping is, by construction, off-window, so it also matches R-05 (FORA_JANELA_OPERACIONAL).
R-05 only flags ("Manter com ressalva"); R-13 removes. Since the user requirement is that garage
records must not exist in `gps_clean`, R-13's Remover action takes precedence.

**Resolution**: Evaluate R-13 before R-05. Any record in a qualifying garage session is dropped;
the remaining off-window records (terminal dwells, sparse night movement) fall through to R-05's
flag. R-13 does **not** consult the R-06 noturno exemption — the >30-min stationary criterion
already excludes vehicles that are actually moving in night service.

---

## Priority Table

Rules ordered by conflict resolution priority (NOISE_WEIGHT descending; lower R-ID wins ties).

| Priority | Rule | Category | Weight | Classification | Scope |
|----------|------|----------|--------|----------------|-------|
| 1 | R-01 | COORD_NULA | 10 | Remover | universal |
| 2 | R-02 | LAT_ZERO | 10 | Remover | universal |
| 3 | R-03 | FORA_BBOX | 8 | Remover | universal |
| 4 | R-09 | VEL_IMPLICITA_IMPOSSIVEL | 7 | Remover | test-only |
| 5 | R-11 | SALTO_GEOGRAFICO | 7 | Remover | test-only |
| 6 | R-04 | DESVIO_TEMPORAL_GRAVE | 6 | Remover | test-only |
| 7 | R-08 | VEL_INVALIDA | 6 | Remover | universal |
| 8 | R-07 | MUDANCA_LINHA | 5 | Remover | test-only |
| 9 | R-13 | GARAGEM | 5 | Remover | test-only |
| 10 | R-05 | FORA_JANELA_OPERACIONAL | 4 | Manter com ressalva | test-only |
| 11 | R-06 | SERVICO_NOTURNO | 4 | Manter com ressalva | test-only |
| 12 | R-10 | DISCREPANCIA_VEL | 3 | Manter com ressalva | test-only |
| 13 | R-12 | TUNEL | 2 | Manter com ressalva | test-only |

> R-13 (GARAGEM) is a catalog amendment, not one of the 12 EDA noise categories. It is sequenced
> at weight 5 (tie with R-07, broken by R-ID) so its Remover action overrides R-05's flag.
