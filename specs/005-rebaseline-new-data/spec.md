# Feature Specification: Re-baseline Evidence & Filters to the Re-ingested Dataset

**Feature Branch**: `005-rebaseline-new-data`

**Created**: 2026-06-11

**Status**: Draft

**Input**: User description: "Re-baseline de auditoria, EDA e regras de limpeza para o novo dataset reingerido — atualizar filtros de `tipo_arquivo` para os novos rótulos (`treino`/`teste`/`testes sem resposta`) e re-medir as evidências, sem reescrever a lógica das regras."

---

## Overview

The re-ingestion (spec 004) reloaded `gps.bus_tracking` with ~174.5M records and changed the
`tipo_arquivo` labels. As a result, the **quantitative evidence** (counts/percentages) and the
**`tipo_arquivo` filters** in the artifacts of specs 001 (data audit), 002 (EDA notebook), and
003 (cleaning rules catalog + `sql/verify/r*.sql`) are now stale: they filter on the retired labels
`full` / `sem_resposta` and cite numbers measured on the discarded dataset.

The **logic is unaffected** — the noise categories and the 13 cleaning rules (with their SQL
criteria) do not change. This feature is a **re-baseline, not a re-derivation**: point the artifacts
at the new labels, re-measure the evidence against the new database, and refresh the cited numbers.

Label mapping (the timestamped/timestamp-less semantics map one-to-one):

| Old label | New label | Has timestamp? |
|-----------|-----------|----------------|
| `full` | `treino` | yes |
| `sem_resposta` | `testes sem resposta` | yes |
| `training` | `teste` | no |

The training corpus is now `treino`; evidence is re-baselined on it (leakage-safe), and the same
deterministic rules apply to the other timestamped set (`testes sem resposta`) when needed.

**Out of scope**: building the `gps_clean` table (future spec) and any change to rule logic/criteria.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Cleaning-rules evidence and filters match the new dataset (Priority: P1)

A reviewer opens the cleaning rules catalog (003) and runs the verification scripts. The scripts
filter on the **current** labels and return counts consistent with the **current** ~174.5M-record
database; the catalog's cited evidence numbers reflect those fresh measurements.

**Why this priority**: The catalog is the authoritative source for the future `gps_clean` build.
While its filters say `full`/`sem_resposta`, every script returns wrong/empty results and the cited
numbers are fiction. This is the core value of the feature.

**Independent Test**: Run each `sql/verify/r*.sql` against the new DB; every script executes without
referencing retired labels and returns a non-error count; the catalog's evidence figures match the
re-measured counts (within the established ±1% window-function tolerance).

**Acceptance Scenarios**:

1. **Given** the verification scripts, **When** they are executed against the new database,
   **Then** none filters on `full`, `training`, or `sem_resposta`, and each returns a count drawn
   from the new data.
2. **Given** the catalog (`docs/cleaning_rules_catalog.md`), **When** a reviewer reads each rule's
   Evidence field, **Then** the count/percentage matches the freshly re-measured value and cites the
   new dataset (not the discarded one).
3. **Given** a rule classified "Remover", **When** its criterion is re-measured, **Then** the catalog
   records the new count and the rule's logic/criterion text is unchanged.

---

### User Story 2 — The dataset filter is defined once (Priority: P1)

The label set used to select the analysis corpus is defined in a **single** place and referenced by
all verification scripts, so a future re-ingestion (or label change) requires editing one location,
not every script.

**Why this priority**: The pain that created this feature was the filter being hard-coded in ~9
scripts. Centralizing it removes the recurring rework permanently and is cheap to do during this
re-baseline.

**Independent Test**: Change the centralized filter definition to a different label and confirm all
verification scripts pick up the change without per-script edits.

**Acceptance Scenarios**:

1. **Given** the verification scripts, **When** the dataset filter changes in the single shared
   definition, **Then** every script reflects the new filter with no other edits.
2. **Given** a new reviewer, **When** they look for "which records the rules are measured on",
   **Then** they find a single authoritative definition rather than repeated literals.

---

### User Story 3 — The EDA evidence source is regenerated (Priority: P2)

The EDA (002), which is the source of the catalog's evidence figures, is re-executed against the new
database with the corrected corpus selection, regenerating the per-category counts.

**Why this priority**: The catalog's numbers ultimately trace to the EDA. Refreshing the catalog
(US1) is only fully trustworthy when the EDA that justifies it has also been re-run on the new data.
P2 because US1's verification scripts can re-measure independently, but the EDA is the documented
provenance.

**Independent Test**: Re-run the EDA against the new DB; it completes without referencing retired
labels and produces per-noise-category counts for the new corpus.

**Acceptance Scenarios**:

1. **Given** the EDA, **When** it is executed against the new database, **Then** it selects the
   corpus by the new labels and outputs refreshed counts per noise category (4.1–4.12).
2. **Given** the refreshed EDA outputs, **When** they are compared to the catalog (US1), **Then** the
   catalog's evidence figures are consistent with the EDA's.

---

### User Story 4 — Data-audit headline figures refreshed (Priority: P3, optional)

The data-audit document (001) has its headline quantities refreshed to the new dataset. The noise
categories and detection strategies are unchanged.

**Why this priority**: The audit is a one-time exploratory document; its categories remain valid and
nothing downstream consumes its exact numbers. Refreshing is nice-to-have, not blocking.

**Independent Test**: The audit's stated totals match the new database for at least the headline
metrics; the category descriptions are unchanged.

**Acceptance Scenarios**:

1. **Given** `docs/data-audit.md`, **When** a reader checks the headline totals, **Then** they
   reflect the new ~174.5M-record dataset, and the qualitative analysis is unchanged.

---

### Edge Cases

- **Heavy re-measurements**: window-function rules (R-09–R-13) over ~174.5M rows are expensive; they
  must be runnable without blocking and may run in the background/parallel.
- **Concurrency with the load**: evidence must be measured only after the re-ingestion has finished,
  not on a partially-loaded table.
- **Rules with EDA count = 0** (coord nula, lat zero, fora bbox): may remain 0 if the pipeline still
  pre-filters them; the re-baseline records the current value, including 0.
- **R-13 GARAGEM amendment**: re-measured like the others; it is sourced from the audit, not the EDA.
- **`teste` (timestamp-less) records**: temporal/sequential rules do not apply to them; the corpus
  selection must exclude them from temporal evidence.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: All verification scripts (`sql/verify/r*.sql`) MUST select the analysis corpus by the
  current labels (`treino`, and `testes sem resposta` where the old logic included `sem_resposta`),
  and MUST NOT reference the retired labels `full` / `training` / `sem_resposta`.
- **FR-002**: The corpus label filter MUST be defined in a single shared location and referenced by
  every verification script (no repeated literal label lists).
- **FR-003**: Each cleaning rule's Evidence (count + percentage) in the catalog MUST be updated to
  the value re-measured against the new database, and MUST cite the new dataset.
- **FR-004**: Rule logic, criteria, classifications, and priorities MUST remain unchanged — only
  evidence numbers and corpus filters are updated.
- **FR-005**: The evidence baseline MUST be measured on the training corpus (`treino`) to avoid
  leakage into later heuristic development; the same deterministic rules remain applicable to other
  timestamped sets.
- **FR-006**: The EDA MUST be re-executed against the new database with the corrected corpus
  selection, regenerating per-noise-category counts that the catalog can cite.
- **FR-007**: Evidence MUST be measured only after the re-ingestion of the full dataset has
  completed (not on a partial load), and the total record count MUST be confirmed beforehand.
- **FR-008**: Re-measurement of the heavy window-function rules MUST be feasible without blocking the
  workflow (e.g., background/parallel execution is acceptable).
- **FR-009**: The data-audit headline figures (001) SHOULD be refreshed to the new dataset; this is
  optional and low priority, and MUST NOT change the audit's noise categories or strategies.
- **FR-010**: Any document previously marking artifacts as "stale after re-ingest" MUST be updated to
  reflect that the re-baseline has been applied.

### Key Entities *(include if feature involves data)*

- **Cleaning Rule Evidence**: The count + percentage + dataset reference attached to each rule.
  Re-measured; the only mutable part of a rule in this feature.
- **Corpus Filter**: The single shared definition of which `tipo_arquivo` labels the rules are
  measured on (`treino`, plus `testes sem resposta` where applicable).
- **Noise Category Count**: The per-category figure (4.1–4.12) produced by the EDA, the provenance
  of the catalog evidence.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Zero verification scripts reference the retired labels (`full` / `training` /
  `sem_resposta`); all reference the centralized corpus filter.
- **SC-002**: Changing the centralized corpus filter in one place propagates to 100% of the
  verification scripts with no other edits.
- **SC-003**: 100% of the catalog's rules have an Evidence figure that matches the re-measured count
  from the new database within the established tolerance (±1% for window-function rules).
- **SC-004**: The EDA re-runs to completion against the new database and emits a refreshed count for
  each of the 12 noise categories (4.1–4.12).
- **SC-005**: The catalog's cited numbers and the refreshed EDA outputs are mutually consistent.
- **SC-006**: All re-measurements are taken against the fully-loaded new database (total record
  count confirmed first), not a partial load.

---

## Assumptions

- The re-ingestion (spec 004) has completed (or will complete) before evidence is measured; the
  total record count (~174.5M) is confirmed first.
- The evidence baseline is the training corpus `treino`. `testes sem resposta` shares the complete
  (timestamped) structure and the same deterministic rules apply to it when needed, but it is not
  part of the leakage-safe evidence baseline. `teste` is timestamp-less and excluded from temporal
  evidence.
- The label mapping is one-to-one: `full`→`treino`, `sem_resposta`→`testes sem resposta`,
  `training`→`teste`.
- Rule logic, SQL criteria, classifications, and priorities are frozen; only evidence numbers and
  corpus filters change. The R-13 GARAGEM amendment is re-measured like the others.
- The centralized corpus filter lives alongside the existing shared thresholds used by the
  verification scripts, so it is loaded the same way they already load shared constants.
- Data-audit (001) refresh is optional and limited to headline figures.
- This feature does not build `gps_clean` and does not alter the ingestion pipeline.
