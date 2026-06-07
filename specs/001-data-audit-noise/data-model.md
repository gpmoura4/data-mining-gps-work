# Data Model: Auditoria e Análise de Ruído dos Dados GPS

**Feature**: `001-data-audit-noise` | **Date**: 2026-06-06

Este documento descreve as entidades e estruturas de dados consultadas pelas queries de auditoria. Não há criação de novas tabelas — todas as queries operam sobre o schema existente.

---

## Entidade Principal: `gps.bus_tracking`

Tabela particionada por RANGE em `inserted_at` (mensal).

| Coluna | Tipo | Nullable | Descrição | Relevância para Auditoria |
|--------|------|----------|-----------|--------------------------|
| `id` | BIGSERIAL | NOT NULL | PK auto-increment | Identificação de duplicatas |
| `ordem` | VARCHAR(20) | NOT NULL | ID do veículo (ex: `D87779`) | Agrupamento por veículo |
| `linha` | VARCHAR(20) | NULL | Código da rota (ex: `474`) | Detecção de mudança de linha |
| `latitude` | DOUBLE PRECISION | NOT NULL | Latitude decimal | Validação de bbox |
| `longitude` | DOUBLE PRECISION | NOT NULL | Longitude decimal | Validação de bbox |
| `geom` | GEOMETRY(Point,4326) | NOT NULL | Ponto PostGIS WGS84 | Cálculo de distância (ST_Distance) |
| `datahora` | TIMESTAMPTZ | NULL | Timestamp GPS | Análise temporal; pode ser NULL em treino |
| `datahoraenvio` | TIMESTAMPTZ | NULL | Timestamp de envio | Detecção de latência de transmissão |
| `datahoraservidor` | TIMESTAMPTZ | NULL | Timestamp de recepção | Comparação com datahora |
| `velocidade` | SMALLINT | NULL | Velocidade em km/h | Detecção de velocidades anômalas |
| `arquivo_origem` | VARCHAR(512) | NOT NULL | Caminho do arquivo fonte | Rastreabilidade |
| `tipo_arquivo` | VARCHAR(20) | NOT NULL | `full` / `training` / `sem_resposta` | Distinção treino/teste |
| `inserted_at` | TIMESTAMPTZ | NOT NULL | Timestamp de ingestão (chave de partição) | Controle de versão dos dados |

### Constraints existentes

- `chk_latitude`: `latitude BETWEEN -90 AND 90`
- `chk_longitude`: `longitude BETWEEN -180 AND 180`
- `chk_velocidade`: `velocidade IS NULL OR velocidade >= 0`
- `chk_tipo`: `tipo_arquivo IN ('full', 'training', 'sem_resposta')`

### Partições

| Partição | Período de `inserted_at` |
|----------|--------------------------|
| `gps.bus_tracking_2024_04` | `[2024-04-01, 2024-05-01)` |
| `gps.bus_tracking_2024_05` | `[2024-05-01, 2024-06-01)` |
| `gps.bus_tracking_2024_06` | `[2024-06-01, 2024-07-01)` |
| `gps.bus_tracking_default` | Todo o restante |

---

## Entidade de Controle: `gps.pipeline_processed_files`

Usada nas queries de visão geral para correlacionar problemas de qualidade com arquivos específicos.

| Coluna | Tipo | Descrição | Relevância para Auditoria |
|--------|------|-----------|--------------------------|
| `arquivo_relativo` | VARCHAR | Caminho relativo (UNIQUE) | Identificar arquivos problemáticos |
| `tipo_arquivo` | VARCHAR | Tipo do arquivo | Distribuição por tipo |
| `registros_total` | INTEGER | Linhas no arquivo | Volume bruto |
| `registros_inseridos` | INTEGER | Linhas aceitas | Taxa de aproveitamento |
| `registros_invalidos` | INTEGER | Linhas rejeitadas | Volume descartado na ingestão |
| `erros_lista` | TEXT[] | Array de mensagens de erro | Diagnóstico de rejeição |
| `processado_em` | TIMESTAMPTZ | Quando foi processado | Timeline de ingestão |

---

## Views Existentes Utilizadas nas Queries

| View | Uso nas Queries de Auditoria |
|------|------------------------------|
| `gps.v_resumo_por_linha` | Seção 5: baseline de contagem por linha |
| `gps.v_resumo_por_veiculo` | Seção 6 e 8: baseline por veículo |
| `gps.v_pipeline_status` | Seção 1: taxa global de aproveitamento |
| `gps.v_particoes` | Seção 1: tamanho das partições |

---

## Domínios de Validação (Thresholds)

Documentados aqui como referência para as queries. Derivados de [research.md](research.md).

| Domínio | Valor | Justificativa |
|---------|-------|---------------|
| Velocidade suspeita | > 80 km/h | Limite CTB para vias urbanas |
| Velocidade anômala | > 100 km/h | Limite prático para ônibus |
| Velocidade inválida | > 120 km/h | Impossível fisicamente |
| Salto geográfico (túnel) | > 300 m em < 30 s com velocidade < 60 km/h | Heurística de detecção de túnel |
| Salto geográfico (GPS error) | > 5.000 m em < 60 s | Erro grave de localização |
| Movimentação impossível | distância (m) / tempo (s) > 40 m/s (= 144 km/h) | Velocidade implícita impossível |
| Gap temporal significativo | > 5 minutos entre pings consecutivos | 10× intervalo normal (~30–60 s) |
| Gap temporal crítico | > 30 minutos | Falha de transmissão ou encerramento |
| Janela operacional | 08:00–22:59 `America/Sao_Paulo` | Período de avaliação das previsões |
| Bounding box RJ (lat) | `[-23.50, -20.50]` | Fonte: `src/config.py` `RioBoundingBox` |
| Bounding box RJ (lon) | `[-45.00, -40.50]` | Fonte: `src/config.py` `RioBoundingBox` |
| Aceleração improvável | Δvelocidade > 40 km/h em < 60 s | Limite físico para ônibus 12t |
| Duplicata exata | Mesmo `(ordem, datahora, latitude, longitude)` | Retransmissão UDP |
| Duplicata semelhante | Mesmo `(ordem, datahora)`, distância < 50 m | Jitter de GPS ou multi-servidor |
| Veículo com poucos registros | < 10 registros por dia | Possível falha de transmissão prolongada |
| Linha com poucos registros | < 100 registros no período total | Possível dado incompleto |

---

## Relações entre Entidades nas Queries

```text
pipeline_processed_files
    │
    │ arquivo_origem → arquivo_relativo
    ▼
bus_tracking (particionada)
    │
    ├─── ordem → veículo (agrupamento)
    ├─── linha  → rota (agrupamento)
    ├─── geom   → análises espaciais (PostGIS)
    ├─── datahora → análises temporais
    └─── tipo_arquivo → distinção treino/teste
```

---

## Padrão SQL Recomendado para Queries Consecutivas

```sql
-- Template para análise de registros consecutivos por veículo
WITH registros_consecutivos AS (
    SELECT
        id, ordem, linha, datahora, geom, velocidade,
        LAG(datahora) OVER w AS datahora_anterior,
        LAG(geom)     OVER w AS geom_anterior,
        LAG(velocidade) OVER w AS velocidade_anterior
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      -- Adicionar filtro de período para performance:
      -- AND datahora >= '2024-04-01' AND datahora < '2024-07-01'
    WINDOW w AS (PARTITION BY ordem ORDER BY datahora)
)
SELECT *
FROM registros_consecutivos
WHERE datahora_anterior IS NOT NULL
  -- Adicionar condição de detecção aqui
;
```
