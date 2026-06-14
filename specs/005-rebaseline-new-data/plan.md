# Implementation Plan: Re-baseline Evidence & Filters to the Re-ingested Dataset

**Branch**: `005-rebaseline-new-data` | **Date**: 2026-06-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-rebaseline-new-data/spec.md`

## Summary

Re-point the cleaning-rules verification scripts, the EDA notebook, and the catalog at the new
`tipo_arquivo` labels and re-measure all evidence against the re-ingested ~174.5M-record database.
The rule logic is frozen; only corpus filters and cited numbers change. The corpus filter is
centralized once (in the existing `sql/verify/00_constants.sql`) so future re-ingestions need a
single edit. Heavy window-function re-measurements (R-09–R-13) run in the background. The evidence
baseline is the training corpus `treino` (leakage-safe).

## Technical Context

**Language/Version**: SQL (PostgreSQL 16 / PostGIS 3.4, executed via `psql`); Python 3.10+ for the EDA notebook (Jupyter)

**Primary Dependencies**: `psql` with `\set`/`\i` variable interpolation (already used by the verify scripts); the existing EDA notebook stack (pandas/SQL) — no new dependencies

**Storage**: `gps.bus_tracking` (re-ingested, ~174.5M rows), read-only for this feature

**Testing**: A DB-free guard test asserting no verify script references retired labels and all reference the centralized constant (SC-001/SC-002); the verify scripts themselves are the live-DB validation of the re-measured counts

**Target Platform**: Local Docker Compose PostGIS stack

**Project Type**: Data analysis / documentation refresh (no application code, no schema change)

**Performance Goals**: Window-function rules over ~174.5M rows must run without blocking the workflow (background/parallel); they benefit from the recreated `ordem`/`geom` indexes

**Constraints**: Measure only on the fully-loaded DB with indexes recreated (FR-007); rule logic/criteria/classifications/priorities are frozen (FR-004); `teste` (timestamp-less) is excluded from temporal evidence

**Scale/Scope**: 13 rules, 13 verify scripts (9 temporal + 4 universal), 1 shared constants file, 1 catalog, 1 EDA notebook, optionally the data-audit doc

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Code Quality | ✅ PASS | Centralizing the corpus filter removes ~9 repeated literals (no magic strings) — directly serves this principle. No raw-string duplication remains. |
| II. Testing Standards | ✅ PASS | A DB-free guard test checks SC-001/SC-002 (no retired labels; centralized reference). The verify scripts are run against the live PostGIS stack to validate re-measured counts — no DB mocking. |
| III. UX Consistency | ✅ PASS | Verify scripts keep their existing `rule | count | expected` output contract; only the cited numbers and the corpus filter change. |
| IV. Performance | ✅ PASS | No change to the ingestion hot path. Heavy re-measurements run in background and use the recreated indexes. Read-only feature. |
| Workflow: migrations/ | ✅ N/A | No schema change in this feature. |

No principle violations. Complexity Tracking not required.

## Project Structure

### Documentation (this feature)

```text
specs/005-rebaseline-new-data/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
└── contracts/
    └── rebaseline-contracts.md   # corpus-filter + verify-output + catalog-evidence contracts
```

### Source artifacts touched (repository root)

```text
sql/verify/
├── 00_constants.sql     # MODIFY: add the centralized corpus filter constant (DATASET_TEMPORAL)
├── r04..r13 (temporal)  # MODIFY: replace IN ('full','sem_resposta') with the centralized constant
│                        #         and refresh the "~N expected" annotations to the new counts
└── r01..r03, r08        # UNCHANGED filter (universal) — only refresh expected annotations if needed

docs/
├── cleaning_rules_catalog.md      # MODIFY: refresh each rule's Evidence (count + %) + dataset ref
├── data-cleaning-workflow.md      # MODIFY: flip the "stale after re-ingest" note to "re-baselined"
└── data-audit.md                  # MODIFY (optional, P3): refresh headline figures only

notebooks/
└── eda_data_quality.ipynb         # MODIFY: remap DATASET_TYPE → new labels; re-run; regenerate counts

tests/
└── unit/test_no_retired_labels.py # NEW: guard — no verify script cites retired labels; all use the constant
```

**Structure Decision**: Pure re-baseline. The single structural change is centralizing the corpus
filter in `sql/verify/00_constants.sql` (already the shared-constants entry point loaded by every
script via `\i`). Everything else is value refresh: re-run the EDA, re-run the verify scripts,
update the catalog numbers. A small DB-free guard test locks in SC-001/SC-002.

## Complexity Tracking

> No constitution violations — section intentionally empty.
