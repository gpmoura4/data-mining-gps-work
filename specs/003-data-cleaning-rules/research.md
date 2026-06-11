# Research: Data Cleaning Rules Definition

**Phase 0 Output** — All technical decisions resolved. No NEEDS CLARIFICATION remain.

---

## Decision 1: Catalog Format

**Decision**: Primary artifact is `docs/cleaning_rules_catalog.md`. Supporting SQL verification
scripts in `sql/verify/`.

**Rationale**: Markdown is directly renderable in GitHub/VS Code, embeds SQL code blocks natively,
and serves as the authoritative human-readable reference for spec 004. Separate SQL scripts can be
executed directly against the database without copying from the document.

**Alternatives considered**:
- SQL-only with embedded comments — harder to read, can't represent structured fields or tables
- JSON/YAML schema — machine-readable but not human-first; unnecessary overhead for a documentation artifact
- Jupyter notebook — existing `eda_data_quality.ipynb` already covers the evidence; a separate
  catalog notebook would duplicate the EDA and couple the catalog to kernel state

---

## Decision 2: Rule Numbering

**Decision**: Rules numbered R-01 through R-12 in EDA section order (Seção 4.1 → R-01, 4.2 → R-02,
..., 4.12 → R-12).

**Rationale**: Direct traceability to the EDA notebook. An engineer reading R-07 immediately knows
to look at Seção 4.7. Conflict resolution uses NOISE_WEIGHTS values — priority is explicit in the
catalog, not encoded in the rule ID.

**Alternatives considered**:
- Priority-descending numbering (R-01 = highest weight): Makes priority implicit in ID, but breaks
  EDA traceability
- Alphabetical: No clear benefit over section order

---

## Decision 3: Rule Priority and Conflict Resolution

**Decision**: When a record matches multiple rules, the rule with the highest NOISE_WEIGHT takes
precedence. Equal-weight ties broken by lower R-ID (EDA section order). One winning action per record.

**Priority table** (descending):

| Priority | Rule | Category | NOISE_WEIGHT |
|----------|------|----------|--------------|
| 1 | R-01 | COORD_NULA | 10 |
| 2 | R-02 | LAT_ZERO | 10 |
| 3 | R-03 | FORA_BBOX | 8 |
| 4 | R-09 | VEL_IMPLICITA_IMPOSSIVEL | 7 |
| 5 | R-11 | SALTO_GEOGRAFICO | 7 |
| 6 | R-04 | DESVIO_TEMPORAL_GRAVE | 6 |
| 7 | R-08 | VEL_INVALIDA | 6 |
| 8 | R-07 | MUDANCA_LINHA | 5 |
| 9 | R-05 | FORA_JANELA_OPERACIONAL | 4 |
| 10 | R-06 | SERVICO_NOTURNO | 4 |
| 11 | R-10 | DISCREPANCIA_VEL | 3 |
| 12 | R-12 | TUNEL | 2 |

---

## Decision 4: Rules with EDA Count = 0

**Decision**: R-01, R-02, R-03 are retained with annotation:
> "EDA count = 0 — filtered at ingestion pipeline. Rule retained for auditability and future
> re-validation after any ingestion pipeline change."

**Rationale**: The pipeline's ingestion guards (bbox check, null coordinate rejection) prevent these
records from reaching `gps.bus_tracking`. If the pipeline changes, these rules activate without
requiring a spec 003 revision.

---

## Decision 5: R-07 MUDANCA_LINHA Missing Count

**Decision**: Include R-07 with fully defined criteria (threshold: > 3 line changes within a 2-hour
rolling window per `ordem`, partitioned by `datahoraservidor`). EDA count annotated as "pending
direct DB query."

**Rationale**: The criterion is unambiguous — derived from `MUDANCA_LINHA_MAX=3` and
`MUDANCA_LINHA_JANELA_H=2` notebook constants. The missing count is an EDA execution gap (window
function failure on PostgreSQL), not a definitional gap.

---

## Decision 6: R-06 SERVICO_NOTURNO Interaction with R-05

**Decision**: R-06 is a **vehicle-level flag** (Manter com ressalva). Vehicles flagged as noturno
are **exempt from R-05 FORA_JANELA_OPERACIONAL removal**. Application order: evaluate R-06 first;
skip R-05 for all records of a noturno vehicle.

**Rationale**: Night-service buses operate outside 08:00–22:00 by design. R-06 identifies the
vehicle segment; R-05 removes off-window noise only for non-noturno vehicles.

---

## Decision 7: Dataset Scope

**Decision**: Each rule carries one of two scope values:

| Scope | Definition |
|-------|-----------|
| `universal` | Applies to both training and test records (no timestamp dependency) |
| `test-only` | Requires `datahoraservidor IS NOT NULL` (temporal/sequential rules) |

**Scope assignment:**

| Rule | Scope | Reason |
|------|-------|--------|
| R-01 COORD_NULA | universal | Coordinate null check — no timestamp needed |
| R-02 LAT_ZERO | universal | Coordinate value check — no timestamp needed |
| R-03 FORA_BBOX | universal | Geographic bound check — no timestamp needed |
| R-04 DESVIO_TEMPORAL_GRAVE | test-only | Requires `datahora` and `datahoraservidor` |
| R-05 FORA_JANELA_OPERACIONAL | test-only | Requires `datahoraservidor` for time-of-day |
| R-06 SERVICO_NOTURNO | test-only | Requires `datahoraservidor` for window ratio |
| R-07 MUDANCA_LINHA | test-only | Requires temporal ordering by `datahoraservidor` |
| R-08 VEL_INVALIDA | universal | Field `velocidade` — no timestamp needed |
| R-09 VEL_IMPLICITA_IMPOSSIVEL | test-only | Requires sequential timestamps between rows |
| R-10 DISCREPANCIA_VEL | test-only | Requires sequential timestamps for implied velocity |
| R-11 SALTO_GEOGRAFICO | test-only | Requires sequential timestamps for displacement rate |
| R-12 TUNEL | test-only | Requires sequential timestamps for heuristic detection |

---

## Decision 8: SQL Verification File Structure

**Decision**: One SQL file per rule in `sql/verify/`. A shared constants header
(`sql/verify/00_constants.sql`) defines all thresholds as `\set` variables to avoid magic numbers.

**Rationale**: Follows the existing convention of numbered SQL files in `sql/` (01–05). The verify
subdirectory keeps them separate from DDL/DML scripts. The constants file enforces the constitution
principle of no magic numbers.
