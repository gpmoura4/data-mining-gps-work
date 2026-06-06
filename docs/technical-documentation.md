# Documentação Técnica — GPS Bus Rio de Janeiro

Pipeline profissional de ingestão e armazenamento geoespacial de dados GPS de ônibus do município do Rio de Janeiro.

---

## Sumário

1. [Visão Geral do Sistema](#1-visão-geral-do-sistema)
2. [Arquitetura da Solução](#2-arquitetura-da-solução)
3. [Fluxo Completo de Dados](#3-fluxo-completo-de-dados)
4. [Ingestão dos Dados](#4-ingestão-dos-dados)
5. [Limpeza e Qualidade dos Dados](#5-limpeza-e-qualidade-dos-dados)
6. [Engenharia de Features](#6-engenharia-de-features)
7. [Separação de Dados para Treinamento](#7-separação-de-dados-para-treinamento)
8. [Treinamento dos Modelos](#8-treinamento-dos-modelos)
9. [Processo de Predição](#9-processo-de-predição)
10. [Banco de Dados](#10-banco-de-dados)
11. [Regras de Negócio](#11-regras-de-negócio)
12. [Fluxogramas](#12-fluxogramas)
13. [Artefatos Gerados](#13-artefatos-gerados)
14. [Observabilidade](#14-observabilidade)
15. [Análise Crítica da Implementação](#15-análise-crítica-da-implementação)

---

## 1. Visão Geral do Sistema

### Objetivo Principal

Ingerir, validar, transformar e persistir dados GPS de ônibus do Rio de Janeiro em um banco de dados geoespacial PostgreSQL + PostGIS, permitindo consultas espaciais e temporais de alta performance sobre o dataset completo (~55M registros).

### Problema de Negócio Resolvido

O dataset bruto consiste em arquivos JSON distribuídos em três subconjuntos (treino, teste, testes sem resposta) provenientes de uma competição/desafio acadêmico de mineração de dados. O sistema resolve o problema de:

- Normalizar formatos heterogêneos dos arquivos (diferentes campos disponíveis por tipo)
- Converter coordenadas de formato brasileiro (vírgula como separador decimal) para float padrão
- Construir geometrias geoespaciais PostGIS a partir de lat/lon brutos
- Garantir idempotência: re-execuções não duplicam dados
- Manter throughput de ingestão compatível com o volume (~500.000 linhas/minuto)

### Principais Funcionalidades

| Funcionalidade | Descrição |
|---|---|
| Descoberta automática de arquivos | Varredura recursiva de toda a árvore `dataset/` |
| Detecção de tipo de arquivo | Classifica cada JSON como `full`, `training`, `sem_resposta`, `resposta` ou `sem_coords` |
| Validação de registros | Campos obrigatórios, coordenadas, bounding box do RJ, timestamp range |
| Bulk insert via COPY | Staging table sem índices + flush com construção de geometria |
| Idempotência | Controle por arquivo em `gps.pipeline_processed_files` |
| Observabilidade | Logs em terminal (Rich) e arquivo, progress bar, sumário final |
| Acesso web ao banco | pgAdmin 4 via Docker Compose (profile `tools`) |

### Fluxo Geral

```
dataset/*.json
     │
     ▼
processor.py → parse + validação + buffer TSV (StringIO)
     │
     ▼
db.py → COPY buffer → gps_staging (TEMP TABLE, sem índices)
     │
     ▼
db.py → INSERT SELECT com ST_SetSRID(ST_MakePoint(lon, lat), 4326)
     │
     ▼
gps.bus_tracking (tabela particionada por mês)
     │
     ▼
gps.pipeline_processed_files (registro de idempotência)
```

### Componentes Envolvidos

| Componente | Tecnologia | Responsabilidade |
|---|---|---|
| `src/ingest.py` | Python 3.10+ | Orquestração da pipeline, CLI, progress bar |
| `src/processor.py` | Python stdlib | Parse JSON, validação, buffer TSV |
| `src/db.py` | psycopg2 | Conexão, COPY, flush, registro de controle |
| `src/config.py` | python-dotenv | Configuração centralizada via `.env` |
| `src/logger_setup.py` | Rich + logging | Logging dual (terminal + arquivo) |
| PostgreSQL 16 + PostGIS 3.4 | Docker | Persistência e consultas geoespaciais |
| pgAdmin 4 | Docker | Interface web de administração |
| `scripts/run_ingest.sh` | Bash | Wrapper de conveniência (venv, deps, docker) |
| `scripts/wait_for_db.sh` | Bash | Health-check do PostgreSQL antes de iniciar |

---

## 2. Arquitetura da Solução

### Estrutura de Diretórios

```
gps/
├── dataset/                  # Dados brutos de entrada (não versionados)
│   ├── treino/               # Arquivos de treino (sem datahora ou sem velocidade)
│   │   ├── 2024-04-26/
│   │   └── 2024-05-09/
│   ├── teste/                # Arquivos completos (full: coord + datahora + velocidade)
│   │   ├── 2024-05-11/
│   │   ├── 2024-05-12/
│   │   ├── 2024-05-13/
│   │   ├── 2024-05-14/
│   │   └── 2024-05-15/
│   └── testes sem resposta/  # Arquivos sem label de resposta
│       ├── 2024-05-16/
│       ├── 2024-05-17/
│       ├── 2024-05-18/
│       ├── 2024-05-19/
│       └── 2024-05-20/
├── src/                      # Código-fonte Python da pipeline
│   ├── __init__.py
│   ├── config.py             # Configuração via variáveis de ambiente
│   ├── db.py                 # Operações de banco de dados (DatabaseManager)
│   ├── ingest.py             # Orquestrador principal + CLI
│   ├── logger_setup.py       # Configuração de logging (terminal + arquivo)
│   └── processor.py          # Parse, validação e serialização TSV
├── sql/                      # Scripts DDL executados na inicialização do container
│   ├── 01_extensions.sql     # Ativação de extensões PostgreSQL
│   ├── 02_schema.sql         # Tabelas, partições, tabela de controle
│   ├── 03_indexes.sql        # Índices GIST e B-Tree
│   ├── 04_views.sql          # Views analíticas
│   └── 05_queries_examples.sql # Exemplos de consultas (referência, não executado)
├── scripts/                  # Scripts de shell utilitários
│   ├── run_ingest.sh         # Wrapper completo da pipeline
│   └── wait_for_db.sh        # Health-check do PostgreSQL
├── logs/                     # Arquivos de log gerados em runtime
├── docs/                     # Documentação do projeto
├── .env                      # Variáveis de ambiente (não versionado com senhas)
├── docker-compose.yml        # Definição dos serviços Docker
├── main.py                   # Stub de entrypoint (sem lógica implementada)
├── pyproject.toml            # Metadados do projeto Python
└── requirements.txt          # Dependências Python
```

### Componentes Principais

#### `src/config.py` — Configuração Centralizada

- **Responsabilidade**: Centralizar todas as configurações em dataclasses imutáveis, lidas de variáveis de ambiente via `python-dotenv`.
- **Dependências**: `python-dotenv`, stdlib `os`, `dataclasses`, `pathlib`
- **Entradas**: Variáveis de ambiente ou arquivo `.env` na raiz do projeto
- **Saídas**: Instâncias globais `db_config` (DatabaseConfig), `ingest_config` (IngestConfig), `rio_bbox` (RioBoundingBox), constantes `TABLE_MAIN`, `TABLE_PROCESSED`

Classes exportadas:

| Classe | Campos principais |
|---|---|
| `DatabaseConfig` | `host`, `port`, `name`, `user`, `password`, `schema`, propriedades `.dsn`, `.url` |
| `IngestConfig` | `dataset_dir`, `logs_dir`, `batch_size`, `skip_processed`, `validate_rio_bbox`, `skip_file_prefixes`, `log_level` |
| `RioBoundingBox` | `lat_min=-23.50`, `lat_max=-20.50`, `lon_min=-45.00`, `lon_max=-40.50`, método `contains(lat, lon)` |

#### `src/processor.py` — Processamento e Validação

- **Responsabilidade**: Ler arquivo JSON, detectar tipo, validar cada registro e serializar para buffer TSV pronto para COPY.
- **Dependências**: `config.py` (ingest_config, rio_bbox), stdlib `json`, `io`, `logging`
- **Entradas**: `file_path: Path`, `arquivo_relativo: str`
- **Saídas**: `tuple[StringIO, ProcessingResult]` — buffer TSV posicionado no início + estatísticas

Funções públicas:

| Função | Assinatura | Descrição |
|---|---|---|
| `parse_float_br` | `(value) → Optional[float]` | Converte string BR com vírgula para float |
| `parse_int_safe` | `(value) → Optional[int]` | Conversão inteira segura, suporta "64.0" |
| `parse_epoch_ms` | `(value) → Optional[int]` | Valida timestamp ms (range 2000–2100) |
| `is_coordinate_valid` | `(lat, lon) → bool` | Valida dentro do bbox do RJ ou globalmente |
| `detect_file_type` | `(filename, sample) → str` | Detecta tipo do arquivo pelo nome e campos |
| `process_json_file` | `(file_path, arquivo_relativo) → tuple` | Função principal de processamento |

#### `src/db.py` — Gerenciador de Banco de Dados

- **Responsabilidade**: Gerenciar conexão psycopg2, criar staging table, executar COPY, transferir para tabela principal, registrar arquivos processados.
- **Dependências**: `config.py`, `psycopg2`
- **Entradas**: `DatabaseConfig`, buffer `StringIO` TSV
- **Saídas**: Registros inseridos na tabela `gps.bus_tracking`

Métodos de `DatabaseManager`:

| Método | Descrição |
|---|---|
| `connection()` | Context manager com commit/rollback automático |
| `test_connection()` | Verifica PostgreSQL + PostGIS e loga versões |
| `set_session_performance_params()` | Configura `work_mem=256MB`, `synchronous_commit=off` etc. |
| `ensure_staging_table()` | Cria `gps_staging` como TEMP TABLE se não existir |
| `copy_buffer_to_staging()` | `cur.copy_from()` do buffer TSV para staging |
| `flush_staging_to_main()` | INSERT com ST_SetSRID + conversão epoch → TIMESTAMPTZ |
| `truncate_staging()` | Limpa staging após flush |
| `ingest_buffer()` | Orquestra: COPY → flush → truncate → commit |
| `is_file_processed()` | Lookup em `pipeline_processed_files` |
| `register_processed_file()` | Upsert em `pipeline_processed_files` |
| `get_table_count()` | Contagem aproximada via `pg_class.reltuples` |

#### `src/ingest.py` — Orquestrador e CLI

- **Responsabilidade**: Descobrir arquivos, iterar sobre eles, coordenar `processor.py` e `db.py`, exibir progress bar e sumário.
- **Dependências**: Todos os módulos de `src/`, `click`, `rich`
- **Entradas**: Flags CLI (`--dataset-dir`, `--dry-run`, `--force`, `--file-filter`)
- **Saídas**: Dados inseridos no banco, logs, sumário no terminal

### Tecnologias Utilizadas

| Categoria | Tecnologia | Versão | Finalidade |
|---|---|---|---|
| Linguagem | Python | ≥ 3.10 | Runtime da pipeline |
| Banco de dados | PostgreSQL | 16 | Persistência relacional |
| Extensão espacial | PostGIS | 3.4 | Geometrias, índices GIST, funções ST_* |
| Driver BD | psycopg2-binary | ≥ 2.9.9 | Conexão Python → PostgreSQL |
| Configuração | python-dotenv | ≥ 1.0.1 | Leitura do `.env` |
| Terminal UI | rich | ≥ 13.7.1 | Progress bars, tabelas, logs coloridos |
| Progress bar | tqdm | ≥ 4.66.4 | Alternativa (não usada ativamente) |
| CLI | click | ≥ 8.1.7 | Interface de linha de comando |
| Containerização | Docker + Compose v2 | 24.x | Isolamento de serviços |
| Interface web BD | pgAdmin 4 | latest | Administração visual |
| Gerenciador deps | uv | qualquer | Alternativa ao pip (opcional) |

---

## 3. Fluxo Completo de Dados

### Etapa 1 — Descoberta de Arquivos

**Entrada**: Diretório `DATASET_DIR` (padrão: `./dataset`)

**Processamento** (`ingest.py::discover_files`):
- `dataset_dir.rglob("*.json")` → lista todos os `.json` recursivamente
- Ordena alfabeticamente
- Filtra por `skip_file_prefixes` (padrão: `resposta-`)
- Aplica `file_filter` (substring match no nome) se fornecido via CLI

**Saída**: `list[Path]` com arquivos a processar

---

### Etapa 2 — Parse e Validação do JSON

**Arquivo/Função**: `src/processor.py::process_json_file`

**Entrada**: `file_path: Path`, `arquivo_relativo: str`

**Processamento**:

1. Leitura com `open(..., encoding="utf-8", errors="replace")` — substitui bytes inválidos
2. `json.load()` — parse do JSON completo
3. Valida que raiz é `list`
4. Lê `raw[0]` como amostra para `detect_file_type()`
5. Se tipo for `resposta` ou `sem_coords`, retorna buffer vazio (skip)
6. Para cada registro (`dict`):
   - Extrai `ordem` (obrigatório, truncado em 20 chars)
   - Parseia `latitude` / `longitude` via `parse_float_br()` (vírgula → ponto)
   - Valida coordenadas via `is_coordinate_valid()` (bbox do RJ)
   - Parseia `linha` (opcional, 20 chars)
   - Parseia `datahora`, `datahoraenvio`, `datahoraservidor` via `parse_epoch_ms()` (mantidos como `int` ms)
   - Parseia `velocidade` via `parse_int_safe()` (aceita "64.0")
   - Sinaliza velocidade > 200 km/h (mantida, não descartada)

**Saída**: `StringIO` com linhas TSV + `ProcessingResult` com estatísticas

---

### Etapa 3 — Serialização TSV

**Arquivo/Função**: `src/processor.py::_write_row`, `_to_col`

Cada registro válido é escrito no buffer como linha tab-separated com 10 colunas:

```
ordem\tlinha\tlatitude\tlongitude\tdatahora_ms\tvelocidade_raw\tdatahoraenvio_ms\tdatahoraservidor_ms\tarquivo_origem\ttipo_arquivo\n
```

- `NULL` representado como `\N` (convenção do PostgreSQL COPY)
- Separador: tab (`\t`)
- Encoding: UTF-8 (StringIO em memória)

---

### Etapa 4 — COPY para Staging

**Arquivo/Método**: `src/db.py::DatabaseManager.copy_buffer_to_staging`

```python
cur.copy_from(file=buffer, table="gps_staging", sep="\t", null="\\N", columns=STAGING_COLUMNS)
```

- `gps_staging` é uma `TEMP TABLE` — visível apenas na sessão atual
- Sem índices, constraints ou triggers → velocidade máxima de escrita
- `ON COMMIT DELETE ROWS` não está ativo; truncagem é feita explicitamente após o flush

---

### Etapa 5 — Flush para Tabela Principal

**Arquivo/Método**: `src/db.py::DatabaseManager.flush_staging_to_main`

SQL executado (`_FLUSH_SQL`):

```sql
INSERT INTO gps.bus_tracking (ordem, linha, latitude, longitude, geom,
    datahora, velocidade, datahoraenvio, datahoraservidor, arquivo_origem, tipo_arquivo)
SELECT
    ordem,
    NULLIF(linha, ''),
    latitude,
    longitude,
    ST_SetSRID(ST_MakePoint(longitude, latitude), 4326),  -- Geometria WGS84
    CASE WHEN datahora_ms IS NOT NULL
         THEN TO_TIMESTAMP(datahora_ms / 1000.0) AT TIME ZONE 'UTC'
         ELSE NULL END,
    CASE WHEN velocidade_raw < 0 THEN NULL ELSE velocidade_raw END,
    -- ... demais timestamps com mesma conversão
FROM gps_staging
WHERE latitude  BETWEEN -90  AND 90
  AND longitude BETWEEN -180 AND 180
```

Transformações aplicadas:
- `ST_MakePoint(longitude, latitude)` — convenção GIS: X=lon, Y=lat
- `TO_TIMESTAMP(ms / 1000.0) AT TIME ZONE 'UTC'` — epoch ms → TIMESTAMPTZ
- `NULLIF(linha, '')` — string vazia → NULL
- `velocidade_raw < 0` → NULL (velocidade negativa é inválida)
- Segunda filtragem de coordenadas globalmente válidas (defesa em profundidade)

---

### Etapa 6 — Registro de Controle

**Arquivo/Método**: `src/db.py::DatabaseManager.register_processed_file`

Upsert em `gps.pipeline_processed_files` via `ON CONFLICT (arquivo_relativo) DO UPDATE`. Garante idempotência: se o arquivo já foi processado e a pipeline é re-executada, o registro é atualizado (não duplicado) e o arquivo é pulado nas execuções seguintes.

---

## 4. Ingestão dos Dados

### Fontes de Dados

| Tipo | Localização | Formato |
|---|---|---|
| Arquivo local | `dataset/treino/YYYY-MM-DD/*.json` | JSON array de objetos |
| Arquivo local | `dataset/teste/YYYY-MM-DD/*.json` | JSON array de objetos |
| Arquivo local | `dataset/testes sem resposta/YYYY-MM-DD/*.json` | JSON array de objetos |

Não há integração com APIs externas, filas ou streams. Todos os dados são arquivos locais pré-existentes.

### Estrutura dos Registros JSON

**Tipo `full`** (pasta `teste/`):
```json
{
  "ordem":             "D87779",
  "linha":             "474",
  "latitude":          "-22,84753",
  "longitude":         "-43,24741",
  "datahora":          1715424000000,
  "velocidade":        35,
  "datahoraenvio":     1715424001000,
  "datahoraservidor":  1715424002000
}
```

**Tipo `training`** (pasta `treino/`):
```json
{
  "ordem":     "D87779",
  "linha":     "474",
  "latitude":  "-22,84753",
  "longitude": "-43,24741"
}
```
*(sem `datahora` e/ou sem `velocidade`)*

**Tipo `sem_resposta`** (pasta `testes sem resposta/`): mesma estrutura do `full`.

**Tipo `resposta`** (prefixo `resposta-`, ignorado):
```json
{
  "ordem":    "D87779",
  "datahora": 1715424000000
}
```
*(sem coordenadas — descartado pela pipeline)*

### Processo de Coleta

- Coleta é **batch** sobre arquivos locais, não há coleta em tempo real
- Frequência: execução manual ou via `scripts/run_ingest.sh`
- A função `discover_files` usa `Path.rglob("*.json")` — ordem determinística (alfabética)
- Idempotência via `gps.pipeline_processed_files`: arquivos já processados são ignorados (controlável via `--force`)

### Tratamento de Erros na Ingestão

| Erro | Comportamento | Local |
|---|---|---|
| `JSONDecodeError` | Log + skip do arquivo, pipeline continua | `processor.py:221` |
| `OSError` ao ler arquivo | Log + skip do arquivo | `processor.py:226` |
| JSON raiz não é lista | Log + skip do arquivo | `processor.py:232` |
| Erro no banco (`psycopg2`) | Rollback + log + truncate staging + skip do arquivo | `ingest.py:229` |
| Banco indisponível | Log + exit code 1 | `ingest.py:291` |
| `KeyboardInterrupt` | Mensagem + exit code 130 | `ingest.py:476` |

Nenhum erro de arquivo único aborta a pipeline completa.

---

## 5. Limpeza e Qualidade dos Dados

### Tratamento de Dados Nulos

| Campo | Regra | Local |
|---|---|---|
| `ordem` | **Obrigatório** — registro descartado se vazio | `processor.py:264` |
| `latitude` / `longitude` | **Obrigatório** — registro descartado se `None` | `processor.py:274` |
| `linha` | Opcional — `None` aceito, string vazia → NULL no banco via `NULLIF` | `processor.py:292`, `db.py:76` |
| `datahora` | Opcional — `None` aceito (arquivos de treino não têm) | `processor.py:294` |
| `velocidade` | Opcional — `None` aceito | `processor.py:295` |
| `datahoraenvio` | Opcional — `None` aceito | `processor.py:304` |
| `datahoraservidor` | Opcional — `None` aceito | `processor.py:305` |

### Tratamento de Dados Inválidos

| Regra | Critério | Ação | Local |
|---|---|---|---|
| Coordenada não parseável | `parse_float_br` retorna `None` | Descarta registro + log de erro | `processor.py:274` |
| Coordenada fora do bbox RJ | `lat ∉ [-23.50, -20.50]` ou `lon ∉ [-45.00, -40.50]` | Descarta registro + log de erro | `processor.py:282` |
| Timestamp fora do range | `ms < 946_684_800_000` ou `ms > 4_102_444_800_000` | Campo vira `None` (NULL) | `processor.py:118` |
| Velocidade negativa | `velocidade_raw < 0` | NULL no banco | `db.py:89` |
| Velocidade suspeita (> 200 km/h) | `velocidade > 200` | Mantida no banco, sinalizada no log | `processor.py:298` |
| Linha string vazia | `""` | NULL via `NULLIF(linha, '')` | `db.py:76` |
| Registro não é dict | `not isinstance(record, dict)` | Descarta + incrementa `invalid_records` | `processor.py:257` |

### Remoção de Registros

Registros são removidos do processamento (não chegam ao banco) quando:

1. `ordem` está ausente ou vazio
2. `latitude` ou `longitude` não são parseáveis para float
3. As coordenadas estão fora do bounding box do Rio de Janeiro
4. O arquivo inteiro é do tipo `resposta` ou `sem_coords`

Critério espacial aplicado (`src/config.py::RioBoundingBox`):
- Latitude: −23.50 a −20.50
- Longitude: −45.00 a −40.50

### Deduplicação

Não há deduplicação de registros individuais dentro da tabela `gps.bus_tracking`. O mecanismo de idempotência opera **por arquivo** — um mesmo arquivo não é processado duas vezes (via `pipeline_processed_files`), mas se o mesmo veículo aparece múltiplas vezes dentro de um arquivo, todos os registros são inseridos.

---

## 6. Engenharia de Features

Não identificado no código analisado.

O sistema atual é exclusivamente uma pipeline de **ingestão e armazenamento**. Não há código de engenharia de features, transformações para Machine Learning, normalização, encoding ou agregações temporais computadas em Python.

As únicas transformações realizadas têm finalidade de persistência:
- Vírgula → ponto decimal (`parse_float_br`)
- Epoch ms → TIMESTAMPTZ (`TO_TIMESTAMP` no SQL de flush)
- lat/lon → `geometry(Point, 4326)` via `ST_SetSRID(ST_MakePoint(...))`

---

## 7. Separação de Dados para Treinamento

Não identificado no código analisado.

O sistema não implementa divisão train/validation/test em código Python. As pastas `treino/`, `teste/` e `testes sem resposta/` são subconjuntos pré-definidos do dataset de origem (provável competição acadêmica) e são carregadas integralmente no banco. A separação é uma característica do dataset, não do sistema.

---

## 8. Treinamento dos Modelos

Não identificado no código analisado.

Não existe código de treinamento de modelos de Machine Learning no projeto. O arquivo `main.py` contém apenas um stub:

```python
def main():
    print("Hello from gps!")
```

---

## 9. Processo de Predição

Não identificado no código analisado.

Não existe código de inferência ou predição no projeto.

---

## 10. Banco de Dados

### Estrutura das Tabelas

#### `gps.bus_tracking` — Tabela Principal

Tabela particionada por `RANGE` na coluna `inserted_at`.
Arquivo: `sql/02_schema.sql`

| Coluna | Tipo | Nulável | Descrição |
|---|---|---|---|
| `id` | `BIGSERIAL` | NOT NULL | PK auto-incremental 64-bit |
| `ordem` | `VARCHAR(20)` | NOT NULL | Identificador do veículo (ex: `D87779`) |
| `linha` | `VARCHAR(20)` | NULL | Código da linha/rota (ex: `474`, `SN474`) |
| `latitude` | `DOUBLE PRECISION` | NOT NULL | Latitude decimal (−90 a 90) |
| `longitude` | `DOUBLE PRECISION` | NOT NULL | Longitude decimal (−180 a 180) |
| `geom` | `GEOMETRY(Point, 4326)` | NOT NULL | Ponto PostGIS WGS84 |
| `datahora` | `TIMESTAMPTZ` | NULL | Timestamp da leitura GPS |
| `datahoraenvio` | `TIMESTAMPTZ` | NULL | Timestamp de envio pelo veículo |
| `datahoraservidor` | `TIMESTAMPTZ` | NULL | Timestamp de chegada no servidor |
| `velocidade` | `SMALLINT` | NULL | Velocidade em km/h (≥ 0) |
| `arquivo_origem` | `VARCHAR(512)` | NOT NULL | Caminho relativo do JSON fonte |
| `tipo_arquivo` | `VARCHAR(20)` | NOT NULL | `full` \| `training` \| `sem_resposta` |
| `inserted_at` | `TIMESTAMPTZ` | NOT NULL | Timestamp de ingestão (chave de partição) |

**Constraints**:
- `chk_latitude`: `latitude BETWEEN -90 AND 90`
- `chk_longitude`: `longitude BETWEEN -180 AND 180`
- `chk_velocidade`: `velocidade IS NULL OR velocidade >= 0`
- `chk_tipo`: `tipo_arquivo IN ('full', 'training', 'sem_resposta')`
- `PRIMARY KEY (id, inserted_at)` — composta por exigência do particionamento

**Partições**:

| Partição | Período (inserted_at) |
|---|---|
| `gps.bus_tracking_2024_04` | [2024-04-01, 2024-05-01) |
| `gps.bus_tracking_2024_05` | [2024-05-01, 2024-06-01) |
| `gps.bus_tracking_2024_06` | [2024-06-01, 2024-07-01) |
| `gps.bus_tracking_default` | Qualquer data fora das partições acima |

---

#### `gps.pipeline_processed_files` — Controle de Idempotência

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | `SERIAL` | PK |
| `arquivo_relativo` | `VARCHAR(512) UNIQUE` | Chave de idempotência |
| `arquivo_nome` | `VARCHAR(255)` | Nome do arquivo |
| `tipo_arquivo` | `VARCHAR(20)` | Tipo detectado |
| `registros_total` | `INTEGER` | Linhas lidas do JSON |
| `registros_validos` | `INTEGER` | Linhas que passaram na validação |
| `registros_inseridos` | `INTEGER` | Linhas efetivamente inseridas no banco |
| `registros_invalidos` | `INTEGER` | Linhas descartadas |
| `erros_lista` | `TEXT[]` | Array de mensagens de erro (máx. 50) |
| `tempo_processamento_ms` | `INTEGER` | Duração em ms |
| `processado_em` | `TIMESTAMPTZ` | Timestamp de conclusão (DEFAULT NOW()) |

---

#### `gps_staging` — Tabela Temporária de Ingestão

Criada como `TEMP TABLE` pela aplicação no início de cada sessão (`db.py::ensure_staging_table`). Não existe como objeto permanente no banco.

| Coluna | Tipo | Descrição |
|---|---|---|
| `ordem` | `VARCHAR(20)` | Identificador do veículo |
| `linha` | `VARCHAR(20)` | Código da linha |
| `latitude` | `DOUBLE PRECISION` | Latitude bruta |
| `longitude` | `DOUBLE PRECISION` | Longitude bruta |
| `datahora_ms` | `BIGINT` | Epoch ms bruto |
| `velocidade_raw` | `INTEGER` | Velocidade bruta |
| `datahoraenvio_ms` | `BIGINT` | Epoch ms bruto |
| `datahoraservidor_ms` | `BIGINT` | Epoch ms bruto |
| `arquivo_origem` | `VARCHAR(512)` | Arquivo fonte |
| `tipo_arquivo` | `VARCHAR(20)` | Tipo do arquivo |

Características: sem índices, sem constraints, sem triggers, sem WAL logging — máxima velocidade de escrita.

---

### Views Analíticas

Arquivo: `sql/04_views.sql`

| View | Descrição |
|---|---|
| `gps.v_ultima_posicao` | Última posição GPS de cada veículo (`DISTINCT ON (ordem) ORDER BY datahora DESC`). Exclui registros com `datahora IS NULL`. |
| `gps.v_resumo_por_linha` | Total de registros, veículos, janela temporal, velocidade média/máxima, % parado por linha |
| `gps.v_resumo_por_veiculo` | Total de registros, linhas distintas, velocidade média/máxima, registros em movimento por veículo |
| `gps.v_pipeline_status` | Arquivos processados, taxa de sucesso, tempo total por tipo de arquivo |
| `gps.v_particoes` | Tamanho e linhas estimadas de cada partição de `bus_tracking` |

---

### Relacionamentos

Não há chaves estrangeiras entre tabelas. `pipeline_processed_files` usa `arquivo_origem` como referência lógica (não FK) para `bus_tracking.arquivo_origem`.

---

### Índices

Arquivo: `sql/03_indexes.sql`. Todos criados na inicialização do container.

| Índice | Tipo | Colunas | Condição |
|---|---|---|---|
| `idx_bus_tracking_geom` | GIST | `geom` | — |
| `idx_bus_tracking_datahora` | B-Tree DESC | `datahora` | `datahora IS NOT NULL` |
| `idx_bus_tracking_ordem` | B-Tree | `ordem` | — |
| `idx_bus_tracking_ordem_datahora` | B-Tree | `ordem, datahora DESC` | `datahora IS NOT NULL` |
| `idx_bus_tracking_linha` | B-Tree | `linha` | `linha IS NOT NULL` |
| `idx_bus_tracking_linha_datahora` | B-Tree | `linha, datahora DESC` | `linha IS NOT NULL AND datahora IS NOT NULL` |
| `idx_bus_tracking_geom_datahora` | GIST | `geom, datahora` | `datahora IS NOT NULL` |
| `idx_pipeline_arquivo` | B-Tree | `arquivo_relativo` | — |

---

### Estratégia de Escrita

1. **COPY bulk** via `psycopg2.cursor.copy_from()` para a staging (sem índices)
2. **INSERT SELECT** único da staging para a tabela principal (com construção de geometria)
3. **TRUNCATE** da staging após o flush
4. **COMMIT** único por arquivo
5. **UPSERT** (`ON CONFLICT DO UPDATE`) para `pipeline_processed_files`

---

### Parâmetros de Performance de Sessão

Configurados por `DatabaseManager.set_session_performance_params()` a cada execução:

| Parâmetro | Valor | Motivo |
|---|---|---|
| `synchronous_commit` | `off` | Dados vão para disco assincronamente; aceito pois fonte é arquivo local |
| `work_mem` | `256MB` | Operações de sort/hash em memória |
| `maintenance_work_mem` | `512MB` | Aceleração de índices/vacuum |
| `lock_timeout` | `0` | Sem limite para operações longas |
| `statement_timeout` | `0` | Sem limite para COPY de arquivos grandes |

---

## 11. Regras de Negócio

| # | Regra | Local | Impacto |
|---|---|---|---|
| RN-01 | `ordem` é obrigatório | `processor.py:264` | Registros sem `ordem` são descartados |
| RN-02 | `latitude` e `longitude` são obrigatórios | `processor.py:274` | Registros sem coordenadas são descartados |
| RN-03 | Coordenadas devem estar dentro do bbox do RJ (lat −23.50 a −20.50, lon −45.00 a −40.50) | `config.py::RioBoundingBox`, `processor.py:282` | Registros fora do bbox são descartados |
| RN-04 | Coordenadas brutas usam vírgula como separador decimal | `processor.py::parse_float_br` | Conversão obrigatória antes de uso |
| RN-05 | Timestamps são Unix Epoch em milissegundos | `processor.py::parse_epoch_ms` | Divididos por 1000 na conversão para TIMESTAMPTZ |
| RN-06 | Timestamps válidos devem estar entre 2000-01-01 e 2100-01-01 | `processor.py:118` | Valores fora do range viram NULL |
| RN-07 | Velocidade negativa é inválida | `db.py:89` | Convertida para NULL no banco |
| RN-08 | Velocidade > 200 km/h é suspeita (mas mantida) | `processor.py:298` | Sinalizada no log como warning |
| RN-09 | Arquivos com prefixo `resposta-` não têm coordenadas e são ignorados | `processor.py:155`, `ingest_config.skip_file_prefixes` | Skip total do arquivo |
| RN-10 | Geometria é `geometry(Point, 4326)` WGS84 | `sql/02_schema.sql` | `ST_MakePoint(longitude, latitude)` (X=lon, Y=lat) |
| RN-11 | SRID padrão é EPSG:4326 (WGS84) | `db.py:_FLUSH_SQL` | Todos os pontos são armazenados com SRID 4326 |
| RN-12 | `campo ordem` é truncado em 20 caracteres | `processor.py:264` | Evita overflow na coluna `VARCHAR(20)` |
| RN-13 | `campo linha` é truncado em 20 caracteres | `processor.py:292` | Idem |
| RN-14 | Erros da lista em `pipeline_processed_files` são limitados a 50 | `db.py:346` | Evita arrays gigantes em banco |
| RN-15 | Um arquivo já processado não é reprocessado por padrão | `ingest_config.skip_processed`, `db.py::is_file_processed` | Idempotência via `pipeline_processed_files` |
| RN-16 | Particionamento usa `inserted_at` (não `datahora`) | `sql/02_schema.sql` | Garante que registros de treino (sem `datahora`) sempre caem em uma partição |
| RN-17 | `synchronous_commit=off` durante ingestão | `db.py:213` | Risco de perda das últimas transações em crash de OS — aceito pois dados vêm de arquivos locais |

---

## 12. Fluxogramas

### Fluxo de Ingestão

```mermaid
flowchart TD
    A([Início: run_ingest.sh]) --> B{.env existe?}
    B -- Não --> C[Copia .env.example → .env]
    B -- Sim --> D{.venv existe?}
    C --> D
    D -- Não --> E[Cria virtualenv]
    D -- Sim --> F{deps instaladas?}
    E --> F
    F -- Não --> G[pip install -r requirements.txt]
    F -- Sim --> H{Docker disponível?}
    G --> H
    H -- Não --> ERR1([Erro: Docker não encontrado])
    H -- Sim --> I{Postgres rodando?}
    I -- Não --> J[docker compose up -d]
    J --> K[wait_for_db.sh: pg_isready loop]
    I -- Sim --> L[python src/ingest.py]
    K --> L
    L --> M([Fim])
```

### Fluxo de Processamento por Arquivo

```mermaid
flowchart TD
    A([Arquivo JSON]) --> B[open + json.load]
    B -- JSONDecodeError --> ERR([Skip + log])
    B -- OK --> C{raiz é lista?}
    C -- Não --> ERR
    C -- Sim --> D[detect_file_type: nome + amostra raw0]
    D -- resposta / sem_coords --> SKIP([Skip total])
    D -- full / training / sem_resposta --> E[Itera registros]

    E --> F{registro é dict?}
    F -- Não --> INVALID[invalid_records++]
    F -- Sim --> G{ordem vazia?}
    G -- Sim --> INVALID
    G -- Não --> H[parse_float_br: lat + lon]
    H -- None --> INVALID
    H -- OK --> I{dentro do bbox RJ?}
    I -- Não --> INVALID
    I -- Sim --> J[parse campos opcionais]
    J --> K[_write_row: buffer TSV]
    K --> L[valid_records++]

    INVALID --> E
    L --> E
    E -- fim --> M([StringIO + ProcessingResult])
```

### Fluxo de Persistência

```mermaid
flowchart TD
    A([StringIO buffer TSV]) --> B{já processado?\npipeline_processed_files}
    B -- Sim --> SKIP([Skip — idempotência])
    B -- Não --> C[set_session_performance_params\nwork_mem=256MB sync_commit=off]
    C --> D[ensure_staging_table\nCREATE TEMP TABLE gps_staging]
    D --> E[copy_buffer_to_staging\ncur.copy_from TSV → gps_staging]
    E --> F[flush_staging_to_main\nINSERT + ST_SetSRID + epoch→TIMESTAMPTZ]
    F --> G[truncate_staging\nTRUNCATE gps_staging]
    G --> H[COMMIT]
    H --> I[register_processed_file\nUPSERT pipeline_processed_files]
    I --> J[COMMIT]
    J --> K([Fim — N registros inseridos])

    E -- psycopg2 error --> ERR[ROLLBACK\ntruncate staging\nlog error\nskip arquivo]
```

### Fluxo de Treinamento

Não aplicável — não identificado no código analisado.

### Fluxo de Predição

Não aplicável — não identificado no código analisado.

---

## 13. Artefatos Gerados

| Artefato | Tipo | Gerado por | Localização | Quando usado |
|---|---|---|---|---|
| Logs de terminal | Saída Rich formatada | `logger_setup.py::RichHandler` | stdout | Durante execução |
| Arquivos de log | `.log` texto | `logger_setup.py::FileHandler` | `logs/ingest_YYYYMMDD_HHMMSS.log` | Auditoria, debug pós-execução |
| `gps.bus_tracking` | Tabela PostgreSQL particionada | `db.py::flush_staging_to_main` | PostgreSQL (Docker volume `gps_bus_postgres_data`) | Consultas geoespaciais |
| `gps.pipeline_processed_files` | Tabela PostgreSQL | `db.py::register_processed_file` | PostgreSQL | Controle de idempotência |
| `gps_staging` | TEMP TABLE PostgreSQL | `db.py::ensure_staging_table` | PostgreSQL (memória/disco temporário da sessão) | Intermediário por arquivo, destruído ao fechar conexão |
| Views analíticas | Views PostgreSQL | `sql/04_views.sql` | PostgreSQL | Consultas de análise |
| Índices | Estruturas B-Tree/GIST | `sql/03_indexes.sql` | PostgreSQL | Aceleração de queries |

### Detalhes dos Logs

Formato do arquivo de log:
```
2024-05-11 14:23:01 | INFO     | ingest       | [1/42] 2024-05-11_06.json | tipo=full | válidos=12340 | inseridos=12340 | (847ms)
2024-05-11 14:23:01 | WARNING  | processor    | Row 5 (D87779): velocidade suspeita=250 km/h (mantida no banco mas sinalizada)
```

Dois loggers nomeados são utilizados: `"ingest"` (criado em `ingest.py:51`) e `"processor"` (criado em `processor.py:23` via `logging.getLogger`). O logger `processor` herda o handler do root logger — **atenção**: o logger do processor não passa por `setup_logger`, portanto não grava em arquivo próprio.

---

## 14. Observabilidade

### Logs

| Nível | Exemplos de eventos |
|---|---|
| `DEBUG` | Criação da staging table, operações COPY, cada arquivo pulado por já processado |
| `INFO` | Versão PostgreSQL/PostGIS, arquivo processado com estatísticas, taxa de inserção |
| `WARNING` | JSON inválido, velocidade suspeita, falha ao registrar arquivo processado |
| `ERROR` | Falha de conexão ao banco, erro ao ler arquivo, erro no psycopg2 |
| `CRITICAL` | Exceção não tratada na pipeline principal |

### Métricas Coletadas (no Sumário Final)

Ao término da execução, `ingest.py::print_summary` exibe no terminal:

- Arquivos processados / com erros
- Registros lidos / válidos / inválidos / pulados
- Registros inseridos no banco
- Taxa de inserção (registros/segundo)
- Tempo total (HH:MM:SS)
- Taxa de aproveitamento (%)
- Primeiros 10 arquivos com problemas + primeiros 3 erros por arquivo

### Monitoramento do Banco

Queries de monitoramento disponíveis em `sql/05_queries_examples.sql`:

```sql
-- Uso de índices
SELECT indexname, idx_scan, pg_size_pretty(pg_relation_size(indexrelid))
FROM pg_stat_user_indexes WHERE schemaname = 'gps';

-- Tamanho de tabelas e índices
SELECT tablename, pg_size_pretty(pg_total_relation_size(...))
FROM pg_tables WHERE schemaname = 'gps';
```

### Tratamento de Exceções

- Exceções de arquivo único são capturadas em `ingest.py::process_single_file` (linha 229) — pipeline continua
- Exceções fatais são capturadas em `ingest.py::main` (linha 480) com `logger.critical` + exit code 1
- `KeyboardInterrupt` resulta em exit code 130 (convenção Unix)
- Rollback automático via context manager `DatabaseManager.connection()` (linha 175)

---

## 15. Análise Crítica da Implementação

### Pontos Fortes

**1. Padrão COPY via Staging**
A escolha de usar COPY sobre tabela temporária sem índices é a abordagem mais eficiente disponível no PostgreSQL para ingestão em massa. A construção de geometria no mesmo `INSERT SELECT` elimina um passo adicional de UPDATE.
*Evidência*: `db.py:_FLUSH_SQL`, `db.py:257–283`

**2. Idempotência por arquivo**
O controle via `pipeline_processed_files` com upsert (`ON CONFLICT DO UPDATE`) garante que re-execuções após falhas são seguras e retomam do ponto correto, sem duplicar dados.
*Evidência*: `db.py:_REGISTER_FILE_SQL`, `db.py:308–319`

**3. Tolerância a falhas por arquivo**
Erros em um arquivo (JSON inválido, erro de banco) não abortam a pipeline inteira — o arquivo é registrado como com erro e o próximo é processado.
*Evidência*: `ingest.py:225–238`

**4. Configuração centralizada e imutável**
O uso de `@dataclass(frozen=True)` em `config.py` evita mutação acidental das configurações durante a execução. A propriedade `.dsn` nunca expõe a senha em `__repr__`.
*Evidência*: `config.py:26`, `config.py:57`

**5. Logging dual (terminal + arquivo)**
A separação entre `RichHandler` (INFO, terminal) e `FileHandler` (DEBUG, arquivo) permite debugging detalhado sem poluir a saída do terminal em produção.
*Evidência*: `logger_setup.py:72–95`

**6. Particionamento por `inserted_at` e não por `datahora`**
Registros de treino não têm `datahora` (NULL), então particionar por `datahora` faria todos cair na partição default. Usar `inserted_at` garante distribuição correta.
*Evidência*: `sql/02_schema.sql`, comentário inline

---

### Problemas Identificados

**1. Logger do `processor.py` não grava em arquivo**
O módulo `processor.py` usa `logging.getLogger("processor")` diretamente sem passar por `setup_logger`. Isso significa que mensagens do processor no nível DEBUG nunca chegam ao arquivo de log — apenas ao terminal via propagação para o root logger.
*Evidência*: `processor.py:23` vs `logger_setup.py:38`

**2. `main.py` é um stub sem funcionalidade**
O entrypoint declarado no `pyproject.toml` (`main.py`) não faz nada. O ponto de entrada real é `src/ingest.py`. Isso pode confundir novos desenvolvedores.
*Evidência*: `main.py:1–5`

**3. Conexão única por pipeline (sem pool)**
A pipeline usa uma única conexão persistente durante toda a execução. Em ambientes com múltiplos workers ou integração futura com outras aplicações, isso pode ser um gargalo. `psycopg2` não tem connection pool nativo.
*Evidência*: `db.py::connection()`, `ingest.py:396`

**4. Erros de `processor.py` não chegam ao arquivo de log**
Como o logger `processor` não tem `FileHandler`, erros de validação de registros individuais (como coordenadas inválidas) só aparecem no terminal e não são gravados no arquivo `logs/ingest_*.log`.
*Evidência*: `processor.py:23`

**5. `synchronous_commit=off` sem documentação de risco explícita para o usuário**
O parâmetro é configurado silenciosamente. Em caso de crash do OS durante ingestão, as últimas transações podem ser perdidas. Isso está comentado no código mas não alertado ao usuário no terminal.
*Evidência*: `db.py:213`

---

### Riscos

| Risco | Severidade | Probabilidade | Descrição |
|---|---|---|---|
| Perda de dados por `synchronous_commit=off` | Médio | Baixa | Crash de OS durante ingestão pode perder últimas transações |
| Crescimento ilimitado da tabela default | Médio | Média | Dados com `inserted_at` fora do range 2024-04/06 vão para `bus_tracking_default`. Se a pipeline for re-executada no futuro (2026+), todos os dados irão para a partição default, degradando performance |
| Ausência de deduplicação intra-arquivo | Baixo | Baixa | O mesmo veículo pode aparecer várias vezes no mesmo arquivo sem deduplicação |
| Staging table perdida em restart de sessão | Informacional | — | A TEMP TABLE é destruída se a conexão cair durante o processamento. A pipeline não verifica se staging existe antes de truncar. O `ensure_staging_table` usa `IF NOT EXISTS`, o que mitiga mas não elimina o risco |
| Velocidades anômalas (> 200 km/h) inseridas | Baixo | Baixa | Mantidas no banco por decisão explícita, mas podem distorcer análises estatísticas |

---

### Possíveis Melhorias (por Impacto)

**Alta prioridade:**

1. **Adicionar partições futuras**: Criar partições para 2025/2026 preventivamente ou implementar criação automática de partições (via `pg_partman`). Sem isso, dados novos acumulam na `bus_tracking_default`.

2. **Corrigir logging do `processor`**: Passar `logs_dir` para `processor.py` ou usar `setup_logger("processor", ...)` para garantir que erros de validação sejam gravados em arquivo.

3. **Documentar risco de `synchronous_commit=off`** no terminal: Emitir um warning explícito informando ao usuário o trade-off antes de iniciar.

**Média prioridade:**

4. **Implementar `main.py` funcional**: Converter `main.py` em entrypoint real que chama `src/ingest.py`, ou remover e atualizar `pyproject.toml` para apontar para `src/ingest.py:main`.

5. **Adicionar connection pool**: Para uso em ambiente com múltiplos processos ou integração futura com API, migrar para `psycopg2.pool.SimpleConnectionPool` ou `psycopg3` com pool nativo.

6. **Deduplicação intra-arquivo**: Adicionar `DISTINCT ON (ordem, datahora_ms)` no `_FLUSH_SQL` para evitar duplicatas dentro de um mesmo arquivo.

**Baixa prioridade:**

7. **Testes automatizados**: O projeto não tem nenhum teste (`pytest` não está em `requirements.txt` e não há diretório `tests/`). Testes de integração contra o banco Docker são críticos para garantir que mudanças no SQL de flush não quebrem a geometria.

8. **Benchmark automatizado**: Adicionar um teste que asserte o throughput mínimo (≥ 500k registros/minuto) para detectar regressões de performance.
