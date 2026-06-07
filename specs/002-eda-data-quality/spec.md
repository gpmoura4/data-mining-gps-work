# Feature Specification: Análise Exploratória e Auditoria de Qualidade dos Dados GPS

**Feature Branch**: `002-eda-data-quality`

**Created**: 2026-06-06

**Status**: Draft

**Input**: User description: Análise Exploratória e Auditoria de Qualidade dos Dados GPS

---

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Auditoria de Ruído por Conjunto (Priority: P1)

O cientista de dados precisa inspecionar a qualidade dos dados de GPS para um conjunto específico (`train` ou `test`) antes de treinar ou avaliar o modelo. Ele define `DATASET_TYPE=train` (ou `=test`) e executa o notebook/script, que gera um relatório completo sobre os problemas encontrados naquele subconjunto.

**Why this priority**: É o ponto de entrada essencial. Sem segmentar train/test, qualquer análise confunde os dois universos e pode levar a conclusões erradas sobre o que o modelo "vê" versus o que será avaliado.

**Independent Test**: Executar o notebook com `DATASET_TYPE=train`; o relatório deve mostrar apenas registros onde `tipo_arquivo = 'training'` e quantificar cada categoria de ruído.

**Acceptance Scenarios**:

1. **Given** `DATASET_TYPE=train`, **When** o notebook é executado, **Then** todas as queries filtram por `tipo_arquivo = 'training'` e o relatório indica o conjunto analisado no cabeçalho.
2. **Given** `DATASET_TYPE=test`, **When** o notebook é executado, **Then** todas as queries filtram por `tipo_arquivo IN ('full', 'sem_resposta')` e o relatório indica `DATASET_TYPE=test`.
3. **Given** um valor inválido em `DATASET_TYPE`, **When** o notebook é executado, **Then** uma mensagem de erro clara é exibida e a execução é interrompida antes de qualquer query.

---

### User Story 2 — Identificação e Quantificação de Ruídos (Priority: P1)

O cientista de dados precisa saber quais tipos de ruído existem, em que volume, e ver exemplos concretos de registros afetados — tudo referenciado ao `datahoraservidor` (campo de tempo confiável), não ao `datahora` (que pode ter desvios de DST e atrasos).

**Why this priority**: Sem quantificação por categoria, é impossível priorizar a limpeza. A premissa de usar `datahoraservidor` é crítica porque `datahora` pode estar errado sistematicamente.

**Independent Test**: Para cada uma das 12 categorias de ruído obrigatórias, o relatório exibe: contagem, percentual e pelo menos 3 exemplos de registros.

**Acceptance Scenarios**:

1. **Given** dados no banco, **When** a seção de coordenadas inválidas é executada, **Then** o relatório mostra contagem de registros com `latitude = 0`, com `latitude IS NULL`, e com coordenadas fora do bbox do RJ.
2. **Given** dados no banco, **When** a seção de desvio temporal é executada, **Then** o relatório calcula `|datahora - datahoraservidor|` e classifica registros por magnitude do desvio (< 1 min, 1–5 min, > 5 min, > 1 h).
3. **Given** dados no banco, **When** a seção de velocidade é executada, **Then** o relatório segrega velocidades em faixas (0, 1–80, 81–120, > 120 km/h) usando `datahoraservidor` para calcular velocidade implícita.

---

### User Story 3 — Detecção de Outliers via Grid Espacial (Priority: P2)

O cientista de dados precisa identificar posições que desviam do padrão operacional de cada veículo, usando uma estratégia baseada em grid geográfico: primeiro perfila o comportamento normal de cada veículo, depois detecta desvios significativos.

**Why this priority**: Outliers espaciais que não são detectáveis por bbox simples (veículo dentro do RJ mas fora da sua rota habitual) exigem uma abordagem por perfil de veículo.

**Independent Test**: Para um veículo com rota conhecida (ex: Linha 474), o relatório identifica corretamente células do grid que aparecem raramente (< 5% das ocorrências do veículo) como candidatas a outlier.

**Acceptance Scenarios**:

1. **Given** dados de um veículo, **When** o grid espacial é aplicado com resolução 0.01°, **Then** cada célula é classificada como "frequente" (> 5% das posições do veículo) ou "rara" (≤ 5%).
2. **Given** o perfil de rotas do veículo, **When** eventos excepcionais são isolados (fins de semana, feriados), **Then** esses eventos são analisados separadamente sem contaminar o perfil normal.

---

### User Story 4 — Visualizações e Relatório Executivo (Priority: P2)

O cientista de dados precisa de evidências visuais dos problemas encontrados: gráficos de distribuição, mapas de posições, heatmaps de incidência de erros, e rankings de veículos/linhas mais problemáticos — tudo integrado em um relatório Markdown autocontido.

**Why this priority**: Evidências visuais são essenciais para comunicar a severidade dos problemas para outros membros do time e para fundamentar decisões de limpeza.

**Independent Test**: O relatório gerado contém pelo menos 8 visualizações (distribuição horária, por linha, por veículo, de velocidades, mapa de posições, heatmap, ranking de veículos, ranking de linhas) e um resumo executivo textual.

**Acceptance Scenarios**:

1. **Given** execução completa do notebook, **When** o relatório é aberto, **Then** ele começa com um resumo executivo listando os 3 principais problemas encontrados por volume.
2. **Given** execução completa do notebook, **When** a seção de rankings é exibida, **Then** há tabelas com Top 10 veículos e Top 10 linhas mais problemáticos, ordenados por score composto de ruído.
3. **Given** execução completa do notebook, **When** a seção de mapa é exibida, **Then** há pelo menos um mapa com posições dos registros (normal vs. anômalo) e um heatmap de densidade de erros por região.

---

### Edge Cases

- O que acontece quando `DATASET_TYPE=train` mas não há registros com `tipo_arquivo = 'training'` no banco? → Relatório informa "0 registros encontrados para o conjunto selecionado" e interrompe a análise.
- O que acontece quando um veículo tem apenas 1 registro? → Análises consecutivas (gaps, velocidade implícita, mudança de linha) são puladas para esse veículo com nota no relatório.
- O que acontece quando `datahoraservidor` é NULL para um registro? → O registro é excluído das análises temporais e de velocidade implícita; a seção de cobertura contabiliza esses casos separadamente.
- Fins de semana e feriados distorcem o perfil de rotas normais? → O perfil de veículo é calculado separadamente para dias úteis vs. fins de semana.

---

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema DEVE aceitar um parâmetro `DATASET_TYPE` com valores `train` ou `test`. Quando `train`, filtrar `tipo_arquivo = 'training'`; quando `test`, filtrar `tipo_arquivo IN ('full', 'sem_resposta')`. Valores inválidos DEVEM gerar erro explícito.

- **FR-002**: Toda análise temporal DEVE usar `datahoraservidor` como fonte primária de tempo. O campo `datahora` DEVE ser usado apenas para análise de desvio (comparação `datahora` vs. `datahoraservidor`), nunca como referência de ordenação ou filtro de janela operacional.

- **FR-003**: O sistema DEVE detectar e quantificar coordenadas inválidas: (a) `latitude IS NULL` ou `longitude IS NULL`; (b) `latitude = 0` (GPS sem sinal); (c) coordenadas fora do bounding box do RJ: lat `[-23.50, -20.50]`, lon `[-45.00, -40.50]`.

- **FR-004**: O sistema DEVE calcular e classificar o desvio temporal `|datahora - datahoraservidor|` por faixa: `< 1 min` (normal), `1–5 min` (atraso leve), `5–60 min` (atraso significativo), `> 60 min` (desvio grave ou erro de DST).

- **FR-005**: O sistema DEVE identificar veículos que operam fora da região do RJ, definida pelo bounding box de `src/config.py`. Registros dentro do bbox mas fora das rotas conhecidas DEVEM ser detectados via grid espacial (FR-009).

- **FR-006**: O sistema DEVE detectar mudanças suspeitas de linha por veículo: mais de 3 linhas distintas em uma janela de 2 horas usando `datahoraservidor`. Cada evento de mudança DEVE ser listado com timestamp e linhas envolvidas.

- **FR-007**: O sistema DEVE analisar velocidades em três níveis: (a) velocidade registrada no campo `velocidade` (km/h); (b) velocidade implícita calculada como `ST_Distance(geom_atual, geom_anterior) / intervalo_segundos * 3.6` usando `datahoraservidor`; (c) discrepâncias entre velocidade registrada e implícita > 30 km/h.

- **FR-008**: O sistema DEVE detectar saltos geográficos: distância > 5.000 m entre registros consecutivos do mesmo veículo com intervalo < 60 s (calculado por `datahoraservidor`). Adicionalmente, DEVE identificar a heurística de túnel: distância 300–3.000 m em < 30 s com `velocidade < 60` km/h.

- **FR-009**: O sistema DEVE aplicar grid espacial com resolução 0,01° (aproximadamente 1 km) para perfil de rotas por veículo. Para cada veículo, classificar células do grid em "frequentes" (> 5% das posições) e "raras" (≤ 5%). Registros em células raras são candidatos a outlier de rota.

- **FR-010**: O sistema DEVE separar eventos excepcionais (fins de semana, baseado em `datahoraservidor`) do perfil de dias úteis, para não contaminar a detecção de outliers de rota.

- **FR-011**: O sistema DEVE gerar as seguintes visualizações obrigatórias: (a) distribuição de registros por hora do dia; (b) distribuição por linha (Top 20); (c) distribuição por veículo (Top 20); (d) histograma de velocidades; (e) mapa de posições colorido por tipo (normal/anômalo); (f) heatmap de densidade de erros por região; (g) ranking dos 10 veículos mais problemáticos; (h) ranking das 10 linhas mais problemáticas.

- **FR-012**: O sistema DEVE gerar um relatório em Markdown com: (a) resumo executivo (top 3 problemas por volume); (b) seção por categoria de ruído com contagem, percentual e exemplos; (c) visualizações embutidas ou referenciadas; (d) seção de critérios de limpeza recomendados; (e) seção de recomendações para treinamento e avaliação.

- **FR-013**: O sistema DEVE detectar veículos possivelmente não representando ônibus de linha: veículos com menos de 50 registros no período total OU com padrão de movimento inconsistente (posições em múltiplas regiões sem rota conectando-as).

- **FR-014**: O sistema DEVE identificar serviços noturnos/parciais: veículos com mais de 30% dos registros fora da janela operacional `08:00–22:59 (America/Sao_Paulo)` baseado em `datahoraservidor`.

### Key Entities

- **Registro GPS**: Um ponto GPS de um ônibus (`ordem`, `linha`, `geom`, `velocidade`, `datahora`, `datahoraservidor`, `tipo_arquivo`). A análise opera sobre a tabela `gps.bus_tracking`.
- **Veículo (ordem)**: Agrupamento de registros pelo ID do veículo. Perfil de rota é construído por veículo.
- **Célula de Grid**: Uma célula de 0,01° × 0,01° no espaço geográfico do RJ. Unidade de análise para detecção de outliers de rota.
- **Categoria de Ruído**: Uma das 12 classes de problema detectáveis (coord. inválida, desvio temporal, fora bbox, mudança de linha, velocidade alta, velocidade inconsistente, salto geográfico, túnel, outlier de rota, veículo suspeito, serviço noturno, duplicata).
- **Evento de Ruído**: Uma instância concreta de um registro classificado em uma ou mais categorias de ruído.

---

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Todas as 12 categorias de ruído são quantificadas com contagem absoluta e percentual sobre o total do conjunto selecionado (`DATASET_TYPE`).
- **SC-002**: O relatório contém pelo menos 8 visualizações distintas (conforme FR-011), cada uma com título e legenda descritiva.
- **SC-003**: Rankings de Top 10 veículos e Top 10 linhas mais problemáticos são gerados com score composto (soma ponderada de categorias de ruído).
- **SC-004**: O relatório é autocontido e legível sem execução de código adicional — conclusões e recomendações são compreensíveis por um leitor sem acesso ao banco de dados.
- **SC-005**: O notebook executa do início ao fim em menos de 10 minutos sobre o dataset completo (55M registros) quando os índices GIST e B-Tree estão ativos.
- **SC-006**: O relatório gerado para `DATASET_TYPE=train` e `DATASET_TYPE=test` são independentes e não se sobrepõem (nenhum registro de treino aparece no relatório de teste e vice-versa).

---

## Assumptions

- `datahoraservidor` é não-NULL para a grande maioria dos registros (> 95%); casos NULL são excluídos das análises temporais e contabilizados separadamente na seção de cobertura.
- O notebook/script será executado no mesmo ambiente Docker Compose que o banco de dados, com acesso à conexão PostgreSQL configurada em `src/config.py`.
- Visualizações são geradas como imagens estáticas (PNG) referenciadas no relatório Markdown; renderização interativa (HTML/folium) é desejável mas opcional.
- O bounding box operacional do RJ segue os limites definidos em `src/config.py` (`RioBoundingBox`): lat `[-23.50, -20.50]`, lon `[-45.00, -40.50]`.
- Feriados nacionais e municipais do Rio de Janeiro não são distinguidos de fins de semana para os fins desta análise — ambos são tratados como "dias não-úteis".
- A resolução do grid espacial de 0,01° (≈ 1 km) é adequada para detectar desvios de rota de ônibus urbano; ajuste fino da resolução está fora do escopo desta versão.
- O deliverable principal é um Jupyter Notebook (`notebooks/eda_data_quality.ipynb`) que gera o relatório Markdown em `docs/eda-report-{DATASET_TYPE}.md`.
- Não há criação de novas tabelas ou alterações de schema — toda análise é somente-leitura sobre o schema existente.
- A especificação de spec 001 (`specs/001-data-audit-noise/spec.md`) e seu documento de auditoria (`docs/data-audit.md`) servem como referência para os thresholds numéricos usados nesta análise.
