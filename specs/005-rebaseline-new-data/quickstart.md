# Quickstart: Validating the Re-baseline

**Feature**: 005-rebaseline-new-data | **Phase 1 Output**

See [contracts/rebaseline-contracts.md](contracts/rebaseline-contracts.md) and
[data-model.md](data-model.md) for details.

---

## Prerequisite gate (FR-007 / SC-006)

Measure only after the re-ingestion finished and the secondary indexes were recreated.

```bash
export DATABASE_URL="postgresql://gps_user:<senha>@localhost:5432/gps_bus_rio"

# load finished — total stable around 174.5M
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM gps.bus_tracking;"

# secondary indexes recreated (PK + 8 secondary)
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM pg_indexes WHERE tablename='bus_tracking';"

# per-label distribution sanity
psql "$DATABASE_URL" -c "SELECT tipo_arquivo, COUNT(*) FROM gps.bus_tracking GROUP BY 1 ORDER BY 1;"
```

---

## Step 1 — Centralized filter (US2 / SC-001 / SC-002)

```bash
# the constant exists
grep -n "DATASET_TEMPORAL" sql/verify/00_constants.sql

# no verify script references retired labels
grep -RnE "'(full|training|sem_resposta)'" sql/verify/ && echo "FAIL: retired label found" || echo "OK: none"

# temporal scripts reference the constant
grep -lE "IN \(:DATASET_TEMPORAL\)" sql/verify/r*.sql | wc -l   # expected: 9
```

Change the single value and confirm propagation:

```bash
# temporarily flip the constant, confirm all temporal scripts pick it up, then revert
grep -c ":DATASET_TEMPORAL" sql/verify/r*.sql
```

---

## Step 2 — Guard test (DB-free)

```bash
uv run pytest tests/unit/test_no_retired_labels.py -q
```

**Pass**: no retired labels anywhere under `sql/verify/`; all 9 temporal scripts use the constant.

---

## Step 3 — Re-run the EDA (US3 / SC-004)

Re-point `DATASET_TYPE` to the `treino` corpus and execute the notebook end-to-end against the new
DB; confirm it emits a refreshed count for each noise category 4.1–4.12.

---

## Step 4 — Re-run the verify scripts (US1 / SC-003)

```bash
# light/universal rules
for f in r01 r02 r03 r08; do psql "$DATABASE_URL" -f sql/verify/${f}_*.sql; done

# heavy window-function rules in the background (R-09–R-13 over ~174.5M)
for f in r09 r10 r11 r12 r13; do
  echo "=== $f ==="; psql "$DATABASE_URL" -f sql/verify/${f}_*.sql
done
```

**Pass**: each script runs without retired labels and returns a count from the new `treino` corpus.

---

## Step 5 — Refresh the catalog (US1 / SC-003 / SC-005)

Update each rule's Evidence (count + % + dataset reference) in `docs/cleaning_rules_catalog.md` to
the values from Steps 3–4. Confirm:

```bash
# criterion/classification/priority unchanged — only Evidence lines differ
git diff docs/cleaning_rules_catalog.md | grep -E '^\+' | grep -vE 'Evidence|Total records|^\+\+\+'
# expected: no functional (criterion/classification) lines changed
```

---

## Step 6 — Flip the stale notes (FR-010) and (optional) audit (US4)

```bash
grep -n "Desatualizado\|stale" docs/data-cleaning-workflow.md   # update to "re-baselined"
```

---

## Done when

- SC-001/SC-002: no retired labels; centralized constant propagates (Steps 1–2 green).
- SC-003/SC-005: catalog Evidence matches verify + EDA within tolerance (Steps 4–5).
- SC-004: EDA re-run emits all 12 category counts (Step 3).
- SC-006: all measured on the fully-loaded, fully-indexed DB (gate).
