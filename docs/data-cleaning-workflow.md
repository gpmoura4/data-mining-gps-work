# Fluxo de Limpeza de Dados — GPS Bus Rio de Janeiro

> ✅ **Re-baseline aplicado (spec 005)**: os scripts `sql/verify/r*.sql` foram re-apontados para o
> novo corpus via o filtro centralizado `:DATASET_TEMPORAL` (= `treino`) em `sql/verify/00_constants.sql`
> — sem referência aos rótulos antigos `full`/`sem_resposta`. As **contagens de evidência** do catálogo
> foram **re-medidas** sobre o dataset reingerido (174.509.911 linhas; corpus `treino` = 139.528.095) e o
> EDA (`eda_data_quality.ipynb`) re-executado. A lógica/critério das regras não mudou. Duas evidências
> ficaram anômalas e sinalizadas no catálogo (R-03 FORA_BBOX e R-12 TUNEL — ver notas das regras).

**O que existe agora** | **O que vem depois (spec 004)**

---

## Resumo rápido

| Artefato | O que é | Executado automaticamente? |
|----------|---------|---------------------------|
| `docs/cleaning_rules_catalog.md` | Catálogo humano — define as 12 regras com justificativa EDA | Não é código, não executa |
| `sql/verify/00_constants.sql` | Limiares numéricos compartilhados entre os scripts | Não (é um header, não um script standalone) |
| `sql/verify/r01_*.sql` … `r12_*.sql` | Scripts de **verificação** — contam quantos registros violam cada regra | **Não — manuais** |

**As queries NÃO rodam automaticamente ao subir o Docker.** Elas são ferramentas de diagnóstico: você as executa manualmente para confirmar que as regras do catálogo reproduzem os números do EDA.

---

## O que foi construído neste spec (003)

### 1. Catálogo de regras (`docs/cleaning_rules_catalog.md`)

Um documento que responde: *"quais problemas existem nos dados, e o que fazer com cada um?"*

- 12 regras formais, cada uma com nome, evidência quantificada do EDA, critério SQL e ação recomendada
- Classificações: **Remover** (excluir o registro) ou **Manter com ressalva** (incluir na tabela limpa com flag)
- **Não executa nada** — é a especificação que guiará a construção da tabela `gps_clean` no spec 004

### 2. Scripts de verificação (`sql/verify/r*.sql`)

Scripts que fazem uma única coisa: **contar** quantos registros satisfazem o critério de cada regra.

```
Retornam:
  rule          | count    | expected
  R-04 DESVIO.. | 100,114  | ~100114 expected
```

Eles **não modificam o banco de dados** — são `SELECT COUNT(*)`, não `DELETE` nem `UPDATE`.

**Para que servem na prática:**
- Confirmar que o critério SQL corresponde ao que o EDA mediu
- Servir como smoke-test depois de qualquer mudança na pipeline de ingestão
- Dar ao engenheiro os números brutos antes de construir a tabela limpa

---

## Pré-requisitos para executar

```bash
# 1. Subir o banco
docker compose up -d postgres

# 2. Aguardar ficar healthy (~30s)
docker compose ps

# 3. Definir a connection string (use os valores do seu .env)
export DATABASE_URL="postgresql://gps_user:gps_secure_pass_2024@localhost:5432/gps_bus_rio"

# 4. Confirmar que os dados estão carregados
psql $DATABASE_URL -c "SELECT COUNT(*) FROM gps.bus_tracking;"
# Esperado: ~51.976.464
```

---

## Como executar os scripts de verificação

### Script individual

```bash
# Todos os scripts devem ser executados com psql -f, não copiados no pgAdmin
# O header \i sql/verify/00_constants.sql depende do psql

psql $DATABASE_URL -f sql/verify/r04_desvio_temporal_grave.sql
```

Saída esperada:
```
          rule           |  count  |        expected
-------------------------+---------+------------------------
 R-04 DESVIO_TEMPORAL.. | 100114  | ~100114 expected
```

### Todas as regras de uma vez

```bash
for f in sql/verify/r*.sql; do
  echo "=== $f ==="
  psql $DATABASE_URL -f "$f"
done
```

### Regras específicas por categoria

```bash
# Regras universais (funcionam com training também, sem filtro de tipo_arquivo)
psql $DATABASE_URL -f sql/verify/r01_coord_nula.sql   # Esperado: 0
psql $DATABASE_URL -f sql/verify/r02_lat_zero.sql     # Esperado: 0
psql $DATABASE_URL -f sql/verify/r03_fora_bbox.sql    # Esperado: 0
psql $DATABASE_URL -f sql/verify/r08_vel_invalida.sql # Esperado: ~38

# Regras temporais (apenas tipo_arquivo IN ('full', 'sem_resposta'))
psql $DATABASE_URL -f sql/verify/r04_desvio_temporal_grave.sql   # ~100.114
psql $DATABASE_URL -f sql/verify/r05_fora_janela_operacional.sql # ~12.899.857
psql $DATABASE_URL -f sql/verify/r06_servico_noturno.sql         # ~448 veículos

# Regras de janela espacial/temporal (mais lentas, ~5-10 min cada no dataset completo)
psql $DATABASE_URL -f sql/verify/r09_vel_implicita_impossivel.sql # ~1.250.619
psql $DATABASE_URL -f sql/verify/r10_discrepancia_vel.sql         # ~2.872.444
psql $DATABASE_URL -f sql/verify/r11_salto_geografico.sql         # ~42.276
psql $DATABASE_URL -f sql/verify/r12_tunel.sql                    # ~2.564.817
psql $DATABASE_URL -f sql/verify/r13_garagem.sql                  # ~2.303.296 (emenda garagem)
```

> **Atenção**: R-09 a R-12 usam window functions (`LAG`/`LEAD`) sobre ~50M registros.
> Espere 5–10 minutos por query no hardware padrão.

---

## Interpretando os resultados

### Contagem bate com o esperado (±1%)

Tudo certo. O critério SQL do catálogo reproduz o que o EDA mediu.

### Contagem muito diferente do esperado

Causas prováveis:
1. Dataset diferente do usado no EDA (verifique `SELECT COUNT(*), tipo_arquivo FROM gps.bus_tracking GROUP BY tipo_arquivo`)
2. Dados novos ingeridos após o EDA
3. Bug no critério SQL — compare com `eda_data_quality.ipynb` Seção correspondente

### Contagem = 0 em R-01, R-02, R-03

**Esperado e correto.** A pipeline de ingestão já filtra esses registros antes de inserir no banco.
As regras existem no catálogo para auditoria e re-validação futura.

---

## Regras de classificação

| Classificação | Significado | Ação no spec 004 |
|--------------|-------------|-----------------|
| **Remover** | Registro não tem valor analítico | Excluído de `gps_clean` |
| **Manter com ressalva** | Registro tem valor, mas com ruído conhecido | Incluído em `gps_clean` com coluna `flag` |

Regras por classificação:

| Remover | Manter com ressalva |
|---------|-------------------|
| R-01 COORD_NULA | R-05 FORA_JANELA_OPERACIONAL |
| R-02 LAT_ZERO | R-06 SERVICO_NOTURNO |
| R-03 FORA_BBOX | R-10 DISCREPANCIA_VEL |
| R-04 DESVIO_TEMPORAL_GRAVE | R-12 TUNEL |
| R-07 MUDANCA_LINHA | |
| R-08 VEL_INVALIDA | |
| R-09 VEL_IMPLICITA_IMPOSSIVEL | |
| R-11 SALTO_GEOGRAFICO | |
| R-13 GARAGEM *(emenda)* | |

> **R-13 GARAGEM** é uma **emenda** ao catálogo — não vem das Seções 4.1–4.12 do EDA, mas da
> Seção 6.2 do `docs/data-audit.md`, com evidência medida por consulta direta ao banco
> (2.303.296 registros, 4,43%, em 2026-06-11). Remove pings de ônibus parados em garagem/depósito
> (parada >30 min num raio <200 m, majoritariamente fora da janela operacional).

---

## O que vem depois — spec 004

O spec 003 **apenas define e verifica as regras**. A limpeza propriamente dita acontece no spec 004:

```
spec 003 (concluído) → define as 12 regras no catálogo
spec 004 (próximo)   → constrói a tabela gps_clean aplicando as regras
```

No spec 004 será criada a tabela `gps_clean` com algo próximo a:

```sql
-- Exemplo conceitual do que o spec 004 produzirá
CREATE TABLE gps.gps_clean AS
SELECT
    *,
    -- flags para "Manter com ressalva"
    (EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
     NOT BETWEEN 8 AND 21) AS flag_fora_janela,
    ...
FROM gps.bus_tracking
WHERE
    -- Aplicar regras "Remover"
    latitude IS NOT NULL AND longitude IS NOT NULL       -- R-01
    AND NOT (latitude = 0 OR longitude = 0)             -- R-02
    AND latitude BETWEEN -23.1 AND -22.7                -- R-03
    AND longitude BETWEEN -43.8 AND -43.1
    AND ...;
```

Os scripts em `sql/verify/` são os testes de regressão para validar que `gps_clean` foi construída corretamente.

---

## Referência rápida dos arquivos

```
sql/verify/
├── 00_constants.sql              # Limiares (carregado por cada script via \i)
├── r01_coord_nula.sql            # Esperado: 0
├── r02_lat_zero.sql              # Esperado: 0
├── r03_fora_bbox.sql             # Esperado: 0
├── r04_desvio_temporal_grave.sql # Esperado: ~100.114
├── r05_fora_janela_operacional.sql # Esperado: ~12.899.857
├── r06_servico_noturno.sql       # Esperado: ~448 veículos
├── r07_mudanca_linha.sql         # Esperado: pendente consulta direta
├── r08_vel_invalida.sql          # Esperado: ~38
├── r09_vel_implicita_impossivel.sql # Esperado: ~1.250.619 (lento)
├── r10_discrepancia_vel.sql      # Esperado: ~2.872.444 (lento)
├── r11_salto_geografico.sql      # Esperado: ~42.276 (lento)
├── r12_tunel.sql                 # Esperado: ~2.564.817 (lento)
└── r13_garagem.sql               # Esperado: ~2.303.296 (lento, ~3,5 min) — emenda Seção 6.2

docs/
└── cleaning_rules_catalog.md    # Catálogo completo das 12 regras
```
