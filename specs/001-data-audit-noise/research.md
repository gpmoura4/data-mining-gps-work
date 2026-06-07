# Research: Auditoria e Análise de Ruído dos Dados GPS

**Feature**: `001-data-audit-noise` | **Date**: 2026-06-06

Nenhum `NEEDS CLARIFICATION` foi encontrado no spec. Este documento consolida as decisões técnicas sobre thresholds, heurísticas e padrões SQL utilizados nas queries de auditoria.

---

## 1. Thresholds de Velocidade

**Decision**: Usar três níveis de severidade para velocidade de ônibus urbano no Rio de Janeiro:
- **Suspeita**: > 80 km/h — possível em vias expressas (Linha Amarela, TransOeste), mas incomum
- **Anômala**: > 100 km/h — altamente improvável para ônibus urbano
- **Inválida**: > 120 km/h — fisicamente impossível para veículo pesado em vias urbanas

**Rationale**: O CTB brasileiro limita velocidade em vias urbanas a 80 km/h (art. 61). Ônibus raramente operam acima de 70 km/h. O limiar de 120 km/h descarta erros de unidade (ex: registros em m/s que não foram convertidos → 100 m/s = 360 km/h aparece como velocidade). O campo `velocidade` é `SMALLINT`, portanto valores negativos são fisicamente impossíveis após o CHECK da tabela, mas podem aparecer se inseridos via bypass.

**Alternatives considered**:
- Usar apenas um threshold único (60 km/h) — rejeitado por ser muito conservador para vias expressas
- Usar percentis do próprio dataset — rejeitado para a versão inicial (circular: dados corrompidos distorceriam os próprios thresholds)

---

## 2. Bounding Box Operacional do Rio de Janeiro

**Decision**: Usar os limites definidos em `src/config.py`:
- `lat_min = -23.50`, `lat_max = -20.50`
- `lon_min = -45.00`, `lon_max = -40.50`

**Rationale**: Estes limites são os mesmos usados pela pipeline de ingestão para validação (`validate_rio_bbox`). Registros que passaram pela validação ainda podem ter coordenadas dentro do bbox mas fora das rotas reais das linhas — isso é capturado pela análise de linhas, não pelo bbox.

**Alternatives considered**:
- Usar bounding box mais restrito (apenas município do Rio) — rejeitado porque algumas linhas metropolitanas cruzam municípios limítrofes (Niterói, São Gonçalo, Duque de Caxias)

---

## 3. Detecção de Passagem por Túneis

**Decision**: Heurística baseada em distância/tempo implausível:
- Dois registros consecutivos do mesmo veículo com `ST_Distance(geom_anterior::geography, geom_atual::geography) > 300` (metros) AND intervalo temporal `< 30 segundos` AND velocidade registrada < 60 km/h são candidatos a erro de GPS por túnel.

**Rationale**: Dentro de túneis, receptores GPS perdem sinal e registram: (a) a última posição antes do túnel repetidamente, (b) uma posição interpolada incorreta, ou (c) nenhum registro. O padrão mais comum é um "salto" — o veículo "teleporta" de um lado para o outro do túnel em poucos segundos, distância de 300 m a 3 km dependendo do túnel (Túnel Rebouças: ~2 km, Túnel Santa Bárbara: ~1 km).

A regra de 300 m em < 30 s com velocidade < 60 km/h filtra:
- Movimentos normais em alta velocidade (seriam detectados com velocidade > 60 km/h)
- Saltos de GPS que NÃO são túneis (ex: garagem → ponto de partida, > 5 km)

**Alternatives considered**:
- Usar polígonos geográficos dos túneis cadastrados — rejeitado por ausência de dados cadastrais no banco
- Usar apenas distância sem considerar velocidade — geraria muitos falso-positivos em vias expressas

---

## 4. Distinção Treino / Teste

**Decision**: `tipo_arquivo = 'training'` → conjunto de treino; `tipo_arquivo IN ('full', 'sem_resposta')` → conjunto de teste/avaliação.

**Rationale**: A coluna `tipo_arquivo` é derivada de `detect_file_type()` em `src/processor.py`. Arquivos na pasta `treino/` são marcados como `training`. Arquivos na pasta principal são `full` ou `sem_resposta` dependendo da presença de campo de resposta. As previsões são avaliadas sobre os dados `full`/`sem_resposta` — esses constituem o conjunto de teste.

---

## 5. Janela Operacional de Avaliação

**Decision**: `EXTRACT(HOUR FROM datahora AT TIME ZONE 'America/Sao_Paulo') BETWEEN 8 AND 22` (08:00–22:59, ou seja, registros com hora < 23).

**Rationale**: O spec define que as previsões serão avaliadas "entre 08:00 e 23:00". A condição `BETWEEN 8 AND 22` em `EXTRACT(HOUR ...)` captura horas de 8 a 22 (ou seja, 08:00:00 até 22:59:59). Registros com hora = 23 (23:00:00 a 23:59:59) ficam fora do intervalo de avaliação e devem ser sinalizados.

---

## 6. Aceleração Improvável

**Decision**: Uma mudança de velocidade > 40 km/h entre dois registros consecutivos com intervalo < 60 segundos é considerada improvável para operação urbana.

**Rationale**: Um ônibus urbano de 12 toneladas acelera ~0.7 m/s² em condições normais. Em 60 segundos, a variação máxima realista é ≈ 42 km/h (0 → 42). Mudanças maiores indicam: (a) erro de GPS com salto de posição, (b) erro no campo de velocidade, ou (c) cálculo de velocidade baseado em posições errôneas.

---

## 7. Duplicatas

**Decision**: Definir duplicata exata como registros com mesmo `(ordem, datahora, latitude, longitude)`. Registros "muito semelhantes" como mesmo `(ordem, datahora)` com distância geográfica < 50 m.

**Rationale**: Duplicatas exatas surgem de retransmissão de pacotes UDP. Registros "muito semelhantes" (mesmo timestamp, posição ligeiramente diferente) surgem de jitter de GPS ou múltiplos servidores de coleta.

---

## 8. Lacunas Temporais

**Decision**: Gap > 5 minutos entre registros consecutivos do mesmo veículo é classificado como lacuna significativa; > 30 minutos como lacuna crítica (possível falha de transmissão ou parada planejada).

**Rationale**: O sistema GPS de ônibus do Rio transmite posições a cada ~30–60 segundos em operação normal. Um gap de 5 minutos (10× o intervalo normal) indica problema. Um gap de 30 minutos é definitivamente uma falha ou encerramento de operação.

---

## 9. Padrão SQL para Registros Consecutivos

**Decision**: Usar `LAG()` e `LEAD()` com `PARTITION BY ordem ORDER BY datahora` para acessar registros adjacentes. Para performance em 55M registros, sempre adicionar filtro `WHERE datahora IS NOT NULL` e opcionalmente `AND datahora BETWEEN '2024-04-01' AND '2024-06-30'` para limitar ao período dos dados.

**Rationale**: Window functions sem filtro de partição podem usar toda a memória disponível em tabelas grandes. O índice `idx_bus_tracking_ordem_datahora` acelera o acesso por `(ordem, datahora DESC)`.

---

## 10. Cálculo de Distância

**Decision**: Usar `ST_Distance(geom_a::geography, geom_b::geography)` para distâncias em metros.

**Rationale**: O cast `::geography` usa cálculo geodésico (Haversine) que é preciso em metros para qualquer latitude. Alternativa `geometry` + `ST_Distance` retorna graus, não metros, e requer transformação manual. A perda de performance (~10× mais lento que geometry) é aceitável pois as queries de salto geográfico filtram por `ordem` antes, reduzindo o conjunto de linhas.
