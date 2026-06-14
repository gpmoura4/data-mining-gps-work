# Phase 1 — Data Model

Feature: 006-route-trajectory-speed. Entidades e schemas dos artefatos materializados no schema `gps`.
Todas as geometrias em SRID 4326 (WGS84); distâncias/comprimentos sempre em `geography`/esfera.

Entrada (já existente): `gps.gps_clean` (view, corpus limpo) e `gps.clean_sample` (amostra clusterizada).

---

## Entidade 1 — `gps.line_terminal` (US2 / 5.4)

Pontos finais por linha (paradas recorrentes de 10–30 min).

| Coluna | Tipo | Descrição |
|--------|------|-----------|
| `linha` | text | identificador da linha |
| `terminal_id` | smallint | 1 ou 2 (ordem estável por longitude/latitude) |
| `geom` | geometry(Point,4326) | localização aproximada do terminal |
| `n_paradas` | int | nº de sessões de parada 10–30 min que ancoraram o cluster |
| `cobertura_ok` | boolean | false se a detecção foi incerta (FR-011) |

**Regras**: parada 10–30 min **dentro** da janela operacional; > 30 min fora da janela = garagem
(R-13), excluída. Tipicamente 2 terminais por linha; linhas circulares podem ter 1 (sinalizado).

---

## Entidade 2 — `gps.line_route` (US1 / 5.3)

Trajeto aproximado por linha e sentido.

| Coluna | Tipo | Descrição |
|--------|------|-----------|
| `linha` | text | identificador da linha |
| `sentido` | text | `ida` ou `volta` |
| `geom` | geometry(LineString,4326) | polilinha ordenada do percurso aproximado |
| `comprimento_m` | double precision | comprimento WGS84 da rota (`ST_Length(geom::geography)`) |
| `n_viagens` | int | nº de viagens agregadas para construir a rota |
| `cobertura_ok` | boolean | false se histórico insuficiente para traçado confiável (FR-011) |

**Regras**: construída a partir das viagens entre terminais; pontos de garagem/desvio/erro excluídos
(vêm de `gps_clean`, já sem eles). `sentido` define a ordenação (terminal A→B = ida).

---

## Entidade 3 — `gps.vehicle_direction` (US3 / 5.5)

Sentido vigente por posição (rótulo por ping) e/ou intervalos de sentido por (veículo, linha).

Representação por **intervalos** (compacta):

| Coluna | Tipo | Descrição |
|--------|------|-----------|
| `ordem` | text | veículo |
| `linha` | text | linha vigente no intervalo |
| `sentido` | text | `ida` ou `volta` |
| `ts_inicio` | timestamptz | início do intervalo (partida do terminal) |
| `ts_fim` | timestamptz | fim do intervalo (chegada ao próximo terminal) |

**Regras**: estado por (ordem, linha); inverte ao chegar a um terminal (histerese por raio + dwell);
reinicia ao trocar de linha (R-07). O sentido de um ping qualquer = intervalo que contém seu timestamp.

**State transition** (sentido):
```
inicio → [classifica pelo terminal mais próximo / gradiente de distância-na-rota]
ida    → (chega terminal B) → volta
volta  → (chega terminal A) → ida
```

---

## Entidade 4 — `gps.speed_model` (US4 / 5.6)

Modelo de velocidade por segmento da via ao longo do trajeto.

| Coluna | Tipo | Descrição |
|--------|------|-----------|
| `linha` | text | identificador da linha |
| `sentido` | text | `ida` ou `volta` |
| `seg_idx` | int | índice do segmento (`floor(dist_m / SEG_LEN)`) |
| `dist_ini_m` | double precision | início do segmento na rota (m) |
| `dist_fim_m` | double precision | fim do segmento na rota (m) |
| `vel_media_kmh` | double precision | velocidade média (implícita) do segmento |
| `n_amostras` | int | nº de pares de pings que contribuíram |
| `cobertura_ok` | boolean | false se `n_amostras` < mínimo (FR-011) |

**Regras**: `SEG_LEN` padrão 1000 m (parametrizável, ex. 1500). Distância via projeção na rota
(`ST_LineLocatePoint` × comprimento WGS84). Velocidade implícita = distância WGS84 entre pings / Δt.

---

## Constantes (em `src/routes/config.py`, espelhando `sql/verify/00_constants.sql`)

| Constante | Valor padrão | Uso |
|-----------|--------------|-----|
| `TERMINAL_DWELL_MIN_S` | 600 (10 min) | limite inferior de parada de terminal |
| `TERMINAL_DWELL_MAX_S` | 1800 (30 min) | limite superior (acima = garagem) |
| `TERMINAL_RAIO_M` | 150 | raio da sessão estacionária / região de terminal |
| `TERMINAL_GRID_M` | 200 | grid de agregação dos terminais |
| `SEGMENTO_LEN_M` | 1000 | comprimento do segmento de velocidade |
| `ROTA_FRAC_BINS` | 200 | nº de bins de fração para a rota mediana |
| `MIN_AMOSTRAS_SEG` | 30 | mínimo de pares por segmento p/ cobertura_ok |
| `MIN_VIAGENS_ROTA` | 5 | mínimo de viagens p/ traçar a rota |

---

## Relações

```
gps.gps_clean ─┬─> line_terminal (US2) ──┐
               │                         ├─> vehicle_direction (US3) ─┐
               └─> line_route (US1) ─────┘                            │
                          │                                            │
                          └────────────> speed_model (US4) <──────────┘
line_route + line_terminal ──> notebook routes_speed (US5, mapas)
```

`line_route` e `line_terminal` (P1) são pré-requisitos de `vehicle_direction` (P2) e `speed_model` (P2);
o notebook de mapas (P3) consome rota + terminais.
