"""Constantes da feature 006 (routes). Espelha os ``\\set`` da seção "Feature 006"
em ``sql/verify/00_constants.sql`` — mantenha os dois em sincronia.
"""

from __future__ import annotations

# Pontos finais (US2 / 5.4)
TERMINAL_DWELL_MIN_S: int = 600       # 10 min — parada mínima de terminal
TERMINAL_DWELL_MAX_S: int = 1800      # 30 min — acima disso é garagem (R-13)
TERMINAL_RAIO_M: float = 150.0        # raio da sessão estacionária / região de terminal
TERMINAL_GRID_M: float = 200.0        # grid de agregação dos terminais

# Trajeto (US1 / 5.3)
ROTA_FRAC_BINS: int = 200             # bins de progresso T1->T2 para a rota mediana
MIN_PONTOS_ROTA: int = 200            # mínimo de pings binados p/ cobertura_ok da rota

# Modelo de velocidade (US4 / 5.6)
SEGMENTO_LEN_M: int = 1000            # comprimento do segmento ao longo do trajeto
MIN_AMOSTRAS_SEG: int = 30            # mínimo de pares por segmento p/ cobertura_ok

# Janela operacional (espelha 00_constants.sql)
HORA_INICIO_OP: int = 8
HORA_FIM_OP: int = 22                 # janela = [HORA_INICIO_OP, HORA_FIM_OP-1]

# Corpus de trabalho: amostra clusterizada (dev) ou view completa (final)
CORPUS: str = "gps.clean_sample"      # final: "gps.gps_clean"
