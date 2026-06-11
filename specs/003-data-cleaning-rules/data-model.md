# Data Model: Data Cleaning Rules Catalog

**Feature**: 003-data-cleaning-rules | **Phase 1 Output**

---

## Primary Entity: CleaningRule

A single, complete, named rule defining the criterion for identifying and handling one category of
data quality noise in `gps.bus_tracking`.

### Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `rule_id` | string | YES | Unique code, format `R-NN` (R-01 through R-12) |
| `category` | string | YES | Uppercase underscore name (e.g., `COORD_NULA`) |
| `eda_section` | string | YES | EDA notebook section (e.g., `4.1`) |
| `priority` | integer | YES | Conflict resolution rank, derived from `NOISE_WEIGHT` constant |
| `noise_weight` | integer | YES | Raw weight from notebook Seção 0 constants |
| `description` | text | YES | Plain-language description of the quality problem |
| `evidence_count` | integer | YES | Number of affected records in the EDA dataset (0 allowed) |
| `evidence_pct` | decimal | YES | Percentage of test dataset (51,976,464 records) |
| `evidence_note` | text | NO | Annotation for count=0 or pending counts |
| `criterion_sql` | text | YES | SQL predicate identifying affected records; must be executable |
| `action` | text | YES | Specific action: record dropped / field corrected / flag added |
| `classification` | enum | YES | One of: `Remover`, `Corrigir`, `Manter com ressalva` |
| `dataset_scope` | enum | YES | One of: `universal`, `test-only` |
| `interaction_notes` | text | NO | Documents behavior when co-occurring with another rule |

### Invariants

1. `rule_id` is unique across all 12 rules.
2. `category` maps 1:1 to an EDA noise category — no category appears in more than one rule.
3. If `classification = Remover`, the `action` field MUST specify the granularity (record-level or
   row-in-pair), e.g., "Drop the destination record of the jump pair."
4. If `dataset_scope = test-only`, the `criterion_sql` MUST contain a predicate that is
   safe to skip when `datahoraservidor IS NULL` (i.e., training records are never affected).
5. `evidence_count = 0` is valid only for R-01, R-02, R-03 (ingestion pre-filters). All other
   rules must have `evidence_count > 0` or an explicit "pending" annotation.
6. Rules with `interaction_notes` MUST reference the interacting rule by `rule_id`.

---

## Secondary Entity: RuleInteraction

Documents how two rules behave when they match the same record or the same vehicle. Not a separate
file — encoded in the `interaction_notes` field of each participating rule.

### Known Interactions

| Rule A | Rule B | Interaction |
|--------|--------|-------------|
| R-06 SERVICO_NOTURNO | R-05 FORA_JANELA_OPERACIONAL | R-06 exempts the vehicle from R-05. Apply R-06 first; skip R-05 for all records of a noturno vehicle. |
| R-09 VEL_IMPLICITA_IMPOSSIVEL | R-11 SALTO_GEOGRAFICO | Can co-occur (same consecutive pair). R-09 wins (higher weight = 7 vs 7, lower R-ID). Same action (drop destination record). |
| R-11 SALTO_GEOGRAFICO | R-12 TUNEL | Tunnel heuristic (R-12) overrides salto classification — if a jump occurs inside a known tunnel corridor, it is reclassified as a tunnel artifact and marked "Manter com ressalva" instead of "Remover". |

---

## Catalog Structure

The catalog document (`docs/cleaning_rules_catalog.md`) contains one section per rule, in R-01
through R-12 order. Each section follows this template:

```markdown
### R-NN — CATEGORY_NAME

| Field | Value |
|-------|-------|
| **EDA Section** | Seção N.N |
| **Priority** | N (weight: N) |
| **Classification** | Remover / Corrigir / Manter com ressalva |
| **Dataset Scope** | universal / test-only |
| **Evidence** | N records (N.NNN%) — Seção N.N |

**Description**: ...

**Identification Criterion**:
(SQL criterion here)

**Recommended Action**: ...

**Interaction Notes**: ...
```

---

## Constants Reference

All numeric thresholds used in rule criteria are sourced from the notebook Seção 0 constants.
These are also defined in `sql/verify/00_constants.sql`.

| Constant | Value | Used By |
|----------|-------|---------|
| `VEL_INVALIDA_KMH` | 120 | R-08 |
| `VEL_IMPLICITA_MS` | 40 | R-09 |
| `SALTO_DIST_M` | 5000 | R-11 |
| `SALTO_INTERVALO_S` | 60 | R-11 |
| `DESVIO_TEMPORAL_GRAVE_S` | 3600 | R-04 |
| `DISCREPANCIA_VEL_KMH` | 30 | R-10 |
| `MUDANCA_LINHA_MAX` | 3 | R-07 |
| `MUDANCA_LINHA_JANELA_H` | 2 | R-07 |
| `HORA_INICIO_OP` | 8 | R-05, R-06 |
| `HORA_FIM_OP` | 22 | R-05, R-06 |
| `SERVICO_NOTURNO_PCTG` | 0.30 | R-06 |
