---
description: "Task list for Route/Terminal/Direction/Speed reconstruction (5.2–5.6)"
---

# Tasks: Reconstrução de Trajetos, Pontos Finais, Sentido e Modelo de Velocidade

**Input**: Design documents from `specs/006-route-trajectory-speed/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/route-speed-contracts.md](contracts/route-speed-contracts.md), [quickstart.md](quickstart.md)

**Tests**: INCLUDED — constituição (Princípio II) exige integração contra PostGIS real; a lógica pura
(máquina de sentido, binning por distância) tem unitários sem DB.

**Corpus**: desenvolver sobre `gps.clean_sample` (rápido); rodar o final sobre `gps.gps_clean`.
Toda passada SQL usa preâmbulo OOM-safe: `SET work_mem='256MB'; SET max_parallel_workers_per_gather=0; SET jit=off;`
Distâncias sempre WGS84/esfera (`geography`/`ST_DistanceSphere`/`ST_LineLocatePoint`) — nunca cartesiano (FR-008).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: parallelizable (different files, no dependency)
- Caminhos relativos à raiz do repo.

---

## Phase 1: Setup

- [X] T001 Criar a estrutura de diretórios da feature: `src/routes/__init__.py`, `sql/routes/.gitkeep`, `tests/integration/` (já existe) e garantir `tests/unit/` presente.
- [X] T002 [P] Criar `src/routes/config.py` com as constantes nomeadas (type hints) de [data-model.md](data-model.md): `TERMINAL_DWELL_MIN_S=600`, `TERMINAL_DWELL_MAX_S=1800`, `TERMINAL_RAIO_M=150`, `TERMINAL_GRID_M=200`, `SEGMENTO_LEN_M=1000`, `ROTA_FRAC_BINS=200`, `MIN_AMOSTRAS_SEG=30`, `MIN_VIAGENS_ROTA=5`, e o nome do corpus (`CORPUS = "gps.clean_sample"`).

---

## Phase 2: Foundational (Blocking Prerequisite)

**Purpose**: confirmar a entrada e fixar o helper de execução OOM-safe.

- [X] T003 Gate-check: confirmar que `gps.clean_sample` e `gps.gps_clean` existem e têm linhas (`SELECT count(*)`); abortar com mensagem clara se ausentes (pré-requisito das specs 004/005/clean).
- [X] T004 [P] Em `src/routes/__init__.py` (ou `src/routes/db.py`), criar helper de conexão que aplica o preâmbulo OOM-safe e `search_path=gps,public`, reaproveitando `src.config.db_config` (sem ORM, raw SQL).

**Checkpoint**: entrada validada; helpers prontos.

---

## Phase 3: User Story 2 — Pontos finais (Priority: P1) 🎯 MVP (executar antes do trajeto)

**Goal**: produzir `gps.line_terminal` com os pontos finais (paradas 10–30 min, em janela) por linha. *(5.4)*

**Independent Test**: linhas radiais retornam 2 terminais coincidentes com os extremos do trajeto; nenhum
terminal coincide com garagem (>30 min fora da janela).

### Tests for User Story 2 ⚠️

- [X] T005 [P] [US2] Escrever `tests/integration/test_routes_speed.py::test_terminals` (PostGIS real): após rodar `01_terminals.sql` numa linha de exemplo, asserir 1–2 terminais com `geom` no bbox do RJ, `n_paradas ≥ 1`, e que nenhum terminal cai em sessão de garagem.

### Implementation for User Story 2

- [X] T006 [US2] Criar `sql/routes/01_terminals.sql`: detectar sessões estacionárias (pings consecutivos dentro de `TERMINAL_RAIO_M` via `ST_DistanceSphere`, partição `(ordem) ORDER BY datahoraservidor`), filtrar duração ∈ [`TERMINAL_DWELL_MIN_S`,`TERMINAL_DWELL_MAX_S`] **dentro** da janela operacional, agregar centróides por `linha` num grid `TERMINAL_GRID_M`, e materializar os 2 clusters mais frequentes/extremos em `gps.line_terminal` (schema da data-model, com `cobertura_ok`). Idempotente (`DROP TABLE IF EXISTS`).
- [X] T007 [US2] Executar `01_terminals.sql` sobre `gps.clean_sample` (OOM-safe, prefixando `00_constants.sql`); registrar contagem de terminais por linha.
- [X] T008 [US2] Rodar `tests/integration/test_routes_speed.py::test_terminals` → verde.

**Checkpoint**: `gps.line_terminal` disponível (âncoras para trajeto e sentido).

---

## Phase 4: User Story 1 — Trajeto ida/volta por linha (Priority: P1) 🎯 MVP

**Goal**: produzir `gps.line_route` (LineString por linha×sentido, comprimento WGS84, dist. acumulada). *(5.3)*

**Independent Test**: 2 rotas por linha (ida/volta) com comprimento>0, extremos próximos dos terminais, e
inspeção visual (US5) seguindo o corredor sem pontos de garagem/desvio.

**Depends on**: US2 (terminais).

### Tests for User Story 1 ⚠️

- [X] T009 [P] [US1] Adicionar `test_routes_speed.py::test_line_route` (PostGIS real): para a linha de exemplo, asserir 2 sentidos, `ST_NPoints(geom) ≥ 2`, `comprimento_m > 0`, e extremos da LineString a < k·`TERMINAL_RAIO_M` dos terminais.

### Implementation for User Story 1

- [X] T010 [US1] Criar `sql/routes/02_line_route.sql`: segmentar a série de cada veículo em viagens entre terminais (`line_terminal`), rotular ida/volta, binar posições por fração do percurso (`ROTA_FRAC_BINS`), tomar mediana de lat/lon por bin e por sentido, montar `LineString` (`ST_MakeLine` ordenado), calcular `comprimento_m=ST_Length(geom::geography)` e `n_viagens`; `cobertura_ok=false` se `n_viagens < MIN_VIAGENS_ROTA`. Materializar `gps.line_route`. Idempotente.
- [X] T011 [US1] Executar `02_line_route.sql` sobre `gps.clean_sample` (OOM-safe); registrar rotas por linha/sentido.
- [X] T012 [US1] Rodar `test_line_route` → verde.

**Checkpoint**: MVP completo — trajeto + terminais reconstruídos (5.3+5.4).

---

## Phase 5: User Story 3 — Sentido atual por veículo (Priority: P2)

**Goal**: produzir `gps.vehicle_direction` (intervalos de sentido por veículo/linha). *(5.5)*

**Independent Test**: para um veículo de exemplo, o sentido alterna a cada chegada de terminal, sem
oscilação no meio; unitários da máquina de estado verdes.

**Depends on**: US1 (rota, para `dist_na_rota`) e US2 (terminais).

### Tests for User Story 3 ⚠️ (write first)

- [ ] T013 [P] [US3] Escrever `tests/unit/test_direction_state.py` (sem DB) cobrindo o contrato de `assign_direction`: (1) série A→B→A alterna uma vez por terminal; (2) oscilação curta sem dwell **não** inverte (histerese); (3) linha circular degenera sem exceção.

### Implementation for User Story 3

- [ ] T014 [US3] Implementar `src/routes/direction.py::assign_direction(pings, *, raio_terminal_m, dwell_min_s) -> pd.Series` — função pura stateful (type hints), conforme [contracts](contracts/route-speed-contracts.md) §B.
- [ ] T015 [US3] Em `src/routes/direction.py`, adicionar o driver: carregar pings limpos por (ordem, linha) com `dist_na_rota` (projeção `ST_LineLocatePoint` na `line_route`) e proximidade a `line_terminal`, aplicar `assign_direction`, e materializar `gps.vehicle_direction` (intervalos). Logs `[INFO] [direction] ...`, exit codes significativos.
- [ ] T016 [US3] Executar `uv run python -m src.routes.direction` sobre `gps.clean_sample`; rodar `tests/unit/test_direction_state.py` → verde e spot-check de um veículo (alternância coerente).

**Checkpoint**: sentido rotulado por veículo.

---

## Phase 6: User Story 4 — Modelo de velocidade por segmento (Priority: P2)

**Goal**: produzir `gps.speed_model` (velocidade média por linha×sentido×segmento de 1 km). *(5.6)*

**Independent Test**: velocidades plausíveis (0–120) onde `cobertura_ok`; Σ(comprimento_seg/vel) ≈ tempo
real de viagem; 100% das distâncias WGS84.

**Depends on**: US1 (rota/distância) e US3 (sentido).

### Tests for User Story 4 ⚠️ (write first)

- [ ] T017 [P] [US4] Escrever `tests/unit/test_distance_binning.py` (sem DB): `seg_idx = floor(dist_m/SEGMENTO_LEN_M)`, bordas de segmento, e que a função de distância usada é esférica (não cartesiana) — checagem da fórmula/assinatura.
- [ ] T018 [P] [US4] Adicionar `test_routes_speed.py::test_speed_model` (PostGIS real): para a linha de exemplo, `vel_media_kmh ∈ (0,120]` onde `cobertura_ok`, `cobertura_ok ⇔ n_amostras≥MIN_AMOSTRAS_SEG`, `dist_ini_m<dist_fim_m`.

### Implementation for User Story 4

- [ ] T019 [US4] Criar `sql/routes/03_speed_model.sql`: projetar cada ping na `line_route` (`ST_LineLocatePoint` × `ST_Length(geog)`) para obter `dist_na_rota`, juntar o `sentido` de `vehicle_direction`, calcular velocidade implícita entre pings consecutivos (distância WGS84 / Δt), agregar por `(linha, sentido, seg_idx=floor(dist/SEGMENTO_LEN_M))` → `vel_media_kmh`, `n_amostras`, `cobertura_ok`. Materializar `gps.speed_model`. Idempotente.
- [ ] T020 [US4] Executar `03_speed_model.sql` sobre `gps.clean_sample` (OOM-safe); rodar `test_distance_binning.py` e `test_speed_model` → verde.

**Checkpoint**: modelo de velocidade pronto (insumo das heurísticas).

---

## Phase 7: User Story 5 — Visualização das rotas em mapa (Priority: P3)

**Goal**: notebook com mapas justificando trajetos e limpeza. *(5.2)*

**Independent Test**: o mapa de uma linha mostra polilinha ida/volta + terminais + contraste bruto vs. limpo.

**Depends on**: US1, US2 (e opcionalmente US4 para colorir por velocidade).

- [ ] T021 [US5] Criar `notebooks/routes_speed.ipynb`: conexão OOM-safe; carregar `line_route`, `line_terminal` (e `speed_model`); desenhar com folium a polilinha ida/volta (cores distintas) + marcadores de terminal, por linha selecionável/representativa.
- [ ] T022 [US5] No mesmo notebook, adicionar a camada de **justificativa da limpeza**: amostra de pontos brutos descartados vs. trajeto limpo (contraste antes/depois) sobre o mapa.
- [ ] T023 [US5] Executar o notebook ponta a ponta (`jupyter nbconvert --execute`) sobre `gps.clean_sample`; confirmar mapas gerados sem erro.

**Checkpoint**: 5.2 completo — rotas e limpeza visualizadas.

---

## Phase 8: Polish & Cross-Cutting

- [ ] T024 [P] Rodar o pipeline final (`01→02→03` + `direction`) sobre `gps.gps_clean` (corpus completo) em background, OOM-safe; registrar contagens das 4 tabelas.
- [ ] T025 [P] Documentar em `docs/` (ex.: `docs/routes-speed.md` ou seção no workflow) o que cada tabela contém e como regenerar, ligando às etapas 5.2–5.6.
- [ ] T026 Passe final: `uv run pytest tests/unit/test_direction_state.py tests/unit/test_distance_binning.py tests/integration/test_routes_speed.py -q` → tudo verde; conferir SC-001..SC-007 da spec.

---

## Dependencies & Execution Order

- **Setup (T001–T002)** → **Foundational (T003–T004)** → histórias.
- **US2 (terminais)** antes de **US1 (rota)** — a rota é construída entre terminais (apesar de ambas P1).
- **US3 (sentido)** e **US4 (velocidade)** dependem de US1 (+US2); US4 também usa US3 (sentido).
- **US5 (mapa)** depende de US1+US2 (e opcional US4).
- **Polish (T024–T026)** após as histórias.

Ordem sugerida: T001→T002→T003→T004 → (US2) T005→T006→T007→T008 → (US1) T009→T010→T011→T012 →
(US3) T013→T014→T015→T016 → (US4) T017‖T018→T019→T020 → (US5) T021→T022→T023 → (Polish) T024‖T025→T026.

### Parallel opportunities

- T002 ‖ outras de setup; T005/T009 (testes de stories diferentes) podem ser escritos em paralelo;
  T017 ‖ T018; T024 ‖ T025.

---

## Implementation Strategy

### MVP scope

**US2 + US1** (terminais + trajeto ida/volta) = MVP: já entrega a reconstrução geográfica das linhas
(5.3+5.4), base de tudo. US3 (sentido) e US4 (velocidade) agregam o insumo das heurísticas; US5 (mapa)
comunica/valida.

### Notas

- Itere na `gps.clean_sample` (segundos); rode o corpus completo `gps.gps_clean` só no Polish (T024), em
  background. Resultados materializados são pequenos (MB) → sem risco de disco.
- Lógica congelada das specs anteriores não é alterada; esta feature **consome** o corpus limpo.
