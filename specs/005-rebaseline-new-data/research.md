# Research: Re-baseline Evidence & Filters

**Feature**: 005-rebaseline-new-data | **Phase 0 Output**

Decisions derived from the existing artifacts (`sql/verify/*.sql`, `sql/verify/00_constants.sql`,
`docs/cleaning_rules_catalog.md`, `notebooks/eda_data_quality.ipynb`) and the new database state.

---

## Decision 1 — The centralized corpus filter is a `\set` constant in `00_constants.sql`

**Decision**: Add a single psql variable to `sql/verify/00_constants.sql`, e.g.
`\set DATASET_TEMPORAL '''treino'''`, and replace every hard-coded
`tipo_arquivo IN ('full', 'sem_resposta')` in the temporal scripts with
`tipo_arquivo IN (:DATASET_TEMPORAL)`.

**Rationale**: All verify scripts already begin with `\i sql/verify/00_constants.sql` and already
consume thresholds via `:VAR` interpolation (e.g. `:SALTO_DIST_M`, `:HORA_INICIO_OP`). Reusing that
exact mechanism for the corpus filter is zero-new-machinery and satisfies US2/SC-002 (one edit
propagates everywhere). psql interpolates the variable textually, so `IN (:DATASET_TEMPORAL)`
expands to `IN ('treino')`.

**Alternatives considered**:
- *A SQL view (e.g. `gps.bus_tracking_temporal`)*: rejected — heavier, changes the query surface,
  and the scripts already standardize on `00_constants.sql`.
- *An environment variable*: rejected — psql `\set` is already the project's pattern; env vars would
  fork the mechanism.

---

## Decision 2 — Evidence baseline = `treino` only (leakage-safe)

**Decision**: The centralized constant resolves to the single label `treino`. `testes sem resposta`
is **not** part of the evidence baseline.

**Rationale**: FR-005 requires a leakage-safe baseline measured on the training corpus, so the
heuristic developed later (over `gps_clean`) is not informed by test-set statistics. `treino` is the
labeled, timestamped corpus. Because the constant is centralized, adding `testes sem resposta` later
(if test-set numbers are ever wanted) is a one-line edit — the same rules apply deterministically.

**Reconciliation note**: The spec's label-mapping table shows `full`→`treino` and
`sem_resposta`→`testes sem resposta` (so the *mechanical* old filter `IN ('full','sem_resposta')`
would map to `IN ('treino','testes sem resposta')`). FR-005's leakage-avoidance refines this to
`treino` only for the evidence baseline. The two are not contradictory: the mapping describes label
equivalence; the baseline decision narrows the *evidence corpus*. We encode `treino`.

**Alternatives considered**:
- *`IN ('treino','testes sem resposta')` (mirror the old two-set filter)*: rejected as the default —
  risks leakage; available as a one-line change if explicitly desired.

---

## Decision 3 — EDA notebook re-run via its `DATASET_TYPE` switch

**Decision**: Update the notebook's `DATASET_TYPE` → `tipo_arquivo` mapping so the analysis corpus
resolves to `treino` (replacing the old `full`/`sem_resposta` selection), then re-execute the
notebook end-to-end against the new DB to regenerate the per-category counts (4.1–4.12).

**Rationale**: The notebook already parameterizes corpus selection through `DATASET_TYPE` (24
references) which expands to `tipo_arquivo IN (...)`. Re-pointing that one switch is the minimal
change; re-execution regenerates all downstream figures the catalog cites (FR-006).

**Alternatives considered**:
- *Hand-edit each cell's literal filter*: rejected — `DATASET_TYPE` is the single intended switch.
- *Rewrite the notebook*: out of scope — logic is frozen.

---

## Decision 4 — Sequencing and the measurement gate

**Decision**: Order of execution: (1) centralize filter + update scripts/notebook switch; (2) **gate**
— confirm the full load completed and the secondary indexes were recreated; (3) re-run EDA; (4)
re-run verify scripts (heavy ones in background); (5) refresh catalog numbers; (6) optional audit
refresh; (7) flip the stale notes.

**Rationale**: FR-007 forbids measuring on a partial load. The window-function rules
(`PARTITION BY ordem ORDER BY datahoraservidor`) also depend on the `ordem` index that was dropped
during the bulk-load optimization, so measurement must wait until indexes are recreated. Editing the
scripts/notebook (step 1) is safe to do before the gate; only the *measurement* steps are gated.

**Alternatives considered**:
- *Measure as data loads*: rejected — partial, inconsistent counts (FR-007).

---

## Decision 5 — Catalog refresh is value-only

**Decision**: Update only each rule's Evidence line (count, percentage, dataset reference) in
`docs/cleaning_rules_catalog.md`. Criterion text, classification, priority, and interactions are
untouched.

**Rationale**: FR-004 freezes rule logic. The catalog's "Total records (test set): 51,976,464"
header and per-rule counts are the mutable surface; everything else stays.

**Alternatives considered**:
- *Re-derive rules from the new EDA*: rejected — explicit non-goal; this is a re-baseline.

---

## Decision 6 — Guard test for SC-001/SC-002

**Decision**: A DB-free test (`tests/unit/test_no_retired_labels.py`) asserts: (a) no file under
`sql/verify/` contains `full`, `training`, or `sem_resposta` as a `tipo_arquivo` literal; (b) every
temporal script references `:DATASET_TEMPORAL` (the centralized constant) rather than an inline label
list.

**Rationale**: Cheap, deterministic, runs in CI without a database, and directly locks in SC-001 and
SC-002 so a future edit cannot silently reintroduce a retired label or an inline filter.

**Alternatives considered**:
- *Manual grep only*: rejected — not durable; a test prevents regression.
