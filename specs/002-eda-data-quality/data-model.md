# Data Model: Análise Exploratória e Auditoria de Qualidade dos Dados GPS

**Feature**: `002-eda-data-quality` | **Date**: 2026-06-06

Esta feature é somente-leitura — nenhuma tabela nova é criada. Todas as queries operam sobre o schema existente.

---

## Entidade Principal: `gps.bus_tracking`

Tabela particionada por RANGE em `inserted_at` (mensal). Usada em todas as 9 seções do notebook.

| Coluna | Tipo | Nullable | Papel na EDA |
|--------|------|----------|-------------|
| `id` | BIGSERIAL | NOT NULL | Identificação de duplicatas |
| `ordem` | VARCHAR(20) | NOT NULL | Agrupamento por veículo |
| `linha` | VARCHAR(20) | NULL | Análise de mudança de linha; **não confiável como verdade** |
| `latitude` | DOUBLE PRECISION | NOT NULL | Validação de coord. zero, bbox |
| `longitude` | DOUBLE PRECISION | NOT NULL | Validação de bbox |
| `geom` | GEOMETRY(Point,4326) | NOT NULL | Distâncias, grid, mapas |
| `datahora` | TIMESTAMPTZ | NULL | Usado APENAS para análise de desvio vs. `datahoraservidor` |
| `datahoraservidor` | TIMESTAMPTZ | NULL | **Fonte primária de tempo** — ordenação, intervalos, janela operacional |
| `datahoraenvio` | TIMESTAMPTZ | NULL | Opcional — latência de transmissão |
| `velocidade` | SMALLINT | NULL | Análise de velocidade registrada |
| `arquivo_origem` | VARCHAR(512) | NOT NULL | Rastreabilidade |
| `tipo_arquivo` | VARCHAR(20) | NOT NULL | `'training'` → treino; `'full'`/`'sem_resposta'` → teste |
| `inserted_at` | TIMESTAMPTZ | NOT NULL | Chave de partição |

### Nota crítica sobre campos de tempo

O notebook usa **`datahoraservidor`** (não `datahora`) como fonte de tempo confiável em todos os cálculos de:
- Ordenação de registros consecutivos: `ORDER BY datahoraservidor`
- Intervalo entre pings: `datahoraservidor - LAG(datahoraservidor)`
- Janela operacional: `EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')`
- Filtros de data: `datahoraservidor >= '2024-04-01'`

`datahora` é usado APENAS para: `ABS(EXTRACT(EPOCH FROM (datahora - datahoraservidor)))` na Seção 4.4.

---

## Entidade de Controle: `gps.pipeline_processed_files`

Usada na Seção 1 (Dataset Overview) para correlacionar qualidade com arquivos de origem.

| Coluna | Tipo | Uso na EDA |
|--------|------|------------|
| `arquivo_relativo` | VARCHAR | Identificar arquivos problemáticos |
| `tipo_arquivo` | VARCHAR | Distribuição por tipo |
| `registros_total` | INTEGER | Volume bruto vs. aceito |
| `registros_inseridos` | INTEGER | Taxa de aproveitamento |
| `registros_invalidos` | INTEGER | Volume rejeitado na ingestão |
| `processado_em` | TIMESTAMPTZ | Timeline de ingestão |

---

## Entidades Derivadas (Estruturas em Memória — Pandas/GeoDataFrames)

Estas estruturas não existem no banco — são criadas no notebook a partir de queries agregadas.

### `df_noise_by_vehicle` — Score de Ruído por Veículo

| Campo | Tipo | Origem |
|-------|------|--------|
| `ordem` | str | `GROUP BY ordem` |
| `total_registros` | int | `COUNT(*)` |
| `cat_coord_nula` | int | Contagem da categoria 4.1 |
| `cat_lat_zero` | int | Contagem da categoria 4.2 |
| `cat_fora_bbox` | int | Contagem da categoria 4.3 |
| `cat_desvio_temporal` | int | Contagem da categoria 4.4 |
| `cat_fora_janela` | int | Contagem da categoria 4.5 |
| `cat_servico_noturno` | int | Flag 0/1 da categoria 4.6 |
| `cat_mudanca_linha` | int | Contagem da categoria 4.7 |
| `cat_vel_alta` | int | Contagem da categoria 4.8 |
| `cat_vel_implicita` | int | Contagem da categoria 4.9 |
| `cat_discrepancia_vel` | int | Contagem da categoria 4.10 |
| `cat_salto_geo` | int | Contagem da categoria 4.11 |
| `cat_tunel` | int | Contagem da categoria 4.12 |
| `noise_score` | float | Score composto ponderado (ver research.md §9) |

### `df_grid_profile` — Perfil de Grid por Veículo

| Campo | Tipo | Origem |
|-------|------|--------|
| `ordem` | str | `GROUP BY ordem` |
| `grid_x` | float | `ST_X(ST_SnapToGrid(geom, 0.01))` |
| `grid_y` | float | `ST_Y(ST_SnapToGrid(geom, 0.01))` |
| `count` | int | `COUNT(*)` por célula |
| `pct_of_vehicle` | float | `count / total_do_veiculo` |
| `is_outlier` | bool | `pct_of_vehicle < 0.05` |

### `df_sample_positions` — Amostra de Posições para Mapa

| Campo | Tipo | Origem |
|-------|------|--------|
| `lat` | float | `ST_Y(geom)` |
| `lon` | float | `ST_X(geom)` |
| `linha` | str | `linha` |
| `ordem` | str | `ordem` |
| `is_noise` | bool | Flag de qualquer categoria de ruído |

---

## Parâmetros Globais do Notebook (Célula de Configuração)

Todos os thresholds são definidos como constantes nomeadas na primeira célula Python:

```python
# Dataset
DATASET_TYPE = os.getenv("DATASET_TYPE", "train")
DATASET_FILTER = {
    "train": "tipo_arquivo = 'training'",
    "test": "tipo_arquivo IN ('full', 'sem_resposta')"
}[DATASET_TYPE]

# Thresholds (de research.md §1 e §6 de 001-data-audit-noise/research.md)
BBOX = {"lat_min": -23.50, "lat_max": -20.50, "lon_min": -45.00, "lon_max": -40.50}
VEL_SUSPEITA_KMH = 80
VEL_ANOMALA_KMH = 100
VEL_INVALIDA_KMH = 120
VEL_IMPLICITA_MS = 40       # m/s = 144 km/h
GAP_SIGNIFICATIVO_S = 300   # 5 minutos
GAP_CRITICO_S = 1800        # 30 minutos
TUNEL_DIST_MIN_M = 300
TUNEL_DIST_MAX_M = 3000
TUNEL_INTERVALO_S = 30
TUNEL_VEL_MAX_KMH = 60
SALTO_DIST_M = 5000
SALTO_INTERVALO_S = 60
HORA_INICIO_OP = 8
HORA_FIM_OP = 22
GRID_RESOLUCAO = 0.01
OUTLIER_ROTA_THRESHOLD = 0.05   # < 5% das posições do veículo na célula
MUDANCA_LINHA_JANELA_H = 2
MUDANCA_LINHA_MAX = 3
MAP_SAMPLE_SIZE = 50000
DESVIO_TEMPORAL_LEVE_S = 60
DESVIO_TEMPORAL_SIGNIFICATIVO_S = 300
DESVIO_TEMPORAL_GRAVE_S = 3600
DISCREPANCIA_VEL_KMH = 30
```

---

## Views Existentes Usadas

| View | Seção do Notebook | Uso |
|------|-------------------|-----|
| `gps.v_resumo_por_linha` | Seção 1 | Baseline de contagem por linha |
| `gps.v_resumo_por_veiculo` | Seção 1, 6 | Baseline por veículo |
| `gps.v_pipeline_status` | Seção 1 | Taxa global de aproveitamento |
| `gps.v_particoes` | Seção 1 | Tamanho das partições |

---

## Diagrama de Dependências entre Seções

```text
Seção 0: Configuração
    │
    ├──► Seção 1: Dataset Overview   (independente — totais globais)
    │
    ├──► Seção 2: Temporal Analysis  (usa datahoraservidor)
    │
    ├──► Seção 3: Spatial Analysis   (usa geom, amostragem)
    │
    ├──► Seção 4: Noise Detection    (12 categorias independentes entre si)
    │       │
    │       └──► df_noise_by_vehicle (output usado em Seção 6)
    │
    ├──► Seção 5: Outlier Detection  (usa df_grid_profile derivado de geom)
    │       │
    │       └──► df_grid_profile (output usado em Seção 6)
    │
    ├──► Seção 6: Rankings           (DEPENDE de Seção 4 e Seção 5)
    │
    ├──► Seção 7: Cleaning Recs     (independente — baseado nos resultados de Seção 4 e 5)
    │
    └──► Seção 8: Executive Summary  (DEPENDE de todas as seções anteriores)
```

**Regra de execução**: Seções 1–5 são independentes entre si (podem ser re-executadas individualmente). Seção 6 depende de 4 e 5. Seção 8 depende de todas.
