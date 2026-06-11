# Tasks: Data Cleaning Rules Definition

**Input**: Design documents from `specs/003-data-cleaning-rules/`

**Prerequisites**: plan.md ✅ | spec.md ✅ | research.md ✅ | data-model.md ✅ | quickstart.md ✅

**Organization**: Tasks grouped by user story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1/US2/US3)

---

## Phase 1: Setup

**Purpose**: Create directory structure and constants foundation.

- [X] T001 Create `sql/verify/` directory under `sql/`
- [X] T002 Write `sql/verify/00_constants.sql` — define all Seção 0 thresholds as `\set` variables: `VEL_INVALIDA_KMH=120`, `VEL_IMPLICITA_MS=40`, `SALTO_DIST_M=5000`, `SALTO_INTERVALO_S=60`, `DESVIO_TEMPORAL_GRAVE_S=3600`, `DISCREPANCIA_VEL_KMH=30`, `MUDANCA_LINHA_MAX=3`, `MUDANCA_LINHA_JANELA_H=2`, `HORA_INICIO_OP=8`, `HORA_FIM_OP=22`, `SERVICO_NOTURNO_PCTG=0.30`

---

## Phase 2: Foundational

**Purpose**: Create the catalog skeleton that all user story tasks will populate.

**⚠️ CRITICAL**: US1, US2, and US3 tasks depend on the catalog skeleton existing.

- [X] T003 Create `docs/cleaning_rules_catalog.md` with: title, overview, constants reference table (from `specs/003-data-cleaning-rules/data-model.md`), and empty rule section template showing required fields (Rule ID, EDA Section, Priority, Classification, Dataset Scope, Evidence, Description, Identification Criterion, Recommended Action, Interaction Notes)

**Checkpoint**: Skeleton exists — user story tasks can now proceed.

---

## Phase 3: User Story 1 — Analyst consults the catalog (Priority: P1) 🎯 MVP

**Goal**: Complete 12-rule catalog — readable, standalone, evidence-backed. An analyst can open `docs/cleaning_rules_catalog.md`, read any rule, and understand exactly what was excluded and why.

**Independent Test**: `grep -c "^### R-" docs/cleaning_rules_catalog.md` returns 12; any rule section read in isolation provides name, evidence count+%, EDA section ref, criterion, action, and classification without requiring the notebook.

### Implementation for User Story 1

- [X] T004 [US1] Write catalog sections for R-01 COORD_NULA, R-02 LAT_ZERO, R-03 FORA_BBOX in `docs/cleaning_rules_catalog.md` — include `EDA count = 0 — filtered at ingestion` annotation; criteria: `latitude IS NULL OR longitude IS NULL`, `latitude = 0 OR longitude = 0`, out-of-bbox predicate; Classification: Remover; Scope: universal
- [X] T005 [US1] Write catalog section for R-04 DESVIO_TEMPORAL_GRAVE in `docs/cleaning_rules_catalog.md` — evidence: 100,114 records (0.193%), Seção 4.4; criterion: `ABS(EXTRACT(EPOCH FROM (datahoraservidor - datahora))) > 3600`; Classification: Remover; Scope: test-only
- [X] T006 [US1] Write catalog sections for R-05 FORA_JANELA_OPERACIONAL and R-06 SERVICO_NOTURNO in `docs/cleaning_rules_catalog.md` — R-05: evidence 12,899,857 (24.819%), Seção 4.5, Classification: Manter com ressalva, note R-06 exemption; R-06: evidence 448 vehicles (10.679% fleet), Seção 4.6, Classification: Manter com ressalva, vehicle-level flag; Scope: test-only for both
- [X] T007 [US1] Write catalog section for R-07 MUDANCA_LINHA in `docs/cleaning_rules_catalog.md` — evidence: count pending (DB query failure on `COUNT(DISTINCT) OVER`; criterion fully defined via `MUDANCA_LINHA_MAX=3`, `MUDANCA_LINHA_JANELA_H=2`); Classification: Remover; Scope: test-only
- [X] T008 [US1] Write catalog section for R-08 VEL_INVALIDA in `docs/cleaning_rules_catalog.md` — evidence: 38 records (~0%), Seção 4.8; criterion: `velocidade > 120`; Classification: Remover; Scope: universal
- [X] T009 [US1] Write catalog sections for R-09 VEL_IMPLICITA_IMPOSSIVEL, R-10 DISCREPANCIA_VEL, R-11 SALTO_GEOGRAFICO, R-12 TUNEL in `docs/cleaning_rules_catalog.md` — evidence: 1,250,619 (2.41%), 2,872,444 (5.53%), 42,276 (0.08%), 2,564,817 (4.93%); Seções 4.9–4.12; window-function SQL criteria from plan.md Phase A; Classifications: R-09 Remover, R-10 Manter com ressalva, R-11 Remover (destination record only), R-12 Manter com ressalva; Scope: test-only for all
- [X] T010 [US1] Append Rule Interactions appendix to `docs/cleaning_rules_catalog.md` — document: R-06 exempts vehicle from R-05; R-09 and R-11 co-occurrence (R-09 wins, lower R-ID tie-break); R-11 overridden by R-12 for tunnel corridors
- [X] T011 [US1] Append Priority Table to `docs/cleaning_rules_catalog.md` — 12-row table ordered by NOISE_WEIGHT descending (R-01/R-02 weight=10, R-03 weight=8, R-09/R-11 weight=7, R-04/R-08 weight=6, R-07 weight=5, R-05/R-06 weight=4, R-10 weight=3, R-12 weight=2)
- [X] T012 [US1] Completeness check on `docs/cleaning_rules_catalog.md`: `grep -c "^### R-"` must return 12; scan for any empty mandatory field; confirm R-01/R-02/R-03 have ingestion annotation

**Checkpoint**: User Story 1 complete — catalog readable, standalone, 12 rules fully populated.

---

## Phase 4: User Story 2 — Engineer SQL verification scripts (Priority: P2)

**Goal**: 12 SQL scripts in `sql/verify/` that let an engineer verify each rule's criterion independently against `gps.bus_tracking`. Each script returns a labeled COUNT for comparison against the EDA evidence.

**Independent Test**: Run `psql $DATABASE_URL -f sql/verify/r04_desvio_temporal_grave.sql` — returns ~100,114 (within ±1% of EDA value). Run R-01/R-02/R-03 — return 0.

### Implementation for User Story 2

- [X] T013 [US2] Write `sql/verify/r01_coord_nula.sql`, `sql/verify/r02_lat_zero.sql`, `sql/verify/r03_fora_bbox.sql` — simple predicate SELECTs with labeled COUNT output; expected: 0 each; include `\i sql/verify/00_constants.sql` header
- [X] T014 [P] [US2] Write `sql/verify/r04_desvio_temporal_grave.sql` — query with `ABS(EXTRACT(EPOCH FROM (datahoraservidor - datahora))) > 3600`; filter: `tipo_arquivo IN ('full', 'sem_resposta')`; labeled output "R-04 DESVIO_TEMPORAL_GRAVE — expected ~100114"; include `\i sql/verify/00_constants.sql`
- [X] T015 [P] [US2] Write `sql/verify/r05_fora_janela_operacional.sql` — query with `EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo') NOT BETWEEN :hora_inicio AND :hora_fim - 1`; labeled output "R-05 FORA_JANELA — expected ~12899857"; include `\i sql/verify/00_constants.sql`
- [X] T016 [P] [US2] Write `sql/verify/r06_servico_noturno.sql` — CTE to count per-vehicle off-window ratio, return ordens where ratio > 0.30; labeled output "R-06 SERVICO_NOTURNO vehicles — expected ~448"; include `\i sql/verify/00_constants.sql`
- [X] T017 [P] [US2] Write `sql/verify/r07_mudanca_linha.sql` — self-join approach to count line changes within 2-hour rolling window per `ordem`; labeled output "R-07 MUDANCA_LINHA — count pending EDA confirmation"; include comment noting the `COUNT(DISTINCT) OVER` PostgreSQL limitation
- [X] T018 [P] [US2] Write `sql/verify/r08_vel_invalida.sql` — simple `velocidade > 120` SELECT with labeled COUNT; expected ~38; include `\i sql/verify/00_constants.sql`
- [X] T019 [P] [US2] Write `sql/verify/r09_vel_implicita_impossivel.sql` — window CTE with `LEAD(geom)` and `LEAD(datahoraservidor)` partitioned by `ordem`; implied velocity `dist_m / dt_s > :vel_implicita_ms`; labeled "R-09 VEL_IMPLICITA — expected ~1250619"; include `\i sql/verify/00_constants.sql`
- [X] T020 [P] [US2] Write `sql/verify/r10_discrepancia_vel.sql` — window CTE for implied velocity in km/h, filter `ABS(velocidade - vel_implicita_kmh) > :discrepancia_vel_kmh`; labeled "R-10 DISCREPANCIA_VEL — expected ~2872444"; include `\i sql/verify/00_constants.sql`
- [X] T021 [P] [US2] Write `sql/verify/r11_salto_geografico.sql` — window CTE with `LAG(geom)` and `LAG(datahoraservidor)`, filter `dist_m > :salto_dist_m AND dt_s BETWEEN 0 AND :salto_intervalo_s`; labeled "R-11 SALTO_GEOGRAFICO — expected ~42276"; include `\i sql/verify/00_constants.sql`
- [X] T022 [P] [US2] Write `sql/verify/r12_tunel.sql` — window CTE with gap_s between 30 and 120 AND implied speed ≤ 40 m/s; labeled "R-12 TUNEL — expected ~2564817"; include `\i sql/verify/00_constants.sql`
- [X] T023 [US2] Update each rule section in `docs/cleaning_rules_catalog.md` to add `Verification: sql/verify/rNN_<name>.sql` link (depends on T013–T022)

**Checkpoint**: User Story 2 complete — 12 SQL scripts callable by an engineer to verify criteria without consulting the notebook.

---

## Phase 5: User Story 3 — Reviewer EDA justification audit (Priority: P3)

**Goal**: Every rule in the catalog has a traceable, non-empty Evidence field with count, percentage, and EDA section reference. No rule was created speculatively.

**Independent Test**: Manual audit — for each of the 12 rules, the Evidence field contains a number (or explicit "0 — filtered at ingestion" note), a percentage, and a "Seção N.N" reference. Total rule count = 12.

### Implementation for User Story 3

- [X] T024 [US3] Audit all 12 rule Evidence fields in `docs/cleaning_rules_catalog.md` — verify each has: (a) numeric count or "0 — filtered at ingestion", (b) percentage of 51,976,464, (c) "Seção N.N" reference; add `Dataset Scope: universal / test-only` field if not already present
- [X] T025 [US3] Verify R-01, R-02, R-03 in `docs/cleaning_rules_catalog.md` explicitly state "EDA count = 0 — filtered at ingestion pipeline. Rule retained for auditability and future re-validation."
- [X] T026 [US3] Verify final rule count = 12 in `docs/cleaning_rules_catalog.md` using `grep -c "^### R-"`; verify no `[NEEDS CLARIFICATION]` or `TODO` markers in mandatory fields

**Checkpoint**: All three user stories complete — catalog is readable, verifiable, and fully auditable.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T027 [P] Add "Cleaning Rules Catalog" reference section to `docs/database.md` — one paragraph pointing to `docs/cleaning_rules_catalog.md` as the authoritative source of data quality rules
- [X] T028 [P] Verify `sql/verify/` scripts R-01, R-02, R-03, R-04 against live Docker Compose stack — confirm 0/0/0/~100114 counts match expected values per quickstart.md Scenarios 1–2
- [X] T029 Run quickstart.md Scenario 5 completeness check on `docs/cleaning_rules_catalog.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — start immediately
- **Phase 2 (Foundational)**: Depends on Phase 1 completion (constants file needed as reference)
- **Phase 3 (US1)**: Depends on Phase 2 (catalog skeleton); T005–T011 depend on T004 section order
- **Phase 4 (US2)**: Depends on Phase 1 (`00_constants.sql` must exist); T023 depends on T013–T022
- **Phase 5 (US3)**: Depends on Phase 3 (catalog rules populated); T025–T026 depend on T024
- **Phase 6 (Polish)**: Depends on Phases 3–5 completion

### User Story Dependencies

- **US1 (P1)**: Can start after Phase 2 — no dependency on US2/US3
- **US2 (P2)**: Can start after Phase 1 — no dependency on US1 for script creation; T023 depends on catalog existence
- **US3 (P3)**: Depends on US1 completion (audits the catalog US1 produces)

### Within Phase 4 (SQL Scripts)

T014–T022 write to different files → all can run in parallel. T023 depends on T014–T022 completion.

---

## Parallel Execution Example: Phase 4

```bash
# All SQL verification scripts can be written simultaneously (different files):
Task: "Write sql/verify/r04_desvio_temporal_grave.sql"   # T014
Task: "Write sql/verify/r05_fora_janela_operacional.sql" # T015
Task: "Write sql/verify/r06_servico_noturno.sql"         # T016
Task: "Write sql/verify/r07_mudanca_linha.sql"           # T017
Task: "Write sql/verify/r08_vel_invalida.sql"            # T018
Task: "Write sql/verify/r09_vel_implicita_impossivel.sql"# T019
Task: "Write sql/verify/r10_discrepancia_vel.sql"        # T020
Task: "Write sql/verify/r11_salto_geografico.sql"        # T021
Task: "Write sql/verify/r12_tunel.sql"                   # T022
# After all complete → T023: update catalog with script references
```

---

## Implementation Strategy

### MVP (User Story 1 Only)

1. Phase 1: Create `sql/verify/` directory (T001)
2. Phase 2: Create catalog skeleton (T003)
3. Phase 3: Write all 12 rule sections (T004–T011)
4. Phase 3: Completeness check (T012)
5. **STOP and VALIDATE**: `grep -c "^### R-" docs/cleaning_rules_catalog.md` → 12

### Incremental Delivery

1. Phase 1 + Phase 2: Infrastructure + skeleton
2. Phase 3 (US1): Full 12-rule catalog → readable by analyst
3. Phase 4 (US2): SQL scripts → verifiable by engineer
4. Phase 5 (US3): Audit + evidence check → auditable by reviewer
5. Phase 6: Polish + database.md reference

---

## Notes

- [P] tasks write to different files and can be executed in any order within their phase
- Catalog rule sections (T004–T011) write to the same file — execute sequentially or in a single write pass
- R-07 count is documented as "pending" — this does not block catalog completion (criteria fully defined)
- The `\i sql/verify/00_constants.sql` header in each script requires running scripts via `psql` (not copy-paste execution)
- Training records have no timestamps → test all queries with `tipo_arquivo IN ('full', 'sem_resposta')` for test-only rules
