    # Implementation Plan: Auditoria e Análise de Ruído dos Dados GPS

**Branch**: `001-data-audit-noise` | **Date**: 2026-06-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-data-audit-noise/spec.md`

---

## Summary

Gerar um documento Markdown (`docs/data-audit.md`) contendo consultas SQL abrangentes para auditoria de qualidade dos dados GPS de ônibus do Rio de Janeiro armazenados em `gps.bus_tracking`. O documento cobre 11 seções temáticas — desde visão geral até ranking de problemas — com queries prontas para pgAdmin que identificam, quantificam e investigam ruído nos conjuntos de treinamento e teste.

O deliverable principal é um documento estático de análise exploratória, não um sistema automatizado. Toda a lógica reside em SQL puro (PostgreSQL 16 + PostGIS 3.4), sem código Python adicional.

---

## Technical Context

**Language/Version**: SQL — PostgreSQL 16 dialect + PostGIS 3.4 | Markdown GFM

**Primary Dependencies**:
- PostGIS 3.4: `ST_Distance`, `ST_DWithin`, `ST_MakePoint`, `ST_AsGeoJSON`, `ST_X`, `ST_Y`
- PostgreSQL window functions: `LAG`, `LEAD`, `ROW_NUMBER`, `RANK`
- PostgreSQL aggregates: `percentile_cont`, `stddev`, `avg`, `count`, `sum`
- Extensão `btree_gist` (já habilitada via `sql/01_extensions.sql`)

**Storage**:
- `gps.bus_tracking` — tabela principal, particionada por `inserted_at` (RANGE mensal)
- `gps.pipeline_processed_files` — controle de ingestão (metadados por arquivo)
- Views existentes: `v_ultima_posicao`, `v_resumo_por_linha`, `v_resumo_por_veiculo`, `v_pipeline_status`, `v_particoes`

**Índices disponíveis** (todos ativos desde a inicialização do container):
- `idx_bus_tracking_geom` — GIST em `geom`
- `idx_bus_tracking_datahora` — B-Tree DESC em `datahora WHERE NOT NULL`
- `idx_bus_tracking_ordem` — B-Tree em `ordem`
- `idx_bus_tracking_ordem_datahora` — B-Tree composto `(ordem, datahora DESC)`
- `idx_bus_tracking_linha` — B-Tree em `linha WHERE NOT NULL`
- `idx_bus_tracking_linha_datahora` — B-Tree composto `(linha, datahora DESC)`
- `idx_bus_tracking_geom_datahora` — GIST espaço-temporal `(geom, datahora)`
- `idx_bus_tracking_arquivo` — B-Tree em `arquivo_origem`

**Testing**: Execução manual no pgAdmin 4 ou via `psql`. Cada query é auto-validável.

**Target Platform**: PostgreSQL 16 + PostGIS 3.4 em Docker (compose stack existente)

**Project Type**: Artefato de documentação/análise (documento SQL estático)

**Performance Goals**: Cada query deve retornar em < 60 s sobre o dataset completo (55M registros) quando usar os índices disponíveis.

**Constraints**:
- Queries com `ST_Distance` ou `ST_DWithin` DEVEM usar o índice GIST — proibido full table scan em `geom`
- Window functions sobre partições grandes (`PARTITION BY ordem`) devem ser usadas com filtros de data para limitar o escopo
- Fuso horário de referência: `America/Sao_Paulo` (UTC−3)
- Distinção treino/teste: `tipo_arquivo = 'training'` → treino; `tipo_arquivo IN ('full', 'sem_resposta')` → teste

**Scale/Scope**: ~55M registros, ~300 veículos distintos, ~200 linhas, período Apr–Jun 2024

---

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Princípio | Aplicabilidade | Status |
|-----------|----------------|--------|
| **I. Code Quality** | SQL equivalente: CTEs nomeadas, sem magic numbers (constantes documentadas nos comentários), sem subqueries aninhadas > 3 níveis | ✅ Aplicado — cada query usa CTEs com nomes descritivos e constantes explicitadas em comentários |
| **II. Testing Standards** | Cada query é executada contra o banco real (PostGIS stack via Docker) — não há possibilidade de mock | ✅ Cumprido por design — pgAdmin + banco real |
| **III. User Experience Consistency** | Documento com seções navegáveis, blocos SQL com syntax highlighting, interpretação em linguagem natural para cada resultado | ✅ Estrutura definida no spec |
| **IV. Performance Requirements** | Queries com `geom` DEVEM usar `idx_bus_tracking_geom` (GIST) — proibido full scan | ✅ Enforçado — todas as queries de distância usam cast `::geography` com GIST, ou `ST_DWithin` que aciona o índice |

**Violações**: Nenhuma.

---

## Project Structure

### Documentation (this feature)

```text
specs/001-data-audit-noise/
├── plan.md              ← este arquivo
├── research.md          ← Phase 0 (gerado)
├── data-model.md        ← Phase 1 (gerado)
├── quickstart.md        ← Phase 1 (gerado)
├── checklists/
│   └── requirements.md
└── tasks.md             ← Phase 2 (/speckit-tasks — ainda não gerado)
```

### Source Code (repository root)

```text
docs/
└── data-audit.md        ← DELIVERABLE PRINCIPAL (gerado na implementação)

docs/
├── database.md          ← existente
└── technical-documentation.md  ← existente
```

**Structure Decision**: O deliverable é um único arquivo Markdown em `docs/data-audit.md`. Não há código Python, migrations, ou schemas adicionais. Todo o conteúdo é SQL + prosa explicativa.

---

## Implementation Phases

### Phase 0: Research → `research.md`

Nenhum `NEEDS CLARIFICATION` foi identificado no spec. O research consolida as decisões técnicas sobre thresholds, heurísticas e SQL patterns usados nas queries.

**Ver**: [research.md](research.md)

---

### Phase 1: Design → `data-model.md`, `quickstart.md`

Não há interface pública a documentar em `contracts/` (artefato puramente interno de análise).

**Ver**: [data-model.md](data-model.md) | [quickstart.md](quickstart.md)

---

### Phase 2: Implementation → `tasks.md` (via `/speckit-tasks`)

O documento `docs/data-audit.md` será construído seção por seção conforme as tasks geradas.

**Estrutura esperada do deliverable**:

```text
docs/data-audit.md
├── 1. Visão Geral da Qualidade dos Dados
├── 2. Análise Temporal (Horários Suspeitos, Lacunas, Timestamps Inválidos)
├── 3. Análise de Velocidade (Negativa, Zero, Alta, Aceleração)
├── 4. Análise de Coordenadas GPS (NULL, Zeradas, Fora do Bbox, Saltos, Impossível)
├── 5. Análise de Linhas (Mudanças Frequentes, Incompatível, Multi-linha, Suspeitas)
├── 6. Análise de Veículos Indo para Garagem (Noturno, Estacionário, Padrão Abrupto)
├── 7. Análise de Duplicidades (Exatas, Muito Semelhantes)
├── 8. Análise de Cobertura (Veículos/Linhas/Dias/Horários com Poucos Registros)
├── 9. Análise Estatística de Outliers (Percentis, IQR, Z-Score)
├── 10. Comparação Treino × Teste (Temporal, Linhas, Veículos, Velocidades, Geo)
└── 11. Ranking de Problemas (Top Veículos, Linhas, Horários, Dias, Regiões)
```

**Formato por problema** (10 componentes obrigatórios):
1. Nome do Problema
2. Descrição
3. Impacto no Modelo
4. Query para Inspeção
5. Query para Contagem
6. Query para Percentual
7. Query para Treino
8. Query para Teste
9. Como Interpretar os Resultados
10. Possíveis Estratégias de Limpeza

---

## Complexity Tracking

Nenhuma violação da constituição identificada. Nenhuma complexidade justificativa necessária.
