# Feature Specification: Dataset Re-ingestion with Folder-Based `tipo_arquivo`

**Feature Branch**: `004-reingest-dataset`

**Created**: 2026-06-11

**Status**: Draft

**Input**: User description: "Descartar os dados atuais do banco e subir um novo dataset (maior, baixado corretamente) nas mesmas tabelas, reusando `src/ingest.py`. Único ajuste: `tipo_arquivo` deve ser exatamente o nome da subpasta de origem (`teste`, `testes sem resposta`, `treino`). Demais campos permanecem iguais."

---

## Overview

The data currently loaded in the GPS tracking tables came from a dataset that was downloaded
incorrectly and must be discarded. A new, larger dataset has been organized into three top-level
subfolders — `teste`, `testes sem resposta`, and `treino` — each containing day-subfolders of JSON
files, in the same structure as before.

This feature replaces the contents of the existing tables with the new dataset by reusing the
existing ingestion pipeline (`src/ingest.py` and its supporting modules), with a single semantic
change: the `tipo_arquivo` field must be set to the **exact name of the source subfolder** the file
came from, instead of being inferred from JSON content. All other fields, parsing, validation, and
table structure remain unchanged.

This is an **ingestion-adjustment** feature only. It does not modify the cleaning rules catalog,
the EDA, or any downstream analysis (see Assumptions for the downstream impact this creates).

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Operator replaces the old dataset with the corrected one (Priority: P1)

A data engineer runs the ingestion pipeline against the new dataset. Before loading, all rows from
the previously (incorrectly) loaded dataset are removed, so the tables end up containing **only**
the new data. The same tables, schema, partitioning, and indexes are reused.

**Why this priority**: This is the core purpose of the feature — the database must reflect the
corrected dataset and nothing from the discarded one. Without it, every downstream analysis runs on
wrong data.

**Independent Test**: Starting from the current (old) database, run the reload. Afterward, the
tracking table contains rows attributable only to the new dataset, and the total record count
matches the new dataset volume (greater than the previous load).

**Acceptance Scenarios**:

1. **Given** the tracking table is populated with the old dataset, **When** the reload runs to
   completion, **Then** no rows from the prior dataset remain and the table holds only newly
   ingested records.
2. **Given** the ingestion control/bookkeeping records mark old files as already processed,
   **When** the reload runs, **Then** the new dataset's files are all processed (none skipped as
   "already done") because the bookkeeping was reset as part of the reload.
3. **Given** the reload completes, **When** the operator reads the load summary, **Then** it
   reports files processed and records read/valid/invalid/inserted, as the current pipeline does.

---

### User Story 2 — `tipo_arquivo` reflects the exact source subfolder (Priority: P1)

For every ingested record, `tipo_arquivo` equals the exact name of the top-level subfolder the
source file belongs to — one of `teste`, `testes sem resposta`, or `treino` — preserving spaces and
accents exactly. The previous content-based inference (`full` / `training` / `sem_resposta`) is
retired.

**Why this priority**: This is the only behavioral change requested and the discriminator used by
all downstream work to separate the dataset partitions. Getting the labels exactly right is
essential and equally critical to the reload itself.

**Independent Test**: After the reload, query the distinct values of `tipo_arquivo`. The result is
exactly the set `{teste, testes sem resposta, treino}`, and a sampled cross-check confirms each
record's label matches the subfolder of its origin file.

**Acceptance Scenarios**:

1. **Given** a file located under the `treino` subfolder, **When** its records are ingested,
   **Then** every resulting record has `tipo_arquivo = 'treino'`.
2. **Given** a file located under the `testes sem resposta` subfolder, **When** its records are
   ingested, **Then** every resulting record has `tipo_arquivo = 'testes sem resposta'` (with the
   space, exactly as written).
3. **Given** the full reload completes, **When** the distinct `tipo_arquivo` values are listed,
   **Then** they are exactly `teste`, `testes sem resposta`, `treino` — with no legacy values
   (`full`, `training`, `sem_resposta`) and no null/empty labels.
4. **Given** the data store previously restricted the allowed values of `tipo_arquivo`, **When**
   the new labels are written, **Then** the value-domain restriction has been updated to permit the
   three new labels (the load is not rejected by a stale constraint).

---

### User Story 3 — Field parity with the previous ingestion (Priority: P2)

Apart from `tipo_arquivo`, every record carries the same fields, populated with the same parsing,
validation, transformation, and geometry handling as the previous ingestion. The tables, columns,
partitioning, and indexes are unchanged.

**Why this priority**: Downstream work depends on field-level continuity; a regression in any other
field (coordinates, timestamps, velocity, line/vehicle ids) would silently corrupt analysis. It is
P2 because it is preservation rather than new capability, but it must hold.

**Independent Test**: Sample records from the reloaded table and confirm each non-`tipo_arquivo`
field has the same semantics and format as before; confirm the table schema, partition list, and
indexes are identical to the prior structure.

**Acceptance Scenarios**:

1. **Given** a reloaded record with coordinates and a timestamp, **When** its fields are inspected,
   **Then** geometry, timestamps, velocity, line, and vehicle id are populated identically to the
   previous ingestion's conventions.
2. **Given** the reload completes, **When** the table structure is inspected, **Then** the columns,
   monthly partitioning, and indexes match the previous structure with no schema regression.

---

### Edge Cases

- **Records without datahora (e.g., `treino`)**: these continue to route to the catch-all
  (default) partition, exactly as the previous ingestion handled timestamp-less records.
- **Records/files without coordinates**: handled exactly as before — skipped and counted, not
  newly admitted nor newly rejected.
- **Empty day-subfolder or empty JSON list**: produces zero records for that file without aborting
  the run.
- **Label width**: `testes sem resposta` (19 characters) must fit within the existing
  `tipo_arquivo` column width.
- **Partial/interrupted reload**: re-running the reload must converge to a clean full load (no
  duplicate rows, no rows from the discarded dataset) rather than appending on top of a partial state.
- **Files nested in deeper day-subfolders**: the top-level subfolder (not the day-subfolder)
  determines `tipo_arquivo`.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST remove all previously ingested records from the GPS tracking tables
  before loading the new dataset, leaving no rows attributable to the prior dataset.
- **FR-002**: The system MUST reset the ingestion bookkeeping so that every file of the new dataset
  is processed and none is skipped as "already processed".
- **FR-003**: The system MUST load every JSON file found recursively under the three top-level
  source subfolders (`teste`, `testes sem resposta`, `treino`) and their day-subfolders.
- **FR-004**: The system MUST set `tipo_arquivo` to the exact name of the top-level source
  subfolder the file came from — one of `teste`, `testes sem resposta`, `treino` — preserving
  spaces and accents exactly, for every record produced from that file.
- **FR-005**: The system MUST derive the `tipo_arquivo` label from the file's folder origin, not
  from JSON-content heuristics.
- **FR-006**: The system MUST persist all fields other than `tipo_arquivo` (vehicle id, line,
  coordinates/geometry, on-board timestamp, send timestamp, server timestamp, velocity, source-file
  reference) using the same parsing, validation, and transformation as the previous ingestion.
- **FR-007**: The system MUST update the value-domain restriction on `tipo_arquivo` so the data
  store accepts exactly the three new labels (the prior `full`/`training`/`sem_resposta` domain is
  retired together with the discarded data).
- **FR-008**: The system MUST preserve the existing table structure, monthly partitioning, indexes,
  and geometry handling unchanged.
- **FR-009**: The system MUST preserve the existing validation behavior for invalid or
  coordinate-less records (skipped/counted as before), neither newly admitting nor newly rejecting
  records relative to the previous pipeline.
- **FR-010**: The system MUST produce a load summary reporting files processed and records
  read / valid / invalid / inserted, as the current pipeline does.

### Key Entities *(include if feature involves data)*

- **GPS Tracking Record**: One vehicle position observation. All fields unchanged from the previous
  ingestion except `tipo_arquivo`, which is now the folder-derived label.
- **Source Subfolder**: One of `teste`, `testes sem resposta`, `treino`. Maps one-to-one to the
  `tipo_arquivo` value of every record originating beneath it.
- **Ingestion Control Record**: Bookkeeping that marks which source files have been processed.
  Reset as part of the reload so the new dataset is fully ingested.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After the reload, the tracking table contains rows only from the new dataset — zero
  rows traceable to the prior load.
- **SC-002**: The distinct values of `tipo_arquivo` are exactly `{teste, testes sem resposta,
  treino}` — no legacy labels, no null/empty values.
- **SC-003**: 100% of audited sampled records have a `tipo_arquivo` equal to the top-level subfolder
  of their source file.
- **SC-004**: The total ingested record count equals the sum of valid records across all new JSON
  files (within the pipeline's existing validation tolerance) and exceeds the previous dataset's
  total volume.
- **SC-005**: For a sampled set of records, every field other than `tipo_arquivo` is populated with
  the same semantics and format as the previous ingestion, and the table schema, partition list,
  and indexes show no regression.

---

## Assumptions

- The new dataset is placed at the configured dataset directory (`$DATASET_DIR`, default
  `./dataset`) with exactly three top-level subfolders named `teste`, `testes sem resposta`, and
  `treino`, each containing day-subfolders of JSON files in the same structure as the prior dataset.
- "Discard the existing data" means emptying the GPS tracking table (all monthly partitions) and
  the ingestion control table; the tables, schema, and indexes themselves are retained and reused —
  not dropped and recreated.
- The value-domain restriction on `tipo_arquivo` is **replaced** to permit exactly the three new
  labels, since the old `full`/`training`/`sem_resposta` data is being discarded.
- The label `testes sem resposta` (19 characters) fits within the existing `tipo_arquivo` column
  width (20).
- The existing ingestion code (`src/ingest.py` and supporting modules) is reused; only the source
  of the `tipo_arquivo` label (folder origin instead of content heuristic) and the value-domain
  restriction change.
- Coordinate-less and invalid records keep the previous skip/validation behavior.
- **Downstream impact (dependency, out of scope here)**: the spec 003 cleaning rules catalog and
  the `sql/verify/` scripts filter on `tipo_arquivo IN ('full','sem_resposta')` and cite evidence
  counts measured on the discarded dataset. After this reload, those filters and counts become
  stale (the labels become `teste` / `testes sem resposta`, and volumes change) and must be
  reconciled separately — by re-running the EDA and updating the filters/evidence. This feature
  covers ingestion only and intentionally does not perform that reconciliation.
