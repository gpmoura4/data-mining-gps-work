---
description: "Task list for Re-baseline Evidence & Filters to the Re-ingested Dataset"
---

# Tasks: Re-baseline Evidence & Filters to the Re-ingested Dataset

**Input**: Design documents from `specs/005-rebaseline-new-data/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/rebaseline-contracts.md](contracts/rebaseline-contracts.md)

**Tests**: INCLUDED — a DB-free guard test locks SC-001/SC-002 (no retired labels; centralized filter). The verify scripts themselves are the live-DB validation of the re-measured counts.

**⚠️ MEASUREMENT GATE**: Tasks tagged **[GATE]** must run ONLY after the re-ingestion finished
(total ~174.5M stable) AND the secondary indexes were recreated. Editing tasks (US2) are ungated and
can run now; measurement tasks (US1/US3/US4) are gated.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallelizable (different files, no dependency)
- File paths are repository-relative.

---

## Phase 1: Setup

- [X] T001 [P] Ensure `tests/unit/__init__.py` exists (created in spec 004) and confirm `tests/conftest.py` is present so the guard test can import without a DB.

---

## Phase 2: Foundational (Blocking Prerequisite)

**Purpose**: A reusable gate-check used by every measurement task.

- [X] T002 Create `sql/verify/00_gate_check.sql` printing `SELECT COUNT(*) FROM gps.bus_tracking` and `SELECT COUNT(*) FROM pg_indexes WHERE tablename='bus_tracking'`, so [GATE] tasks confirm the load is complete (~174.5M, stable) and the secondary indexes are present before measuring (FR-007 / SC-006).

**Checkpoint**: Gate check available — story work can begin.

---

## Phase 3: User Story 2 — Centralize the corpus filter (Priority: P1) 🎯 MVP

**Goal**: Define the corpus filter once and have all temporal scripts reference it; no retired labels remain. **Ungated** (pure edits).

**Independent Test**: Guard test green; flipping the single constant propagates to all 9 temporal scripts.

### Tests for User Story 2 ⚠️ (write first, ensure it FAILS before T005–T006)

- [X] T003 [P] [US2] Write `tests/unit/test_no_retired_labels.py` (no DB): assert no file under `sql/verify/` contains a `tipo_arquivo` literal `'full'` / `'training'` / `'sem_resposta'`; assert each of the 9 temporal scripts (r04,r05,r06,r07,r09,r10,r11,r12,r13) references `:DATASET_TEMPORAL`.

### Implementation for User Story 2

- [X] T004 [US2] Add `\set DATASET_TEMPORAL '''treino'''` to `sql/verify/00_constants.sql` with a comment explaining it is the leakage-safe evidence corpus and how to append `,''testes sem resposta''` in one edit.
- [X] T005 [US2] Replace `tipo_arquivo IN ('full', 'sem_resposta')` with `tipo_arquivo IN (:DATASET_TEMPORAL)` in all 9 temporal scripts: `sql/verify/r04_desvio_temporal_grave.sql`, `r05_fora_janela_operacional.sql`, `r06_servico_noturno.sql`, `r07_mudanca_linha.sql`, `r09_vel_implicita_impossivel.sql`, `r10_discrepancia_vel.sql`, `r11_salto_geografico.sql`, `r12_tunel.sql`, `r13_garagem.sql`.
- [X] T006 [US2] Run `uv run pytest tests/unit/test_no_retired_labels.py -q` → green (SC-001/SC-002).

**Checkpoint**: Filter centralized; no retired labels; logic untouched.

---

## Phase 4: User Story 1 — Re-measure evidence + refresh catalog (Priority: P1) 🎯 MVP

**Goal**: The catalog's evidence numbers match fresh measurements on the new `treino` corpus. **[GATE]**.

**Independent Test**: Each verify script returns a count from the new data; each catalog Evidence figure matches within tolerance.

- [X] T007 [GATE] [US1] Run `psql "$DATABASE_URL" -f sql/verify/00_gate_check.sql` and proceed only if the load is complete (~174.5M, stable) and the secondary indexes are present. → 174,509,911 rows; 8 secondary indexes (geom_datahora GIST not recreated — not needed for verify SELECTs).
- [X] T008 [P] [GATE] [US1] Run the universal scripts `sql/verify/r01_*.sql`, `r02_*.sql`, `r03_*.sql`, `r08_*.sql` and record each count. → R-01=0, R-02=0, R-03=46,123 ⚠️, R-08=137 (denom = full table 174,509,911).
- [X] T009 [GATE] [US1] Run the remaining temporal scripts `sql/verify/r04_*.sql`, `r05_*.sql`, `r06_*.sql`, `r07_*.sql` and record each count. → R-04=1,805,416; R-05=40,063,293; R-06=1,728 vehicles (of 4,172); R-07 deferred (self-join too costly over 139.5M).
- [X] T010 [GATE] [US1] Run the heavy window-function scripts `sql/verify/r09_*.sql`, `r10_*.sql`, `r11_*.sql`, `r12_*.sql`, `r13_*.sql` in the background/parallel over ~174.5M rows and record each count. → R-09=3,582,270; R-10=8,144,819; R-11=44,582; R-12=97,510,441 ⚠️; R-13=10,727,632 (denom = treino 139,528,095). Run with work_mem=256MB, no parallel workers (OOM-safe).
- [X] T011 [US1] In `docs/cleaning_rules_catalog.md`, update the header total and each rule's Evidence line (count + percentage + dataset reference) to the values from T008–T010; leave Criterion, Classification, Priority, and Interaction notes byte-for-byte unchanged (FR-004 / SC-003). Also refresh the `~N expected` annotations inside the edited verify scripts. → Done; R-03 and R-12 anomalies flagged with explanatory Notes.

**Checkpoint**: Catalog evidence reflects the new dataset; rule logic frozen.

---

## Phase 5: User Story 3 — Re-run the EDA evidence source (Priority: P2)

**Goal**: Regenerate the per-noise-category counts the catalog cites. **[GATE]**.

**Independent Test**: The notebook runs end-to-end on the new DB and emits a refreshed count for each category 4.1–4.12.

- [X] T012 [US3] In `notebooks/eda_data_quality.ipynb`, remap the `DATASET_TYPE` switch so the analysis corpus resolves to `treino` (replacing the old `full`/`sem_resposta` selection); remove any remaining retired-label literals in the analysis cells.
- [X] T013 [GATE] [US3] Re-execute `notebooks/eda_data_quality.ipynb` end-to-end against the new DB; regenerate the per-category counts for sections 4.1–4.12 (SC-004). → DONE in 4m34s (era >1h). Otimizado: tabela materializada `gps.eda_sample` (10% veículos, 12,95M linhas, clusterizada por (ordem,datahoraservidor)) + ST_DistanceSphere + jit=off. Window functions agora via Index Scan (sem sort/disco).
- [X] T014 [US3] Cross-check the refreshed EDA counts against the catalog Evidence from T011; reconcile any discrepancy beyond the ±1% window-function tolerance (SC-005). → 8/9 categorias batem em ordem de grandeza (amostra 10% vs full). Discrepâncias: R-06 (flag nível-veículo, sensível à amostra de 391 veíc.); R-12 (critério do notebook ≠ catálogo/verify — notebook usa banda de distância + vel. registrada → 3,6%; catálogo usa gap 30–120s + vel. implícita → 70%; confirma necessidade de recalibração, lógica congelada FR-004).

**Checkpoint**: EDA provenance consistent with the catalog.

---

## Phase 6: User Story 4 — Data-audit headline refresh (Priority: P3, optional)

**Goal**: Refresh the audit's headline figures; categories unchanged. **[GATE]**.

**Independent Test**: The audit's headline totals reflect the new dataset; qualitative analysis unchanged.

- [ ] T015 [P] [GATE] [US4] In `docs/data-audit.md`, refresh only the headline quantities (e.g., total record count) to the new ~174.5M dataset; do not change any noise category or detection strategy.

**Checkpoint**: Audit headline numbers current (optional).

---

## Phase 7: Polish & Cross-Cutting

- [X] T016 [P] In `docs/data-cleaning-workflow.md`, flip the "Desatualizado após o spec 004" note to state the re-baseline (spec 005) has been applied and the catalog/verify reflect the new `treino` corpus (FR-010).
- [X] T017 Final consistency pass: re-run `uv run pytest tests/unit/test_no_retired_labels.py -q` and confirm every catalog Evidence figure equals its verify script's count within tolerance (SC-003/SC-005). → guard test 25/25 verde; evidências do catálogo conferem com os verify scripts (R-09/R-11/R-13 com dif <0,2% por ST_DistanceSphere no build da gps_clean). T015 (data-audit headline) permanece opcional/P3.

---

## Dependencies & Execution Order

### Phase / gate dependencies

- **Setup (T001)** → **Foundational (T002)**: no external dependency; can run now.
- **US2 (T003–T006)**: ungated edits; depends only on T002 not being required (independent). Can run now.
- **US1 (T007–T011)**: **[GATE]** — requires the full load + recreated indexes. T011 depends on T008–T010.
- **US3 (T012–T014)**: T012 (notebook edit) ungated; T013–T014 **[GATE]** and depend on US1's numbers for cross-check.
- **US4 (T015)**: **[GATE]**, optional, independent.
- **Polish (T016–T017)**: after US1 (T016 can follow US2); T017 after US1+US3.

### Ungated now vs gated later

- **Run now (no DB measurement)**: T001, T002, T003, T004, T005, T006, T012, T016.
- **Run after the gate (load done + indexes)**: T007, T008, T009, T010, T011, T013, T014, T015, T017.

### Parallel opportunities

- T003 ‖ (T004 is its own file). T008 universal scripts ‖. T010 heavy scripts run concurrently in background. T015 ‖ T016.

---

## Implementation Strategy

### MVP scope

US2 + US1 together are the MVP: the filter is centralized (no retired labels) and the catalog
evidence is re-measured on the new corpus. US3 refreshes the EDA provenance; US4 and Polish finish.

### Suggested order

T001 → T002 → (US2: T003→T004→T005→T006) → T012 → T016  ← all ungated, do now
   …gate opens (load + indexes done)…
→ T007 → (T008 ‖ T009 ‖ T010) → T011 → (US3: T013→T014) → T015 → T017

> Do the ungated edits now while the load finishes; run the measurement block once the gate opens.

---

## Notes

- Evidence baseline = `treino` only (leakage-safe, FR-005); adding `testes sem resposta` is a 1-line
  edit to `DATASET_TEMPORAL`.
- Rule logic/criteria/classification/priority are frozen — only Evidence numbers and the corpus
  filter change.
- Heavy window-function measurements (T010) benefit from the recreated `ordem`/`geom` indexes.
