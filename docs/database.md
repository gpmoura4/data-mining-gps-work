# Database — GPS Bus Rio de Janeiro

Guia de referência para o banco de dados da pipeline de rastreamento GPS de ônibus do Rio de Janeiro.
Stack: **PostgreSQL 16 + PostGIS 3.4** via **Docker Compose**.

---

## Sumário

- [Pré-requisitos](#pré-requisitos)
- [Variáveis de ambiente](#variáveis-de-ambiente)
- [Subindo o banco](#subindo-o-banco)
- [Estrutura do banco de dados](#estrutura-do-banco-de-dados)
- [Acesso ao banco](#acesso-ao-banco)
- [pgAdmin (interface web)](#pgadmin-interface-web)
- [Instalando dependências Python](#instalando-dependências-python)
- [Executando a ingestão](#executando-a-ingestão)
- [Views úteis para consulta](#views-úteis-para-consulta)

---

## Pré-requisitos

| Ferramenta | Versão mínima | Verificação |
|---|---|---|
| Docker | 24.x | `docker --version` |
| Docker Compose | 2.x (plugin) | `docker compose version` |
| Python | 3.10+ | `python3 --version` |
| uv *(opcional)* | qualquer | `uv --version` |

---

## Variáveis de ambiente

Crie um arquivo `.env` na raiz do projeto. Se o arquivo não existir, os valores padrão abaixo são usados automaticamente.

```env
# ── Banco de dados ──────────────────────────────────
DB_HOST=localhost
DB_PORT=5432
DB_NAME=gps_bus_rio
DB_USER=gps_user
DB_PASSWORD=gps_secure_pass_2024

# ── Pipeline de ingestão ─────────────────────────────
DATASET_DIR=./dataset          # Diretório com os arquivos JSON do dataset
LOGS_DIR=./logs                # Diretório para arquivos de log
BATCH_SIZE=100000              # Registros por operação COPY (ajuste conforme RAM)
SKIP_PROCESSED=true            # Ignora arquivos já processados (idempotência)
VALIDATE_RIO_BBOX=true         # Rejeita coordenadas fora do bounding box do RJ
SKIP_FILE_PREFIXES=resposta-   # Prefixos de arquivo a ignorar
LOG_LEVEL=INFO                 # DEBUG | INFO | WARNING | ERROR

# ── pgAdmin (interface web — opcional) ───────────────
PGADMIN_EMAIL=admin@gps.com
PGADMIN_PASSWORD=admin123
PGADMIN_PORT=5050
```

> **Segurança**: não versione o `.env` com credenciais reais. O `.gitignore` deve conter `.env`.

---

## Subindo o banco

### Somente o PostgreSQL

```bash
docker compose up -d postgres
```

Aguardar o healthcheck ficar `healthy` (~30 s):

```bash
docker compose ps
```

### PostgreSQL + pgAdmin

```bash
docker compose --profile tools up -d

# Confirme que a porta do pgAdmin foi publicada no host:
docker compose port pgadmin 80   # esperado: 0.0.0.0:5050 (ou PGADMIN_PORT)
```

> Se aparecer `address already in use` (ex.: a porta `5050` já usada pelo VS Code ou outro processo),
> defina uma porta livre em `PGADMIN_PORT` no `.env` e recrie o container:
> `docker compose --profile tools up -d --force-recreate pgadmin`.
> Detalhes em [`docs/docker-database.md`](docker-database.md#solução-de-problemas).

### Parando os serviços

```bash
docker compose down          # para e remove containers (dados persistem nos volumes)
docker compose down -v       # DESTRÓI os volumes (apaga todos os dados)
```

---

## Estrutura do banco de dados

Todos os objetos ficam no schema **`gps`**, criado automaticamente pelos scripts em `sql/` na primeira inicialização.

### Scripts de inicialização (ordem de execução)

| Arquivo | O que faz |
|---|---|
| `sql/01_extensions.sql` | Ativa `postgis`, `postgis_topology`, `btree_gist`, `pg_stat_statements` |
| `sql/02_schema.sql` | Cria o schema `gps`, tabelas e partições |
| `sql/03_indexes.sql` | Cria todos os índices (GIST espacial, B-Tree temporais) |
| `sql/04_views.sql` | Cria as views analíticas |
| `sql/05_queries_examples.sql` | Exemplos de consultas geoespaciais |

---

### Tabela principal: `gps.bus_tracking`

Tabela particionada por `RANGE` na coluna `inserted_at` (mês de ingestão).

| Coluna | Tipo | Descrição |
|---|---|---|
| `id` | `BIGSERIAL` | Chave primária (64-bit) |
| `ordem` | `VARCHAR(20)` | Identificador do veículo (ex: `D87779`) |
| `linha` | `VARCHAR(20)` | Código da linha/rota (ex: `474`, `SN474`) |
| `latitude` | `DOUBLE PRECISION` | Latitude decimal — válida entre −90 e 90 |
| `longitude` | `DOUBLE PRECISION` | Longitude decimal — válida entre −180 e 180 |
| `geom` | `GEOMETRY(Point, 4326)` | Ponto PostGIS em WGS84 derivado de lat/lon |
| `datahora` | `TIMESTAMPTZ` | Timestamp da leitura GPS (pode ser NULL) |
| `datahoraenvio` | `TIMESTAMPTZ` | Timestamp de envio pelo veículo |
| `datahoraservidor` | `TIMESTAMPTZ` | Timestamp de chegada no servidor |
| `velocidade` | `SMALLINT` | Velocidade instantânea em km/h |
| `arquivo_origem` | `VARCHAR(512)` | Arquivo JSON de origem |
| `tipo_arquivo` | `VARCHAR(20)` | `teste` \| `testes sem resposta` \| `treino` (derivado da subpasta de origem) |
| `inserted_at` | `TIMESTAMPTZ` | Timestamp de ingestão (chave de partição) |

**Partições existentes:**

| Partição | Período coberto |
|---|---|
| `gps.bus_tracking_2024_04` | Abril 2024 |
| `gps.bus_tracking_2024_05` | Maio 2024 |
| `gps.bus_tracking_2024_06` | Junho 2024 |
| `gps.bus_tracking_default` | Qualquer data fora das partições acima |

---

### Tabela de controle: `gps.pipeline_processed_files`

Registra cada arquivo processado pela pipeline, permitindo **re-execução idempotente** após falhas.

| Coluna | Descrição |
|---|---|
| `arquivo_relativo` | Caminho relativo do arquivo (chave única) |
| `tipo_arquivo` | Rótulo derivado da subpasta de origem (`teste` / `testes sem resposta` / `treino`) |
| `registros_total` | Total de linhas lidas |
| `registros_inseridos` | Linhas efetivamente inseridas |
| `registros_invalidos` | Linhas rejeitadas (coordenada fora do bbox, JSON inválido etc.) |
| `erros_lista` | Array com mensagens de erro |
| `tempo_processamento_ms` | Duração do processamento em ms |
| `processado_em` | Timestamp de conclusão |

---

### Índices criados

| Índice | Tipo | Colunas | Finalidade |
|---|---|---|---|
| `idx_bus_tracking_geom` | GIST | `geom` | Queries espaciais (`ST_DWithin`, `&&`) |
| `idx_bus_tracking_datahora` | B-Tree DESC | `datahora` | Filtro temporal |
| `idx_bus_tracking_ordem` | B-Tree | `ordem` | Rastreamento por veículo |
| `idx_bus_tracking_ordem_datahora` | B-Tree | `ordem, datahora DESC` | Tracking por veículo + período |
| `idx_bus_tracking_linha` | B-Tree | `linha` | Filtro por linha/rota |
| `idx_bus_tracking_linha_datahora` | B-Tree | `linha, datahora DESC` | Análise de headway por linha |
| `idx_bus_tracking_geom_datahora` | GIST | `geom, datahora` | Queries espaço-temporais combinadas |

---

## Acesso ao banco

### Via psql (linha de comando)

```bash
# Usando credenciais padrão
psql -h localhost -p 5432 -U gps_user -d gps_bus_rio

# Ou se o container estiver rodando
docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio
```

### String de conexão (URI)

```
postgresql://gps_user:gps_secure_pass_2024@localhost:5432/gps_bus_rio
```

### Em Python (psycopg2)

```python
import psycopg2

conn = psycopg2.connect(
    host="localhost",
    port=5432,
    dbname="gps_bus_rio",
    user="gps_user",
    password="gps_secure_pass_2024",
    options="-c search_path=gps,public"
)
```

O módulo `src/config.py` expõe o `DatabaseConfig` com a propriedade `.dsn` e `.url` pré-configuradas via variáveis de ambiente.

---

## pgAdmin (interface web)

Disponível apenas com o profile `tools` ativo:

```bash
docker compose --profile tools up -d
```

| Parâmetro | Valor padrão |
|---|---|
| URL de acesso | `http://localhost:5050` (ou `PGADMIN_PORT`) |
| E-mail | `admin@gps.com` |
| Senha | `admin123` |

> O serviço roda em **modo desktop** (`PGADMIN_CONFIG_SERVER_MODE=False`): não há tela de login —
> a interface abre direto. E-mail e senha acima são usados apenas internamente pelo pgAdmin.

**Registrando o servidor no pgAdmin:**

1. Acesse `http://localhost:5050`
2. Clique em **Add New Server**
3. **General → Name**: `GPS Bus RJ`
4. **Connection:**
   - Host: `postgres` *(nome do serviço Docker — funciona dentro da rede `gps_bus_network`)*
   - Port: `5432`
   - Database: `gps_bus_rio`
   - Username: `gps_user`
   - Password: `gps_secure_pass_2024`

> Use `localhost` como host se estiver conectando de fora do Docker.

---

## Instalando dependências Python

### Com uv (recomendado)

```bash
uv venv
uv pip install -r requirements.txt
```

### Com pip

```bash
python -m venv .venv
source .venv/bin/activate      # Linux/macOS
.venv\Scripts\activate         # Windows
pip install -r requirements.txt
```

### Dependências principais

| Pacote | Versão | Finalidade |
|---|---|---|
| `psycopg2-binary` | ≥ 2.9.9 | Driver PostgreSQL |
| `python-dotenv` | ≥ 1.0.1 | Carregamento do `.env` |
| `rich` | ≥ 13.7.1 | Formatação de terminal e progress bars |
| `click` | ≥ 8.1.7 | Interface CLI |
| `tqdm` | ≥ 4.66.4 | Barra de progresso alternativa |

---

## Executando a ingestão

Com o banco `healthy` e o `.env` configurado:

```bash
# Aguarda o banco ficar disponível e inicia a ingestão
bash scripts/run_ingest.sh

# Ou diretamente
python -m src.ingest
```

A pipeline:
1. Lê os arquivos JSON em `DATASET_DIR`
2. Valida coordenadas e campos obrigatórios
3. Usa `COPY` via tabela staging (sem índices) para máxima velocidade
4. Transfere para `gps.bus_tracking` com `ST_SetSRID(ST_MakePoint(lon, lat), 4326)`
5. Registra o resultado em `gps.pipeline_processed_files`

Arquivos já presentes em `pipeline_processed_files` são ignorados automaticamente (`SKIP_PROCESSED=true`).

**Throughput esperado:** ≥ 500 000 registros/minuto em hardware padrão (4 vCPU, 8 GB RAM).

---

## Views úteis para consulta

```sql
-- Última posição conhecida de cada veículo
SELECT * FROM gps.v_ultima_posicao LIMIT 10;

-- Estatísticas por linha (total de ônibus, velocidade média, % parado)
SELECT * FROM gps.v_resumo_por_linha LIMIT 20;

-- Estatísticas por veículo individual
SELECT * FROM gps.v_resumo_por_veiculo LIMIT 20;

-- Status consolidado da ingestão (arquivos processados, taxa de sucesso)
SELECT * FROM gps.v_pipeline_status;

-- Tamanho e linhas estimadas por partição
SELECT * FROM gps.v_particoes;
```

### Exemplo de query geoespacial

```sql
-- Ônibus a menos de 500 m do Cristo Redentor nas últimas 24 h
SELECT ordem, linha, velocidade, datahora,
       ST_Distance(geom::geography, ST_MakePoint(-43.2105, -22.9519)::geography) AS dist_metros
FROM gps.bus_tracking
WHERE datahora > NOW() - INTERVAL '24 hours'
  AND ST_DWithin(
        geom::geography,
        ST_MakePoint(-43.2105, -22.9519)::geography,
        500
      )
ORDER BY dist_metros;
```

### Registros de uma linha por tipo de dataset

```sql
-- Substitua '474' pela linha desejada e ajuste o tipo_arquivo conforme necessário.
-- Rótulos derivados da subpasta de origem do dataset:
--   'treino'              → dataset de treino completo (com timestamps e velocidade)
--   'teste'               → conjunto-alvo de previsão (posição sem timestamp)
--   'testes sem resposta' → teste sem gabarito (estrutura completa)

SELECT id, ordem, linha, latitude, longitude, geom,
       datahora, datahoraenvio, datahoraservidor, velocidade,
       arquivo_origem, tipo_arquivo, inserted_at
FROM gps.bus_tracking
WHERE linha = '474'
  AND tipo_arquivo = 'treino'   -- altere para 'teste' ou 'testes sem resposta' conforme necessário
ORDER BY datahoraservidor
LIMIT 100;
```

### Registro único por id

```sql
-- Substitua 123456 pelo id desejado
SELECT id, ordem, linha, latitude, longitude,
       ST_AsText(geom)          AS geom_wkt,
       datahora, datahoraenvio, datahoraservidor,
       velocidade, arquivo_origem, tipo_arquivo, inserted_at
FROM gps.bus_tracking
WHERE id = 123456;
```

---

## Regras de Qualidade de Dados

O catálogo de regras de limpeza está em [`docs/cleaning_rules_catalog.md`](cleaning_rules_catalog.md).

Ele define 12 regras formais derivadas exclusivamente do EDA (`eda_data_quality.ipynb`), cada uma
com evidência quantificada, critério SQL de identificação, ação recomendada e classificação
(Remover / Manter com ressalva). Este catálogo é a fonte autorizada para a construção da tabela
`gps_clean` (spec 004).

Scripts de verificação SQL individuais estão em `sql/verify/` (um arquivo por regra, mais
`00_constants.sql` com os limiares do notebook). Para executar:

```bash
psql $DATABASE_URL -f sql/verify/r04_desvio_temporal_grave.sql
# Retorna ~100.114 registros com desvio temporal grave
```
