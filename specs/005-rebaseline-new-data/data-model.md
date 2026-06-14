# Data Model: Re-baseline Evidence & Filters

**Feature**: 005-rebaseline-new-data | **Phase 1 Output**

No database schema changes. The "model" here is the set of analysis artifacts and the one shared
parameter that drives them. Nothing in `gps.bus_tracking` is altered (read-only feature).

---

## Entity: Corpus Filter (shared constant)

The single authoritative definition of which `tipo_arquivo` records the rules are measured on.

| Attribute | Value |
|-----------|-------|
| Location | `sql/verify/00_constants.sql` (loaded by every script via `\i`) |
| Name | `DATASET_TEMPORAL` (psql `\set` variable) |
| Value | `'treino'` (the leakage-safe training corpus) |
| Consumed by | the 9 temporal/sequential verify scripts via `tipo_arquivo IN (:DATASET_TEMPORAL)` |
| Notebook analogue | `DATASET_TYPE` switch in `eda_data_quality.ipynb`, re-pointed to the same corpus |

**Change-propagation rule**: editing this one value MUST change the corpus for all temporal scripts
(SC-002). Universal scripts (r01–r03, r08) have no corpus filter and are unaffected.

---

## Entity: Cleaning Rule Evidence (mutable surface of a rule)

Per rule in `docs/cleaning_rules_catalog.md`, only the Evidence line changes.

| Field | Mutable? | Notes |
|-------|----------|-------|
| Rule ID / Name | no | frozen |
| Criterion (SQL) | no | frozen (FR-004) |
| Classification (Remover/Manter) | no | frozen |
| Priority / weight | no | frozen |
| **Evidence: count** | **yes** | re-measured on the new DB |
| **Evidence: percentage** | **yes** | recomputed vs the new corpus total |
| **Evidence: dataset reference** | **yes** | now cites the re-ingested dataset |

**Validation**: each refreshed count MUST match the corresponding verify script's output within the
established tolerance (±1% for window-function rules R-09–R-13; exact for the others).

---

## Entity: Noise Category Count (EDA output)

| Attribute | Value |
|-----------|-------|
| Source | `notebooks/eda_data_quality.ipynb`, sections 4.1–4.12 |
| Count | 12 categories (the R-13 GARAGEM amendment is measured by its verify script, not the EDA) |
| Provenance role | the documented justification the catalog's Evidence cites (FR-006) |

**Consistency rule**: the catalog's per-rule Evidence MUST be consistent with the EDA's regenerated
category counts (SC-005).

---

## State transition: the re-baseline

```text
[ artifacts cite OLD labels + OLD numbers (~52M, full/sem_resposta) ]
        │  1. centralize filter (DATASET_TEMPORAL='treino') + update scripts + notebook switch
        │  2. GATE: full load done + indexes recreated; total record count confirmed
        │  3. re-run EDA  → fresh category counts
        │  4. re-run verify scripts (heavy ones in background) → fresh rule counts
        │  5. refresh catalog Evidence from (3)/(4)
        │  6. (optional) refresh data-audit headline numbers
        │  7. flip stale notes → re-baselined
        ▼
[ artifacts cite NEW labels + NEW numbers (treino corpus), logic unchanged ]
```

Steps 1 (edits) may precede the gate; steps 3–6 (measurement) MUST follow it (FR-007).
