# Quickstart: Validating the Cleaning Rules Catalog

**Feature**: 003-data-cleaning-rules | **Phase 1 Output**

This guide documents how to validate that the catalog (`docs/cleaning_rules_catalog.md`) is correct —
i.e., that each rule's SQL criterion reproduces the EDA count when run against `gps.bus_tracking`.

---

## Prerequisites

```bash
# Database stack must be running
docker compose up -d

# Verify connectivity
psql $DATABASE_URL -c "SELECT COUNT(*) FROM gps.bus_tracking;"
# Expected: 51,976,464 (or the total for the loaded dataset)
```

---

## Validation Scenarios

### Scenario 1: Rules with count = 0 (R-01, R-02, R-03)

These rules should return 0 rows, confirming the ingestion pipeline pre-filters them.

```bash
psql $DATABASE_URL -f sql/verify/r01_coord_nula.sql
# Expected: 0

psql $DATABASE_URL -f sql/verify/r02_lat_zero.sql
# Expected: 0

psql $DATABASE_URL -f sql/verify/r03_fora_bbox.sql
# Expected: 0
```

**Pass condition**: Each query returns 0 rows.

---

### Scenario 2: Temporal rules (R-04, R-05)

These rules apply only to test records (`tipo_arquivo IN ('full', 'sem_resposta')`).

```bash
psql $DATABASE_URL -f sql/verify/r04_desvio_temporal_grave.sql
# Expected: ~100,114 rows (±1% = 99,113 – 101,115)

psql $DATABASE_URL -f sql/verify/r05_fora_janela_operacional.sql
# Expected: ~12,899,857 rows (±1% = 12,770,858 – 13,028,856)
```

**Pass condition**: Count within ±1% of EDA figure.

---

### Scenario 3: Vehicle-level flag (R-06 SERVICO_NOTURNO)

R-06 returns **vehicle IDs** (ordens), not record counts.

```bash
psql $DATABASE_URL -f sql/verify/r06_servico_noturno.sql
# Expected: ~448 distinct vehicle IDs (ordens)
```

**Pass condition**: Returned vehicle count within ±5% of 448.

---

### Scenario 4: Window-function rules (R-09, R-10, R-11, R-12)

These queries use `LAG()` / `LEAD()` window functions partitioned by `ordem`. Allow up to 10
minutes for completion on the full dataset.

```bash
psql $DATABASE_URL -f sql/verify/r09_vel_implicita_impossivel.sql
# Expected: ~1,250,619 rows (±1%)

psql $DATABASE_URL -f sql/verify/r10_discrepancia_vel.sql
# Expected: ~2,872,444 rows (±1%)

psql $DATABASE_URL -f sql/verify/r11_salto_geografico.sql
# Expected: ~42,276 rows (±1%)

psql $DATABASE_URL -f sql/verify/r12_tunel.sql
# Expected: ~2,564,817 rows (±1%)
```

**Pass condition**: Each count within ±1% of the confirmed EDA figure.

---

### Scenario 5: Catalog completeness check

```bash
# Count rules in catalog (12 EDA categories R-01–R-12 + 1 amendment R-13)
grep -c "^### R-" docs/cleaning_rules_catalog.md
# Expected: 13

# Confirm no empty fields (no "TODO" or "PENDING" in mandatory fields)
grep -n "TODO\|PENDING\|NEEDS CLARIFICATION" docs/cleaning_rules_catalog.md
# Expected: 0 matches (or only the R-07 count annotation)
```

**Pass condition**: 13 rules (12 EDA + R-13 amendment), no unfilled mandatory fields.

---

### Scenario 7: Garage amendment (R-13 GARAGEM)

R-13 is a post-EDA amendment (source: `docs/data-audit.md` Seção 6.2). It removes pings from a
prolonged stationary session (> 30 min within 200 m) that is majority off-window — buses parked in
a garage/depot with the GPS still on. Uses `LAG()` over `ST_Distance` partitioned by `ordem`;
allow ~3.5 minutes on the full dataset.

```bash
psql $DATABASE_URL -f sql/verify/r13_garagem.sql
# Expected: ~2,303,296 rows (±1%: 2,280,263–2,326,329)
```

**Pass condition**: Count within ±1% of 2,303,296 (window-function tie nondeterminism tolerated,
as with R-09–R-12). R-13's Remover action takes precedence over R-05's flag for the same records.

---

### Scenario 6: Rule interaction — R-06 exempts from R-05

Verify that a known noturno vehicle (e.g., B31122, identified in EDA as 100% off-window) has
records that would be caught by R-05 but should be exempt.

```sql
-- Replace 'B31122' with an actual noturno vehicle from R-06 output
SELECT COUNT(*) FROM gps.bus_tracking
WHERE ordem = 'B31122'
  AND tipo_arquivo IN ('full', 'sem_resposta')
  AND EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
      NOT BETWEEN 8 AND 21;
-- Expected: > 0 rows (confirms the vehicle HAS off-window pings)
-- These rows are EXEMPT from removal by R-05 because R-06 classifies B31122 as noturno
```

**Pass condition**: Count > 0 (confirming exemption is non-trivial).

---

## Full Validation Run

```bash
# Run all verification scripts in order
for f in sql/verify/r*.sql; do
  echo "=== $f ==="
  psql $DATABASE_URL -f "$f"
done
```

All queries must complete within 10 minutes each. Any query exceeding this threshold or returning
a count outside the ±1% tolerance is a catalog defect requiring investigation.
