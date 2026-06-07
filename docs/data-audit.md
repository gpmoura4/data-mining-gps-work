# Auditoria e Análise de Ruído dos Dados GPS — Bus Rio de Janeiro

**Banco**: `gps_bus_rio` | **Schema**: `gps` | **Tabela principal**: `gps.bus_tracking`
**Stack**: PostgreSQL 16 + PostGIS 3.4 | **Gerado em**: 2026-06-06

> Todas as queries são compatíveis com PostgreSQL 16 e executáveis diretamente no pgAdmin ou via `psql`.
> Substitua filtros de data conforme o período do seu dataset.

---

## Sumário

1. [Visão Geral da Qualidade dos Dados](#1-visão-geral-da-qualidade-dos-dados)
2. [Análise Temporal](#2-análise-temporal)
3. [Análise de Velocidade](#3-análise-de-velocidade)
4. [Análise de Coordenadas GPS](#4-análise-de-coordenadas-gps)
5. [Análise de Linhas](#5-análise-de-linhas)
6. [Análise de Veículos Indo para Garagem](#6-análise-de-veículos-indo-para-garagem)
7. [Análise de Duplicidades](#7-análise-de-duplicidades)
8. [Análise de Cobertura dos Dados](#8-análise-de-cobertura-dos-dados)
9. [Análise Estatística de Outliers](#9-análise-estatística-de-outliers)
10. [Comparação Treino × Teste](#10-comparação-treino--teste)
11. [Ranking de Problemas de Qualidade](#11-ranking-de-problemas-de-qualidade)

---

## Convenções

| Símbolo | Significado |
|---------|-------------|
| `treino` | `tipo_arquivo = 'training'` |
| `teste` | `tipo_arquivo IN ('full', 'sem_resposta')` |
| bbox RJ | lat `[-23.50, -20.50]`, lon `[-45.00, -40.50]` |
| Janela operacional | 08:00–22:59 `America/Sao_Paulo` |

---

## 1. Visão Geral da Qualidade dos Dados

### 1.1 Panorama Geral

```sql
-- Visão consolidada do dataset completo
SELECT
    COUNT(*)                                                        AS total_registros,
    COUNT(DISTINCT ordem)                                           AS total_veiculos,
    COUNT(DISTINCT linha)                                           AS total_linhas,
    MIN(datahora) AT TIME ZONE 'America/Sao_Paulo'                 AS data_inicio,
    MAX(datahora) AT TIME ZONE 'America/Sao_Paulo'                 AS data_fim,
    MAX(datahora) - MIN(datahora)                                   AS janela_total,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training')               AS registros_treino,
    COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')) AS registros_teste,
    COUNT(*) FILTER (WHERE datahora IS NULL)                        AS sem_datahora,
    COUNT(*) FILTER (WHERE linha IS NULL)                           AS sem_linha,
    COUNT(*) FILTER (WHERE velocidade IS NULL)                      AS sem_velocidade
FROM gps.bus_tracking;
```

### 1.2 Distribuição por Hora do Dia

```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS hora,
    COUNT(*)                                                            AS total_registros,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)                AS pct_do_total
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY hora
ORDER BY hora;
```

### 1.3 Distribuição por Dia da Semana

```sql
SELECT
    TO_CHAR(datahora AT TIME ZONE 'America/Sao_Paulo', 'Day') AS dia_semana,
    EXTRACT(DOW FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS num_dia,
    COUNT(*)                                                           AS total_registros,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)               AS pct
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY dia_semana, num_dia
ORDER BY num_dia;
```

### 1.4 Distribuição por Conjunto (Treino / Teste)

```sql
SELECT
    tipo_arquivo,
    COUNT(*)                              AS total_registros,
    COUNT(DISTINCT ordem)                 AS veiculos_distintos,
    COUNT(DISTINCT linha)                 AS linhas_distintas,
    MIN(datahora)                         AS data_inicio,
    MAX(datahora)                         AS data_fim,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_dataset
FROM gps.bus_tracking
GROUP BY tipo_arquivo
ORDER BY tipo_arquivo;
```

### 1.5 Status da Pipeline de Ingestão

```sql
-- Taxa de aproveitamento por arquivo
SELECT
    tipo_arquivo,
    COUNT(*)                                                  AS arquivos_processados,
    SUM(registros_total)                                      AS registros_brutos,
    SUM(registros_inseridos)                                  AS registros_inseridos,
    SUM(registros_invalidos)                                  AS registros_descartados,
    ROUND(100.0 * SUM(registros_inseridos)
          / NULLIF(SUM(registros_total), 0), 2)              AS taxa_aproveitamento_pct
FROM gps.pipeline_processed_files
GROUP BY tipo_arquivo
ORDER BY tipo_arquivo;
```

### 1.6 Tamanho por Partição

```sql
SELECT
    tablename,
    pg_size_pretty(pg_total_relation_size('gps.' || tablename)) AS tamanho_total,
    pg_size_pretty(pg_relation_size('gps.' || tablename))        AS tamanho_dados,
    (SELECT reltuples::BIGINT FROM pg_class
     WHERE relname = tablename)                                   AS estimativa_linhas
FROM pg_tables
WHERE schemaname = 'gps'
  AND tablename LIKE 'bus_tracking%'
ORDER BY tablename;
```

---

## 2. Análise Temporal

---

### 2.1 Registros Fora da Janela Operacional (08:00–23:00)

**Descrição**: Registros com `datahora` fora do intervalo 08:00–22:59 no horário de Brasília. As previsões do modelo serão avaliadas apenas nesse intervalo — registros fora dele são ruído que pode distorcer padrões aprendidos.

**Impacto no Modelo**: O modelo aprenderá comportamentos de madrugada (ônibus indo para garagem, trânsito zero, velocidades atípicas) que não existem no período de avaliação, introduzindo viés sistemático.

**Query para Inspeção**:
```sql
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') AS hora,
    velocidade,
    latitude, longitude
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
  AND (
      EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
      OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23
  )
ORDER BY datahora
LIMIT 500;
```

**Query para Contagem**:
```sql
SELECT COUNT(*) AS registros_fora_janela
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
  AND (
      EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
      OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23
  );
```

**Query para Percentual**:
```sql
SELECT
    COUNT(*) FILTER (WHERE
        EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
        OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23
    )                                                            AS fora_janela,
    COUNT(*) FILTER (WHERE datahora IS NOT NULL)                AS com_datahora,
    ROUND(100.0 *
        COUNT(*) FILTER (WHERE
            EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
            OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23
        )
        / NULLIF(COUNT(*) FILTER (WHERE datahora IS NOT NULL), 0), 2
    )                                                            AS pct_fora_janela
FROM gps.bus_tracking;
```

**Query para Treino**:
```sql
SELECT COUNT(*) AS registros_fora_janela_treino
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training'
  AND datahora IS NOT NULL
  AND (
      EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
      OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23
  );
```

**Query para Teste**:
```sql
SELECT COUNT(*) AS registros_fora_janela_teste
FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full', 'sem_resposta')
  AND datahora IS NOT NULL
  AND (
      EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
      OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23
  );
```

**Como Interpretar**: Se > 5% dos registros estiverem fora da janela, o modelo está aprendendo com dados irrelevantes para a avaliação. Verifique se os registros noturnos pertencem a linhas específicas ou a todos os veículos.

**Estratégias de Limpeza**: Filtrar com `WHERE EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') BETWEEN 8 AND 22` ao criar o conjunto de treinamento. Não apagar do banco — manter para auditoria.

---

### 2.2 Lacunas Temporais entre Registros Consecutivos

**Descrição**: Intervalos excessivos entre pings GPS consecutivos de um mesmo veículo. O sistema GPS deve transmitir a cada 30–60 segundos em operação normal. Gaps maiores indicam falha de transmissão, perda de sinal ou encerramento de operação.

**Impacto no Modelo**: Lacunas criam sequências temporais com buracos que invalidam cálculos de velocidade média, headway e posição estimada. Modelos de séries temporais pressupõem regularidade no intervalo.

**Query para Inspeção** (gaps > 5 minutos):
```sql
WITH consecutivos AS (
    SELECT
        id,
        ordem,
        linha,
        datahora,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS datahora_anterior,
        LAG(id)       OVER (PARTITION BY ordem ORDER BY datahora) AS id_anterior
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
)
SELECT
    id,
    id_anterior,
    ordem,
    linha,
    datahora_anterior AT TIME ZONE 'America/Sao_Paulo' AS fim_periodo,
    datahora          AT TIME ZONE 'America/Sao_Paulo' AS inicio_periodo,
    EXTRACT(EPOCH FROM (datahora - datahora_anterior)) / 60.0 AS gap_minutos
FROM consecutivos
WHERE datahora_anterior IS NOT NULL
  AND datahora - datahora_anterior > INTERVAL '5 minutes'
ORDER BY gap_minutos DESC
LIMIT 200;
```

**Query para Contagem** (classificada por severidade):
```sql
WITH consecutivos AS (
    SELECT
        datahora,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
)
SELECT
    COUNT(*) FILTER (WHERE datahora - dt_ant > INTERVAL '5 minutes'
                      AND datahora - dt_ant <= INTERVAL '30 minutes') AS gaps_5_30min,
    COUNT(*) FILTER (WHERE datahora - dt_ant > INTERVAL '30 minutes'
                      AND datahora - dt_ant <= INTERVAL '2 hours')    AS gaps_30min_2h,
    COUNT(*) FILTER (WHERE datahora - dt_ant > INTERVAL '2 hours')    AS gaps_acima_2h
FROM consecutivos
WHERE dt_ant IS NOT NULL;
```

**Query para Percentual**:
```sql
WITH consecutivos AS (
    SELECT
        datahora,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
),
totais AS (
    SELECT
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL)                          AS pares_total,
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL
                          AND datahora - dt_ant > INTERVAL '5 minutes')    AS com_gap
    FROM consecutivos
)
SELECT
    pares_total,
    com_gap,
    ROUND(100.0 * com_gap / NULLIF(pares_total, 0), 2) AS pct_com_gap
FROM totais;
```

**Query para Treino**:
```sql
WITH consecutivos AS (
    SELECT
        datahora,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND tipo_arquivo = 'training'
)
SELECT COUNT(*) AS gaps_treino
FROM consecutivos
WHERE dt_ant IS NOT NULL AND datahora - dt_ant > INTERVAL '5 minutes';
```

**Query para Teste**:
```sql
WITH consecutivos AS (
    SELECT
        datahora,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND tipo_arquivo IN ('full', 'sem_resposta')
)
SELECT COUNT(*) AS gaps_teste
FROM consecutivos
WHERE dt_ant IS NOT NULL AND datahora - dt_ant > INTERVAL '5 minutes';
```

**Como Interpretar**: Gaps de 5–30 min podem indicar paradas em terminais ou garagens. Gaps > 2 h são definitivamente falhas de transmissão ou fim de operação. Gaps muito concentrados em certos veículos ou horários indicam problemas de hardware/rede.

**Estratégias de Limpeza**: Segmentar trajetos quando o gap ultrapassa o limiar. Cada segmento contínuo é tratado como uma "viagem" independente. Não interpolar posições em gaps longos.

---

### 2.3 Timestamps Inválidos

**Descrição**: Registros com `datahora` no futuro, muito no passado, ou fora do período esperado do dataset (Abr–Jun 2024).

**Impacto no Modelo**: Datas incorretas corrompem qualquer análise temporal — janelas de tempo, ordenação de sequências, e cálculo de velocidade média.

**Query para Inspeção**:
```sql
-- Período esperado do dataset: 2024-04-01 a 2024-06-30
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    CASE
        WHEN datahora > NOW()                  THEN 'data_futura'
        WHEN datahora < '2020-01-01'           THEN 'data_muito_antiga'
        WHEN datahora < '2024-04-01'           THEN 'anterior_ao_dataset'
        WHEN datahora > '2024-07-01'           THEN 'posterior_ao_dataset'
        ELSE 'ok'
    END AS tipo_problema
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
  AND (
      datahora > NOW()
      OR datahora < '2024-04-01'
      OR datahora > '2024-07-01'
  )
ORDER BY datahora
LIMIT 200;
```

**Query para Contagem**:
```sql
SELECT
    COUNT(*) FILTER (WHERE datahora > NOW())         AS datas_futuras,
    COUNT(*) FILTER (WHERE datahora < '2024-04-01') AS anteriores_dataset,
    COUNT(*) FILTER (WHERE datahora > '2024-07-01') AS posteriores_dataset,
    COUNT(*) FILTER (WHERE datahora IS NULL)         AS sem_datahora
FROM gps.bus_tracking;
```

**Query para Percentual**:
```sql
SELECT
    COUNT(*) FILTER (WHERE datahora IS NULL OR datahora > NOW()
                     OR datahora < '2024-04-01' OR datahora > '2024-07-01') AS invalidos,
    COUNT(*)                                                                  AS total,
    ROUND(100.0 *
        COUNT(*) FILTER (WHERE datahora IS NULL OR datahora > NOW()
                          OR datahora < '2024-04-01' OR datahora > '2024-07-01')
        / COUNT(*), 2
    ) AS pct_invalido
FROM gps.bus_tracking;
```

**Query para Treino**:
```sql
SELECT COUNT(*) AS timestamps_invalidos_treino
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training'
  AND (datahora IS NULL OR datahora > NOW()
       OR datahora < '2024-04-01' OR datahora > '2024-07-01');
```

**Query para Teste**:
```sql
SELECT COUNT(*) AS timestamps_invalidos_teste
FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full', 'sem_resposta')
  AND (datahora IS NULL OR datahora > NOW()
       OR datahora < '2024-04-01' OR datahora > '2024-07-01');
```

**Como Interpretar**: Qualquer data futura é definitivamente incorreta. Datas anteriores a 2024 podem ser arquivos históricos ingeridos por engano. Ajuste as datas de corte conforme o período real do dataset.

**Estratégias de Limpeza**: Excluir registros fora do período do dataset antes do treinamento. Verificar na `pipeline_processed_files` quais arquivos geraram timestamps inválidos.

---

## 3. Análise de Velocidade

---

### 3.1 Velocidade Negativa

**Descrição**: O campo `velocidade` possui um CHECK constraint (`velocidade >= 0`) que impede inserção de negativos via pipeline. Porém, registros com `velocidade IS NULL` representam ausência de dado — potencialmente problemática.

**Impacto no Modelo**: Velocidade nula em um modelo que usa velocidade como feature força o uso de imputação, que pode introduzir viés.

**Query para Inspeção**:
```sql
-- Verificar se o constraint foi respeitado
SELECT COUNT(*) AS velocidade_negativa FROM gps.bus_tracking WHERE velocidade < 0;
-- Esperado: 0 (constraint chk_velocidade garante isso)

-- Verificar registros sem velocidade
SELECT
    tipo_arquivo,
    COUNT(*) FILTER (WHERE velocidade IS NULL) AS sem_velocidade,
    COUNT(*)                                   AS total,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade IS NULL) / COUNT(*), 2) AS pct_nulo
FROM gps.bus_tracking
GROUP BY tipo_arquivo;
```

**Query para Contagem**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade IS NULL)  AS velocidade_nula,
    COUNT(*) FILTER (WHERE velocidade = 0)      AS velocidade_zero,
    COUNT(*) FILTER (WHERE velocidade < 0)      AS velocidade_negativa,
    COUNT(*)                                    AS total
FROM gps.bus_tracking;
```

**Query para Percentual**:
```sql
SELECT
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade IS NULL) / COUNT(*), 2)  AS pct_nulo,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade = 0)     / COUNT(*), 2)  AS pct_zero
FROM gps.bus_tracking;
```

**Query para Treino**:
```sql
SELECT COUNT(*) AS velocidade_nula_treino
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training' AND velocidade IS NULL;
```

**Query para Teste**:
```sql
SELECT COUNT(*) AS velocidade_nula_teste
FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full', 'sem_resposta') AND velocidade IS NULL;
```

**Como Interpretar**: Velocidade nula é esperada em alguns arquivos (tipos sem telemetria completa). Se > 20% dos registros do treino tiverem velocidade nula, considere remover a feature ou usar imputação.

**Estratégias de Limpeza**: Imputar com mediana da linha/veículo naquele horário, ou excluir a feature `velocidade` se a ausência for sistemática.

---

### 3.2 Velocidade Zero por Longo Período

**Descrição**: Veículos parados (`velocidade = 0`) por mais de 15 minutos consecutivos. Pode indicar ônibus em terminal, garagem, ou GPS com falha de sinal reportando zero.

**Impacto no Modelo**: Longas sequências de velocidade zero inflam o "tempo parado" e mascaram a distribuição real de velocidades operacionais.

**Query para Inspeção**:
```sql
WITH sequencias AS (
    SELECT
        ordem, linha, datahora, velocidade,
        datahora - LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS intervalo,
        SUM(CASE WHEN velocidade > 0 THEN 1 ELSE 0 END)
            OVER (PARTITION BY ordem ORDER BY datahora) AS grupo_movimento
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
),
paradas AS (
    SELECT
        ordem, linha,
        MIN(datahora) AS inicio_parada,
        MAX(datahora) AS fim_parada,
        COUNT(*)       AS pings_parado,
        MAX(datahora) - MIN(datahora) AS duracao
    FROM sequencias
    WHERE velocidade = 0
    GROUP BY ordem, linha, grupo_movimento
)
SELECT *
FROM paradas
WHERE duracao > INTERVAL '15 minutes'
ORDER BY duracao DESC
LIMIT 100;
```

**Query para Contagem**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade = 0) AS registros_parado,
    COUNT(*)                               AS total,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade = 0) / COUNT(*), 2) AS pct_parado
FROM gps.bus_tracking
WHERE datahora IS NOT NULL;
```

**Query para Percentual**: (incluída acima)

**Query para Treino**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade = 0) AS parado_treino,
    COUNT(*)                               AS total_treino,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade = 0) / COUNT(*), 2) AS pct
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training' AND datahora IS NOT NULL;
```

**Query para Teste**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade = 0) AS parado_teste,
    COUNT(*)                               AS total_teste,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade = 0) / COUNT(*), 2) AS pct
FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full', 'sem_resposta') AND datahora IS NOT NULL;
```

**Como Interpretar**: 20–40% de registros com velocidade zero é normal (semáforos, trânsito, terminais). Acima de 60% por veículo sugere problema. Use a query de sequências para identificar paradas longas específicas.

**Estratégias de Limpeza**: Para modelos de previsão de posição, remover sequências paradas > 30 min pode melhorar a qualidade. Registrar o critério de exclusão para reprodutibilidade.

---

### 3.3 Velocidades Extremamente Altas

**Descrição**: Registros com velocidade acima dos limites operacionais para ônibus urbanos no Rio de Janeiro.

**Impacto no Modelo**: Outliers de alta velocidade distorcem estatísticas de velocidade, poluem features de "velocidade média por segmento" e podem indicar erros de unidade (km/h vs m/s).

**Query para Inspeção**:
```sql
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    velocidade,
    latitude, longitude,
    CASE
        WHEN velocidade > 120 THEN 'INVALIDA (>120 km/h)'
        WHEN velocidade > 100 THEN 'ANOMALA (>100 km/h)'
        WHEN velocidade > 80  THEN 'SUSPEITA (>80 km/h)'
    END AS classificacao
FROM gps.bus_tracking
WHERE velocidade > 80
ORDER BY velocidade DESC
LIMIT 500;
```

**Query para Contagem**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade > 80  AND velocidade <= 100) AS suspeita_80_100,
    COUNT(*) FILTER (WHERE velocidade > 100 AND velocidade <= 120) AS anomala_100_120,
    COUNT(*) FILTER (WHERE velocidade > 120)                       AS invalida_acima_120,
    COUNT(*)                                                        AS total
FROM gps.bus_tracking;
```

**Query para Percentual**:
```sql
SELECT
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade > 80)  / NULLIF(COUNT(*) FILTER (WHERE velocidade IS NOT NULL), 0), 3) AS pct_acima_80,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade > 100) / NULLIF(COUNT(*) FILTER (WHERE velocidade IS NOT NULL), 0), 3) AS pct_acima_100,
    ROUND(100.0 * COUNT(*) FILTER (WHERE velocidade > 120) / NULLIF(COUNT(*) FILTER (WHERE velocidade IS NOT NULL), 0), 3) AS pct_acima_120
FROM gps.bus_tracking;
```

**Query para Treino**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade > 80)  AS suspeita_treino,
    COUNT(*) FILTER (WHERE velocidade > 120) AS invalida_treino
FROM gps.bus_tracking
WHERE tipo_arquivo = 'training';
```

**Query para Teste**:
```sql
SELECT
    COUNT(*) FILTER (WHERE velocidade > 80)  AS suspeita_teste,
    COUNT(*) FILTER (WHERE velocidade > 120) AS invalida_teste
FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full', 'sem_resposta');
```

**Como Interpretar**: Se velocidade > 120 km/h aparecer em muitos registros, verifique se há um bug de unidade (m/s → multiplicar por 3.6 daria esse efeito). Velocidades de 81–100 km/h em vias expressas são fisicamente possíveis mas raras.

**Estratégias de Limpeza**: Substituir `velocidade > 120` por NULL antes do treinamento. Para 80–120, manter mas usar como flag de "regime de alta velocidade".

---

### 3.4 Acelerações Improváveis

**Descrição**: Variação de velocidade > 40 km/h entre dois registros consecutivos em menos de 60 segundos. Fisicamente impossível para ônibus urbano (máx ~0,7 m/s² ≈ 2,5 km/h por segundo).

**Impacto no Modelo**: Features de aceleração calculadas sobre esses pares serão corrompidas, afetando modelos que usam dinâmica veicular como entrada.

**Query para Inspeção**:
```sql
WITH consecutivos AS (
    SELECT
        id, ordem, linha, datahora, velocidade,
        LAG(velocidade) OVER (PARTITION BY ordem ORDER BY datahora) AS vel_ant,
        LAG(datahora)   OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND velocidade IS NOT NULL
)
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    vel_ant                                    AS velocidade_anterior,
    velocidade                                 AS velocidade_atual,
    ABS(velocidade - vel_ant)                  AS delta_velocidade,
    EXTRACT(EPOCH FROM (datahora - dt_ant))    AS intervalo_segundos
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ABS(velocidade - vel_ant) > 40
ORDER BY delta_velocidade DESC
LIMIT 200;
```

**Query para Contagem**:
```sql
WITH consecutivos AS (
    SELECT
        velocidade,
        LAG(velocidade) OVER (PARTITION BY ordem ORDER BY datahora) AS vel_ant,
        LAG(datahora)   OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant,
        datahora
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND velocidade IS NOT NULL
)
SELECT COUNT(*) AS aceleracoes_impossiveis
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ABS(velocidade - vel_ant) > 40;
```

**Query para Percentual**:
```sql
WITH consecutivos AS (
    SELECT
        velocidade,
        LAG(velocidade) OVER (PARTITION BY ordem ORDER BY datahora) AS vel_ant,
        LAG(datahora)   OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant,
        datahora
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND velocidade IS NOT NULL
),
totais AS (
    SELECT
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL)                            AS pares,
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL
            AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
            AND ABS(velocidade - vel_ant) > 40)                               AS impossiveis
    FROM consecutivos
)
SELECT pares, impossiveis,
       ROUND(100.0 * impossiveis / NULLIF(pares, 0), 3) AS pct_impossivel
FROM totais;
```

**Query para Treino**:
```sql
WITH consecutivos AS (
    SELECT velocidade,
           LAG(velocidade) OVER (PARTITION BY ordem ORDER BY datahora) AS vel_ant,
           LAG(datahora)   OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant,
           datahora
    FROM gps.bus_tracking
    WHERE tipo_arquivo = 'training' AND datahora IS NOT NULL AND velocidade IS NOT NULL
)
SELECT COUNT(*) AS aceleracoes_impossiveis_treino
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ABS(velocidade - vel_ant) > 40;
```

**Query para Teste**:
```sql
WITH consecutivos AS (
    SELECT velocidade,
           LAG(velocidade) OVER (PARTITION BY ordem ORDER BY datahora) AS vel_ant,
           LAG(datahora)   OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant,
           datahora
    FROM gps.bus_tracking
    WHERE tipo_arquivo IN ('full','sem_resposta')
      AND datahora IS NOT NULL AND velocidade IS NOT NULL
)
SELECT COUNT(*) AS aceleracoes_impossiveis_teste
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ABS(velocidade - vel_ant) > 40;
```

**Como Interpretar**: Cada aceleração impossível corresponde a um par de registros com erro. Verifique se o padrão corresponde a saltos de GPS (seção 4.4) — eles tendem a ocorrer juntos.

**Estratégias de Limpeza**: Marcar o registro com velocidade suspeita como NULL. Ao detectar salto geográfico + aceleração impossível no mesmo par, excluir ambos os registros.

---

## 4. Análise de Coordenadas GPS

---

### 4.1 Latitude e Longitude Nulas

**Descrição**: Registros sem coordenadas. A pipeline rejeita esses na ingestão, mas vale verificar.

**Query para Inspeção**:
```sql
-- Verificação de integridade (constraints NOT NULL na tabela)
SELECT COUNT(*) AS coords_nulas
FROM gps.bus_tracking
WHERE latitude IS NULL OR longitude IS NULL;
-- Esperado: 0 (NOT NULL constraint)
```

**Query para Contagem / Percentual**:
```sql
SELECT
    COUNT(*) FILTER (WHERE geom IS NULL) AS geom_nula,
    COUNT(*)                             AS total
FROM gps.bus_tracking;
-- Esperado: 0 (NOT NULL constraint em geom)
```

---

### 4.2 Coordenadas Zeradas (lat=0, lon=0)

**Descrição**: Coordenadas (0, 0) indicam falha do receptor GPS — ponto no Oceano Atlântico (Golfo da Guiné). A pipeline aceita essas coordenadas se estiverem dentro do bbox, mas (0,0) está fora do bbox do RJ e seria rejeitado. Verificar por completude.

**Impacto no Modelo**: Se existirem, corrompem qualquer feature geográfica.

**Query para Inspeção**:
```sql
SELECT id, ordem, linha, latitude, longitude, datahora, tipo_arquivo
FROM gps.bus_tracking
WHERE latitude = 0 OR longitude = 0
LIMIT 100;
```

**Query para Contagem**:
```sql
SELECT COUNT(*) AS coordenadas_zeradas
FROM gps.bus_tracking
WHERE latitude = 0 OR longitude = 0;
```

**Query para Percentual**:
```sql
SELECT
    COUNT(*) FILTER (WHERE latitude = 0 OR longitude = 0) AS zeradas,
    ROUND(100.0 * COUNT(*) FILTER (WHERE latitude = 0 OR longitude = 0)
          / COUNT(*), 4)                                    AS pct
FROM gps.bus_tracking;
```

**Query para Treino / Teste**:
```sql
-- Treino
SELECT COUNT(*) AS zeradas_treino FROM gps.bus_tracking
WHERE tipo_arquivo = 'training' AND (latitude = 0 OR longitude = 0);

-- Teste
SELECT COUNT(*) AS zeradas_teste FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full','sem_resposta') AND (latitude = 0 OR longitude = 0);
```

---

### 4.3 Coordenadas Fora da Região Operacional (Bbox RJ)

**Descrição**: Posições fora do bounding box do Rio de Janeiro. A pipeline filtra com `validate_rio_bbox`, mas registros ingeridos com essa validação desativada podem existir.

**Impacto no Modelo**: Coordenadas fora do RJ corrompem features geoespaciais e modelos de trajetória.

**Query para Inspeção**:
```sql
SELECT
    id, ordem, linha, latitude, longitude,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    tipo_arquivo
FROM gps.bus_tracking
WHERE latitude  NOT BETWEEN -23.50 AND -20.50
   OR longitude NOT BETWEEN -45.00 AND -40.50
ORDER BY ordem, datahora
LIMIT 200;
```

**Query para Contagem**:
```sql
SELECT COUNT(*) AS fora_bbox_rj
FROM gps.bus_tracking
WHERE latitude  NOT BETWEEN -23.50 AND -20.50
   OR longitude NOT BETWEEN -45.00 AND -40.50;
```

**Query para Percentual**:
```sql
SELECT
    COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                     OR longitude NOT BETWEEN -45.00 AND -40.50) AS fora_bbox,
    ROUND(100.0 *
        COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                          OR longitude NOT BETWEEN -45.00 AND -40.50)
        / COUNT(*), 4) AS pct_fora_bbox
FROM gps.bus_tracking;
```

**Query para Treino**:
```sql
SELECT COUNT(*) FROM gps.bus_tracking
WHERE tipo_arquivo = 'training'
  AND (latitude NOT BETWEEN -23.50 AND -20.50
       OR longitude NOT BETWEEN -45.00 AND -40.50);
```

**Query para Teste**:
```sql
SELECT COUNT(*) FROM gps.bus_tracking
WHERE tipo_arquivo IN ('full','sem_resposta')
  AND (latitude NOT BETWEEN -23.50 AND -20.50
       OR longitude NOT BETWEEN -45.00 AND -40.50);
```

**Como Interpretar**: Se o banco foi populado com `VALIDATE_RIO_BBOX=true`, o resultado deve ser zero. Qualquer valor positivo indica ingestão inconsistente.

**Estratégias de Limpeza**: Filtrar `WHERE latitude BETWEEN -23.50 AND -20.50 AND longitude BETWEEN -45.00 AND -40.50` na criação do dataset de treino.

---

### 4.4 Saltos Geográficos (Erros de GPS)

**Descrição**: Distância excessiva (> 5 km) entre dois registros consecutivos do mesmo veículo em menos de 60 segundos, sem velocidade compatível. Indica erro de GPS, falha de transmissão ou entrada/saída de túnel.

**Impacto no Modelo**: Saltos criam "teleportações" que distorcem features de distância percorrida, velocidade média e trajetória.

**Query para Inspeção**:
```sql
WITH consecutivos AS (
    SELECT
        id, ordem, linha, datahora, geom, velocidade,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
)
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    velocidade,
    ROUND(ST_Distance(geom::geography, geom_ant::geography)::numeric, 1)  AS distancia_metros,
    ROUND(EXTRACT(EPOCH FROM (datahora - dt_ant))::numeric, 0)            AS intervalo_segundos
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ST_Distance(geom::geography, geom_ant::geography) > 5000
ORDER BY distancia_metros DESC
LIMIT 200;
```

**Query para Contagem**:
```sql
WITH consecutivos AS (
    SELECT
        geom, datahora,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
)
SELECT COUNT(*) AS saltos_geograficos
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ST_Distance(geom::geography, geom_ant::geography) > 5000;
```

**Query para Percentual**:
```sql
WITH consecutivos AS (
    SELECT
        geom, datahora,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
),
totais AS (
    SELECT
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL)                 AS pares,
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL
            AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
            AND ST_Distance(geom::geography, geom_ant::geography) > 5000) AS saltos
    FROM consecutivos
)
SELECT pares, saltos, ROUND(100.0 * saltos / NULLIF(pares, 0), 4) AS pct_saltos
FROM totais;
```

**Query para Treino**:
```sql
WITH c AS (
    SELECT geom, datahora,
           LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS g_ant,
           LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE tipo_arquivo = 'training' AND datahora IS NOT NULL
)
SELECT COUNT(*) AS saltos_treino FROM c
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ST_Distance(geom::geography, g_ant::geography) > 5000;
```

**Query para Teste**:
```sql
WITH c AS (
    SELECT geom, datahora,
           LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS g_ant,
           LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE tipo_arquivo IN ('full','sem_resposta') AND datahora IS NOT NULL
)
SELECT COUNT(*) AS saltos_teste FROM c
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60
  AND ST_Distance(geom::geography, g_ant::geography) > 5000;
```

**Como Interpretar**: Saltos > 5 km em < 60 s são definitivamente erros. Saltos de 300 m–5 km em < 30 s com velocidade baixa podem ser passagens por túneis (ver 4.5).

**Estratégias de Limpeza**: Marcar o registro de destino do salto com flag de ruído. Ao segmentar trajetos, iniciar novo segmento após cada salto.

---

### 4.5 Detecção de Passagem por Túnel

**Descrição**: Heurística para identificar registros possivelmente corrompidos por perda de sinal GPS dentro de túneis do Rio de Janeiro. Padrão: distância > 300 m em < 30 s com `velocidade < 60` km/h registrada.

**Impacto no Modelo**: Posições registradas durante passagem por túnel são inválidas — o GPS interpola ou usa a última posição antes do túnel.

**Query para Inspeção**:
```sql
WITH consecutivos AS (
    SELECT
        id, ordem, linha, datahora, geom, velocidade,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant,
        LAG(velocidade) OVER (PARTITION BY ordem ORDER BY datahora) AS vel_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
)
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    velocidade,
    vel_ant                                    AS velocidade_anterior,
    ROUND(ST_Distance(geom::geography, geom_ant::geography)::numeric, 1) AS distancia_metros,
    ROUND(EXTRACT(EPOCH FROM (datahora - dt_ant))::numeric, 0)           AS intervalo_segundos,
    latitude, longitude
FROM consecutivos
WHERE dt_ant IS NOT NULL
  -- Salto de 300m a 3000m (menor que 3km: provável túnel, maior: outro erro)
  AND ST_Distance(geom::geography, geom_ant::geography) BETWEEN 300 AND 3000
  -- Em menos de 30 segundos
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 30
  -- Velocidade registrada não justifica o deslocamento
  AND COALESCE(velocidade, 0) < 60
ORDER BY distancia_metros DESC
LIMIT 200;
```

**Query para Contagem**:
```sql
WITH consecutivos AS (
    SELECT
        geom, datahora, velocidade,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
)
SELECT COUNT(*) AS candidatos_tunel
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND ST_Distance(geom::geography, geom_ant::geography) BETWEEN 300 AND 3000
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 30
  AND COALESCE(velocidade, 0) < 60;
```

**Query para Percentual**:
```sql
WITH consecutivos AS (
    SELECT
        geom, datahora, velocidade,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
),
totais AS (
    SELECT
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL) AS pares,
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL
            AND ST_Distance(geom::geography, geom_ant::geography) BETWEEN 300 AND 3000
            AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 30
            AND COALESCE(velocidade, 0) < 60)      AS tunel
    FROM consecutivos
)
SELECT pares, tunel, ROUND(100.0 * tunel / NULLIF(pares, 0), 4) AS pct_tunel
FROM totais;
```

**Query para Treino**:
```sql
WITH c AS (
    SELECT geom, datahora, velocidade,
           LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS g_ant,
           LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE tipo_arquivo = 'training' AND datahora IS NOT NULL
)
SELECT COUNT(*) AS candidatos_tunel_treino FROM c
WHERE dt_ant IS NOT NULL
  AND ST_Distance(geom::geography, g_ant::geography) BETWEEN 300 AND 3000
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 30
  AND COALESCE(velocidade, 0) < 60;
```

**Query para Teste**:
```sql
WITH c AS (
    SELECT geom, datahora, velocidade,
           LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS g_ant,
           LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE tipo_arquivo IN ('full','sem_resposta') AND datahora IS NOT NULL
)
SELECT COUNT(*) AS candidatos_tunel_teste FROM c
WHERE dt_ant IS NOT NULL
  AND ST_Distance(geom::geography, g_ant::geography) BETWEEN 300 AND 3000
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 30
  AND COALESCE(velocidade, 0) < 60;
```

**Como Interpretar**: Os candidatos a túnel devem ser inspecionados no mapa para confirmar que coincidem com a localização de túneis conhecidos (Rebouças, Santa Bárbara, Alaor Prata etc.). Falso-positivos ocorrem em vias rápidas curvas.

**Estratégias de Limpeza**: Excluir registros que satisfaçam a condição de túnel do conjunto de treino. Opcionalmente, interpolar posição com base na velocidade registrada antes e depois.

---

### 4.6 Movimentação Impossível (Velocidade Implícita > 144 km/h)

**Descrição**: A velocidade implícita — calculada pela distância entre dois pontos dividida pelo tempo — excede 40 m/s (144 km/h), fisicamente impossível para um ônibus.

**Query para Inspeção**:
```sql
WITH consecutivos AS (
    SELECT
        id, ordem, linha, datahora, geom, velocidade,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
)
SELECT
    id, ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    velocidade,
    ROUND(ST_Distance(geom::geography, geom_ant::geography)::numeric, 1)      AS distancia_metros,
    ROUND(EXTRACT(EPOCH FROM (datahora - dt_ant))::numeric, 0)                AS intervalo_segundos,
    ROUND((ST_Distance(geom::geography, geom_ant::geography)
           / NULLIF(EXTRACT(EPOCH FROM (datahora - dt_ant)), 0))::numeric, 2) AS vel_implicita_ms,
    ROUND((ST_Distance(geom::geography, geom_ant::geography)
           / NULLIF(EXTRACT(EPOCH FROM (datahora - dt_ant)), 0) * 3.6)::numeric, 1) AS vel_implicita_kmh
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) > 0
  AND ST_Distance(geom::geography, geom_ant::geography)
      / NULLIF(EXTRACT(EPOCH FROM (datahora - dt_ant)), 0) > 40
ORDER BY vel_implicita_ms DESC
LIMIT 200;
```

**Query para Contagem**:
```sql
WITH consecutivos AS (
    SELECT
        geom, datahora,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
)
SELECT COUNT(*) AS movimentacao_impossivel
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) > 0
  AND ST_Distance(geom::geography, geom_ant::geography)
      / EXTRACT(EPOCH FROM (datahora - dt_ant)) > 40;
```

**Query para Percentual**:
```sql
WITH consecutivos AS (
    SELECT
        geom, datahora,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
),
totais AS (
    SELECT
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL AND
            EXTRACT(EPOCH FROM (datahora - dt_ant)) > 0)               AS pares,
        COUNT(*) FILTER (WHERE dt_ant IS NOT NULL AND
            EXTRACT(EPOCH FROM (datahora - dt_ant)) > 0 AND
            ST_Distance(geom::geography, geom_ant::geography)
            / EXTRACT(EPOCH FROM (datahora - dt_ant)) > 40)             AS impossiveis
    FROM consecutivos
)
SELECT pares, impossiveis,
       ROUND(100.0 * impossiveis / NULLIF(pares, 0), 4) AS pct
FROM totais;
```

**Query para Treino / Teste**: Adicionar filtro `WHERE tipo_arquivo = 'training'` ou `WHERE tipo_arquivo IN ('full','sem_resposta')` no CTE.

**Como Interpretar**: Alta sobreposição com saltos geográficos (seção 4.4) é esperada — são o mesmo problema medido de ângulos diferentes.

**Estratégias de Limpeza**: Excluir o registro de destino de toda movimentação impossível.

---

## 5. Análise de Linhas

---

### 5.1 Mudanças Frequentes de Linha pelo Mesmo Veículo

**Descrição**: Veículos que trocam de linha mais de 3 vezes em uma janela de 1 hora. Pode indicar que o motorista esqueceu de atualizar a linha ao trocar de operação.

**Impacto no Modelo**: Sequências misturadas de múltiplas linhas corrompem modelos que usam a linha como feature para prever trajetória.

**Query para Inspeção**:
```sql
WITH trocas AS (
    SELECT
        ordem,
        datahora,
        linha,
        LAG(linha) OVER (PARTITION BY ordem ORDER BY datahora) AS linha_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND linha IS NOT NULL
),
mudancas AS (
    SELECT
        ordem,
        DATE_TRUNC('hour', datahora) AS hora,
        COUNT(*) FILTER (WHERE linha <> linha_ant) AS n_trocas
    FROM trocas
    WHERE linha_ant IS NOT NULL
    GROUP BY ordem, hora
)
SELECT *
FROM mudancas
WHERE n_trocas >= 3
ORDER BY n_trocas DESC
LIMIT 100;
```

**Query para Contagem**:
```sql
WITH trocas AS (
    SELECT
        ordem, datahora, linha,
        LAG(linha) OVER (PARTITION BY ordem ORDER BY datahora) AS linha_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND linha IS NOT NULL
)
SELECT COUNT(*) AS pares_com_troca
FROM trocas
WHERE linha_ant IS NOT NULL AND linha <> linha_ant;
```

**Query para Percentual**:
```sql
WITH trocas AS (
    SELECT
        linha,
        LAG(linha) OVER (PARTITION BY ordem ORDER BY datahora) AS linha_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND linha IS NOT NULL
),
totais AS (
    SELECT
        COUNT(*) FILTER (WHERE linha_ant IS NOT NULL)                       AS pares,
        COUNT(*) FILTER (WHERE linha_ant IS NOT NULL AND linha <> linha_ant) AS trocas
    FROM trocas
)
SELECT pares, trocas, ROUND(100.0 * trocas / NULLIF(pares, 0), 3) AS pct_troca
FROM totais;
```

**Query para Treino**:
```sql
WITH trocas AS (
    SELECT linha, LAG(linha) OVER (PARTITION BY ordem ORDER BY datahora) AS linha_ant
    FROM gps.bus_tracking
    WHERE tipo_arquivo = 'training' AND datahora IS NOT NULL AND linha IS NOT NULL
)
SELECT COUNT(*) AS trocas_treino FROM trocas
WHERE linha_ant IS NOT NULL AND linha <> linha_ant;
```

**Query para Teste**:
```sql
WITH trocas AS (
    SELECT linha, LAG(linha) OVER (PARTITION BY ordem ORDER BY datahora) AS linha_ant
    FROM gps.bus_tracking
    WHERE tipo_arquivo IN ('full','sem_resposta')
      AND datahora IS NOT NULL AND linha IS NOT NULL
)
SELECT COUNT(*) AS trocas_teste FROM trocas
WHERE linha_ant IS NOT NULL AND linha <> linha_ant;
```

**Como Interpretar**: Trocas ocasionais de linha entre dias são normais (mesmo veículo opera rotas distintas). Trocas frequentes dentro de 1 hora são suspeitas.

**Estratégias de Limpeza**: Segmentar a trajetória a cada mudança de linha. Tratar cada segmento como uma viagem independente com linha fixa.

---

### 5.2 Veículos Operando Múltiplas Linhas Simultaneamente

**Descrição**: Registros do mesmo veículo com linhas diferentes no mesmo timestamp (ou em timestamps muito próximos). Impossível fisicamente — indica erro de dado.

**Query para Inspeção**:
```sql
-- Veículos com mais de uma linha em janelas de 5 minutos
SELECT
    ordem,
    DATE_TRUNC('minute', datahora) - (EXTRACT(MINUTE FROM datahora)::INT % 5
        * INTERVAL '1 minute') AS janela_5min,
    ARRAY_AGG(DISTINCT linha ORDER BY linha) AS linhas_simultaneas,
    COUNT(DISTINCT linha)                    AS n_linhas
FROM gps.bus_tracking
WHERE datahora IS NOT NULL AND linha IS NOT NULL
GROUP BY ordem, janela_5min
HAVING COUNT(DISTINCT linha) > 1
ORDER BY n_linhas DESC, janela_5min
LIMIT 100;
```

**Query para Contagem**:
```sql
WITH multi AS (
    SELECT ordem, DATE_TRUNC('minute', datahora) AS minuto,
           COUNT(DISTINCT linha) AS n_linhas
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND linha IS NOT NULL
    GROUP BY ordem, minuto
    HAVING COUNT(DISTINCT linha) > 1
)
SELECT COUNT(*) AS minutos_com_multiplas_linhas FROM multi;
```

**Query para Percentual**:
```sql
WITH minutos AS (
    SELECT ordem, DATE_TRUNC('minute', datahora) AS minuto,
           COUNT(DISTINCT linha) AS n_linhas
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL AND linha IS NOT NULL
    GROUP BY ordem, minuto
),
totais AS (
    SELECT
        COUNT(*) AS total_minutos,
        COUNT(*) FILTER (WHERE n_linhas > 1) AS multiplas
    FROM minutos
)
SELECT total_minutos, multiplas,
       ROUND(100.0 * multiplas / NULLIF(total_minutos, 0), 3) AS pct
FROM totais;
```

**Query para Treino / Teste**: Adicionar filtro `tipo_arquivo` nas queries acima.

---

### 5.3 Linhas com Registros Suspeitos (Volume ou Período)

**Descrição**: Linhas com volume muito baixo ou com concentração temporal anômala que pode indicar dados de teste, erros de configuração do veículo, ou linhas desativadas.

**Query para Inspeção**:
```sql
SELECT
    linha,
    COUNT(*)                    AS total_registros,
    COUNT(DISTINCT ordem)       AS veiculos_distintos,
    MIN(datahora AT TIME ZONE 'America/Sao_Paulo') AS primeira_leitura,
    MAX(datahora AT TIME ZONE 'America/Sao_Paulo') AS ultima_leitura,
    COUNT(DISTINCT DATE(datahora AT TIME ZONE 'America/Sao_Paulo')) AS dias_com_dados,
    ROUND(AVG(velocidade)::numeric, 1) AS velocidade_media
FROM gps.bus_tracking
WHERE linha IS NOT NULL AND datahora IS NOT NULL
GROUP BY linha
HAVING COUNT(*) < 100
ORDER BY total_registros ASC;
```

**Query para Contagem**:
```sql
SELECT
    COUNT(*) FILTER (WHERE cnt < 100)   AS linhas_com_poucos_registros,
    COUNT(*)                            AS total_linhas
FROM (
    SELECT linha, COUNT(*) AS cnt
    FROM gps.bus_tracking
    WHERE linha IS NOT NULL
    GROUP BY linha
) sub;
```

**Query para Percentual / Treino / Teste**: Adaptar com filtro `tipo_arquivo`.

---

## 6. Análise de Veículos Indo para Garagem

---

### 6.1 Movimentações Noturnas (00:00–05:59)

**Descrição**: Registros em horário de madrugada (fora até da janela operacional ampliada 06:00–00:00). Tipicamente ônibus retornando para a garagem com GPS ainda ligado.

**Query para Inspeção**:
```sql
SELECT
    ordem, linha,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local,
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') AS hora,
    velocidade, latitude, longitude
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
  AND EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 6
ORDER BY ordem, datahora
LIMIT 300;
```

**Query para Contagem**:
```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS hora,
    COUNT(*) AS registros
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
  AND EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 6
GROUP BY hora
ORDER BY hora;
```

**Query para Percentual**:
```sql
SELECT
    COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 6) AS noturno,
    COUNT(*) FILTER (WHERE datahora IS NOT NULL) AS com_datahora,
    ROUND(100.0 *
        COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 6)
        / NULLIF(COUNT(*) FILTER (WHERE datahora IS NOT NULL), 0), 2) AS pct_noturno
FROM gps.bus_tracking;
```

**Query para Treino / Teste**: Adicionar filtro `tipo_arquivo`.

---

### 6.2 Permanência Prolongada em Região Fixa (Possível Garagem)

**Descrição**: Veículo que permanece dentro de um raio de 200 m por mais de 30 minutos. Forte indicador de parada em garagem ou terminal com GPS ligado.

**Query para Inspeção**:
```sql
WITH posicoes AS (
    SELECT
        ordem,
        datahora,
        geom,
        datahora - LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS intervalo,
        CASE
            WHEN ST_Distance(
                geom::geography,
                LAG(geom) OVER (PARTITION BY ordem ORDER BY datahora)::geography
            ) < 200 THEN 1
            ELSE 0
        END AS ainda_no_mesmo_lugar
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
),
grupos AS (
    SELECT
        ordem,
        datahora,
        SUM(CASE WHEN ainda_no_mesmo_lugar = 0 THEN 1 ELSE 0 END)
            OVER (PARTITION BY ordem ORDER BY datahora) AS grupo_parada
    FROM posicoes
),
duracoes AS (
    SELECT
        ordem,
        grupo_parada,
        MIN(datahora) AS inicio,
        MAX(datahora) AS fim,
        MAX(datahora) - MIN(datahora) AS duracao,
        COUNT(*)       AS n_pings
    FROM grupos
    GROUP BY ordem, grupo_parada
)
SELECT *
FROM duracoes
WHERE duracao > INTERVAL '30 minutes'
ORDER BY duracao DESC
LIMIT 100;
```

**Query para Contagem**:
```sql
-- Conta sessões de parada prolongada (> 30 min dentro de raio de 200 m)
WITH posicoes AS (
    SELECT
        ordem, datahora, geom,
        CASE
            WHEN ST_Distance(
                geom::geography,
                LAG(geom) OVER (PARTITION BY ordem ORDER BY datahora)::geography
            ) < 200 THEN 1 ELSE 0
        END AS parado
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
),
grupos AS (
    SELECT ordem, datahora,
           SUM(CASE WHEN parado = 0 THEN 1 ELSE 0 END)
               OVER (PARTITION BY ordem ORDER BY datahora) AS grp
    FROM posicoes
),
duracoes AS (
    SELECT ordem, grp,
           MAX(datahora) - MIN(datahora) AS duracao
    FROM grupos GROUP BY ordem, grp
)
SELECT COUNT(*) AS paradas_longas FROM duracoes
WHERE duracao > INTERVAL '30 minutes';
```

**Query para Percentual / Treino / Teste**: Adaptar conforme `tipo_arquivo`.

**Como Interpretar**: Paradas longas com o veículo claramente fora do trajeto operacional (bairros industriais, zonas portuárias, depósitos) são garagens. Paradas em terminais de ônibus são operacionais e devem ser mantidas.

**Estratégias de Limpeza**: Identificar coordenadas das garagens conhecidas e excluir registros com `ST_DWithin(geom, garagem_geom, 500)`. Sem cadastro de garagens, usar a heurística de parada prolongada fora do horário operacional.

---

### 6.3 Mudança Abrupta de Padrão Operacional

**Descrição**: Veículo que opera normalmente por horas, para abruptamente e reaparece em local completamente diferente, sem registro intermediário — indicador de GPS desligado e religado (garagem ou pernoite).

**Query para Inspeção**:
```sql
WITH gaps AS (
    SELECT
        ordem,
        datahora,
        geom,
        datahora - LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS gap,
        ST_Distance(
            geom::geography,
            LAG(geom) OVER (PARTITION BY ordem ORDER BY datahora)::geography
        ) AS dist_metros
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
)
SELECT
    ordem,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS retorno_operacao,
    ROUND((gap / INTERVAL '1 hour')::numeric, 1) AS gap_horas,
    ROUND(dist_metros::numeric, 0)                AS distancia_metros_desde_ultimo
FROM gaps
WHERE gap > INTERVAL '4 hours'
  AND dist_metros > 1000
ORDER BY gap DESC
LIMIT 100;
```

---

## 7. Análise de Duplicidades

---

### 7.1 Registros Duplicados Exatos

**Descrição**: Múltiplos registros com mesmo `(ordem, datahora, latitude, longitude)`. Surgem de retransmissão de pacotes ou reprocessamento de arquivos com `--force`.

**Impacto no Modelo**: Registros duplicados inflam artificialmente o peso de determinados momentos, distorcendo distribuições e médias.

**Query para Inspeção**:
```sql
SELECT
    ordem, datahora, latitude, longitude,
    COUNT(*) AS n_duplicatas,
    ARRAY_AGG(id ORDER BY id) AS ids
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY ordem, datahora, latitude, longitude
HAVING COUNT(*) > 1
ORDER BY n_duplicatas DESC
LIMIT 100;
```

**Query para Contagem**:
```sql
SELECT
    SUM(cnt - 1) AS registros_duplicados_excedentes,
    COUNT(*)     AS grupos_com_duplicata
FROM (
    SELECT COUNT(*) AS cnt
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
    GROUP BY ordem, datahora, latitude, longitude
    HAVING COUNT(*) > 1
) sub;
```

**Query para Percentual**:
```sql
WITH dup AS (
    SELECT COUNT(*) AS cnt
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
    GROUP BY ordem, datahora, latitude, longitude
    HAVING COUNT(*) > 1
)
SELECT
    SUM(cnt - 1)                              AS excedentes,
    (SELECT COUNT(*) FROM gps.bus_tracking
     WHERE datahora IS NOT NULL)              AS total,
    ROUND(100.0 * SUM(cnt - 1)
        / NULLIF((SELECT COUNT(*) FROM gps.bus_tracking
                  WHERE datahora IS NOT NULL), 0), 4) AS pct_duplicados
FROM dup;
```

**Query para Treino**:
```sql
SELECT SUM(cnt - 1) AS duplicatas_treino FROM (
    SELECT COUNT(*) AS cnt
    FROM gps.bus_tracking
    WHERE tipo_arquivo = 'training' AND datahora IS NOT NULL
    GROUP BY ordem, datahora, latitude, longitude
    HAVING COUNT(*) > 1
) sub;
```

**Query para Teste**:
```sql
SELECT SUM(cnt - 1) AS duplicatas_teste FROM (
    SELECT COUNT(*) AS cnt
    FROM gps.bus_tracking
    WHERE tipo_arquivo IN ('full','sem_resposta') AND datahora IS NOT NULL
    GROUP BY ordem, datahora, latitude, longitude
    HAVING COUNT(*) > 1
) sub;
```

**Como Interpretar**: Qualquer duplicata exata é um erro de ingestão. Verifique `pipeline_processed_files` — arquivos processados mais de uma vez (com `--force`) geram duplicatas.

**Estratégias de Limpeza**: Manter apenas o registro com menor `id` para cada grupo `(ordem, datahora, latitude, longitude)`. Criar view ou CTE com `DISTINCT ON`.

---

### 7.2 Registros Muito Semelhantes (Mesmo Veículo, Mesmo Timestamp, Posição Próxima)

**Descrição**: Registros com mesmo `(ordem, datahora)` mas com pequena variação de posição (< 50 m) — indica múltiplos servidores de coleta ou jitter de GPS.

**Query para Inspeção**:
```sql
WITH por_timestamp AS (
    SELECT
        ordem, datahora,
        COUNT(*)                           AS n_registros,
        MIN(latitude)                      AS lat_min,
        MAX(latitude)                      AS lat_max,
        MIN(longitude)                     AS lon_min,
        MAX(longitude)                     AS lon_max,
        ARRAY_AGG(id ORDER BY id)          AS ids,
        ARRAY_AGG(DISTINCT linha)          AS linhas
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
    GROUP BY ordem, datahora
    HAVING COUNT(*) > 1
)
SELECT *,
    ST_Distance(
        ST_MakePoint(lon_min, lat_min)::geography,
        ST_MakePoint(lon_max, lat_max)::geography
    ) AS variacao_pos_metros
FROM por_timestamp
WHERE ST_Distance(
    ST_MakePoint(lon_min, lat_min)::geography,
    ST_MakePoint(lon_max, lat_max)::geography
) < 50
ORDER BY variacao_pos_metros DESC
LIMIT 100;
```

**Query para Contagem / Percentual / Treino / Teste**: Adaptar com filtros `tipo_arquivo` e agrupamentos.

**Como Interpretar**: Variação < 10 m é GPS jitter normal. 10–50 m pode ser multi-servidor. > 50 m com mesmo timestamp é definitivamente erro.

**Estratégias de Limpeza**: Para modelos, usar a posição mediana (lat e lon) quando existirem múltiplos registros para o mesmo veículo e timestamp.

---

## 8. Análise de Cobertura dos Dados

---

### 8.1 Veículos com Poucos Registros

```sql
SELECT
    ordem,
    COUNT(*)                                                         AS total_registros,
    COUNT(DISTINCT DATE(datahora AT TIME ZONE 'America/Sao_Paulo')) AS dias_com_dados,
    MIN(datahora AT TIME ZONE 'America/Sao_Paulo')                  AS primeira_leitura,
    MAX(datahora AT TIME ZONE 'America/Sao_Paulo')                  AS ultima_leitura,
    tipo_arquivo
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY ordem, tipo_arquivo
HAVING COUNT(*) < 50
ORDER BY total_registros ASC;
```

### 8.2 Linhas com Poucos Registros

```sql
SELECT
    linha,
    COUNT(*)                                                         AS total_registros,
    COUNT(DISTINCT ordem)                                            AS veiculos,
    COUNT(DISTINCT DATE(datahora AT TIME ZONE 'America/Sao_Paulo')) AS dias_com_dados,
    tipo_arquivo
FROM gps.bus_tracking
WHERE datahora IS NOT NULL AND linha IS NOT NULL
GROUP BY linha, tipo_arquivo
HAVING COUNT(*) < 100
ORDER BY total_registros ASC;
```

### 8.3 Dias com Falta de Dados

```sql
-- Dias esperados no período: 2024-04-01 a 2024-06-30 (91 dias)
WITH serie AS (
    SELECT generate_series(
        '2024-04-01'::date,
        '2024-06-30'::date,
        '1 day'::interval
    )::date AS dia
),
com_dados AS (
    SELECT DATE(datahora AT TIME ZONE 'America/Sao_Paulo') AS dia,
           COUNT(*) AS registros
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
    GROUP BY dia
)
SELECT
    s.dia,
    COALESCE(c.registros, 0) AS registros,
    CASE WHEN c.registros IS NULL THEN 'SEM DADOS'
         WHEN c.registros < 1000 THEN 'POUCOS DADOS'
         ELSE 'OK'
    END AS status
FROM serie s
LEFT JOIN com_dados c ON s.dia = c.dia
ORDER BY s.dia;
```

### 8.4 Horários com Baixa Cobertura

```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS hora,
    COUNT(*)                                                           AS registros,
    COUNT(DISTINCT ordem)                                              AS veiculos_ativos,
    COUNT(DISTINCT linha)                                              AS linhas_ativas,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)               AS pct_do_total
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY hora
ORDER BY hora;
```

---

## 9. Análise Estatística de Outliers

---

### 9.1 Percentis e Quartis de Velocidade

```sql
SELECT
    percentile_cont(0.05) WITHIN GROUP (ORDER BY velocidade)  AS p05,
    percentile_cont(0.25) WITHIN GROUP (ORDER BY velocidade)  AS q1,
    percentile_cont(0.50) WITHIN GROUP (ORDER BY velocidade)  AS mediana,
    percentile_cont(0.75) WITHIN GROUP (ORDER BY velocidade)  AS q3,
    percentile_cont(0.90) WITHIN GROUP (ORDER BY velocidade)  AS p90,
    percentile_cont(0.95) WITHIN GROUP (ORDER BY velocidade)  AS p95,
    percentile_cont(0.99) WITHIN GROUP (ORDER BY velocidade)  AS p99,
    AVG(velocidade)                                           AS media,
    STDDEV(velocidade)                                        AS desvio_padrao,
    MAX(velocidade)                                           AS maximo
FROM gps.bus_tracking
WHERE velocidade IS NOT NULL;
```

### 9.2 Outliers de Velocidade via IQR

```sql
WITH stats AS (
    SELECT
        percentile_cont(0.25) WITHIN GROUP (ORDER BY velocidade) AS q1,
        percentile_cont(0.75) WITHIN GROUP (ORDER BY velocidade) AS q3
    FROM gps.bus_tracking WHERE velocidade IS NOT NULL
),
limites AS (
    SELECT q1, q3,
           q3 - q1                     AS iqr,
           q1 - 1.5 * (q3 - q1)       AS limite_inferior,
           q3 + 1.5 * (q3 - q1)       AS limite_superior
    FROM stats
)
SELECT
    l.q1, l.q3, l.iqr,
    l.limite_inferior, l.limite_superior,
    COUNT(*) FILTER (WHERE b.velocidade < l.limite_inferior
                     OR b.velocidade > l.limite_superior) AS outliers_iqr,
    COUNT(*)                                              AS total
FROM gps.bus_tracking b, limites l
WHERE b.velocidade IS NOT NULL
GROUP BY l.q1, l.q3, l.iqr, l.limite_inferior, l.limite_superior;
```

### 9.3 Z-Score de Velocidade (outliers > 3σ)

```sql
WITH stats AS (
    SELECT AVG(velocidade) AS media, STDDEV(velocidade) AS sigma
    FROM gps.bus_tracking WHERE velocidade IS NOT NULL
)
SELECT
    id, ordem, linha, velocidade,
    ROUND(((velocidade - stats.media) / NULLIF(stats.sigma, 0))::numeric, 2) AS z_score,
    datahora AT TIME ZONE 'America/Sao_Paulo' AS datahora_local
FROM gps.bus_tracking, stats
WHERE velocidade IS NOT NULL
  AND ABS((velocidade - stats.media) / NULLIF(stats.sigma, 0)) > 3
ORDER BY z_score DESC
LIMIT 200;
```

### 9.4 Percentis de Intervalo Temporal entre Pings

```sql
WITH intervalos AS (
    SELECT
        EXTRACT(EPOCH FROM
            (datahora - LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora))
        ) AS segundos
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
)
SELECT
    percentile_cont(0.50) WITHIN GROUP (ORDER BY segundos) AS mediana_s,
    percentile_cont(0.75) WITHIN GROUP (ORDER BY segundos) AS p75_s,
    percentile_cont(0.90) WITHIN GROUP (ORDER BY segundos) AS p90_s,
    percentile_cont(0.95) WITHIN GROUP (ORDER BY segundos) AS p95_s,
    percentile_cont(0.99) WITHIN GROUP (ORDER BY segundos) AS p99_s,
    MAX(segundos) / 60.0                                   AS max_min,
    AVG(segundos)                                          AS media_s
FROM intervalos
WHERE segundos IS NOT NULL AND segundos > 0;
```

### 9.5 Outliers de Registros por Veículo via IQR

```sql
WITH por_veiculo AS (
    SELECT ordem, COUNT(*) AS n
    FROM gps.bus_tracking
    GROUP BY ordem
),
stats AS (
    SELECT
        percentile_cont(0.25) WITHIN GROUP (ORDER BY n) AS q1,
        percentile_cont(0.75) WITHIN GROUP (ORDER BY n) AS q3
    FROM por_veiculo
),
limites AS (
    SELECT q1, q3,
           q1 - 1.5*(q3-q1) AS lim_inf,
           q3 + 1.5*(q3-q1) AS lim_sup
    FROM stats
)
SELECT pv.ordem, pv.n,
       CASE
           WHEN pv.n < l.lim_inf THEN 'ABAIXO (poucos registros)'
           WHEN pv.n > l.lim_sup THEN 'ACIMA (muitos registros)'
           ELSE 'NORMAL'
       END AS classificacao
FROM por_veiculo pv, limites l
WHERE pv.n < l.lim_inf OR pv.n > l.lim_sup
ORDER BY pv.n;
```

---

## 10. Comparação Treino × Teste

---

### 10.1 Distribuição Temporal

```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS hora,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training')                  AS treino,
    COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta'))    AS teste,
    ROUND(100.0 *
        COUNT(*) FILTER (WHERE tipo_arquivo = 'training')
        / NULLIF(COUNT(*) FILTER (WHERE tipo_arquivo = 'training')
                 + COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')), 0), 1) AS pct_treino
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY hora
ORDER BY hora;
```

### 10.2 Distribuição de Linhas

```sql
SELECT
    linha,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training')               AS registros_treino,
    COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')) AS registros_teste,
    CASE
        WHEN COUNT(*) FILTER (WHERE tipo_arquivo = 'training') = 0
             THEN 'SÓ NO TESTE'
        WHEN COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')) = 0
             THEN 'SÓ NO TREINO'
        ELSE 'EM AMBOS'
    END AS presenca
FROM gps.bus_tracking
WHERE linha IS NOT NULL
GROUP BY linha
ORDER BY linha;
```

### 10.3 Distribuição de Veículos

```sql
SELECT
    ordem,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training')               AS pings_treino,
    COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')) AS pings_teste,
    CASE
        WHEN COUNT(*) FILTER (WHERE tipo_arquivo = 'training') = 0
             THEN 'SÓ NO TESTE'
        WHEN COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')) = 0
             THEN 'SÓ NO TREINO'
        ELSE 'EM AMBOS'
    END AS presenca
FROM gps.bus_tracking
GROUP BY ordem
HAVING COUNT(*) FILTER (WHERE tipo_arquivo = 'training') = 0
    OR COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta')) = 0
ORDER BY ordem;
```

### 10.4 Distribuição de Velocidades por Conjunto

```sql
SELECT
    tipo_arquivo,
    ROUND(AVG(velocidade)::numeric, 2)                                     AS media,
    ROUND(STDDEV(velocidade)::numeric, 2)                                  AS desvio,
    percentile_cont(0.50) WITHIN GROUP (ORDER BY velocidade)               AS mediana,
    percentile_cont(0.95) WITHIN GROUP (ORDER BY velocidade)               AS p95,
    MAX(velocidade)                                                        AS maximo
FROM gps.bus_tracking
WHERE velocidade IS NOT NULL
GROUP BY tipo_arquivo;
```

### 10.5 Distribuição Geográfica (Centroide por Conjunto)

```sql
SELECT
    tipo_arquivo,
    ROUND(AVG(latitude)::numeric, 6)   AS lat_media,
    ROUND(AVG(longitude)::numeric, 6)  AS lon_media,
    ROUND(STDDEV(latitude)::numeric, 6)  AS lat_desvio,
    ROUND(STDDEV(longitude)::numeric, 6) AS lon_desvio,
    -- Área de dispersão aproximada (graus²)
    ROUND((MAX(latitude) - MIN(latitude))::numeric, 4)  AS lat_amplitude,
    ROUND((MAX(longitude) - MIN(longitude))::numeric, 4) AS lon_amplitude
FROM gps.bus_tracking
GROUP BY tipo_arquivo;
```

### 10.6 Comparação de Distribuição por Dia da Semana

```sql
SELECT
    EXTRACT(DOW FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS dia_semana,
    TO_CHAR(datahora AT TIME ZONE 'America/Sao_Paulo', 'Day')         AS nome_dia,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training')                  AS treino,
    COUNT(*) FILTER (WHERE tipo_arquivo IN ('full','sem_resposta'))    AS teste
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY dia_semana, nome_dia
ORDER BY dia_semana;
```

**Como Interpretar**: Diferenças > 10% na distribuição horária entre treino e teste indicam possível viés de seleção. Linhas ou veículos presentes apenas no teste criam dificuldade de generalização para o modelo.

**Estratégias**: Garantir que treino e teste tenham a mesma distribuição de linhas e horários (estratified split). Se não for possível, documentar a diferença e monitorar métricas por linha no teste.

---

## 11. Ranking de Problemas de Qualidade

---

### 11.1 Top 10 Veículos Mais Problemáticos

```sql
-- Consolida múltiplos tipos de problemas por veículo
WITH problemas AS (
    SELECT
        bt.ordem,
        -- Velocidade alta
        COUNT(*) FILTER (WHERE bt.velocidade > 80)                    AS vel_alta,
        -- Fora da janela operacional
        COUNT(*) FILTER (WHERE bt.datahora IS NOT NULL
            AND (EXTRACT(HOUR FROM bt.datahora AT TIME ZONE 'America/Sao_Paulo') < 8
                 OR EXTRACT(HOUR FROM bt.datahora AT TIME ZONE 'America/Sao_Paulo') >= 23)) AS fora_janela,
        -- Fora do bbox
        COUNT(*) FILTER (WHERE bt.latitude  NOT BETWEEN -23.50 AND -20.50
                          OR bt.longitude NOT BETWEEN -45.00 AND -40.50) AS fora_bbox,
        COUNT(*) AS total_registros
    FROM gps.bus_tracking bt
    GROUP BY bt.ordem
)
SELECT
    ordem,
    total_registros,
    vel_alta,
    fora_janela,
    fora_bbox,
    vel_alta + fora_janela + fora_bbox AS total_problemas,
    ROUND(100.0 * (vel_alta + fora_janela + fora_bbox) / NULLIF(total_registros, 0), 2) AS pct_problemas
FROM problemas
ORDER BY total_problemas DESC
LIMIT 10;
```

### 11.2 Top 10 Linhas Mais Problemáticas

```sql
WITH problemas AS (
    SELECT
        linha,
        COUNT(*) FILTER (WHERE velocidade > 80)                     AS vel_alta,
        COUNT(*) FILTER (WHERE datahora IS NOT NULL AND (
            EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') < 8
            OR EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') >= 23)) AS fora_janela,
        COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                          OR longitude NOT BETWEEN -45.00 AND -40.50) AS fora_bbox,
        COUNT(*) AS total_registros
    FROM gps.bus_tracking
    WHERE linha IS NOT NULL
    GROUP BY linha
)
SELECT
    linha,
    total_registros,
    vel_alta,
    fora_janela,
    fora_bbox,
    vel_alta + fora_janela + fora_bbox                                        AS total_problemas,
    ROUND(100.0 * (vel_alta + fora_janela + fora_bbox)
          / NULLIF(total_registros, 0), 2)                                    AS pct_problemas
FROM problemas
ORDER BY total_problemas DESC
LIMIT 10;
```

### 11.3 Horários com Maior Quantidade de Ruído

```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo')::INT AS hora,
    COUNT(*) FILTER (WHERE velocidade > 80)  AS vel_alta,
    COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                     OR longitude NOT BETWEEN -45.00 AND -40.50) AS fora_bbox,
    COUNT(*)                                 AS total,
    ROUND(100.0 *
        (COUNT(*) FILTER (WHERE velocidade > 80)
         + COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                             OR longitude NOT BETWEEN -45.00 AND -40.50))
        / NULLIF(COUNT(*), 0), 2)           AS pct_problemas
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY hora
ORDER BY pct_problemas DESC;
```

### 11.4 Dias com Maior Quantidade de Ruído

```sql
SELECT
    DATE(datahora AT TIME ZONE 'America/Sao_Paulo')                AS dia,
    TO_CHAR(datahora AT TIME ZONE 'America/Sao_Paulo', 'Day')      AS dia_semana,
    COUNT(*) FILTER (WHERE velocidade > 80)                        AS vel_alta,
    COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                     OR longitude NOT BETWEEN -45.00 AND -40.50)   AS fora_bbox,
    COUNT(*)                                                        AS total,
    ROUND(100.0 *
        (COUNT(*) FILTER (WHERE velocidade > 80)
         + COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                             OR longitude NOT BETWEEN -45.00 AND -40.50))
        / NULLIF(COUNT(*), 0), 2)                                  AS pct_problemas
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY DATE(datahora AT TIME ZONE 'America/Sao_Paulo'),
         TO_CHAR(datahora AT TIME ZONE 'America/Sao_Paulo', 'Day')
ORDER BY pct_problemas DESC
LIMIT 30;
```

### 11.5 Regiões com Maior Quantidade de Erros GPS

```sql
-- Grade de 0.01° (~1 km) — ajustar conforme granularidade desejada
SELECT
    ROUND(latitude::numeric, 2)   AS lat_grade,
    ROUND(longitude::numeric, 2)  AS lon_grade,
    COUNT(*) FILTER (WHERE velocidade > 80)                       AS vel_alta,
    COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                     OR longitude NOT BETWEEN -45.00 AND -40.50)  AS fora_bbox,
    COUNT(*)                                                       AS total_registros
FROM gps.bus_tracking
GROUP BY lat_grade, lon_grade
HAVING COUNT(*) FILTER (WHERE velocidade > 80) > 10
    OR COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                         OR longitude NOT BETWEEN -45.00 AND -40.50) > 0
ORDER BY vel_alta + (COUNT(*) FILTER (WHERE latitude NOT BETWEEN -23.50 AND -20.50
                                       OR longitude NOT BETWEEN -45.00 AND -40.50)) DESC
LIMIT 50;
```

**Como Interpretar**: Células da grade com alta concentração de erros de velocidade mas coordenadas válidas indicam cruzamentos, viadutos ou vias expressas onde o GPS registra anomalias. Podem corresponder a túneis ou radares automáticos que interferem no sinal.

---

## Apêndice: Verificação dos Índices

Antes de executar queries de alto custo, confirme que os índices estão ativos:

```sql
SELECT
    indexname,
    indexdef,
    pg_size_pretty(pg_relation_size(indexname::regclass)) AS tamanho
FROM pg_indexes
WHERE schemaname = 'gps'
  AND tablename LIKE 'bus_tracking%'
ORDER BY indexname;
```

**Esperado**: 7 índices listados (geom, datahora, ordem, ordem_datahora, linha, linha_datahora, geom_datahora) mais os PKs das partições.

---

*Documento gerado para o projeto GPS Bus Rio de Janeiro — MSc Data Mining*
*Schema: PostgreSQL 16 + PostGIS 3.4 | Branch: `001-data-audit-noise`*
