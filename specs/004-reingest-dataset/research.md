# Research: Dataset Re-ingestion with Folder-Based `tipo_arquivo`

**Feature**: 004-reingest-dataset | **Phase 0 Output**

All decisions below are derived from the existing codebase (`src/processor.py`, `src/ingest.py`,
`src/db.py`, `sql/02_schema.sql`) and the live database state. No external research was required —
the feature reuses an established pipeline.

---

## Decision 1 — Where `tipo_arquivo` is currently set, and how to change it

**Decision**: Derive `tipo_arquivo` from the file's top-level source subfolder at the orchestration
layer (`ingest.py`) and pass it down to `process_json_file`, which writes it into the TSV buffer.
Keep `detect_file_type` (`processor.py`) **only** as the skip gate for content-less files.

**Rationale**: Today `process_json_file` calls `detect_file_type(filename, sample)` once per file
([processor.py:242](../../src/processor.py#L242)) and writes that value as the last TSV column
([processor.py:318](../../src/processor.py#L318)). Two responsibilities are entangled in that value:
(a) deciding whether to skip a content-less file (`resposta` / `sem_coords`), and (b) the stored
label. The folder change only affects (b). Splitting them — `content_type` for the skip gate,
`tipo_arquivo` (folder) for the stored/registered label — preserves the existing validation behavior
(FR-009) while satisfying the folder-label requirement (FR-004/005).

**Alternatives considered**:
- *Compute the folder inside `process_json_file` from `file_path`*: rejected — it would need the
  dataset root to compute the relative top-level folder, coupling the processor to config/CWD.
  Passing the resolved label in keeps the processor pure and testable.
- *Delete `detect_file_type` entirely*: rejected — its `resposta`/`sem_coords` skip gate is the
  current validation behavior that FR-009 requires preserving.

---

## Decision 2 — Folder → label mapping

**Decision**: `tipo_arquivo = relative_path.parts[0]` where `relative_path = file_path.relative_to(
dataset_dir)`. The mapping is the identity of the top-level subfolder name (`teste`,
`testes sem resposta`, `treino`). Validate the result against an allowed-label constant; a file not
under one of the three expected subfolders is logged as an error and skipped (exit code 1 semantics).

**Rationale**: `discover_files` already walks `dataset_dir` recursively and `ingest.py` already
computes `file_path.relative_to(dataset_dir)` ([ingest.py:336](../../src/ingest.py#L336)). `parts[0]`
is exactly the top-level subfolder, independent of the day-subfolder depth (Edge Case: "files nested
in deeper day-subfolders"). The labels are stored verbatim (spaces/accents preserved) per FR-004.

**Alternatives considered**:
- *Normalize/slug the folder name* (e.g., `testes sem resposta` → `testes_sem_resposta`): rejected —
  the spec explicitly requires the exact subfolder string.
- *Infer label from the day-subfolder*: rejected — the top-level folder is the discriminator.

---

## Decision 3 — Discarding old data vs. the CHECK constraint ordering

**Decision**: In a single migration transaction, **TRUNCATE first, then swap the constraint**:
`TRUNCATE gps.bus_tracking, gps.pipeline_processed_files;` → `DROP CONSTRAINT chk_tipo` →
`ADD CONSTRAINT chk_tipo CHECK (tipo_arquivo IN ('teste','testes sem resposta','treino'))`.

**Rationale**: Existing rows carry legacy labels (`full`, `training`). `ADD CONSTRAINT` validates
existing rows, so adding the new CHECK while legacy rows are present would **fail**. Truncating the
tracking table (and the control table, satisfying FR-002) before the swap removes the offending rows.
`TRUNCATE` on the partitioned parent cascades to all partitions, is far faster than `DELETE`, and
retains the table/partitions/indexes (Assumption: "discard = truncate, not drop").

**Alternatives considered**:
- *`ALTER ... ADD CONSTRAINT ... NOT VALID`*: rejected — leaves the constraint unvalidated and the
  old rows present; does not discard data.
- *Drop & recreate the table*: rejected — needlessly destroys partitions/indexes the spec says to
  retain; higher risk.
- *Bulk `UPDATE` legacy labels to new ones*: rejected — the old dataset is being discarded, not
  relabeled; the new (larger) dataset replaces it.

---

## Decision 4 — Migration file location (`migrations/` vs `sql/`)

**Decision**: Create `migrations/0001_relabel_tipo_arquivo.sql` for the one-time reload DDL/DML, and
also update `sql/02_schema.sql` so a fresh bootstrap produces the new constraint.

**Rationale**: The constitution (Development Workflow) mandates schema changes as versioned files in
`migrations/`; the directory does not yet exist, so this feature introduces it. Keeping
`sql/02_schema.sql` in sync ensures a clean `docker compose up` bootstrap is consistent with the
migrated state.

**Alternatives considered**:
- *Only edit `sql/02_schema.sql`*: rejected — violates the constitution's migration-file requirement
  and would not run against an already-initialized database.
- *Only add the migration*: rejected — a fresh bootstrap from `sql/` would recreate the stale
  constraint.

---

## Decision 5 — Reload is repeatable / idempotent

**Decision**: The reload = run the migration (truncate + constraint swap) then
`python src/ingest.py`. Re-running converges to a clean full load: the migration truncates first, so
no duplicate rows accumulate and no discarded-dataset rows survive. `--force` is unnecessary because
the control table is truncated, but remains available.

**Rationale**: Satisfies the "partial/interrupted reload" edge case and SC-001. Truncate-then-load
is inherently convergent.

**Alternatives considered**:
- *Rely on `pipeline_processed_files` skip + `--force`*: rejected for the discard step — it would not
  remove already-inserted rows from a prior partial run.

---

## Decision 6 — Performance & partitioning

**Decision**: Leave the COPY-via-staging path (`db.py`) and the partitioning DDL untouched. The label
change is a single string assignment in the existing per-row buffer write.

**Rationale**: Principle IV forbids per-row INSERT and mandates COPY-via-staging with in-SQL geometry
construction — all preserved. No new index/constraint on the hot path. Throughput baseline
(≥ 500 000 rows/min) is unaffected. Records without `datahora` (e.g., `treino`) continue to route to
the catch-all partition exactly as before.

**Note (observation, out of scope)**: `gps.bus_tracking` is declared `PARTITION BY RANGE
(inserted_at)` with month-named partitions ([sql/02_schema.sql:79](../../sql/02_schema.sql#L79)).
The feature preserves this as-is (FR-008); any partition-key reconciliation is a separate concern.
