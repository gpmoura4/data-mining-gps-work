# Contracts: Re-baseline Evidence & Filters

**Feature**: 005-rebaseline-new-data | **Phase 1 Output**

---

## Contract 1 — Centralized corpus filter

**Definition** (in `sql/verify/00_constants.sql`):

```sql
-- Corpus de evidência (leakage-safe): apenas o conjunto de treino rotulado.
-- Para incluir o conjunto de teste, adicione ',''testes sem resposta''' aqui (1 edição).
\set DATASET_TEMPORAL '''treino'''
```

**Usage** (in each temporal verify script, replacing the old literal):

```sql
-- antes:  WHERE tipo_arquivo IN ('full', 'sem_resposta')
-- depois: WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
```

**Guarantees**:
- Changing the single `\set` value changes the corpus for **all** temporal scripts (r04, r05, r06,
  r07, r09, r10, r11, r12, r13) — no per-script edit (SC-002).
- No verify script contains the retired literals `full`, `training`, or `sem_resposta` (SC-001).
- Universal scripts (r01, r02, r03, r08) carry no corpus filter and are unchanged.

---

## Contract 2 — Verify script output (unchanged shape, refreshed numbers)

Each `sql/verify/r*.sql` keeps its three-column contract:

```text
        rule         |  count  |     expected
---------------------+---------+-------------------
 R-NN NAME           | <int>   | ~<new_count> expected
```

**Guarantees**:
- The `rule` label and column shape are unchanged (UX contract).
- `count` is drawn from the re-ingested DB over the `treino` corpus.
- The `expected` annotation is refreshed to the new measured value.
- Window-function rules (R-09–R-13) match within ±1%; others match exactly (or remain 0 for
  pipeline-pre-filtered rules r01–r03).

---

## Contract 3 — Catalog evidence (value-only refresh)

For every rule in `docs/cleaning_rules_catalog.md`:

```text
| **Evidence** | <new_count> records (<new_pct>%) — <new dataset reference> |
```

**Guarantees**:
- Only the Evidence line changes; Criterion, Classification, Priority, Interaction notes are
  byte-for-byte unchanged (FR-004).
- The header "Total records" reflects the new corpus total.
- Each Evidence figure equals the corresponding verify script's `count` within tolerance (SC-003)
  and is consistent with the EDA's regenerated category count (SC-005).

---

## Contract 4 — Guard test (DB-free)

`tests/unit/test_no_retired_labels.py`:

```text
- asserts no file in sql/verify/ contains a tipo_arquivo literal of 'full' | 'training' | 'sem_resposta'
- asserts every temporal verify script references :DATASET_TEMPORAL (not an inline label list)
```

**Guarantees**: SC-001 and SC-002 are locked against regression; runs without a database.

---

## Contract 5 — Measurement gate

Before any measurement step (EDA re-run, verify re-run, catalog refresh):

```sql
-- the full dataset is loaded and indexes recreated
SELECT COUNT(*) FROM gps.bus_tracking;                 -- ~174.5M, stable (load finished)
SELECT COUNT(*) FROM pg_indexes WHERE tablename='bus_tracking';  -- secondary indexes present again
```

**Guarantee**: measurements are taken only on the fully-loaded, fully-indexed DB (FR-007, SC-006).
