# Feature Specification: Data Cleaning Rules Definition

**Feature Branch**: `003-data-cleaning-rules`

**Created**: 2026-06-07

**Status**: Draft

---

## Overview

Define a formal catalog of data quality rules derived from the findings in
`notebooks/eda_data_quality.ipynb` (executed with `DATASET_TYPE=test`). Each rule maps one or more
detected quality issues to a deterministic action, forming the single authoritative source for
constructing the `gps_clean` table.

The core catalog contains 12 rules (R-01–R-12), one per EDA noise category (Seções 4.1–4.12). One
additional rule, **R-13 GARAGEM**, is included as a post-EDA amendment sourced from
`docs/data-audit.md` Seção 6.2 and quantified by a direct DB query, bringing the total to 13.

No rule may exist without a quantified evidence reference — either from the EDA (R-01–R-12) or, for
the R-13 amendment, from the garage analysis in `docs/data-audit.md` plus a direct DB measurement.

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Analyst consults the catalog to understand which records are removed (Priority: P1)

A data analyst or ML engineer wants to understand exactly what was excluded from the clean table and
why. They open the catalog, find each rule by name, read the evidence from the EDA, and can
independently verify the criterion against `gps.bus_tracking`.

**Why this priority**: The catalog is the only artifact that bridges raw data → clean data. Without
it, `gps_clean` is a black box.

**Independent Test**: Given the catalog exists, a reader can take any rule's identification
criterion, execute it as a SQL query against `gps.bus_tracking`, and reproduce the count cited in
the EDA evidence.

**Acceptance Scenarios**:

1. **Given** the catalog rule `R-07 DESVIO_TEMPORAL_GRAVE`, **When** a reader runs the rule's
   criterion SQL against `gps.bus_tracking WHERE tipo_arquivo IN ('full', 'sem_resposta')`,
   **Then** the result count matches the EDA figure of 100,114 records (0.193%).

2. **Given** the catalog rule `R-11 FORA_JANELA_OPERACIONAL`, **When** a reader checks the
   classification, **Then** the rule is marked "Manter com ressalva" with the EDA figure of
   12,899,857 records (24.819%) and the night-service condition is explicitly documented.

3. **Given** rules `R-01`, `R-02`, `R-03` (coordenadas nulas, latitude zero, fora do bbox),
   **When** a reader inspects them, **Then** each shows EDA count = 0 and is annotated as
   "filtered at ingestion — rule retained for documentation and future re-validation."

---

### User Story 2 — Engineer implements `gps_clean` using the catalog as the single source of truth (Priority: P2)

An engineer building the `gps_clean` table opens the catalog, reads each rule's criterion and
action, and translates each rule into a SQL `WHERE` clause or `UPDATE` statement — with no
ambiguity about which records to include, exclude, or flag.

**Why this priority**: Without unambiguous criteria, the engineer must re-interpret EDA outputs,
introducing implementation drift.

**Independent Test**: Every rule's criterion section contains a formulation precise enough to
be written as a single SQL predicate or set of predicates.

**Acceptance Scenarios**:

1. **Given** rule `R-09 SERVICO_NOTURNO`, **When** an engineer reads the criterion,
   **Then** they can write the exact SQL to identify vehicles with > 30% of pings outside
   08:00–22:00 (America/Sao_Paulo) without consulting the notebook.

2. **Given** rule `R-13 SALTO_GEOGRAFICO`, **When** an engineer reads the criterion,
   **Then** they can write a window-function SQL using `ST_Distance`, `EXTRACT(EPOCH ...)`,
   threshold 5,000 m / 60 s without consulting the notebook.

---

### User Story 3 — Reviewer validates that every rule has a quantified EDA justification (Priority: P3)

A technical reviewer auditing the data pipeline checks that no rule was added speculatively —
every rule must cite a count, percentage, and the notebook section where the evidence was generated.

**Why this priority**: Prevents rule bloat and keeps the catalog traceable to its evidence base.

**Independent Test**: For each rule, the "Evidence" field contains a non-zero count (or an
explicit "0 — filtered at ingestion" note), a percentage, and a reference to the EDA section.

**Acceptance Scenarios**:

1. **Given** any rule in the catalog, **When** a reviewer reads it, **Then** the "Evidence"
   field references a specific EDA section (e.g., "Seção 4.5") and includes at least one
   numeric figure from that section.

2. **Given** the full catalog, **When** a reviewer counts the rules, **Then** the total equals
   13 — 12 EDA noise categories (R-01–R-12) plus the R-13 GARAGEM amendment. R-13 cites
   `docs/data-audit.md` Seção 6.2 and a direct DB count instead of an EDA section.

---

### Edge Cases

- What happens when a record matches multiple rules (e.g., `R-15 VEL_IMPLICITA_IMPOSSIVEL` and
  `R-13 SALTO_GEOGRAFICO` can co-occur)? Rule priority and ordering must be defined.
- How should rules `R-09 SERVICO_NOTURNO` and `R-11 FORA_JANELA_OPERACIONAL` interact — a vehicle
  classified as noturno is exempt from the fora-da-janela removal criterion.
- Rules with EDA count = 0 (4.1, 4.2, 4.3) are retained for documentation and future
  re-validation after any new ingestion batch. The catalog must be forward-compatible.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The catalog MUST contain exactly one rule per EDA noise category (12 rules,
  R-01–R-12, corresponding to Seções 4.1–4.12 of `eda_data_quality.ipynb`). It MAY additionally
  contain amendment rules that are not EDA noise categories, provided each carries its own
  quantified evidence reference and is explicitly marked as an amendment. The catalog currently
  contains one such amendment, **R-13 GARAGEM** (source: `docs/data-audit.md` Seção 6.2), for a
  total of 13 rules.

- **FR-002**: Each rule MUST include: Name (unique code), Description, Evidence (count +
  percentage + EDA section), Identification Criterion (SQL-expressible predicate), Recommended
  Action, and Classification (Remover / Corrigir / Manter com ressalva).

- **FR-003**: No rule may be created without a quantified evidence reference. For R-01–R-12 this
  is the EDA; for amendment rules (e.g., R-13) it is the cited source document plus a direct DB
  measurement. Rules with count = 0 are retained for documentation purposes with explicit
  annotation.

- **FR-004**: Rules classified as "Remover" MUST specify whether the entire record is dropped or
  only the offending pair (e.g., salto geográfico drops the destination record, not both).

- **FR-005**: Rules that involve sequential/window logic (4.9, 4.10, 4.11, 4.12) MUST specify
  the window partition key (`ordem`), ordering field (`datahoraservidor`), and lookback
  distance/interval thresholds.

- **FR-006**: Rule interactions MUST be documented: when two rules apply to the same record,
  the higher-priority rule takes precedence. Priority is derived from `NOISE_WEIGHTS` in the
  notebook constants.

- **FR-007**: The catalog MUST distinguish between rules applicable to both training and test
  datasets and rules that only apply to the test dataset (temporal rules require
  `datahoraservidor IS NOT NULL`, which excludes training records).

- **FR-008**: The catalog MUST be structured so it can be directly used as input to the
  `gps_clean` table construction task (spec `004-*`), without requiring additional
  interpretation.

### Key Entities

- **Cleaning Rule**: A named, versioned data quality assertion with criterion, action,
  classification, and EDA evidence. Referenced by `Rule ID` (e.g., `R-01`).
- **Noise Category**: One of the 12 problem types identified in EDA Seção 4 (4.1–4.12).
  Each maps to exactly one Cleaning Rule.
- **Classification**: Enum — `Remover` (record excluded from `gps_clean`),
  `Corrigir` (value adjusted), `Manter com ressalva` (retained with noise flag).
- **Rule Priority**: Integer derived from `NOISE_WEIGHTS` notebook constants; used to resolve
  multi-rule conflicts on the same record.
- **Dataset Scope**: `test-only` (requires `datahoraservidor`) or `universal` (applies to
  both train and test).

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The catalog contains 13 rules — 12 EDA noise categories (4.1–4.12, R-01–R-12) with
  no duplicate or missing categories, plus the R-13 GARAGEM amendment, which is explicitly marked
  as non-EDA and carries its own quantified evidence.

- **SC-002**: Every rule's identification criterion can be executed as a SQL query against
  `gps.bus_tracking` and returns a count consistent with the EDA output (within ±1% for
  time-sampled queries).

- **SC-003**: All 12 rules are fully populated — no empty fields in Name, Description,
  Evidence, Criterion, Action, or Classification.

- **SC-004**: Rule priority ordering is unambiguous: given any record that matches multiple
  rules, there is exactly one winning action.

- **SC-005**: The catalog is usable as a standalone document — a reader with no prior context
  can derive the complete `gps_clean` table definition from the catalog alone.

---

## Assumptions

- EDA was executed with `DATASET_TYPE=test` on the full dataset of 51,976,464 records
  covering 26 Apr 2024 – 20 May 2024 (14 days).
- The pipeline already enforces bbox filtering at ingestion (3,344 records rejected). Rules
  4.1, 4.2, 4.3 return count = 0 in the EDA because the pipeline pre-filters them. These
  rules are retained in the catalog for auditability.
- `datahoraservidor` is the authoritative timestamp. `datahora` is used only in Rule `R-07`
  (desvio temporal) as a secondary signal.
- The operational window 08:00–22:00 `America/Sao_Paulo` is the baseline for temporal rules.
  Rules acknowledging night-service vehicles (4.6) treat those vehicles as a separate segment,
  not noise.
- Rule thresholds come directly from the notebook constants defined in Seção 0:
  `VEL_INVALIDA_KMH=120`, `VEL_IMPLICITA_MS=40`, `SALTO_DIST_M=5000`, `SALTO_INTERVALO_S=60`,
  `DESVIO_TEMPORAL_GRAVE_S=3600`, `DISCREPANCIA_VEL_KMH=30`, `MUDANCA_LINHA_MAX=3`,
  `MUDANCA_LINHA_JANELA_H=2`, `HORA_INICIO_OP=8`, `HORA_FIM_OP=22`.
- Sequential rules (4.9, 4.10, 4.11, 4.12) were computed over the date range
  2024-04-01 to 2024-07-01 using a rolling window partitioned by `ordem`.
  Confirmed EDA counts: VEL_IMPLICITA_IMPOSSIVEL=1,250,619 (2.41%),
  DISCREPANCIA_VEL=2,872,444 (5.53%), SALTO_GEOGRAFICO=42,276 (0.08%),
  TUNEL=2,564,817 (4.93%).
- The catalog is version 1.0 and will be updated if EDA is re-run with a new dataset batch.
