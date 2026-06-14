# Data Model: Dataset Re-ingestion with Folder-Based `tipo_arquivo`

**Feature**: 004-reingest-dataset | **Phase 1 Output**

No new tables or columns are introduced. The model below documents the entities the feature touches
and the one field whose **derivation rule** changes.

---

## Entity: GPS Tracking Record (`gps.bus_tracking`)

Existing table, structure unchanged (FR-008). Fields (abridged):

| Field | Type | Origin | Change |
|-------|------|--------|--------|
| `ordem` | `VARCHAR(20) NOT NULL` | JSON `ordem` | unchanged |
| `linha` | `VARCHAR(20)` | JSON `linha` | unchanged |
| `geom` | `geometry(Point,4326) NOT NULL` | `ST_SetSRID(ST_MakePoint(lon,lat),4326)` | unchanged |
| `latitude` / `longitude` | numeric | JSON, BR-decimal parsed | unchanged |
| `datahora` | `TIMESTAMPTZ` | JSON `datahora` (epoch ms) | unchanged |
| `datahoraenvio` | `TIMESTAMPTZ` | JSON `datahoraenvio` | unchanged |
| `datahoraservidor` | `TIMESTAMPTZ` | JSON `datahoraservidor` | unchanged |
| `velocidade` | `SMALLINT` | JSON `velocidade` | unchanged |
| `arquivo_origem` | text | relative source path | unchanged |
| **`tipo_arquivo`** | **`VARCHAR(20) NOT NULL`** | **top-level source subfolder name** | **derivation changed: folder origin, not content heuristic** |
| `inserted_at` | `TIMESTAMPTZ DEFAULT NOW()` | system | unchanged (partition key) |

### Validation rules (unchanged — FR-009)

- `ordem` required and non-empty; row skipped otherwise.
- `latitude`/`longitude` parseable and within the Rio bounding box (`is_coordinate_valid`); row
  skipped otherwise. (This is the ingestion-time bbox filter.)
- Files whose content has no coordinates (`detect_file_type` → `resposta` / `sem_coords`) are skipped
  wholesale.
- `velocidade > 200` is flagged in logs but retained.

### Changed field: `tipo_arquivo`

- **Old rule**: `detect_file_type(filename, first_record)` → one of `full` / `training` /
  `sem_resposta`.
- **New rule**: `relative_path.parts[0]` where `relative_path = file_path.relative_to(dataset_dir)`
  → exactly one of the allowed labels (verbatim, spaces/accents preserved).
- **Domain constraint** (`chk_tipo`): changes from `IN ('full','training','sem_resposta')` to
  `IN ('teste','testes sem resposta','treino')`.
- **Width**: `VARCHAR(20)`; longest label `testes sem resposta` = 19 chars → fits.

---

## Entity: Source Subfolder (filesystem, not stored)

| Subfolder (on disk) | → `tipo_arquivo` value |
|---------------------|------------------------|
| `teste` | `teste` |
| `testes sem resposta` | `testes sem resposta` |
| `treino` | `treino` |

- One-to-one identity mapping (no normalization).
- A file not located under one of these three top-level subfolders is an error: logged and skipped.

---

## Entity: Ingestion Control Record (`gps.pipeline_processed_files`)

Existing bookkeeping table. The reload **truncates** it (FR-002) so every file of the new dataset is
processed. Its `tipo_arquivo` column now receives the folder-derived label for newly registered
files. Structure unchanged.

---

## State transition: the reload

```text
[ DB: old dataset, chk_tipo = legacy domain ]
        │  migrations/0001_relabel_tipo_arquivo.sql
        │   1. TRUNCATE gps.bus_tracking, gps.pipeline_processed_files
        │   2. DROP/ADD chk_tipo → new label domain
        ▼
[ DB: empty tracking + control, chk_tipo = new domain ]
        │  python src/ingest.py  (folder-derived tipo_arquivo)
        ▼
[ DB: new dataset, tipo_arquivo ∈ {teste, testes sem resposta, treino} ]
```

Ordering is mandatory: **truncate precedes the constraint swap** (legacy rows would fail the new
CHECK). See research Decision 3.
