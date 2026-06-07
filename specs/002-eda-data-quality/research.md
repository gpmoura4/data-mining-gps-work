# Research: Análise Exploratória e Auditoria de Qualidade dos Dados GPS

**Feature**: `002-eda-data-quality` | **Date**: 2026-06-06

Nenhum `NEEDS CLARIFICATION` foi encontrado no spec. Este documento consolida as decisões técnicas sobre bibliotecas, estratégias de consulta e padrões de implementação do notebook.

---

## 1. Estratégia de Conexão ao PostgreSQL no Notebook

**Decision**: Usar **SQLAlchemy engine** como backend de `pandas.read_sql()` para queries que retornam DataFrames. Para queries de controle (validação de conexão, queries que retornam um único valor escalar), usar `psycopg2` diretamente via `DatabaseConfig.dsn` de `src/config.py`.

**Rationale**: `pandas.read_sql()` com SQLAlchemy engine é a integração mais idiomática para retornar resultados de queries como DataFrames prontos para visualização. Evita conversão manual de cursores psycopg2 → dicts → DataFrame. O SQLAlchemy engine não usa ORM (apenas como camada de conexão) — mantém compatibilidade com a proibição de ORM da constituição no hot path do pipeline (este notebook não é o pipeline).

**Alternatives considered**:
- `psycopg2` cursor direto com `pd.DataFrame(cursor.fetchall(), columns=[...])` — mais verboso, sem vantagem funcional para leitura
- `asyncpg` — desnecessário para notebook síncrono

---

## 2. Biblioteca de Mapas

**Decision**: **folium** para mapas interativos (scatter de posições, heatmap de densidade). As imagens são salvas como HTML embutido ou PNG via selenium/webdriver para inclusão no relatório Markdown.

**Rationale**: `folium` gera mapas Leaflet interativos que funcionam em Jupyter sem extensões adicionais (via `IFrame`). Para o relatório Markdown estático, o mapa é exportado como PNG via `folium`'s screenshot ou simplesmente referenciado como arquivo HTML separado.

Para o heatmap de erros por região, usar `seaborn.heatmap()` sobre uma grade 2D gerada a partir de `ST_SnapToGrid` — mais simples e adequado para visualização de densidade em grade regular.

**Alternatives considered**:
- `geopandas.plot()` + `contextily` (tile de fundo) — requer GDAL compilado, mais difícil de instalar
- `plotly.express.scatter_mapbox` — requer token Mapbox ou tile público; mais complexo

---

## 3. Exportação do Notebook para Markdown

**Decision**: `nbconvert --to markdown --execute` — executar o notebook e exportar para Markdown em um único comando. Imagens embutidas (base64) ou salvas em `docs/assets/eda-{DATASET_TYPE}/`.

**Rationale**: `nbconvert` é a solução oficial do ecossistema Jupyter. A flag `--execute` re-executa o notebook antes de exportar, garantindo que o relatório reflete o estado atual do banco. Imagens de matplotlib são automaticamente incluídas no Markdown como base64 ou como arquivos referenciados.

**Alternatives considered**:
- Template Jinja2 manual — requer manutenção adicional sem benefício claro
- Quarto — overkill para um único notebook

---

## 4. Estratégia de Amostragem para Mapas

**Decision**: `TABLESAMPLE SYSTEM(p)` onde `p` é calculado dinamicamente para retornar ~50.000 registros: `p = 50000 / total_records * 100`. Para conjuntos menores que 100.000 registros, sem amostragem.

**Rationale**: `TABLESAMPLE SYSTEM` opera em blocos de disco e é muito mais rápido que `ORDER BY RANDOM() LIMIT n` para tabelas grandes (não precisa ordenar a tabela inteira). A amostragem é aceitável para visualização — não para cálculos estatísticos. Visualizações de densidade usam dados agregados do PostgreSQL (não amostragem).

**Alternatives considered**:
- `ORDER BY RANDOM() LIMIT 50000` — funciona mas é muito lento em 55M registros (full scan + sort)
- Pré-materializar uma tabela de amostra — cria estado persistente desnecessário no banco

---

## 5. Parametrização do DATASET_TYPE

**Decision**: Variável de ambiente `DATASET_TYPE` lida na **primeira célula do notebook** via `os.getenv("DATASET_TYPE", "train")`. O notebook valida que o valor é `"train"` ou `"test"` e levanta `ValueError` imediatamente se inválido.

Para execução via linha de comando: `DATASET_TYPE=test jupyter nbconvert --execute notebooks/eda_data_quality.ipynb`

**Rationale**: Variável de ambiente é o mecanismo mais simples e compatível com execução headless (CI, linha de comando). Alternativas como Papermill adicionam dependências e complexidade. A validação imediata na primeira célula falha rápido antes de qualquer query.

**Alternatives considered**:
- Papermill parameters — adiciona dependência e camada de abstração desnecessária
- Célula com `input()` — não funciona em execução headless

---

## 6. Resolução do Grid Espacial

**Decision**: **0,01° × 0,01°** (aproximadamente 1,1 km × 0,9 km no RJ). Implementado via `ST_SnapToGrid(geom, 0.01)` no PostgreSQL.

**Rationale**: Para ônibus urbano com trajetórias em escala de rua, 1 km² é uma célula adequada: grande o suficiente para agregar registros de uma rota (que tipicamente tem 50–200m de variação lateral) e pequena o suficiente para distinguir linhas vizinhas. Resolução maior (0,005°) tornaria as queries mais lentas sem ganho analítico significativo nesta fase exploratória.

**Profile de veículo**: Para cada `ordem`, contar registros por célula do grid. Células com `COUNT(*) / total_do_veiculo < 0.05` (< 5%) são classificadas como raras — candidatas a outlier de rota.

**Alternatives considered**:
- H3 (Uber hexagonal grid) — mais preciso mas requer extensão PostgreSQL adicional
- Clustering DBSCAN — mais flexível mas computacionalmente intensivo em 55M registros sem pré-filtro

---

## 7. Detecção de Mudança Suspeita de Linha

**Decision**: Para cada `ordem`, usar window function com `datahoraservidor` para contar linhas distintas em janelas deslizantes de 2 horas. Implementação via CTE com `LAG()` + comparação de `linha` consecutiva + filtragem de janelas com mais de 3 mudanças.

**Rationale**: A janela de 2 horas foi escolhida porque: (a) uma viagem de ônibus típica no Rio dura 45–90 min; (b) janelas menores geram falso-positivos em terminais onde o veículo pode trocar de linha legitimamente; (c) mais de 3 linhas distintas em 2h é definitivamente suspeito.

A query delega o cálculo ao PostgreSQL usando o índice `idx_bus_tracking_ordem_datahora`, evitando full scan.

**Query pattern**:
```sql
WITH mudancas AS (
    SELECT
        ordem,
        datahoraservidor,
        linha,
        LAG(linha) OVER (PARTITION BY ordem ORDER BY datahoraservidor) AS linha_ant,
        COUNT(DISTINCT linha) OVER (
            PARTITION BY ordem
            ORDER BY datahoraservidor
            RANGE BETWEEN INTERVAL '2 hours' PRECEDING AND CURRENT ROW
        ) AS linhas_na_janela
    FROM gps.bus_tracking
    WHERE datahoraservidor IS NOT NULL
      AND {dataset_filter}
)
SELECT ordem, COUNT(*) AS eventos_suspeitos
FROM mudancas
WHERE linhas_na_janela > 3
GROUP BY ordem
ORDER BY eventos_suspeitos DESC;
```

**Alternatives considered**:
- Janela de 1 hora — falso-positivos em terminais de integração
- Janela de 4 horas — perde granularidade, mascara mudanças rápidas

---

## 8. Visualização de Velocidade Implícita

**Decision**: Calcular velocidade implícita no PostgreSQL usando `ST_Distance(geom::geography, geom_ant::geography) / EXTRACT(EPOCH FROM (datahoraservidor - dhs_ant))` e retornar como coluna numérica em m/s. Converter para km/h no Python para visualização.

**Rationale**: O cast `::geography` garante distância em metros via Haversine. Dividir por segundos dá m/s (limite de detecção: > 40 m/s = 144 km/h). A conversão para km/h é feita no Python (`velocidade_implicita_kmh = velocidade_implicita_ms * 3.6`) para manter a query PostgreSQL sem constantes de conversão.

**Alternatives considered**:
- Calcular apenas no Python com Haversine manual — não usa GIST, mais lento
- Usar o campo `velocidade` diretamente — não detecta inconsistências entre velocidade registrada e real

---

## 9. Pesos do Score de Ruído Composto

**Decision**: Score de ruído por veículo/linha calculado como soma ponderada das 12 categorias de ruído. Pesos refletem impacto no modelo:

| Categoria | Peso |
|-----------|------|
| Coordenadas nulas | 10 |
| Latitude zero | 10 |
| Fora do bbox | 8 |
| Salto geográfico | 7 |
| Velocidade implícita impossível | 7 |
| Desvio temporal severo (> 1h) | 6 |
| Velocidade alta (> 120 km/h) | 6 |
| Mudança suspeita de linha | 5 |
| Fora da janela operacional | 4 |
| Serviço noturno | 4 |
| Discrepância de velocidade | 3 |
| Heurística de túnel | 2 |

Score final = soma(peso × count_da_categoria) / total_registros_do_veículo × 1000 (normalizado por mil registros).

**Rationale**: Pesos mais altos para erros que comprometem a posição (GPS inválido, saltos, bbox) versus problemas menores de contexto (fora da janela, túnel). Score normalizado por volume permite comparar veículos com quantidades diferentes de registros.

---

## 10. Análise de Desvio Temporal

**Decision**: Calcular `desvio_segundos = ABS(EXTRACT(EPOCH FROM (datahora - datahoraservidor)))` e classificar em 4 faixas: `< 60` (normal), `60–300` (leve), `300–3600` (significativo), `> 3600` (grave/DST). NULL em qualquer dos dois campos é contabilizado separadamente.

**Rationale**: O campo `datahora` pode ter: (a) atraso de rede de 1–5 min (normal para GPS urbano), (b) offset de 1h por DST (horário de verão não aplicado), (c) shift maior por erro de configuração do equipamento. Classificar por faixa permite distinguir os casos.

O limiar de 3.600 s (1 hora) é a assinatura clássica de erro de DST (Brazil não usa mais DST desde 2019, mas equipamentos podem estar configurados com fuso antigo).

**Alternatives considered**:
- Usar apenas desvio absoluto médio por veículo — perde a distribuição dos desvios
