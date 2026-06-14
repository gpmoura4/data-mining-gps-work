# Phase 1 — Contracts

Feature: 006-route-trajectory-speed. Como é um pipeline de análise interno, os "contratos" são (A) os
schemas das tabelas de resultado e (B) a API Python da lógica de sentido. Cada contrato tem critérios
verificáveis (base dos testes de integração/unitários).

---

## A. Contratos de dados (tabelas de saída, schema `gps`)

### A1. `gps.line_terminal` — US2
- Chave lógica: `(linha, terminal_id)`. `terminal_id ∈ {1,2}`.
- `geom` é Point/4326 válido dentro do bbox do RJ.
- Para linhas radiais com cobertura, **2** terminais; circulares/incertas podem ter 1 com `cobertura_ok=false`.
- **Verificável**: toda linha com `cobertura_ok=true` tem ≥1 terminal cujo `n_paradas ≥ MIN`; nenhum
  terminal coincide com sessão de garagem (>30 min, fora da janela).

### A2. `gps.line_route` — US1
- Chave lógica: `(linha, sentido)`, `sentido ∈ {ida,volta}`.
- `geom` é LineString/4326 com ≥2 pontos; `comprimento_m = ST_Length(geom::geography)` > 0.
- Os extremos da LineString ficam próximos (< raio terminal × k) dos dois `line_terminal` da linha.
- **Verificável**: `cobertura_ok=true` ⇒ `n_viagens ≥ MIN_VIAGENS_ROTA` e a rota não passa por células
  de garagem conhecidas.

### A3. `gps.vehicle_direction` — US3
- Intervalos por `(ordem, linha)` não se sobrepõem e cobrem a faixa temporal observada do veículo na linha.
- `sentido` alterna entre intervalos adjacentes do mesmo (ordem, linha) (sem dois `ida` seguidos sem
  passar por terminal).
- **Verificável**: para um veículo de exemplo, a sequência de `sentido` alterna a cada chegada de
  terminal; o sentido de um ping = intervalo que contém seu `datahoraservidor`.

### A4. `gps.speed_model` — US4
- Chave lógica: `(linha, sentido, seg_idx)`. `dist_ini_m < dist_fim_m`; `seg_idx = floor(dist_ini_m/SEG_LEN)`.
- `vel_media_kmh` em faixa plausível (0–120) quando `cobertura_ok=true`.
- `cobertura_ok=false ⇔ n_amostras < MIN_AMOSTRAS_SEG`.
- **Verificável**: distâncias calculadas via `geography`/`ST_LineLocatePoint` (nunca cartesiano);
  Σ(comprimento_seg / vel_media) ≈ tempo real de viagem observado dentro de margem.

---

## B. Contrato da API Python — `src/routes/direction.py` (US3)

Função pura (testável sem DB) que aplica a máquina de estado de sentido a uma trajetória.

```python
def assign_direction(
    pings: pd.DataFrame,          # colunas: ts, dist_na_rota_m (0..comprimento), perto_terminal: int|None
    *,
    raio_terminal_m: float,
    dwell_min_s: float,
) -> pd.Series:                   # sentido por ping: "ida" | "volta"
    ...
```

**Contrato**:
- Entrada ordenada por `ts` (ascendente) de UM (veículo, linha).
- Inicializa o sentido pelo terminal mais próximo do 1º ping (ou pelo gradiente de `dist_na_rota_m`).
- Inverte o sentido **apenas** ao confirmar chegada a um terminal (entra no raio + permanece ≥ dwell) —
  histerese para não oscilar.
- Saída: mesma indexação da entrada, valores em `{"ida","volta"}`, sem `NaN`.

**Casos de teste (unit, sem DB)**:
1. Série A→B→A: produz `ida...` depois `volta...`, uma única virada em cada terminal.
2. Oscilação curta perto do terminal (sem dwell): **não** inverte (histerese).
3. Linha circular (um terminal): degenera para um sentido + flag (não lança exceção).

---

## C. Contrato de execução (SQL)

- Scripts em `sql/routes/*.sql` rodam com `work_mem` moderado, `max_parallel_workers_per_gather=0`,
  `jit=off` (OOM-safe). Parametrizáveis pelo corpus (`gps.clean_sample` p/ dev, `gps.gps_clean` p/ final).
- Idempotentes: `DROP ... IF EXISTS` + recriação; resultados pequenos (MB).
- Nenhuma distância calculada como diferença cartesiana de lat/lon (grep proíbe `latitude - `/`longitude - `
  em contexto de distância) — checagem de revisão.
