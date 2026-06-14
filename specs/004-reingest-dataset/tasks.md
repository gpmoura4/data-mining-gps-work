---
description: "Task list for Dataset Re-ingestion with Folder-Based tipo_arquivo"
---

# Tasks: Dataset Re-ingestion with Folder-Based `tipo_arquivo`

**Input**: Design documents from `specs/004-reingest-dataset/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/reingest-contracts.md](contracts/reingest-contracts.md)

**Tests**: INCLUDED — the project constitution (Testing Standards, NON-NEGOTIABLE) requires DB-free unit tests for pure logic and a live-PostGIS integration test for the ingest path.

**Organization**: Tasks grouped by user story. US1 and US2 are both P1 and tightly coupled (the migration's new constraint only accepts the folder-derived labels). They are independently *authorable/testable* but the full end-to-end reload (Polish) requires both.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- File paths are repository-relative.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Scaffolding for new directories and the test harness

- [X] T001 [P] Create directories `migrations/`, `tests/`, `tests/unit/`, `tests/integration/` with empty `tests/__init__.py`, `tests/unit/__init__.py`, `tests/integration/__init__.py`
- [X] T002 [P] Add `tests/conftest.py` providing a pytest fixture that opens a psycopg2 connection from `DATABASE_URL` (or `src.config.db_config`) and skips integration tests when the DB is unreachable (exit-code-2 semantics), plus a `dataset_tmp` fixture that builds a tiny on-disk dataset with the three subfolders `teste/`, `testes sem resposta/`, `treino/` each holding one day-subfolder and one minimal valid JSON file

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The shared label constant referenced by both the folder derivation (US2) and the migration/tests (US1)

**⚠️ CRITICAL**: Complete before US1/US2 implementation

- [X] T003 Add the named constant `TIPO_ARQUIVO_LABELS: tuple[str, ...] = ("teste", "testes sem resposta", "treino")` to `src/config.py` (module-level, no magic strings elsewhere), with a short docstring/comment noting it is the authoritative label domain shared by the folder derivation and the `chk_tipo` constraint

**Checkpoint**: Foundation ready — user stories can begin

---

## Phase 3: User Story 1 — Discard old data + swap the constraint (Priority: P1) 🎯 MVP

**Goal**: Empty the tracking + control tables and replace `chk_tipo` with the new label domain, in the correct order (truncate before constraint swap).

**Independent Test**: Run the migration against the live DB; `gps.bus_tracking` and `gps.pipeline_processed_files` are empty, `chk_tipo` accepts the three new labels and rejects legacy/other values.

### Tests for User Story 1 ⚠️ (write first, ensure they FAIL before T006)

- [X] T004 [P] [US1] Integration test in `tests/integration/test_migration_constraint.py`: apply `migrations/0001_relabel_tipo_arquivo.sql`; assert (a) `SELECT COUNT(*)` is 0 on both `gps.bus_tracking` and `gps.pipeline_processed_files`, (b) an INSERT with `tipo_arquivo='treino'` succeeds, (c) an INSERT with `tipo_arquivo='full'` raises a CHECK violation, (d) re-running the migration is a no-op (idempotent)

### Implementation for User Story 1

- [X] T005 [US1] Write `migrations/0001_relabel_tipo_arquivo.sql` as a single transaction: `TRUNCATE gps.bus_tracking;` (cascades to partitions) → `TRUNCATE gps.pipeline_processed_files;` → `ALTER TABLE gps.bus_tracking DROP CONSTRAINT IF EXISTS chk_tipo;` → `ADD CONSTRAINT chk_tipo CHECK (tipo_arquivo IN ('teste','testes sem resposta','treino'));` → `COMMENT ON COLUMN gps.bus_tracking.tipo_arquivo IS ...` (new label domain). Truncate MUST precede the constraint swap (see research Decision 3)
- [X] T006 [US1] Sync `sql/02_schema.sql`: update the inline `chk_tipo` CHECK (line ~72) and the `tipo_arquivo` column comment (line ~89) to the new label domain so a fresh bootstrap matches the migrated state

**Checkpoint**: Migration verified — DB can be emptied and re-constrained independently

---

## Phase 4: User Story 2 — Folder-derived `tipo_arquivo` (Priority: P1)

**Goal**: Set `tipo_arquivo` to the exact top-level source subfolder name, derived at the orchestration layer; keep `detect_file_type` only as the content-less skip gate.

**Independent Test**: Unit tests for the derivation pass; a `--dry-run` over the fixture dataset shows each file labeled by its top-level folder.

### Tests for User Story 2 ⚠️ (write first, ensure they FAIL before T008–T010)

- [X] T007 [P] [US2] Unit tests in `tests/unit/test_tipo_arquivo_derivation.py` (no DB): `derive_tipo_arquivo` returns `"teste"`, `"testes sem resposta"`, `"treino"` for files under each folder; returns the top-level folder for a deeply nested day path; raises/signals an error for a file not under any of `config.TIPO_ARQUIVO_LABELS`

### Implementation for User Story 2

- [X] T008 [US2] Implement `derive_tipo_arquivo(file_path: Path, dataset_dir: Path) -> str` in `src/ingest.py`: returns `file_path.relative_to(dataset_dir).parts[0]` verbatim; validates membership in `config.TIPO_ARQUIVO_LABELS` and raises `ValueError` otherwise (pure, type-hinted, ≤30 lines)
- [X] T009 [US2] Modify `src/processor.py`: add parameter `tipo_arquivo: str` to `process_json_file(...)`; use a local `content_type = detect_file_type(...)` ONLY for the existing skip gate (`resposta`/`sem_coords`); write `tipo_arquivo` (not `content_type`) as the last TSV column (line ~318) and set `result.file_type = tipo_arquivo`. Do NOT change any other field, parsing, or validation (FR-006/FR-009)
- [X] T010 [US2] Modify `src/ingest.py`: in `process_single_file`/the run loop, call `derive_tipo_arquivo(file_path, dataset_dir)`; on `ValueError` log to stderr and skip the file (count toward exit code 1, do not abort the batch); pass the label into `process_json_file(...)`; ensure `register_processed_file` receives the folder label via `result.file_type`

**Checkpoint**: Labeling correct on dry-run; `db.py` untouched

---

## Phase 5: User Story 3 — Field parity with the previous ingestion (Priority: P2)

**Goal**: Confirm every non-`tipo_arquivo` field and the table structure are unchanged after reload.

**Independent Test**: Ingest the fixture dataset into the live DB and assert field-level + schema parity.

### Tests for User Story 3 ⚠️

- [X] T011 [P] [US3] Integration test in `tests/integration/test_reingest_labels.py`: using the `dataset_tmp` fixture, run the migration then ingest; assert (a) `SELECT DISTINCT tipo_arquivo` equals exactly `{teste, testes sem resposta, treino}` with no nulls/legacy, (b) a sampled `treino` record's `tipo_arquivo='treino'` matches its `arquivo_origem` prefix, (c) non-tipo fields are populated per prior conventions (`geom` is a 4326 point, coords parsed, `datahora`/`velocidade` present where the JSON had them), (d) the columns, partition list, and indexes of `gps.bus_tracking` are unchanged from the prior structure

**Checkpoint**: Parity proven; all three stories independently green

---

## Phase 6: Polish & Cross-Cutting (End-to-End Reload + Docs)

**Purpose**: The real reload (requires US1 + US2) and documentation

- [~] T012 Execute the end-to-end reload per [quickstart.md](quickstart.md). **Migration applied** (2026-06-11): `gps.bus_tracking` and `gps.pipeline_processed_files` truncated to 0, `chk_tipo` swapped to the new label domain. **Ingest PENDING by user choice** — run `DATASET_DIR="$(pwd)/dataset" python src/ingest.py` (dry-run validated 174,509,911 records / 498 files / 0 invalid folders), then verify SC-001…SC-005 via quickstart Step 4
- [X] T013 [P] Update `docs/database.md` to note the new `tipo_arquivo` label domain (`teste` / `testes sem resposta` / `treino`) and that labels are folder-derived
- [X] T014 [P] Add a one-line downstream-staleness note in `docs/data-cleaning-workflow.md`: the spec 003 catalog and `sql/verify/r*.sql` filter `tipo_arquivo IN ('full','sem_resposta')` and must be reconciled to the new labels in a separate effort
- [X] T015 Run `pytest tests/ -q` (unit + integration) and confirm green from a clean `docker compose up -d`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies
- **Foundational (Phase 2 / T003)**: depends on Setup; BLOCKS US1 and US2
- **US1 (Phase 3)**: depends on T003 (uses the label values in the constraint/tests)
- **US2 (Phase 4)**: depends on T003 (derivation validates against `TIPO_ARQUIVO_LABELS`)
- **US3 (Phase 5)**: depends on US1 + US2 (it ingests through the new seam into the re-constrained table)
- **Polish (Phase 6)**: T012/T015 depend on US1 + US2 + US3; T013/T014 depend only on US1/US2

### User Story Dependencies

- US1 and US2 are independently authorable/testable but the **full reload** (T012) needs both.
- US3 validates the combined result and therefore follows both.

### Within Each User Story

- Tests first (T004 before T005–T006; T007 before T008–T010; T011 after the seam exists), confirm they FAIL before implementing.

### Parallel Opportunities

- Setup: T001 ‖ T002
- US1 vs US2 implementation can proceed in parallel after T003 (different files: SQL/`sql/` vs `src/`), converging at US3.
- Within US2: T007 (test) is [P]; T008→T009→T010 are sequential (shared `ingest.py`/`processor.py` seam).
- Polish: T013 ‖ T014.

---

## Implementation Strategy

### MVP scope

US1 + US2 together form the MVP: the database is emptied, re-constrained, and reloadable with
correct folder-derived labels. US3 hardens it with field-parity proof; Polish runs the real reload.

### Suggested order

T001–T002 → T003 → (US2: T007→T008→T009→T010) → (US1: T004→T005→T006) → (US3: T011) → T012→T013‖T014→T015

> US2 is sequenced before US1's reload because the ingestion must produce valid labels before any
> real load; the US1 migration itself can be authored in parallel.

---

## Notes

- `db.py` and the COPY/staging/geometry path are intentionally untouched (Principle IV).
- The real reload (T012) requires the corrected dataset on disk at `$DATASET_DIR`; confirm placement before running.
- Commit after each task or logical group; keep `migrations/` as the versioned source of the schema change.
