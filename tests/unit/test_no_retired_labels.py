"""
Guard (sem banco) — trava SC-001/SC-002 do spec 005:

- Nenhum script em sql/verify/ pode referenciar os rótulos retirados
  ('full' | 'training' | 'sem_resposta') como literais de tipo_arquivo.
- Os 9 scripts temporais devem selecionar o corpus pela constante centralizada
  :DATASET_TEMPORAL (e não por uma lista de rótulos inline).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_VERIFY_DIR = Path(__file__).resolve().parents[2] / "sql" / "verify"

_RETIRED = ("full", "training", "sem_resposta")

# Scripts temporais que selecionam corpus (devem usar a constante).
_TEMPORAL_SCRIPTS = (
    "r04_desvio_temporal_grave.sql",
    "r05_fora_janela_operacional.sql",
    "r06_servico_noturno.sql",
    "r07_mudanca_linha.sql",
    "r09_vel_implicita_impossivel.sql",
    "r10_discrepancia_vel.sql",
    "r11_salto_geografico.sql",
    "r12_tunel.sql",
    "r13_garagem.sql",
)


@pytest.mark.parametrize("sql_file", sorted(_VERIFY_DIR.glob("*.sql")), ids=lambda p: p.name)
def test_no_retired_label_literals(sql_file: Path) -> None:
    text = sql_file.read_text(encoding="utf-8")
    for label in _RETIRED:
        assert f"'{label}'" not in text, (
            f"{sql_file.name} ainda referencia o rótulo retirado '{label}'"
        )


@pytest.mark.parametrize("name", _TEMPORAL_SCRIPTS)
def test_temporal_scripts_use_centralized_filter(name: str) -> None:
    text = (_VERIFY_DIR / name).read_text(encoding="utf-8")
    assert re.search(r"IN\s*\(\s*:DATASET_TEMPORAL\s*\)", text), (
        f"{name} não usa o filtro centralizado IN (:DATASET_TEMPORAL)"
    )


def test_constant_is_defined() -> None:
    constants = (_VERIFY_DIR / "00_constants.sql").read_text(encoding="utf-8")
    assert "\\set DATASET_TEMPORAL" in constants, "DATASET_TEMPORAL não definido em 00_constants.sql"
