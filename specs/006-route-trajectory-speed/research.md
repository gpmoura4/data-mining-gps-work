# Phase 0 — Research & Method Decisions

Feature: 006-route-trajectory-speed. Resolve as escolhas de método para reconstruir trajetos, pontos
finais, sentido e modelo de velocidade sobre o corpus limpo. Todas as distâncias usam WGS84/esfera
(FR-008).

---

## D1 — Detecção de pontos finais (terminais) — US2 / 5.4

**Decision**: Detectar **sessões estacionárias** (pings consecutivos do mesmo veículo dentro de um raio
pequeno, ex. 150 m) e selecionar as de **duração entre 10 e 30 min dentro da janela operacional**.
Agregar os centróides dessas sessões **por linha** num grid grosseiro (~200 m) e tomar os 2 clusters
mais frequentes/extremos como os pontos finais da linha.

**Rationale**: Reaproveita exatamente a lógica de sessão estacionária já validada na regra R-13
(garagem), apenas trocando o alvo de duração (10–30 min, em janela) e excluindo o caso garagem (>30 min,
fora da janela). Distância via `ST_DistanceSphere`/`geography`. É robusto a amostragem esparsa porque
agrega sobre todo o histórico da linha.

**Alternatives considered**:
- Pegar apenas os extremos geográficos (min/max) do trajeto — rejeitado: sensível a outliers e não
  garante que o ponto é de fato uma parada.
- Clustering DBSCAN das paradas — viável, mas mais dependência/tuning; o grid + frequência é suficiente
  para "aproximado" e mais simples (constituição: simplicidade).

---

## D2 — Reconstrução do trajeto ida/volta por linha — US1 / 5.3

**Decision**: Com os dois terminais (D1), segmentar a série temporal de cada veículo em **viagens** entre
terminais; rotular cada viagem como **ida** (→ terminal B) ou **volta** (→ terminal A). Para cada
sentido, construir a **rota representativa** binando as posições por **fração do percurso** (0..1) e
tomando a **mediana** de lat/lon por bin → polilinha ordenada. Materializar como `LineString` (geom) com
comprimento WGS84 e distância acumulada.

**Rationale**: A mediana por fração de viagem é resistente a ruído residual e produz um traçado suave e
ordenado sem depender de map-matching externo. A ordenação "ao longo do percurso" sai naturalmente da
fração temporal de cada viagem (monotônica entre terminais). Atende "trajeto aproximado" do enunciado.

**Alternatives considered**:
- Principal curve / PCA-1D — mais sofisticado, mais código e instável em linhas com laços; rejeitado para
  o escopo.
- Encadeamento por vizinho mais próximo em grid — pode criar atalhos/saltos em cruzamentos; rejeitado.
- Map-matching a OSM — fora de escopo (assumption); exigiria malha viária externa.

---

## D3 — Distância ao longo do trajeto (projeção) — US4 / 5.6

**Decision**: Representar a rota de cada (linha, sentido) como `LineString` e projetar cada ping com
`ST_LineLocatePoint(route, point)` (fração 0..1), convertendo para metros via comprimento WGS84
(`ST_Length(route::geography)`). O segmento é `floor(dist_m / SEG_LEN)` (SEG_LEN padrão 1000 m).

**Rationale**: `ST_LineLocatePoint`/`ST_LineSubstring` são nativos do PostGIS e resolvem "distância ao
longo do trajeto" corretamente. Combinado com `geography` para metros reais, satisfaz FR-008/SC-005.

**Alternatives considered**:
- Distância euclidiana em lat/lon — proibido (cartesiano), viola FR-008.
- Acumular distância ping-a-ping por veículo — funciona para velocidade implícita, mas não dá um eixo
  comum entre veículos; a projeção na rota dá o eixo compartilhado necessário ao "modelo de vias
  compartilhadas".

---

## D4 — Modelo de velocidade por segmento — US4 / 5.6

**Decision**: Para cada (linha, sentido, segmento de 1 km), calcular a velocidade média a partir da
**velocidade implícita** entre pings consecutivos (distância WGS84 / Δt), agregada por segmento; reportar
também contagem de amostras (cobertura). Onde a amostra for insuficiente (< N pares), marcar o segmento
como **sem cobertura** (FR-011). Comprimento de segmento parametrizável (1 km / 1500 m).

**Rationale**: A velocidade implícita já é computada e validada nas specs anteriores (mesma técnica do
R-09/R-10), agora agregada por trecho da via. Usar a mediana/média robusta evita contaminação por
resíduo. Separar por sentido captura assimetrias de via.

**Alternatives considered**:
- Usar a coluna `velocidade` (reportada) — disponível como variante, mas tem ruído conhecido (R-08/R-10);
  a implícita é mais coerente com a geometria. Pode-se reportar as duas.

---

## D5 — Máquina de estado de sentido por veículo — US3 / 5.5

**Decision**: Processo **stateful em Python** (pandas) por (veículo, linha): percorrer a série temporal,
manter `sentido_atual`, inicializar pelo terminal mais próximo no primeiro ping, e **inverter** quando o
veículo entra na região de um terminal (raio) e permanece (chegada). Emitir o sentido por posição.

**Rationale**: A regra "altere o sentido ao chegar ao ponto final" é inerentemente sequencial/stateful —
window functions SQL não expressam bem a troca com histerese (evitar flip-flop). Python torna a lógica
explícita e testável (unitário puro com série sintética). Por (veículo, linha) para lidar com R-07
(troca de linha).

**Alternatives considered**:
- `LAG`/`LEAD` em SQL — difícil para o estado com histerese; rejeitado.
- Inferir sentido só pelo gradiente de distância-na-rota (crescente=ida) — bom como verificação cruzada,
  mas falha em laços; usado como sinal auxiliar de inicialização, não como única fonte.

---

## D6 — Visualização em mapa — US5 / 5.2

**Decision**: Notebook `routes_speed.ipynb` com **folium**: polilinha da rota (ida em uma cor, volta em
outra), marcadores dos terminais, e uma camada de contraste **bruto vs. limpo** (amostra de pontos
descartados vs. trajeto) para justificar a limpeza. Opcionalmente colorir a rota pelo modelo de
velocidade (segmentos). Seletor/loop por linha representativa.

**Rationale**: folium já é usado no projeto (Seções 3/5 do EDA). Polilinha + terminais comunica o
trajeto; o contraste bruto/limpo cumpre "justificar a limpeza" (5.2).

**Alternatives considered**:
- kepler.gl/deck.gl — mais poderoso, dependência nova desnecessária; rejeitado.

---

## D7 — Corpus, materialização e desempenho

**Decision**: Iterar sobre `gps.clean_sample` (11,5M, clusterizada) e rodar o final sobre `gps.gps_clean`.
Materializar resultados **pequenos** no schema `gps`: `line_route`, `line_terminal`, `vehicle_direction`,
`speed_model`. Executar passadas pesadas com `work_mem` moderado, `max_parallel_workers_per_gather=0`,
`jit=off` (evitar OOM e `/dev/shm`), reaproveitando o padrão das specs anteriores.

**Rationale**: As tabelas de resultado são por (linha[/sentido/segmento]) — milhares de linhas, não
milhões → poucos MB, sem risco de disco. A amostra clusterizada dá iteração em segundos; o corpus
completo roda em background.

**Alternatives considered**:
- Computar tudo só em pandas carregando o corpus — estouraria RAM; rejeitado. Agregação pesada fica no
  PostGIS; só o estado de sentido (sequencial leve) vai para pandas por veículo.
