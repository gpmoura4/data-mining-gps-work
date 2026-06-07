# Quickstart: Validação do Notebook de EDA GPS

**Feature**: `002-eda-data-quality` | **Date**: 2026-06-06

Guia para instalar dependências e validar que o notebook `notebooks/eda_data_quality.ipynb` executa corretamente. Execute cada cenário após confirmar que o banco está `healthy`.

---

## Pré-requisitos

1. **Docker stack rodando com banco saudável**:
   ```bash
   docker compose ps
   # Esperado: gps_bus_postgres Status = healthy
   ```

2. **Dados ingeridos** (pelo menos uma partição populada):
   ```sql
   -- Via psql ou pgAdmin:
   SELECT tipo_arquivo, COUNT(*) FROM gps.bus_tracking GROUP BY tipo_arquivo;
   -- Esperado: pelo menos uma linha com tipo_arquivo = 'training' ou 'full'
   ```

3. **Dependências Python instaladas** (usando pip ou uv):
   ```bash
   # Com pip:
   pip install jupyter ipykernel pandas matplotlib seaborn folium geopandas shapely sqlalchemy nbconvert
   
   # Com uv (preferido):
   uv pip install jupyter ipykernel pandas matplotlib seaborn folium geopandas shapely sqlalchemy nbconvert
   ```

4. **Variável de ambiente configurada** (opcional — padrão é `train`):
   ```bash
   export DATASET_TYPE=train   # ou 'test'
   ```

---

## Cenário 1: Validar Configuração e Conexão

**O que testar**: A primeira célula do notebook conecta ao banco e detecta `DATASET_TYPE` corretamente.

Execute apenas as células da Seção 0:

```python
# Célula de configuração — resultado esperado:
# DATASET_TYPE: train
# Dataset filter: tipo_arquivo = 'training'
# Conexão PostgreSQL: OK (X.XXX registros disponíveis)
```

**Validação adicional**:
```python
# Executar a célula de validação de DATASET_TYPE com valor inválido:
import os
os.environ["DATASET_TYPE"] = "invalid"
# Esperado: ValueError: DATASET_TYPE deve ser 'train' ou 'test'. Recebido: 'invalid'
```

---

## Cenário 2: Validar Dataset Overview (Seção 1)

**O que testar**: A seção retorna métricas coerentes com os dados conhecidos.

Execute as células da Seção 1 após a Seção 0. Verifique:

```
Total de registros: > 0
Veículos distintos: > 0
Linhas distintas: > 0
Período coberto: dentro de Abr–Jun 2024
```

**Query de referência** (executar no psql para comparar):
```sql
SELECT
    COUNT(*) AS total,
    COUNT(DISTINCT ordem) AS veiculos,
    COUNT(DISTINCT linha) AS linhas,
    MIN(datahoraservidor) AS inicio,
    MAX(datahoraservidor) AS fim
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training';  -- ou IN ('full', 'sem_resposta')
```

---

## Cenário 3: Validar Detecção de Coordenada Zero (Seção 4.2)

**O que testar**: A query de latitude zero retorna corretamente.

```python
# Query esperada internamente:
# SELECT COUNT(*) FROM gps.bus_tracking WHERE latitude = 0 AND {DATASET_FILTER}
# Resultado: um número (pode ser 0 se todos os dados foram filtrados na ingestão)
```

**Validação do constraint**:
```sql
-- O CHECK constraint chk_latitude não impede latitude = 0 (somente NOT BETWEEN -90 AND 90):
SELECT COUNT(*) FROM gps.bus_tracking WHERE latitude = 0;
-- Se > 0: registros GPS sem sinal foram ingeridos
-- Se = 0: filtro de ingestão já eliminava latitude = 0
```

---

## Cenário 4: Validar Grid Espacial (Seção 5)

**O que testar**: `ST_SnapToGrid` funciona e o PostGIS está disponível.

```sql
-- Executar no psql para verificar que ST_SnapToGrid está disponível:
SELECT PostGIS_Version();
-- Esperado: '3.4 ...'

-- Testar ST_SnapToGrid:
SELECT
    ST_X(ST_SnapToGrid(geom, 0.01)) AS grid_x,
    ST_Y(ST_SnapToGrid(geom, 0.01)) AS grid_y,
    COUNT(*) AS registros
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training'
  AND datahoraservidor >= '2024-04-01'
  AND datahoraservidor <  '2024-05-01'
GROUP BY grid_x, grid_y
ORDER BY registros DESC
LIMIT 10;
-- Esperado: 10 linhas com coordenadas arredondadas a 0,01°
```

---

## Cenário 5: Validar Amostragem para Mapa (TABLESAMPLE)

**O que testar**: A amostragem com `TABLESAMPLE SYSTEM` funciona e retorna ~50.000 pontos.

```sql
-- Calcular percentual necessário para ~50.000 registros:
WITH total AS (
    SELECT COUNT(*) AS n FROM gps.bus_tracking WHERE tipo_arquivo = 'training'
)
SELECT
    n AS total_registros,
    LEAST(100.0, 50000.0 / n * 100) AS sample_pct
FROM total;

-- Executar a amostragem:
SELECT ST_Y(geom) AS lat, ST_X(geom) AS lon
FROM gps.bus_tracking TABLESAMPLE SYSTEM(0.1)
WHERE tipo_arquivo = 'training'
LIMIT 50000;
-- Esperado: ~50.000 linhas, sem timeout
```

---

## Cenário 6: Validar Score de Ruído (Seção 6)

**O que testar**: O cálculo do score composto retorna resultados ordenados corretamente.

```python
# O DataFrame df_noise_by_vehicle deve:
# - Ter uma linha por veículo (ordem)
# - noise_score >= 0 para todos
# - Estar ordenado por noise_score DESC
# - Top 10 veículos com noise_score mais alto aparecem no ranking

# Verificação no notebook:
assert df_noise_by_vehicle['noise_score'].min() >= 0
assert df_noise_by_vehicle.index.is_monotonic_decreasing or \
       df_noise_by_vehicle['noise_score'].is_monotonic_decreasing
```

---

## Cenário 7: Validar Exportação para Markdown

**O que testar**: O notebook exporta corretamente para Markdown via nbconvert.

```bash
# Após execução completa do notebook:
DATASET_TYPE=train jupyter nbconvert \
  --to markdown \
  --execute \
  --output ../docs/eda-report-train.md \
  --ExecutePreprocessor.timeout=600 \
  notebooks/eda_data_quality.ipynb

# Verificar que o arquivo foi criado:
ls -lh docs/eda-report-train.md
# Esperado: arquivo > 10 KB com conteúdo Markdown
```

---

## Critérios de Aprovação Global

| Critério | Como Verificar | Aprovado Quando |
|----------|----------------|-----------------|
| Conexão ao banco | Seção 0 executa sem erro | Sem ConnectionError |
| DATASET_TYPE validado | Valor inválido → ValueError | Exceção explícita levantada |
| Seção 1 retorna dados | COUNT(*) > 0 | Pelo menos 1 registro |
| ST_SnapToGrid disponível | Query de grid retorna linhas | Sem `function does not exist` |
| Amostragem funcional | TABLESAMPLE retorna pontos | < 5 s para ~50.000 registros |
| 12 categorias quantificadas | Seção 4 completa | 12 DataFrames de contagem |
| Rankings Top 10 gerados | Seção 6 completa | 3 tabelas com 10 linhas |
| Export para Markdown | nbconvert sem erro | `docs/eda-report-{type}.md` criado |

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'folium'`**
→ Instalar dependências: `pip install folium geopandas shapely sqlalchemy`

**`OperationalError: could not connect to server`**
→ Banco não está rodando: `docker compose up -d` e aguardar `healthy`

**`ProgrammingError: function st_snaptogrid does not exist`**
→ PostGIS não habilitado: `SELECT PostGIS_Version();` no banco. Se erro, executar: `CREATE EXTENSION IF NOT EXISTS postgis;`

**Seção 4 (consecutivos) muito lenta (> 60 s)**
→ Adicionar filtro de partição: `AND datahoraservidor >= '2024-04-01' AND datahoraservidor < '2024-05-01'`

**`TABLESAMPLE SYSTEM(p)` retorna 0 linhas**
→ `p` muito pequeno para tabelas menores: aumentar para `TABLESAMPLE SYSTEM(1)` ou usar `LIMIT 50000` sem amostragem.

**Jupyter não abre o notebook**
→ Verificar que `jupyter` está instalado no mesmo ambiente Python: `which jupyter && jupyter --version`
