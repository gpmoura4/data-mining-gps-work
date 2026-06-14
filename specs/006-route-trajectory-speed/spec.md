# Feature Specification: Reconstrução de Trajetos, Pontos Finais, Sentido e Modelo de Velocidade

**Feature Branch**: `006-route-trajectory-speed`

**Created**: 2026-06-14

**Status**: Draft

**Input**: User description: "gere uma spec para os pontos 5.3, 5.4, 5.5, 5.6 e completar o 5.2"

## Contexto

A fase anterior (specs 001–005) auditou, limpou e materializou os dados GPS: a view `gps.gps_clean`
(123,6M registros sobre o corpus `treino`) já entrega trajetórias sem pontos de garagem, saltos,
velocidades impossíveis e ruídos. Esta feature usa esses dados limpos para **reconstruir o conhecimento
de rede** que as heurísticas de previsão (feature seguinte) vão consumir: o percurso de cada linha, seus
pontos finais, o sentido de cada veículo e um modelo de velocidade por segmento da via — além de
visualizar as rotas em mapa. Cobre as etapas **5.3, 5.4, 5.5, 5.6** e completa a **5.2** da descrição do
trabalho.

Princípio geográfico transversal: distâncias e comprimentos **NÃO** podem tratar latitude/longitude como
coordenadas cartesianas; devem usar a Terra como esfera ou, preferencialmente, o esferoide WGS84.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trajeto aproximado de ida e volta por linha (Priority: P1)

Como analista da rede, quero o percurso aproximado (ida e volta) de cada linha de ônibus, derivado do
histórico limpo, para ter uma representação geográfica do trajeto livre de pontos de garagem, desvios e
erros — base para todas as etapas seguintes (5.4, 5.5, 5.6) e para a visualização (5.2).

**Why this priority**: É a fundação. Sem o traçado da linha não há como definir pontos finais, sentido,
nem distância-ao-longo-do-trajeto para o modelo de velocidade.

**Independent Test**: Para uma linha conhecida, o trajeto reconstruído pode ser sobreposto às posições
brutas e inspecionado: a polilinha segue o corredor viário real e não inclui pontos de garagem/desvio.

**Acceptance Scenarios**:

1. **Given** o corpus limpo de uma linha, **When** o trajeto é reconstruído, **Then** o resultado é uma
   sequência ordenada de posições representando o percurso aproximado, com os sentidos ida e volta
   distinguíveis.
2. **Given** pontos remanescentes de garagem/desvio/erro, **When** o trajeto é reconstruído, **Then**
   esses pontos não aparecem na geometria final da rota.
3. **Given** uma linha com poucos dados, **When** não há histórico suficiente para um traçado confiável,
   **Then** a linha é sinalizada como "trajeto não reconstruível" em vez de produzir uma rota espúria.

---

### User Story 2 - Pontos finais (terminais) por linha (Priority: P1)

Como analista, quero identificar os pontos finais de cada linha — os locais onde o ônibus normalmente
permanece parado entre 10 e 30 minutos — para ancorar o trajeto e permitir a detecção de mudança de
sentido.

**Why this priority**: Os terminais são as âncoras do percurso e a condição de virada de sentido (US3);
têm alto valor independente (já permitem marcar início/fim de viagem).

**Independent Test**: Para uma linha, os terminais detectados coincidem com as extremidades do trajeto
(US1) e correspondem a aglomerados de paradas longas (10–30 min) no histórico.

**Acceptance Scenarios**:

1. **Given** o histórico limpo de uma linha, **When** os pontos finais são determinados, **Then**
   retornam-se as regiões onde ocorrem paradas com duração tipicamente entre 10 e 30 minutos.
2. **Given** uma parada estacionária > 30 min fora da janela operacional, **When** os terminais são
   determinados, **Then** essa parada é tratada como garagem (não terminal) e excluída.
3. **Given** uma linha radial com dois extremos, **When** os terminais são determinados, **Then**
   identificam-se (tipicamente) dois pontos finais distintos.

---

### User Story 3 - Sentido atual de cada veículo (Priority: P2)

Como analista, quero uma lista com o sentido atual (ida/volta) de cada carro, atualizada quando o veículo
chega a um ponto final, para rotular cada posição com o sentido em que o ônibus se desloca.

**Why this priority**: Habilita análises e previsões direcionais (a velocidade e a posição dependem do
sentido). Depende de US1 (rota) e US2 (terminais).

**Independent Test**: Para um veículo ao longo de um dia, a sequência de sentidos alterna a cada chegada a
um terminal, e cada posição fica rotulada com um sentido coerente com o deslocamento observado.

**Acceptance Scenarios**:

1. **Given** o trajeto e os terminais de uma linha, **When** percorre-se a série temporal de um veículo,
   **Then** mantém-se um sentido atual por veículo, alternado ao chegar a um ponto final.
2. **Given** um veículo que chega a um terminal, **When** ele permanece e parte novamente, **Then** o
   sentido é invertido a partir da partida.
3. **Given** uma posição qualquer de um veículo, **When** o sentido é consultado, **Then** retorna-se o
   sentido vigente naquele instante (ida ou volta).

---

### User Story 4 - Modelo de velocidade por segmento da via (Priority: P2)

Como analista, quero um modelo de velocidade das vias compartilhadas baseado na **distância ao longo do
trajeto** (por exemplo, segmentos de 1 km, 1500 m), para estimar quanto tempo o ônibus leva em cada
trecho — insumo direto das heurísticas de chegada e de posição.

**Why this priority**: É o entregável quantitativo da fase; consome US1 (distância ao longo da rota) e
idealmente US3 (sentido). Independente o suficiente para ser avaliado isoladamente.

**Independent Test**: Para uma linha, consultar a velocidade média de um segmento (ex.: km 3–4, sentido
ida) retorna um valor plausível (faixa urbana), e a soma dos tempos por segmento aproxima o tempo real de
viagem observado.

**Acceptance Scenarios**:

1. **Given** o trajeto de uma linha com distância acumulada, **When** o modelo é construído, **Then**
   produz-se a velocidade média por segmento de comprimento configurável (padrão 1 km), por sentido.
2. **Given** coordenadas geográficas, **When** distâncias e comprimentos de segmento são calculados,
   **Then** usa-se distância esférica/WGS84 (nunca diferença cartesiana de lat/lon).
3. **Given** um segmento sem amostras suficientes, **When** o modelo é construído, **Then** o segmento é
   marcado como sem cobertura em vez de receber uma velocidade não confiável.

---

### User Story 5 - Visualização das rotas em mapa (Priority: P3)

Como analista, quero ver em mapa os trajetos aproximados das linhas (ida e volta), os pontos finais e a
evidência de limpeza, para justificar visualmente a identificação dos percursos e a remoção de ruído.

**Why this priority**: Completa a etapa 5.2; comunica e valida o resultado, mas depende das geometrias
produzidas por US1/US2.

**Independent Test**: Abrir o mapa de uma linha mostra a polilinha do trajeto (ida/volta), os pontos
finais marcados e, sobreposto, o contraste entre dados brutos e limpos.

**Acceptance Scenarios**:

1. **Given** o trajeto reconstruído de uma linha, **When** o mapa é gerado, **Then** exibe-se a rota como
   polilinha (com ida e volta distinguíveis) sobre o mapa do Rio.
2. **Given** os pontos finais de uma linha, **When** o mapa é gerado, **Then** os terminais aparecem
   marcados sobre a rota.
3. **Given** o antes/depois da limpeza, **When** o mapa é gerado, **Then** há uma visualização que
   justifica a limpeza (ex.: pontos descartados vs. trajeto resultante).

---

### Edge Cases

- Linha circular (sem dois extremos claros): a detecção de terminais pode retornar um único ponto de
  retorno; o sentido pode degenerar — deve ser sinalizado, não forçado.
- Veículo que muda de linha no dia (R-07): cada posição é atribuída à linha vigente; o estado de sentido
  é por (veículo, linha) e reinicia ao trocar de linha.
- Terminal não detectado por amostragem esparsa: a linha deve ser marcada como "terminais incertos".
- Segmentos com cobertura desigual entre ida e volta: cada sentido é modelado independentemente.
- Amostragem temporal esparsa do novo dataset (gaps de 30–120 s): a reconstrução não deve interpolar
  através de gaps grandes a ponto de criar atalhos geográficos falsos.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: O sistema MUST reconstruir, a partir do corpus limpo (`gps.gps_clean`), o percurso
  aproximado de cada linha como uma sequência ordenada de posições, distinguindo ida e volta. *(5.3)*
- **FR-002**: A reconstrução MUST excluir pontos associados a garagem, desvios e erros (regras já
  definidas no catálogo), de modo que a geometria final represente o corredor real da linha. *(5.3)*
- **FR-003**: O sistema MUST determinar os pontos finais de cada linha como os locais de parada com
  duração tipicamente entre 10 e 30 minutos. *(5.4)*
- **FR-004**: O sistema MUST distinguir ponto final (parada 10–30 min) de garagem (parada > 30 min,
  majoritariamente fora da janela operacional), não confundindo os dois. *(5.4)*
- **FR-005**: O sistema MUST manter, por veículo, o sentido atual (ida/volta) e MUST alterná-lo quando o
  veículo chega a um ponto final. *(5.5)*
- **FR-006**: O sistema MUST permitir rotular cada posição de um veículo com o sentido vigente naquele
  instante. *(5.5)*
- **FR-007**: O sistema MUST produzir um modelo de velocidade das vias por **segmento ao longo do
  trajeto**, com comprimento de segmento configurável (padrão 1 km), separado por sentido. *(5.6)*
- **FR-008**: Todo cálculo de distância/comprimento MUST usar distância esférica ou esferoide WGS84;
  tratar latitude/longitude como coordenadas cartesianas é proibido. *(5.6, constituição)*
- **FR-009**: O sistema MUST gerar visualizações em mapa que exibam, por linha, o trajeto aproximado
  (ida e volta) e os pontos finais. *(5.2)*
- **FR-010**: O sistema MUST gerar visualização que justifique a limpeza (contraste entre dados brutos e
  trajeto/limpeza), reforçando a identificação dos percursos. *(5.2)*
- **FR-011**: Cada artefato (trajeto, terminais, modelo de velocidade) MUST sinalizar explicitamente
  cobertura insuficiente (linha/segmento sem dados confiáveis) em vez de emitir resultado espúrio.
- **FR-012**: Os artefatos MUST ser reprodutíveis a partir do corpus limpo, sem reintroduzir os rótulos
  ou pontos já descartados nas fases anteriores.

### Key Entities *(include if feature involves data)*

- **Linha (route)**: identificador `linha`; agrega o histórico de posições limpas que a percorrem.
- **Trajeto/Percurso**: geometria aproximada por linha, com os dois sentidos (ida/volta) e a distância
  acumulada ao longo do percurso.
- **Ponto Final (terminal)**: localização aproximada de uma extremidade da linha, caracterizada por
  paradas de 10–30 min; tipicamente dois por linha.
- **Estado de Sentido do Veículo**: por (veículo, linha), o sentido vigente (ida/volta) e o instante da
  última virada (chegada a terminal).
- **Segmento de Via**: trecho do trajeto definido por faixa de distância acumulada (ex.: km 0–1), por
  sentido; portador da velocidade média modelada.
- **Modelo de Velocidade**: mapeamento (linha, sentido, segmento) → velocidade média + indicador de
  cobertura.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Para ao menos 80% das linhas com histórico suficiente, o trajeto reconstruído (ida e volta)
  é produzido e, em inspeção visual de uma amostra, segue o corredor viário sem incluir pontos de
  garagem/desvio. *(5.3)*
- **SC-002**: Para as linhas radiais da amostra, os pontos finais detectados coincidem com as extremidades
  do trajeto e correspondem a paradas de 10–30 min. *(5.4)*
- **SC-003**: Para um veículo de exemplo ao longo de um dia, a sequência de sentidos alterna corretamente
  a cada chegada a terminal, sem inversões espúrias no meio do percurso. *(5.5)*
- **SC-004**: O modelo de velocidade cobre os segmentos (padrão 1 km) das linhas da amostra, e a soma dos
  tempos por segmento aproxima o tempo real de viagem observado dentro de uma margem razoável. *(5.6)*
- **SC-005**: 100% dos cálculos de distância usam método esférico/WGS84 (verificável no código/consulta),
  sem aritmética cartesiana de lat/lon. *(5.6)*
- **SC-006**: O mapa de uma linha exibe trajeto (ida/volta) + pontos finais + evidência de limpeza, de
  forma legível. *(5.2)*
- **SC-007**: Linhas/segmentos sem dados suficientes são marcados como tal (cobertura insuficiente), sem
  emitir geometria ou velocidade não confiável.

## Assumptions

- **Corpus**: a entrada é o corpus limpo `gps.gps_clean` (treino); para desenvolvimento/iteração rápida
  pode-se usar a amostra limpa `gps.clean_sample`. Evita-se vazamento usando apenas dados rotulados de
  treino, coerente com as fases anteriores.
- **Limiares de terminal**: parada de 10–30 min define ponto final; > 30 min (majoritariamente fora da
  janela) é garagem (regra R-13 já existente). Valores configuráveis.
- **Comprimento de segmento**: padrão 1 km, parametrizável (ex.: 1500 m), conforme a descrição do
  trabalho.
- **Sentido**: modelado como binário ida/volta entre os dois terminais; linhas circulares são tratadas
  como caso especial sinalizado.
- **Aproximação**: "trajeto aproximado" — não se exige conformação a um mapa viário externo (sem
  map-matching a OSM); a rota é derivada do próprio histórico GPS.
- **Visualização**: mapas interativos no notebook (ferramenta já usada no projeto), por linha
  representativa e/ou seletor de linha; não é uma aplicação web.
- **Fora de escopo**: as heurísticas de previsão de chegada e de posição futura (próxima feature);
  qualquer mudança nas regras de limpeza já congeladas; map-matching a malha viária externa.
- **Dependência**: requer `gps.gps_clean` (e tabelas de apoio) já construídas na fase anterior; PostGIS
  para distância WGS84 (`ST_DistanceSphere`/`geography`).
