# Quickstart: Validação das Queries de Auditoria GPS

**Feature**: `001-data-audit-noise` | **Date**: 2026-06-06

Guia para validar que as queries do documento `docs/data-audit.md` funcionam corretamente no banco. Execute cada cenário no pgAdmin ou via `psql` após confirmar que o banco está `healthy`.

---

## Pré-requisitos

1. **Docker rodando com o banco saudável**:
   ```bash
   docker compose ps
   # Esperado: gps_bus_postgres Status = healthy
   ```

2. **Dados ingeridos** (pelo menos uma partição populada):
   ```sql
   SELECT COUNT(*) FROM gps.bus_tracking;
   -- Esperado: > 0
   ```

3. **pgAdmin acessível** (opcional, para uso via interface):
   ```bash
   docker compose --profile tools up -d
   # Acesse: http://localhost:5050
   # Email: admin@gps.com | Senha: admin123
   ```

4. **Ou via psql**:
   ```bash
   docker exec -it gps_bus_postgres psql -U gps_user -d gps_bus_rio
   ```

---

## Cenário 1: Validar Seção 1 — Visão Geral

**O que testar**: A query de visão geral retorna métricas coerentes com os dados conhecidos.

```sql
-- Executar no pgAdmin ou psql
SELECT
    COUNT(*)                           AS total_registros,
    COUNT(DISTINCT ordem)              AS total_veiculos,
    COUNT(DISTINCT linha)              AS total_linhas,
    MIN(datahora)                      AS data_inicio,
    MAX(datahora)                      AS data_fim,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training')   AS registros_treino,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'full')        AS registros_teste
FROM gps.bus_tracking;
```

**Resultado esperado**: Contagens não-zero, período em torno de Abr–Jun 2024, proporção treino/teste coerente com o dataset.

---

## Cenário 2: Validar Detecção de Velocidade Anômala

**O que testar**: Existem registros com velocidade > 80 km/h? A query retorna corretamente.

```sql
SELECT COUNT(*) AS registros_velocidade_alta
FROM gps.bus_tracking
WHERE velocidade > 80;
```

**Resultado esperado**: Um número (pode ser zero se todos os dados foram filtrados na ingestão). A query deve completar em < 5 s.

```sql
-- Verificar se o CHECK constraint está impedindo negativos:
SELECT COUNT(*) FROM gps.bus_tracking WHERE velocidade < 0;
-- Esperado: 0 (constraint chk_velocidade garante isso)
```

---

## Cenário 3: Validar Queries de Janela Temporal

**O que testar**: A detecção de registros fora do horário operacional (08:00–23:00) funciona.

```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') AS hora,
    COUNT(*) AS total
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY hora
ORDER BY hora;
```

**Resultado esperado**: Tabela com 24 linhas (horas 0–23) e contagens por hora. Horas entre 0–7 e 23 são candidatas a registros fora do intervalo de avaliação.

---

## Cenário 4: Validar Query de Salto Geográfico (usa GIST)

**O que testar**: A query de detecção de saltos geográficos usa o índice GIST e não faz full scan.

```sql
-- Verificar plano de execução (deve usar Index Scan):
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
WITH consecutivos AS (
    SELECT
        id, ordem, datahora, geom,
        LAG(datahora) OVER (PARTITION BY ordem ORDER BY datahora) AS dt_ant,
        LAG(geom)     OVER (PARTITION BY ordem ORDER BY datahora) AS geom_ant
    FROM gps.bus_tracking
    WHERE datahora IS NOT NULL
      AND datahora >= '2024-04-01'
      AND datahora <  '2024-05-01'
)
SELECT COUNT(*) AS saltos
FROM consecutivos
WHERE dt_ant IS NOT NULL
  AND EXTRACT(EPOCH FROM (datahora - dt_ant)) < 60  -- intervalo < 60 s
  AND ST_Distance(geom::geography, geom_ant::geography) > 5000;  -- > 5 km
```

**Resultado esperado**: O plano menciona `Index Scan` ou `Bitmap Index Scan` em `idx_bus_tracking_datahora` ou `idx_bus_tracking_ordem_datahora`. Tempo de execução < 30 s para uma partição mensal.

---

## Cenário 5: Validar Distinção Treino/Teste

**O que testar**: Os dois conjuntos são distinguíveis e as queries filtradas retornam subsets corretos.

```sql
SELECT tipo_arquivo, COUNT(*) AS total
FROM gps.bus_tracking
GROUP BY tipo_arquivo
ORDER BY tipo_arquivo;
```

**Resultado esperado**: Linhas com `tipo_arquivo` = `training`, `full`, ou `sem_resposta`. Se apenas `full` aparecer, o dataset não contém arquivos de treino — as queries "para treino" retornarão zero (correto, sem erro).

---

## Cenário 6: Validar Comparação Treino × Teste — Distribuição Temporal

**O que testar**: Possível comparar distribuições horárias entre conjuntos.

```sql
SELECT
    EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') AS hora,
    COUNT(*) FILTER (WHERE tipo_arquivo = 'training') AS treino,
    COUNT(*) FILTER (WHERE tipo_arquivo IN ('full', 'sem_resposta')) AS teste,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE tipo_arquivo = 'training') / NULLIF(COUNT(*), 0), 1
    ) AS pct_treino
FROM gps.bus_tracking
WHERE datahora IS NOT NULL
GROUP BY hora
ORDER BY hora;
```

**Resultado esperado**: 24 linhas. Se as distribuições horárias de treino e teste forem muito diferentes (ex: treino tem 80% de registros às 10h, teste tem 20%), isso indica potencial problema de distribuição.

---

## Critérios de Aprovação Global

| Critério | Como Verificar | Aprovado Quando |
|----------|----------------|-----------------|
| Seção 1 retorna dados | Executar query de visão geral | COUNT(*) > 0 |
| Queries de velocidade completam < 5 s | Executar com `\timing` no psql | Tempo < 5000 ms |
| Queries consecutivas usam índice | `EXPLAIN ANALYZE` mostra Index Scan | Sem Seq Scan em `geom` |
| Distinção treino/teste funciona | Query de `tipo_arquivo` retorna linhas | Pelo menos 1 tipo presente |
| Queries de comparação retornam 24 horas | Distribuição temporal | 24 linhas na tabela |
| Sem erros de sintaxe em nenhuma query | Executar todas as queries do documento | Nenhum erro `ERROR:` |

---

## Troubleshooting

**Erro: `relation "gps.bus_tracking" does not exist`**
→ O banco não foi inicializado. Executar: `docker compose down -v && docker compose up -d`

**Erro: `function st_distance does not exist`**
→ PostGIS não está instalado. Verificar: `SELECT PostGIS_Version();` no banco.

**Query de window function muito lenta (> 60 s)**
→ Adicionar filtro `AND datahora >= 'YYYY-MM-01' AND datahora < 'YYYY-MM-01'::date + INTERVAL '1 month'` para limitar a uma partição.

**`EXPLAIN` mostra Seq Scan em `geom`**
→ Verificar se os índices existem: `SELECT indexname FROM pg_indexes WHERE schemaname = 'gps';`
→ Se ausentes, executar: `docker exec gps_bus_postgres psql -U gps_user -d gps_bus_rio -f /docker-entrypoint-initdb.d/03_indexes.sql`
