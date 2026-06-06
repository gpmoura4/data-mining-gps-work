# GPS Bus Rio de Janeiro — Pipeline de Ingestão PostGIS

Pipeline profissional para ingestão, armazenamento e consulta geoespacial de dados GPS de ônibus do Rio de Janeiro, usando **PostgreSQL 16 + PostGIS 3.4** via **Docker**.

---

## Sumário

- [Arquitetura](#arquitetura)
- [Pré-requisitos](#pré-requisitos)
- [Instalação rápida](#instalação-rápida)
- [Configuração](#configuração)
- [Subindo o banco de dados](#subindo-o-banco-de-dados)
- [Executando a ingestão](#executando-a-ingestão)
- [Acompanhando os logs](#acompanhando-os-logs)
- [Conectando ao banco](#conectando-ao-banco)
- [Consultas SQL e exemplos geoespaciais](#consultas-sql-e-exemplos-geoespaciais)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Modelagem do banco de dados](#modelagem-do-banco-de-dados)
- [Estratégias de performance](#estratégias-de-performance)
- [Solução de problemas](#solução-de-problemas)

---

## Arquitetura

```
dataset/
└── *.json  ──►  processor.py (parse + validação)
                      │
                      ▼
               StringIO TSV buffer
                      │
                      ▼
              COPY → gps_staging   ← tabela temporária sem índice
                      │
                      ▼
              INSERT SELECT        ← ST_SetSRID(ST_MakePoint(lon, lat), 4326)
                      │
                      ▼
          gps.bus_tracking (particionada por mês)
          ├── bus_tracking_2024_04
          ├── bus_tracking_2024_05
          └── bus_tracking_default
```

**Por que COPY via staging?**
O PostgreSQL COPY é 10–100× mais rápido que `INSERT VALUES` individuais. A tabela de staging não tem índices, constraints ou triggers — apenas recebe dados brutos na velocidade máxima de escrita. Depois, um único `INSERT ... SELECT` com `ST_SetSRID(ST_MakePoint(...))` transfere os dados para a tabela principal já com a geometria construída.

---

## Pré-requisitos

| Software | Versão mínima | Verificação |
|---|---|---|
| Docker | 24.x | `docker --version` |
| Docker Compose | 2.x (plugin) | `docker compose version` |
| Python | 3.10+ | `python3 --version` |
| pg_isready | PostgreSQL client | `which pg_isready` |

```bash
# Ubuntu / Debian — instalar pg_isready sem o servidor completo
sudo apt install postgresql-client
```

---

## Instalação rápida

```bash
# 1. Clone / acesse o diretório do projeto
cd /caminho/para/gps

# 2. Crie o arquivo de configuração
cp .env.example .env
# Edite .env se necessário (senha, porta, etc.)

# 3. Use o script all-in-one (recomendado)
chmod +x scripts/run_ingest.sh scripts/wait_for_db.sh
./scripts/run_ingest.sh
```

O script `run_ingest.sh`:
1. Cria o virtualenv Python automaticamente
2. Instala dependências do `requirements.txt`
3. Inicia o Docker (se não estiver rodando)
4. Aguarda o PostgreSQL ficar saudável
5. Executa a pipeline de ingestão

---

## Configuração

Copie `.env.example` para `.env` e ajuste:

```ini
# Conexão com o banco
DB_HOST=localhost
DB_PORT=5432
DB_NAME=gps_bus_rio
DB_USER=gps_user
DB_PASSWORD=gps_secure_pass_2024

# Dataset
DATASET_DIR=./dataset

# Performance (aumente BATCH_SIZE com mais RAM disponível)
BATCH_SIZE=100000

# Comportamento da pipeline
SKIP_PROCESSED=true           # Pula arquivos já ingeridos (idempotência)
VALIDATE_RIO_BBOX=true         # Rejeita coords fora do Rio de Janeiro
SKIP_FILE_PREFIXES=resposta-   # Arquivos "resposta-" sem coords são ignorados
```

---

## Subindo o banco de dados

```bash
# Subir PostgreSQL + PostGIS em background
docker compose up -d

# Verificar status e saúde dos containers
docker compose ps

# Acompanhar logs do banco em tempo real
docker compose logs -f postgres

# Subir com pgAdmin (interface web em http://localhost:5050)
docker compose --profile tools up -d

# Parar containers (dados persistem no volume)
docker compose down

# Parar e APAGAR todos os dados (irreversível!)
docker compose down -v
```

---

## Executando a ingestão

### Via script all-in-one (recomendado)

```bash
./scripts/run_ingest.sh               # Ingestão completa
./scripts/run_ingest.sh --dry-run     # Valida sem inserir no banco
./scripts/run_ingest.sh --force       # Reprocessa todos os arquivos
./scripts/run_ingest.sh --file-filter treino   # Só arquivos de treino
```

### Via Python diretamente

```bash
source .venv/bin/activate

python src/ingest.py                             # Ingestão completa
python src/ingest.py --dry-run                   # Dry run
python src/ingest.py --force                     # Força reprocessamento
python src/ingest.py --file-filter 2024-04-26    # Filtra por data
python src/ingest.py --dataset-dir /outro/path   # Dataset customizado
python src/ingest.py --help                      # Ajuda completa
```

### O que aparece no terminal

```
╔══════════════════════════════════════════════════════════╗
║     GPS Bus Rio de Janeiro                               ║
║     Pipeline de Ingestão PostgreSQL + PostGIS            ║
║                                                          ║
║  Dataset:  ./dataset        Arquivos: 126                ║
║  Banco:    localhost:5432/gps_bus_rio                    ║
║  Modo:     PRODUÇÃO                                      ║
╚══════════════════════════════════════════════════════════╝

[14:23:01] PostgreSQL: PostgreSQL 16.3 | PostGIS: 3.4.2

  2024-04-26_00.json ━━━━━━━━━━━━━ 12%  16/126  ETA 0:05:10  48,230 reg/s

 ╭─────────────────── Sumário da Ingestão ───────────────────╮
 │ Arquivos processados          126                          │
 │ Registros lidos         66,245,780                        │
 │ Registros válidos       65,891,234  (99.5%)               │
 │ Registros inseridos     65,891,234                        │
 │ Taxa de inserção            47,320 reg/s                  │
 │ Tempo total                 0:23:17                       │
 ╰────────────────────────────────────────────────────────────╯
```

---

## Acompanhando os logs

```bash
# Logs detalhados em arquivo (DEBUG level)
tail -f logs/ingest_YYYYMMDD_HHMMSS.log

# Logs do PostgreSQL
docker compose logs -f postgres

# Status da ingestão via SQL
docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio \
    -c "SELECT * FROM gps.v_pipeline_status;"
```

---

## Conectando ao banco

### Credenciais (padrão do .env.example)

| Campo | Valor |
|---|---|
| Host | `localhost` |
| Porta | `5432` |
| Banco | `gps_bus_rio` |
| Usuário | `gps_user` |
| Senha | `gps_secure_pass_2024` |
| Schema | `gps` |

### psql

```bash
psql -h localhost -p 5432 -U gps_user -d gps_bus_rio
# Dentro do container:
docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio
```

### DBeaver

1. **Arquivo → Nova Conexão → PostgreSQL**
2. Host: `localhost` | Port: `5432`
3. Database: `gps_bus_rio` | Username: `gps_user`
4. Password: `gps_secure_pass_2024`
5. Em **PostgreSQL** (aba avançada): Default schema = `gps`
6. **Test Connection** → Finish

> Para ver geometrias: clique em uma célula com valor `geometry` → aba **Spatial Data**

### pgAdmin

Após `docker compose --profile tools up -d`:
1. Acesse http://localhost:5050
2. Login: `admin@gps.local` / `admin123`
3. Servidores → Registrar → Servidor:
   - Host: `postgres` (nome do serviço Docker, não localhost)
   - Port: `5432` | Database: `gps_bus_rio`
   - Username: `gps_user` | Password: `gps_secure_pass_2024`

### QGIS (visualização avançada)

1. Layer → Add PostGIS Layers → Nova Conexão
2. Host: `localhost`, Port: `5432`, DB: `gps_bus_rio`
3. Schema: `gps` | Table: `bus_tracking` | Geometry: `geom`
4. Estilize por `velocidade` (gradiente de cor) ou `linha`

---

## Consultas SQL e exemplos geoespaciais

### Verificações básicas

```sql
-- Total de registros
SELECT COUNT(*) FROM gps.bus_tracking;

-- Por tipo de arquivo
SELECT tipo_arquivo, COUNT(*) FROM gps.bus_tracking GROUP BY 1;

-- Por partição (com tamanhos)
SELECT * FROM gps.v_particoes;
```

### Última posição de cada veículo

```sql
SELECT * FROM gps.v_ultima_posicao LIMIT 20;
```

### Ônibus em raio de 1km do Cristo Redentor

```sql
SELECT ordem, linha, velocidade, datahora,
       ROUND(
           ST_Distance(
               geom::geography,
               ST_SetSRID(ST_MakePoint(-43.2105, -22.9519), 4326)::geography
           )::numeric
       ) AS metros
FROM gps.bus_tracking
WHERE ST_DWithin(
    geom::geography,
    ST_SetSRID(ST_MakePoint(-43.2105, -22.9519), 4326)::geography,
    1000  -- metros
)
ORDER BY metros
LIMIT 20;
```

### Trajeto de um ônibus (LineString para visualização)

```sql
SELECT ordem,
       ST_AsGeoJSON(ST_MakeLine(geom ORDER BY datahora)) AS trajeto_geojson,
       COUNT(*) AS pontos,
       MIN(datahora) AS inicio,
       MAX(datahora) AS fim
FROM gps.bus_tracking
WHERE ordem = 'D87779' AND datahora IS NOT NULL
GROUP BY ordem;
```

### Ônibus dentro de um bounding box (Zona Sul)

```sql
SELECT ordem, linha, latitude, longitude, datahora
FROM gps.bus_tracking
WHERE geom && ST_MakeEnvelope(-43.25, -23.00, -43.10, -22.85, 4326)
AND datahora IS NOT NULL
LIMIT 50;
```

### Estatísticas por linha

```sql
SELECT * FROM gps.v_resumo_por_linha LIMIT 10;
```

> Ver `sql/05_queries_examples.sql` para catálogo completo de queries.

---

## Estrutura do projeto

```
gps/
├── docker-compose.yml          # PostgreSQL + PostGIS + pgAdmin
├── .env.example                # Template de configuração
├── .gitignore
├── requirements.txt            # Dependências Python
├── README.md
│
├── sql/                        # DDL executado na inicialização do Docker
│   ├── 01_extensions.sql       # PostGIS, btree_gist, pg_stat_statements
│   ├── 02_schema.sql           # Tabelas particionadas + tabela de controle
│   ├── 03_indexes.sql          # GIST espacial, BTREE temporais, compostos
│   ├── 04_views.sql            # Views analíticas (última posição, resumos)
│   └── 05_queries_examples.sql # Referência de queries (não executado)
│
├── src/                        # Código Python da pipeline
│   ├── config.py               # Todas as configurações via env vars
│   ├── logger_setup.py         # Rich terminal + FileHandler detalhado
│   ├── db.py                   # Conexão psycopg2, COPY, staging flush
│   ├── processor.py            # Parse JSON, validação, TSV buffer
│   └── ingest.py               # CLI Click — entry point da pipeline
│
├── scripts/
│   ├── wait_for_db.sh          # Polling pg_isready com timeout
│   └── run_ingest.sh           # All-in-one: venv + docker + pipeline
│
└── logs/                       # Logs gerados (não versionados)
```

---

## Modelagem do banco de dados

### Tabela principal: `gps.bus_tracking`

```sql
CREATE TABLE gps.bus_tracking (
    id                  BIGSERIAL,
    ordem               VARCHAR(20)   NOT NULL,   -- Código do veículo
    linha               VARCHAR(20),              -- Linha/rota (nullable)
    latitude            DOUBLE PRECISION NOT NULL,
    longitude           DOUBLE PRECISION NOT NULL,
    geom                GEOMETRY(Point, 4326) NOT NULL, -- WGS84
    datahora            TIMESTAMPTZ,              -- GPS timestamp (nullable)
    datahoraenvio       TIMESTAMPTZ,
    datahoraservidor    TIMESTAMPTZ,
    velocidade          SMALLINT,                 -- km/h
    arquivo_origem      VARCHAR(512) NOT NULL,
    tipo_arquivo        VARCHAR(20)  NOT NULL,    -- full/training/sem_resposta
    inserted_at         TIMESTAMPTZ DEFAULT NOW()
) PARTITION BY RANGE (inserted_at);
```

### Decisões de design

| Decisão | Por quê |
|---|---|
| `PARTITION BY RANGE (inserted_at)` | Queries temporais varrem apenas partições relevantes. Para 66M+ registros, a diferença é de segundos vs. minutos |
| `geometry(Point, 4326)` | Compatível com GPS (WGS84), Google Maps, GeoJSON, QGIS. `::geography` cast sob demanda para distâncias métricas precisas |
| `BIGSERIAL` para PK | `INT` estouraria em ~2B registros; `BIGINT` suporta 9.2 quintilhões |
| `SMALLINT` para velocidade | Ônibus não passam de ~200 km/h. 2 bytes vs. 4 = economia significativa multiplicada por 66M linhas |
| `datahora` nullable | Arquivos `treino-` têm coordenadas mas sem timestamp — dados ainda úteis para análise espacial |
| Tabela staging temporária (TEMP) | Sem índices = COPY na velocidade máxima. Visível apenas na sessão atual. Auto-destruída ao fechar conexão |
| `synchronous_commit=off` em sessão | Commits assíncronos durante ingestão. Seguro pois a fonte é arquivo local (idempotente) |

### Índices

| Nome | Tipo | Coluna(s) | Uso |
|---|---|---|---|
| `idx_bus_tracking_geom` | GIST | `geom` | Queries espaciais: `ST_DWithin`, `&&` |
| `idx_bus_tracking_datahora` | BTREE DESC | `datahora` | Séries temporais, filtros de período |
| `idx_bus_tracking_ordem` | BTREE | `ordem` | Tracking por veículo |
| `idx_bus_tracking_linha` | BTREE | `linha` | Análise por rota |
| `idx_bus_tracking_linha_datahora` | BTREE composto | `linha, datahora DESC` | Rota + período (headway, frequência) |
| `idx_bus_tracking_geom_datahora` | GIST (btree_gist) | `geom, datahora` | Filtros espaço-temporais simultâneos |

---

## Estratégias de performance

### COPY em vez de INSERT (diferença fundamental)

```
INSERT individual: ~5.000 registros/s
COPY via psycopg2: ~50.000–200.000 registros/s
                    (10–40× mais rápido)
```

O COPY usa protocolo binário interno do PostgreSQL, evitando parse de SQL para cada linha.

### Tuning do PostgreSQL (configurado no docker-compose.yml)

```
shared_buffers = 512MB         # Cache de dados em memória
work_mem = 64MB                # Sort/hash em RAM (por query)
maintenance_work_mem = 256MB   # Para CREATE INDEX, VACUUM
checkpoint_completion_target = 0.9  # Distribui checkpoints
wal_buffers = 32MB             # Buffer do WAL
max_wal_size = 2GB             # Permite mais dados antes de checkpoint
```

### Para ingestão de volumes maiores (>500M registros)

```sql
-- 1. Antes da ingestão: dropar índices
DROP INDEX CONCURRENTLY gps.idx_bus_tracking_geom;

-- 2. Executar pipeline normalmente

-- 3. Depois: recriar índices em paralelo (não bloqueia leituras)
CREATE INDEX CONCURRENTLY idx_bus_tracking_geom
    ON gps.bus_tracking USING GIST (geom);

-- 4. Atualizar estatísticas do query planner
ANALYZE gps.bus_tracking;
```

---

## Tipos de arquivo suportados

| Prefixo | Tipo | Campos presentes | Ingerido? |
|---|---|---|---|
| *(sem prefixo)* | `full` | ordem, linha, lat, lon, datahora, velocidade, ... | ✅ completo |
| `treino-` | `training` | id, ordem, linha, lat, lon | ✅ sem timestamps |
| *(testes sem resposta)* | `sem_resposta` | ordem, linha, lat, lon, datahora, velocidade | ✅ completo |
| `resposta-` | `resposta` | id, datahora | ❌ sem coordenadas |

---

## Solução de problemas

### PostgreSQL não inicia

```bash
docker compose logs postgres | tail -50
# Porta ocupada? Altere DB_PORT=5433 no .env
```

### Erro de extensão PostGIS

```bash
docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio \
    -c "CREATE EXTENSION IF NOT EXISTS postgis;"
```

### Memória insuficiente

Reduza `BATCH_SIZE` no `.env`:
```ini
BATCH_SIZE=25000
```

### Reprocessar um arquivo específico

```bash
docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio -c \
    "DELETE FROM gps.pipeline_processed_files
     WHERE arquivo_nome = '2024-04-26_00.json';"

python src/ingest.py --file-filter 2024-04-26_00
```

### Verificar saúde do container

```bash
docker inspect gps_bus_postgres --format='{{.State.Health.Status}}'
# Deve retornar: healthy
```
