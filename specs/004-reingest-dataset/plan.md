# Implementation Plan: Dataset Re-ingestion with Folder-Based `tipo_arquivo`

**Branch**: `004-reingest-dataset` | **Date**: 2026-06-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/004-reingest-dataset/spec.md`

## Summary

Discard the incorrectly-loaded dataset from `gps.bus_tracking` and reload a new, larger dataset
organized in three top-level subfolders (`teste`, `testes sem resposta`, `treino`), reusing the
existing COPY-staging ingestion pipeline. The single behavioral change: `tipo_arquivo` is derived
from the **top-level source subfolder name** (exact string, spaces/accents preserved) instead of the
content heuristic `detect_file_type`. Supporting changes: swap the `chk_tipo` CHECK constraint to the
three new labels, and truncate the tracking + control tables before reload (old rows carry legacy
labels that would violate the new constraint, so truncate must precede the constraint swap).

## Technical Context

**Language/Version**: Python 3.10+ (uv-managed)

**Primary Dependencies**: psycopg2 (raw SQL, no ORM), click (CLI), rich (progress/logs); PostgreSQL 16 + PostGIS 3.4 via Docker Compose

**Storage**: PostgreSQL 16 + PostGIS 3.4 — `gps.bus_tracking` (range-partitioned), `gps.pipeline_processed_files` (ingestion bookkeeping)

**Testing**: pytest — unit tests for the pure folder→label derivation; one integration test against the live Docker PostGIS stack for the staging → `bus_tracking` flow with the new labels

**Target Platform**: Linux server / Docker Compose host

**Project Type**: Single-project CLI data pipeline (`src/`)

**Performance Goals**: Preserve existing COPY-via-staging throughput (≥ 500 000 rows/min baseline, Principle IV); no per-row INSERT introduced

**Constraints**: `tipo_arquivo` is `VARCHAR(20)` — longest new label `testes sem resposta` = 19 chars (fits). Reload must be idempotent/repeatable (converges to a clean full load). Invalid/coordinate-less record handling unchanged.

**Scale/Scope**: New dataset larger than the prior ~55M rows; three label classes; touches `src/processor.py`, `src/ingest.py`, `src/config.py`, one SQL migration, and tests.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Code Quality | ✅ PASS | New label-derivation is a small single-responsibility pure function with type hints; allowed labels and folder set extracted to named constants in `config.py` (no magic strings). `detect_file_type` retained only for the skip gate. |
| II. Testing Standards | ✅ PASS | Pure derivation covered by DB-free unit tests; full staging → `bus_tracking` path covered by one integration test against the live PostGIS stack (no DB mocking). |
| III. UX Consistency | ✅ PASS | Reuses existing structured logs, progress bar, and summary. Unknown/missing source subfolder → logged error + skip, exit code 1 (data error); DB unreachable keeps exit code 2. |
| IV. Performance | ✅ PASS | COPY-via-staging path untouched; geometry still built in the staging→main SQL; partitioning DDL untouched. Label change is a string assignment in the existing per-row buffer write — no throughput impact. |
| Workflow: migrations/ | ⚠️ ADDRESSED | Constitution mandates schema changes as versioned files under `migrations/`. The repo previously kept DDL in `sql/`. This feature introduces `migrations/` with `0001_relabel_tipo_arquivo.sql` to comply; existing `sql/02_schema.sql` is updated to keep the canonical schema in sync for fresh bootstraps. |

No principle violations. No entries required in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/004-reingest-dataset/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
└── contracts/
    └── reingest-contracts.md   # CLI + folder-label + DB-constraint + reset contracts
```

### Source Code (repository root)

```text
src/
├── config.py        # MODIFY: add TIPO_ARQUIVO_LABELS constant + expected source-folder set
├── processor.py     # MODIFY: process_json_file accepts tipo_arquivo (folder); detect_file_type
│                    #         kept ONLY as the skip gate (resposta/sem_coords)
├── ingest.py        # MODIFY: derive top-level subfolder → tipo_arquivo; pass through; validate label
├── db.py            # UNCHANGED (staging/COPY/geometry/register flow reused as-is)
└── logger_setup.py  # UNCHANGED

migrations/
└── 0001_relabel_tipo_arquivo.sql   # NEW: truncate tracking+control, then swap chk_tipo to new labels

sql/
└── 02_schema.sql    # MODIFY: chk_tipo + column comment reflect the new label domain (fresh bootstrap)

tests/
├── unit/
│   └── test_tipo_arquivo_derivation.py   # NEW: pure folder→label mapping (no DB)
└── integration/
    └── test_reingest_labels.py           # NEW: staging → bus_tracking with new labels (live DB)
```

**Structure Decision**: Single-project CLI pipeline. Changes are localized to the labeling seam
(`config.py`/`processor.py`/`ingest.py`); the high-performance `db.py` COPY path is reused unchanged.
A new `migrations/` directory is introduced to satisfy the constitution's migration-file requirement;
`sql/02_schema.sql` is kept in sync so a clean bootstrap produces the same constraint.

## Complexity Tracking

> No constitution violations — section intentionally empty.
