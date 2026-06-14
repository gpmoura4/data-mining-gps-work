# Quickstart: Validating the Dataset Re-ingestion

**Feature**: 004-reingest-dataset | **Phase 1 Output**

This guide validates that the reload replaces the old dataset and that `tipo_arquivo` carries the
exact source-subfolder labels. See [contracts/reingest-contracts.md](contracts/reingest-contracts.md)
for the full contract and [data-model.md](data-model.md) for field details.

---

## Prerequisites

```bash
# DB stack running
docker compose up -d postgres

# New dataset in place: three top-level subfolders under the dataset dir
export DATASET_DIR="$(pwd)/dataset"
ls "$DATASET_DIR"
# Expected: 'teste'  'testes sem resposta'  'treino'   (each with day-subfolders of *.json)

export DATABASE_URL="postgresql://gps_user:<senha>@localhost:5432/gps_bus_rio"
```

---

## Step 1 — Discard old data + swap the constraint (migration)

```bash
psql "$DATABASE_URL" -f migrations/0001_relabel_tipo_arquivo.sql
```

Validate the tables are empty and the constraint is the new domain:

```bash
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM gps.bus_tracking;"                 # 0
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM gps.pipeline_processed_files;"     # 0
psql "$DATABASE_URL" -c "\d+ gps.bus_tracking" | grep chk_tipo
# chk_tipo CHECK (tipo_arquivo IN ('teste','testes sem resposta','treino'))
```

> **Order matters**: the migration truncates *before* swapping the constraint. Legacy rows
> (`full`/`training`) would otherwise fail the new CHECK.

---

## Step 2 — Dry run (no DB writes)

```bash
python src/ingest.py --dry-run
# Confirm the summary shows files from all three subfolders and the expected valid-record counts.
```

---

## Step 3 — Reload

```bash
python src/ingest.py
# Watch the progress bar and final summary (files processed, records read/valid/invalid/inserted).
```

---

## Step 4 — Validate labels (the core acceptance check)

```bash
# SC-002: exactly the three labels, nothing else
psql "$DATABASE_URL" -c "SELECT DISTINCT tipo_arquivo FROM gps.bus_tracking ORDER BY 1;"
# teste / testes sem resposta / treino

# SC-002: zero legacy labels / nulls
psql "$DATABASE_URL" -c "
SELECT COUNT(*) FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full','training','sem_resposta') OR tipo_arquivo IS NULL;"
# 0

# SC-004: positive per-label counts
psql "$DATABASE_URL" -c "SELECT tipo_arquivo, COUNT(*) FROM gps.bus_tracking GROUP BY 1 ORDER BY 1;"
```

**SC-003 spot check** — a record's label matches its source folder:

```bash
psql "$DATABASE_URL" -c "
SELECT tipo_arquivo, arquivo_origem
FROM gps.bus_tracking
WHERE arquivo_origem LIKE 'treino/%' LIMIT 5;"
# every row's tipo_arquivo = 'treino'
```

---

## Step 5 — Automated tests

```bash
# Unit (no DB): folder → label derivation
pytest tests/unit/test_tipo_arquivo_derivation.py -q

# Integration (live PostGIS): staging → bus_tracking with new labels
pytest tests/integration/test_reingest_labels.py -q
```

**Pass condition**: all tests green; distinct `tipo_arquivo` equals the three labels; no legacy
labels remain; per-label counts are positive and the total exceeds the previous load.

---

## Repeatability

Re-running Steps 1 + 3 converges to the same clean state (truncate-then-load). No duplicate rows, no
surviving rows from the discarded dataset.

---

## Downstream reminder (out of scope here)

After this reload, the spec 003 catalog and `sql/verify/r*.sql` scripts (which filter
`tipo_arquivo IN ('full','sem_resposta')` and cite old counts) are **stale**. Reconcile them
separately — re-run the EDA and update the filters/evidence to the new labels.
