# Contracts: Dataset Re-ingestion with Folder-Based `tipo_arquivo`

**Feature**: 004-reingest-dataset | **Phase 1 Output**

The pipeline exposes a CLI and a database schema; the contracts below define the behavior the
implementation MUST satisfy.

---

## Contract 1 — Folder → label derivation (pure function)

**Signature** (new helper, in `ingest.py` or `config.py`):

```python
def derive_tipo_arquivo(file_path: Path, dataset_dir: Path) -> str
```

| Input (`file_path` relative to `dataset_dir`) | Output |
|-----------------------------------------------|--------|
| `teste/2024-04-26/00.json` | `"teste"` |
| `testes sem resposta/2024-05-01/12.json` | `"testes sem resposta"` |
| `treino/2024-04-30/23.json` | `"treino"` |
| `teste/a/b/c/file.json` (deeper nesting) | `"teste"` (top-level only) |

**Rules**:
- Returns `relative_path.parts[0]` verbatim — no normalization, spaces/accents preserved.
- MUST raise / signal an error for a path not under one of the allowed top-level subfolders
  (`config.TIPO_ARQUIVO_LABELS`), so the caller can log + skip the file (exit code 1 semantics).
- Pure and deterministic — covered by DB-free unit tests.

---

## Contract 2 — CLI behavior (`python src/ingest.py`)

Unchanged invocation surface. Behavioral guarantees relevant to this feature:

- Processes every `*.json` under `dataset_dir` recursively, applying existing `skip_file_prefixes`
  (e.g., `resposta-`) and `--file-filter`.
- Each inserted record's `tipo_arquivo` equals the top-level subfolder of its source file.
- A file outside the three expected subfolders → error logged to stderr, file skipped, run continues.
- Exit codes (Principle III): `0` success, `1` data/validation error, `2` infrastructure (DB
  unreachable / Docker down).
- Emits the existing load summary (files processed, records read/valid/invalid/inserted) and progress
  feedback.

---

## Contract 3 — Database label domain (`chk_tipo`)

**Before**:

```sql
CONSTRAINT chk_tipo CHECK (tipo_arquivo IN ('full', 'training', 'sem_resposta'))
```

**After** (`migrations/0001_relabel_tipo_arquivo.sql` and `sql/02_schema.sql`):

```sql
CONSTRAINT chk_tipo CHECK (tipo_arquivo IN ('teste', 'testes sem resposta', 'treino'))
```

**Guarantees**:
- The constraint accepts exactly the three new labels and rejects any other value (including the
  legacy labels).
- `tipo_arquivo` column width (`VARCHAR(20)`) accommodates the longest label (19 chars).

---

## Contract 4 — Reload migration (`migrations/0001_relabel_tipo_arquivo.sql`)

A single transaction, executed before ingestion, that MUST:

1. `TRUNCATE gps.bus_tracking` (cascades to all partitions) — removes all discarded-dataset rows.
2. `TRUNCATE gps.pipeline_processed_files` — resets ingestion bookkeeping (FR-002).
3. Drop the old `chk_tipo` and add the new `chk_tipo` with the three new labels.
4. Update the `tipo_arquivo` column comment to describe the new label domain.

**Ordering guarantee**: steps 1–2 (truncate) MUST precede step 3 (constraint swap); otherwise the new
CHECK fails validation against surviving legacy rows. The script MUST be safe to run repeatedly
(idempotent: truncating an empty table and re-asserting the constraint are no-ops).

---

## Contract 5 — Post-reload database invariants (verifiable)

After a successful reload:

```sql
-- exactly the three new labels, nothing else, no nulls
SELECT DISTINCT tipo_arquivo FROM gps.bus_tracking ORDER BY 1;
--   teste / testes sem resposta / treino

-- zero legacy labels
SELECT COUNT(*) FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full','training','sem_resposta') OR tipo_arquivo IS NULL;
--   0

-- per-label counts are positive
SELECT tipo_arquivo, COUNT(*) FROM gps.bus_tracking GROUP BY 1;
```

These map to SC-001, SC-002, SC-003, SC-004.
