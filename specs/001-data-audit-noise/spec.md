# Feature Specification: Auditoria e Análise de Ruído dos Dados GPS

**Feature Branch**: `001-data-audit-noise`

**Created**: 2026-06-06

**Status**: Draft

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Diagnóstico Geral da Qualidade dos Dados (Priority: P1)

Um cientista de dados ou pesquisador acessa o banco e quer obter, em uma única execução de queries, um panorama completo do estado dos dados: quantidade total de registros, veículos, linhas, período coberto e distribuição temporal. Este é o ponto de entrada obrigatório antes de qualquer limpeza.

**Why this priority**: Sem o panorama geral, as análises específicas de ruído não têm contexto. É a base para todas as demais investigações.

**Independent Test**: Pode ser testado executando individualmente as queries da Seção 1 contra o banco e confirmando que retornam contagens e intervalos de datas coerentes com o dataset conhecido.

**Acceptance Scenarios**:

1. **Given** o banco populado com dados de GPS, **When** o analista executa as queries de visão geral, **Then** obtém: total de registros, contagem distinta de veículos (ordem), contagem distinta de linhas, data mínima e máxima de `datahora`, distribuição de registros por hora do dia e distribuição por conjunto (treino/teste).
2. **Given** o banco com dados de treino e teste misturados, **When** o analista executa a query de distribuição por conjunto, **Then** consegue distinguir o volume de cada tipo (`training` vs `full`) e identificar proporções desequilibradas.

---

### User Story 2 — Identificação de Registros Ruidosos por Categoria (Priority: P1)

Um analista de qualidade de dados quer investigar cada categoria específica de ruído (temporal, velocidade, GPS, linhas, duplicatas) usando queries prontas, sem precisar escrever SQL do zero. Quer poder executar cada bloco isoladamente no pgAdmin.

**Why this priority**: A existência de dados ruidosos impacta diretamente a qualidade do modelo preditivo. Saber exatamente quais registros são problemáticos é necessário antes de qualquer decisão de limpeza.

**Independent Test**: Cada seção de queries (2 a 8) pode ser testada isoladamente: executa-se a query de inspeção e verifica-se que os registros retornados de fato violam a regra descrita.

**Acceptance Scenarios**:

1. **Given** registros com velocidade negativa no banco, **When** o analista executa a query de velocidade negativa, **Then** os registros com `velocidade < 0` são retornados com `ordem`, `linha`, `datahora`, `velocidade` e localização.
2. **Given** registros com saltos geográficos > 5 km em menos de 1 minuto, **When** a query de saltos geográficos é executada, **Then** os pares de registros consecutivos com distância implausível são listados com a distância calculada e o intervalo de tempo.
3. **Given** o banco com dados de ônibus em horário de madrugada (00:00–05:59), **When** a query de horários suspeitos é executada, **Then** os registros fora do intervalo operacional (08:00–23:00) são identificados e quantificados.

---

### User Story 3 — Comparação entre Treino e Teste (Priority: P2)

Um cientista de dados quer verificar se os dados de treinamento e os dados de teste têm distribuições compatíveis. Diferenças significativas podem indicar data leakage, viés de seleção ou problemas que comprometam a generalização do modelo.

**Why this priority**: Modelos treinados em distribuições diferentes das de teste falham silenciosamente. Esta análise é necessária antes de submeter qualquer previsão.

**Independent Test**: Executar as queries de comparação treino × teste e verificar que produzem uma tabela lado a lado com métricas para ambos os conjuntos.

**Acceptance Scenarios**:

1. **Given** dados de treino e teste no banco, **When** o analista executa a comparação de distribuição temporal, **Then** obtém, para cada hora do dia, a contagem de registros em treino e em teste, permitindo visualizar desvios.
2. **Given** linhas presentes apenas no treino ou apenas no teste, **When** a query de distribuição de linhas é executada, **Then** as linhas exclusivas de cada conjunto são identificadas e quantificadas.

---

### User Story 4 — Ranking de Problemas e Priorização de Limpeza (Priority: P2)

Um pesquisador quer saber quais veículos, linhas, horários e regiões geográficas concentram mais problemas, para priorizar esforços de limpeza ou exclusão de dados.

**Why this priority**: Com 55M de registros, a limpeza exaustiva é inviável. Um ranking direcionado maximiza o impacto da limpeza no menor tempo.

**Independent Test**: Executar as queries de ranking (Seção 11) e verificar que retornam os top 10 veículos/linhas mais problemáticos com a contagem de ocorrências de problemas.

**Acceptance Scenarios**:

1. **Given** múltiplos tipos de ruído identificados nas seções anteriores, **When** o analista executa o ranking de veículos mais problemáticos, **Then** obtém uma lista ordenada dos 10 veículos com maior número total de registros problemáticos (qualquer tipo de ruído).
2. **Given** erros de GPS concentrados em certas regiões (ex: túneis, viadutos), **When** a query de regiões com mais erros é executada, **Then** as células de grade geográfica com maior densidade de erros são listadas.

---

### Edge Cases

- O que acontece quando `datahora` é NULL para registros de treino? A query deve tratar NULLs explicitamente sem retornar erro.
- O que acontece quando um veículo tem apenas 1 registro? Queries de salto temporal e geográfico (que dependem de registros consecutivos) devem retornar 0 resultados para esse veículo, sem erro.
- O que acontece quando todos os registros de uma linha estão dentro do bounding box mas o trajeto real passa por fora? A query de coordenadas fora da região deve usar os limites geográficos do Rio de Janeiro como critério objetivo.
- Dados de ônibus passando por túneis: coordenadas podem "saltar" para pontos inválidos ou repetir a última posição antes do túnel. As queries devem identificar esses padrões por distância implausível em curto intervalo ou por coordenadas conhecidas de túneis do Rio.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O documento DEVE cobrir exatamente 11 seções temáticas: (1) Visão Geral, (2) Análise Temporal, (3) Análise de Velocidade, (4) Análise de Coordenadas GPS, (5) Análise de Linhas, (6) Análise de Retorno à Garagem, (7) Análise de Duplicidades, (8) Análise de Cobertura, (9) Análise Estatística de Outliers, (10) Comparação Treino × Teste, (11) Ranking de Problemas.
- **FR-002**: Cada problema identificado DEVE ser documentado com: nome do problema, descrição, impacto no modelo, query de inspeção, query de contagem, query de percentual, versão para treino, versão para teste, interpretação dos resultados e estratégias de limpeza.
- **FR-003**: Todas as queries DEVEM ser compatíveis com PostgreSQL 16 + PostGIS 3.4 e executáveis diretamente no pgAdmin sem modificações de ambiente.
- **FR-004**: Registros fora do intervalo operacional 08:00–23:00 (horário de Brasília, `America/Sao_Paulo`) DEVEM ser identificados como suspeitos, uma vez que as previsões serão avaliadas apenas nesse intervalo.
- **FR-005**: A detecção de passagem por túneis DEVE ser implementada via regra de distância: se a distância entre dois registros consecutivos do mesmo veículo exceder 300 m em menos de 30 segundos sem que a velocidade registrada justifique, o registro é candidato a erro de GPS por túnel.
- **FR-006**: Coordenadas fora do bounding box do Rio de Janeiro (lat: −23.50 a −20.50, lon: −45.00 a −40.50) DEVEM ser sinalizadas como fora da região operacional.
- **FR-007**: Velocidades superiores a 80 km/h DEVEM ser sinalizadas como suspeitas; superiores a 120 km/h como provavelmente inválidas para operação urbana de ônibus.
- **FR-008**: A distinção entre dados de treino e teste DEVE ser feita via coluna `tipo_arquivo` (`training` = treino; `full` = teste/avaliação) ou via `arquivo_origem` quando `tipo_arquivo` não estiver disponível.
- **FR-009**: Queries de análise de outliers DEVEM usar funções nativas do PostgreSQL: `percentile_cont`, `stddev`, janelas com `LAG`/`LEAD`, e `ST_Distance` via PostGIS.
- **FR-010**: O documento de saída DEVE ser gerado em formato Markdown com blocos de código SQL destacados e seções navegáveis via âncoras.

### Key Entities

- **Registro GPS** (`gps.bus_tracking`): Unidade básica de análise — um ping de localização de um ônibus. Atributos relevantes: `ordem` (ID do veículo), `linha`, `latitude`, `longitude`, `geom`, `datahora`, `velocidade`, `tipo_arquivo`, `inserted_at`.
- **Veículo** (`ordem`): Identificador único do ônibus. Um veículo pode operar múltiplas linhas em dias distintos.
- **Linha**: Código da rota do ônibus (ex: `474`, `SN474`). Uma linha tem um trajeto esperado; desvios são suspeitos.
- **Conjunto de dados** (`tipo_arquivo`): Classificação `training` (treino) ou `full` (teste/avaliação). A comparação entre conjuntos é crítica para detectar data leakage.
- **Problema de qualidade**: Categorização de um ou mais registros como ruidosos segundo critérios definidos (velocidade, coordenada, temporal, duplicata etc.).

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: O documento cobre 100% das 11 seções especificadas, com pelo menos 2 queries funcionais (inspeção + contagem) por problema identificado.
- **SC-002**: Cada query retorna resultados em menos de 60 segundos sobre o dataset completo (55M registros) quando executada com os índices disponíveis.
- **SC-003**: As queries de percentual permitem ao analista determinar, para cada tipo de ruído, qual proporção do dataset total é afetada — sem necessidade de cálculo manual.
- **SC-004**: As queries de comparação treino × teste identificam discrepâncias de distribuição maiores que 10% em qualquer métrica (volume por hora, linhas, velocidade média) quando presentes.
- **SC-005**: Após a execução do conjunto completo de queries, o analista é capaz de identificar os 3 tipos de ruído com maior impacto (por volume de registros afetados) sem consultar fontes externas.
- **SC-006**: O documento permite a um novo membro da equipe entender e executar qualquer query individualmente, sem conhecimento prévio do schema do banco.

---

## Assumptions

- O schema do banco é `gps`, a tabela principal é `gps.bus_tracking`, e a tabela de controle é `gps.pipeline_processed_files`, conforme o schema atual do projeto.
- A distinção treino/teste é feita pela coluna `tipo_arquivo`: `'training'` = treino, `'full'` = teste. Arquivos de tipo `sem_resposta` são tratados como conjunto de teste sem rótulos de posição futura.
- O intervalo operacional avaliado é 08:00–23:00 no fuso `America/Sao_Paulo` (UTC−3). Registros fora desse intervalo são sinalizados mas não necessariamente descartados — a decisão de exclusão fica com o analista.
- Os túneis do Rio de Janeiro não têm coordenadas cadastradas no banco; a detecção é feita por heurística de distância/tempo (salto > 300 m em < 30 s sem velocidade compatível).
- O bounding box operacional do Rio de Janeiro é: lat [−23.50, −20.50], lon [−45.00, −40.50], conforme configuração em `src/config.py`.
- Velocidade máxima realista para ônibus urbano: 80 km/h em condições normais; acima de 120 km/h é considerado inválido.
- As queries devem usar a coluna `datahora` (timestamp do GPS) como referência temporal principal. `datahoraservidor` e `datahoraenvio` são auxiliares.
- O documento gerado é um artefato de análise exploratória, não um sistema automatizado. As queries são para execução manual pelo analista no pgAdmin ou via psql.
- Partições existentes cobrem Apr–Jun 2024. Queries que cruzam partições devem ser testadas sem filtro de partição para garantir que o planner do PostgreSQL selecione as partições corretas.
