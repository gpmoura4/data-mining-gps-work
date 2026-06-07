# Implementation Plan: Análise Exploratória e Auditoria de Qualidade dos Dados GPS

**Branch**: `002-eda-data-quality` | **Date**: 2026-06-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-eda-data-quality/spec.md`

---

## Summary

Produzir um Jupyter Notebook (`notebooks/eda_data_quality.ipynb`) que realiza análise exploratória completa dos dados GPS de ônibus do Rio de Janeiro armazenados em `gps.bus_tracking`. O notebook é parametrizável via `DATASET_TYPE=train|test`, usa `datahoraservidor` como fonte primária de tempo, delega toda a computação pesada ao PostgreSQL/PostGIS e gera visualizações a partir de dados agregados.

O deliverable é simultaneamente: (a) ferramenta interativa de investigação, (b) documentação técnica executável, (c) base para decisões de limpeza e feature engineering.

---

## Technical Context

**Language/Version**: Python 3.13+ | Jupyter Notebook | SQL — PostgreSQL 16 + PostGIS 3.4

**Deliverable principal**: `notebooks/eda_data_quality.ipynb`

**Deliverable secundário**: `docs/eda-report-{DATASET_TYPE}.md` — gerado via `nbconvert --to markdown` após execução

**New Dependencies** (adicionadas ao `requirements.txt`):

| Pacote | Versão mínima | Finalidade |
|--------|--------------|------------|
| `jupyter` | ≥ 1.1.0 | Ambiente de notebook |
| `ipykernel` | ≥ 6.29 | Kernel Python para Jupyter |
| `pandas` | ≥ 2.2.0 | DataFrames para resultado de queries |
| `matplotlib` | ≥ 3.9.0 | Gráficos estáticos (bar, hist, scatter) |
| `seaborn` | ≥ 0.13.0 | Visualizações estatísticas (heatmap, boxplot) |
| `folium` | ≥ 0.17.0 | Mapas interativos (Leaflet) |
| `geopandas` | ≥ 1.0.0 | GeoDataFrames para dados espaciais |
| `shapely` | ≥ 2.0.0 | Geometrias Python (requerido por geopandas) |
| `sqlalchemy` | ≥ 2.0.0 | `pandas.read_sql()` via engine |
| `nbconvert` | ≥ 7.16 | Exportar notebook para Markdown |

**Existing Dependencies (reused)**:
- `psycopg2-binary` — conexão direta para queries de controle
- `python-dotenv` — leitura do `.env` para credenciais
- `rich` — feedback visual durante execução das queries

**Storage (read-only)**:
- `gps.bus_tracking` — tabela principal (55M registros, particionada por `inserted_at`)
- `gps.pipeline_processed_files` — metadados de ingestão
- Views existentes: `v_resumo_por_linha`, `v_resumo_por_veiculo`, `v_pipeline_status`, `v_particoes`

**Índices disponíveis (todos ativos)**:
- `idx_bus_tracking_geom` — GIST em `geom`
- `idx_bus_tracking_datahora` — B-Tree DESC em `datahora WHERE NOT NULL`
- `idx_bus_tracking_ordem` — B-Tree em `ordem`
- `idx_bus_tracking_ordem_datahora` — B-Tree composto `(ordem, datahora DESC)`
- `idx_bus_tracking_linha` — B-Tree em `linha WHERE NOT NULL`

**DATASET_TYPE mapping**:
- `DATASET_TYPE=train` → `tipo_arquivo = 'training'`
- `DATASET_TYPE=test` → `tipo_arquivo IN ('full', 'sem_resposta')`

**Primary time field**: `datahoraservidor` (ordenação, janela operacional, cálculo de intervalos)
**Auxiliary time field**: `datahora` — usado APENAS para análise de desvio (`|datahora - datahoraservidor|`)

**Thresholds (de `specs/001-data-audit-noise/research.md`)**:
- Bbox RJ: lat `[-23.50, -20.50]`, lon `[-45.00, -40.50]`
- Velocidade suspeita: > 80 km/h | anômala: > 100 km/h | inválida: > 120 km/h
- Gap temporal significativo: > 5 min | crítico: > 30 min
- Salto geográfico: > 5.000 m em < 60 s
- Túnel: 300–3.000 m em < 30 s com velocidade < 60 km/h
- Janela operacional: 08:00–22:59 `America/Sao_Paulo`
- Grid espacial: resolução 0,01° (≈ 1 km²/célula)
- Outlier de rota: célula com < 5% das posições do veículo

**Performance Constraints**:
- NUNCA carregar o dataset completo (55M registros) em memória — toda computação pesada DEVE ser delegada ao PostgreSQL
- Queries com `geom` DEVEM usar índice GIST (`ST_DWithin`, `ST_Distance` com filtro por `ordem` antes)
- Visualizações são construídas sobre resultados de queries de agregação (máximo ~10.000 linhas por query)
- Mapas de posição usam amostragem (`TABLESAMPLE SYSTEM` ou `LIMIT` com `ORDER BY RANDOM()`) — máximo 50.000 pontos

**Testing**: Execução manual do notebook via `jupyter lab`. Cada seção é independentemente re-executável.

---

## Constitution Check

| Princípio | Aplicabilidade no Notebook | Status |
|-----------|--------------------------|--------|
| **I. Code Quality** | CTEs nomeadas nas queries SQL; constantes de threshold extraídas para célula de configuração (`VELOCIDADE_ALTA = 80`, `BBOX = RioBoundingBox()`); sem subqueries aninhadas > 3 níveis | ✅ Aplicado |
| **II. Testing Standards** | Notebook não é código de produção — não há testes automatizados. Cada célula é validada por execução manual. Queries rodam contra o banco real (não mock). | ✅ Não-aplicável ao pipeline; sem violação |
| **III. UX Consistency** | Seções do notebook têm cabeçalhos Markdown claros; feedback de progresso com `tqdm` em loops; erros de conexão levantam exceção explícita com mensagem descritiva | ✅ Aplicado |
| **IV. Performance Requirements** | Queries com `geom` usam GIST; agregações são delegadas ao PostgreSQL; mapas usam amostragem; sem full scan em `geom` | ✅ Aplicado |

**Violações**: Nenhuma.

---

## Project Structure

### Notebooks (nova pasta)

```text
notebooks/
└── eda_data_quality.ipynb        ← DELIVERABLE PRINCIPAL
```

### Documentation

```text
docs/
├── eda-report-train.md           ← Gerado via nbconvert (DATASET_TYPE=train)
├── eda-report-test.md            ← Gerado via nbconvert (DATASET_TYPE=test)
├── data-audit.md                 ← Existente (001-data-audit-noise)
├── database.md                   ← Existente
└── technical-documentation.md    ← Existente
```

### Specs

```text
specs/002-eda-data-quality/
├── plan.md                       ← Este arquivo
├── research.md                   ← Phase 0 (gerado)
├── data-model.md                 ← Phase 1 (gerado)
├── quickstart.md                 ← Phase 1 (gerado)
└── checklists/
    └── requirements.md           ← Existente (14/14 ✅)
```

---

## Implementation Phases

### Phase 0: Research → `research.md`

**Decisões técnicas a documentar**:

1. Estratégia de conexão ao PostgreSQL no notebook (`psycopg2` direto vs. `SQLAlchemy engine` via `pandas.read_sql`)
2. Estratégia de geração de mapas (`folium` interativo vs. `geopandas.plot` estático)
3. Estratégia de exportação do notebook para Markdown (`nbconvert` vs. template manual)
4. Estratégia de amostragem para mapas de posição (55M registros — impossível plotar tudo)
5. Parametrização do `DATASET_TYPE` (variável de ambiente vs. célula de configuração no topo do notebook)
6. Resolução do grid espacial (0,01° é adequado? Alternativas: 0,005° ou clusters automáticos)
7. Estratégia para desvio de linha (janela temporal de 2h: como construir a query de window com `datahoraservidor`)

**Ver**: [research.md](research.md)

---

### Phase 1: Design → `data-model.md`, `quickstart.md`

**Ver**: [data-model.md](data-model.md) | [quickstart.md](quickstart.md)

---

### Phase 2: Implementation → `notebooks/eda_data_quality.ipynb`

**Arquitetura do Notebook — 9 seções independentes**:

```text
notebooks/eda_data_quality.ipynb
│
├── [Seção 0] Configuração e Parâmetros
│   ├── Importações
│   ├── DATASET_TYPE = os.getenv("DATASET_TYPE", "train")
│   ├── Constantes de threshold (copiadas de research.md)
│   ├── Conexão PostgreSQL via SQLAlchemy engine
│   └── Função utilitária: dataset_filter() → cláusula WHERE de tipo_arquivo
│
├── [Seção 1] Dataset Overview
│   ├── Query: totais por tipo_arquivo, período, bbox, veículos, linhas
│   ├── Query: distribuição de tipo_arquivo no conjunto selecionado
│   └── Visualização: tabela de resumo + bar chart por conjunto
│
├── [Seção 2] Temporal Analysis
│   ├── Query: distribuição por hora (via datahoraservidor)
│   ├── Query: distribuição por dia da semana (via datahoraservidor)
│   ├── Query: distribuição por mês
│   ├── Query: frequência de atualização (percentis do intervalo entre registros consecutivos por veículo)
│   └── Visualizações: line chart hora, bar chart dia da semana, histograma de intervalos
│
├── [Seção 3] Spatial Analysis
│   ├── Query amostra: 50.000 pontos aleatórios (TABLESAMPLE SYSTEM)
│   ├── Query: contagem por célula de grid 0,01° (ST_SnapToGrid)
│   ├── Query: centroide e dispersão por linha
│   └── Visualizações: mapa folium (scatter de amostra) + heatmap de densidade (seaborn/matplotlib)
│
├── [Seção 4] Noise Detection (12 categorias)
│   ├── 4.1 Coordenadas nulas: latitude IS NULL OR longitude IS NULL
│   ├── 4.2 Latitude zero: latitude = 0
│   ├── 4.3 Fora do bbox: lat/lon fora de RioBoundingBox
│   ├── 4.4 Desvio temporal: |datahora - datahoraservidor| por faixa
│   ├── 4.5 Fora da janela operacional: hora(datahoraservidor) NOT BETWEEN 8 AND 22
│   ├── 4.6 Serviço noturno: > 30% dos registros do veículo fora da janela
│   ├── 4.7 Mudança de linha: > 3 linhas distintas em 2h por veículo (via datahoraservidor)
│   ├── 4.8 Velocidade alta: velocidade registrada > 80 km/h
│   ├── 4.9 Velocidade implícita: ST_Distance / intervalo > 40 m/s (144 km/h)
│   ├── 4.10 Discrepância de velocidade: |velocidade - velocidade_implícita| > 30 km/h
│   ├── 4.11 Salto geográfico: > 5.000 m em < 60 s (via datahoraservidor)
│   └── 4.12 Heurística de túnel: 300–3.000 m em < 30 s, velocidade < 60 km/h
│
├── [Seção 5] Outlier Detection — Grid Espacial
│   ├── Query: perfil de rota por veículo (células frequentes vs. raras)
│   ├── Query: separação dias úteis vs. fins de semana (via datahoraservidor)
│   ├── Query: veículos com padrão anômalo (< 50 registros OU multi-região sem rota)
│   └── Visualização: mapa com células normais (azul) vs. outlier (vermelho) para Top 5 veículos mais problemáticos
│
├── [Seção 6] Rankings
│   ├── Query: score de ruído por veículo (soma ponderada das 12 categorias)
│   ├── Query: score de ruído por linha (idem)
│   ├── Query: horas com maior percentual de ruído
│   └── Visualizações: 3 tabelas Top 10 + bar charts horizontal
│
├── [Seção 7] Cleaning Recommendations
│   └── Tabela Markdown de critérios de descarte, correção e imputação por categoria
│
└── [Seção 8] Executive Summary
    ├── Top 3 problemas por volume
    ├── Percentual geral de registros ruidosos
    └── Impacto estimado no modelo (qual tipo de bias cada ruído introduz)
```

**Padrão SQL para consultas consecutivas no notebook** (usa `datahoraservidor`, não `datahora`):

```sql
WITH consecutivos AS (
    SELECT
        id, ordem, linha, datahoraservidor, geom, velocidade,
        LAG(datahoraservidor) OVER (PARTITION BY ordem ORDER BY datahoraservidor) AS dhs_ant,
        LAG(geom)             OVER (PARTITION BY ordem ORDER BY datahoraservidor) AS geom_ant
    FROM gps.bus_tracking
    WHERE datahoraservidor IS NOT NULL
      AND {dataset_filter}
      AND datahoraservidor >= '2024-04-01' AND datahoraservidor < '2024-07-01'
)
SELECT ...
FROM consecutivos
WHERE dhs_ant IS NOT NULL
  AND [condição de ruído];
```

**Estratégia de amostragem para mapas**:

```sql
-- 50.000 pontos aleatórios para visualização
SELECT ST_X(geom) AS lon, ST_Y(geom) AS lat, linha, ordem
FROM gps.bus_tracking
WHERE {dataset_filter}
  AND datahoraservidor IS NOT NULL
TABLESAMPLE SYSTEM (0.1)  -- ~0.1% = ~55.000 registros de 55M
LIMIT 50000;
```

**Exportação do relatório**:

```bash
jupyter nbconvert \
  --to markdown \
  --execute \
  --output ../docs/eda-report-train.md \
  --ExecutePreprocessor.timeout=600 \
  notebooks/eda_data_quality.ipynb
```

---

## Complexity Tracking

Nenhuma violação da constituição identificada.

**Complexidade justificada**:
- Seção 5 (Grid Espacial) usa `ST_SnapToGrid` — função PostGIS avançada necessária para construir perfis de rota por célula. Sem alternativa mais simples que produza resultado equivalente.
- Amostragem com `TABLESAMPLE SYSTEM` — necessária pois 55M pontos em um mapa folium travam o browser. Aceita-se a imprecisão de amostragem para visualização.
