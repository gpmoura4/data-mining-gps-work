-- ============================================================
-- 02_schema.sql
-- Modelagem do banco de dados GPS Bus Rio de Janeiro
-- ============================================================
-- DECISÕES DE DESIGN:
--
-- 1. TABELA PARTICIONADA POR RANGE (datahora)
--    Por quê: Datasets de séries temporais se beneficiam imensamente
--    de particionamento por data. Queries com filtro de período
--    (WHERE datahora BETWEEN ...) varrrem apenas as partições relevantes,
--    reduzindo I/O drasticamente. Para 66M+ registros, a diferença
--    é de segundos vs. minutos.
--
-- 2. geometry(Point, 4326) — WGS84
--    Por quê: EPSG:4326 é o sistema de coordenadas do GPS (latitude/longitude
--    em graus decimais). Compatível com Google Maps, OpenStreetMap, GeoJSON.
--    Alternativa seria usar geography(Point, 4326) que calcula distâncias
--    geodésicas automaticamente, mas é 10-20x mais lento.
--    Com geometry, usamos ST_Distance com ::geography apenas quando precisamos
--    de distâncias precisas em metros.
--
-- 3. BIGSERIAL como PK
--    Por quê: Volume potencialmente alto (>100M registros). BIGINT (64-bit)
--    evita overflow. SERIAL (32-bit) atingiria o limite em ~2 bilhões de linhas.
--
-- 4. SMALLINT para velocidade
--    Por quê: Velocidade de ônibus raramente ultrapassa 32.767 km/h.
--    Economiza 2 bytes por linha vs. INTEGER — multiplique por 66M registros.
--
-- 5. VARCHAR com limite explícito
--    Por quê: Evita inserção acidental de dados corrompidos. Os campos
--    "ordem" e "linha" têm tamanhos conhecidos na fonte dos dados.
-- ============================================================

-- ────────────────────────────────────────────────────────────
-- Schema dedicado para organização
-- ────────────────────────────────────────────────────────────
CREATE SCHEMA IF NOT EXISTS gps;

-- ============================================================
-- TABELA PRINCIPAL: gps.bus_tracking (PARTICIONADA POR TEMPO)
-- ============================================================
CREATE TABLE IF NOT EXISTS gps.bus_tracking (
    -- Identificação
    id                  BIGSERIAL,
    ordem               VARCHAR(20)   NOT NULL,  -- Código do ônibus (ex: "D87779")
    linha               VARCHAR(20),             -- Linha/rota (ex: "2336", "SN474")

    -- Coordenadas brutas (preservadas para auditoria e debugging)
    latitude            DOUBLE PRECISION NOT NULL
                        CONSTRAINT chk_latitude CHECK (latitude BETWEEN -90 AND 90),
    longitude           DOUBLE PRECISION NOT NULL
                        CONSTRAINT chk_longitude CHECK (longitude BETWEEN -180 AND 180),

    -- Geometria espacial: ponto em WGS84 (EPSG:4326)
    -- DERIVADA de latitude/longitude — sempre consistente
    -- Computada no INSERT SELECT a partir dos valores numéricos
    geom                GEOMETRY(Point, 4326) NOT NULL,

    -- Timestamps — timezone UTC, convertido de Unix Epoch milliseconds
    datahora            TIMESTAMPTZ,             -- Momento da leitura GPS (pode ser NULL em arquivos treino-)
    datahoraenvio       TIMESTAMPTZ,             -- Momento do envio pelo ônibus
    datahoraservidor    TIMESTAMPTZ,             -- Momento de chegada no servidor

    -- Telemetria
    velocidade          SMALLINT
                        CONSTRAINT chk_velocidade CHECK (velocidade IS NULL OR velocidade >= 0),

    -- Metadados de ingestão
    arquivo_origem      VARCHAR(512)  NOT NULL,  -- Caminho relativo do arquivo fonte
    tipo_arquivo        VARCHAR(20)   NOT NULL    -- 'teste', 'testes sem resposta', 'treino'
                        CONSTRAINT chk_tipo CHECK (tipo_arquivo IN ('teste', 'testes sem resposta', 'treino')),
    inserted_at         TIMESTAMPTZ  DEFAULT NOW() NOT NULL,

    -- PK composta com partição (exigência do PostgreSQL para tabelas particionadas)
    -- datahora pode ser NULL (arquivos treino), então particionamos por inserted_at
    PRIMARY KEY (id, inserted_at)

) PARTITION BY RANGE (inserted_at);

-- Comentários documentando o modelo
COMMENT ON TABLE  gps.bus_tracking IS 'Dados de rastreamento GPS de ônibus do Rio de Janeiro';
COMMENT ON COLUMN gps.bus_tracking.ordem IS 'Identificador único do veículo (ex: D87779, A29025)';
COMMENT ON COLUMN gps.bus_tracking.linha IS 'Código da linha/rota (ex: 474, SN474, 2336)';
COMMENT ON COLUMN gps.bus_tracking.geom IS 'Ponto geoespacial em WGS84 (EPSG:4326): ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)';
COMMENT ON COLUMN gps.bus_tracking.datahora IS 'Timestamp da leitura GPS — convertido de Unix Epoch ms';
COMMENT ON COLUMN gps.bus_tracking.velocidade IS 'Velocidade instantânea em km/h reportada pelo veículo';
COMMENT ON COLUMN gps.bus_tracking.arquivo_origem IS 'Caminho relativo do arquivo JSON de origem';
COMMENT ON COLUMN gps.bus_tracking.tipo_arquivo IS 'Rótulo derivado da subpasta de origem do dataset: teste | testes sem resposta | treino';

-- ============================================================
-- PARTIÇÕES MENSAIS
-- Os dados cobrem Abril e Maio de 2024
-- A partição "default" captura qualquer data fora do range
-- ============================================================

-- Partição para dados inseridos em qualquer data de 2024 (cobertura segura)
-- Subdividimos por inserted_at (data de processamento) para garantir
-- que todos os registros caiam em alguma partição

CREATE TABLE IF NOT EXISTS gps.bus_tracking_2024_04
    PARTITION OF gps.bus_tracking
    FOR VALUES FROM ('2024-04-01 00:00:00+00') TO ('2024-05-01 00:00:00+00');

CREATE TABLE IF NOT EXISTS gps.bus_tracking_2024_05
    PARTITION OF gps.bus_tracking
    FOR VALUES FROM ('2024-05-01 00:00:00+00') TO ('2024-06-01 00:00:00+00');

CREATE TABLE IF NOT EXISTS gps.bus_tracking_2024_06
    PARTITION OF gps.bus_tracking
    FOR VALUES FROM ('2024-06-01 00:00:00+00') TO ('2024-07-01 00:00:00+00');

-- Partição padrão: captura registros fora das partições explícitas
-- Útil para dados históricos ou futuros não previstos
CREATE TABLE IF NOT EXISTS gps.bus_tracking_default
    PARTITION OF gps.bus_tracking DEFAULT;

-- ============================================================
-- TABELA DE CONTROLE DA PIPELINE
-- Rastreia arquivos já processados para permitir re-execução
-- idempotente (resume após falhas sem duplicar dados)
-- ============================================================
CREATE TABLE IF NOT EXISTS gps.pipeline_processed_files (
    id                  SERIAL PRIMARY KEY,
    arquivo_relativo    VARCHAR(512)  NOT NULL UNIQUE,  -- Caminho relativo do dataset
    arquivo_nome        VARCHAR(255)  NOT NULL,
    tipo_arquivo        VARCHAR(20)   NOT NULL,
    registros_total     INTEGER       DEFAULT 0,
    registros_validos   INTEGER       DEFAULT 0,
    registros_inseridos INTEGER       DEFAULT 0,
    registros_invalidos INTEGER       DEFAULT 0,
    erros_lista         TEXT[],                        -- Array de mensagens de erro
    tempo_processamento_ms INTEGER,
    processado_em       TIMESTAMPTZ   DEFAULT NOW()
);

COMMENT ON TABLE gps.pipeline_processed_files IS 'Histórico de arquivos processados pela pipeline de ingestão';
COMMENT ON COLUMN gps.pipeline_processed_files.arquivo_relativo IS 'Caminho relativo a partir do DATASET_DIR — chave de idempotência';

-- Índice para lookup rápido por nome de arquivo
CREATE INDEX IF NOT EXISTS idx_pipeline_arquivo
    ON gps.pipeline_processed_files (arquivo_relativo);

-- ============================================================
-- TABELA STAGING — TEMPORÁRIA POR TRANSAÇÃO
-- Recebe dados brutos via COPY para transformação
-- Não tem índices nem constraints para máxima velocidade de escrita
-- Criada dinamicamente pela aplicação como TEMP TABLE
-- (Este DDL é apenas documentação — a app cria como TEMP)
-- ============================================================

-- NOTA: A staging table é criada como TEMP TABLE na conexão da aplicação:
--
-- CREATE TEMP TABLE gps_staging (
--     ordem               VARCHAR(20),
--     linha               VARCHAR(20),
--     latitude            DOUBLE PRECISION,
--     longitude           DOUBLE PRECISION,
--     datahora_ms         BIGINT,
--     velocidade_raw      INTEGER,
--     datahoraenvio_ms    BIGINT,
--     datahoraservidor_ms BIGINT,
--     arquivo_origem      VARCHAR(512),
--     tipo_arquivo        VARCHAR(20)
-- ) ON COMMIT DELETE ROWS;
--
-- Por ser TEMP e ON COMMIT DELETE ROWS:
-- - Visível apenas para a sessão atual (sem conflito com outras sessões)
-- - Automaticamente limpa após cada COMMIT
-- - Sem WAL logging (muito mais rápido que tabelas regulares)
-- - Sem índices = escrita máxima pelo COPY

DO $$
BEGIN
    RAISE NOTICE '✓ Schema gps criado com particionamento por range (inserted_at)';
END;
$$;
