"""
Unit tests (sem banco) para a derivação de `tipo_arquivo` a partir da subpasta de origem.

Contrato: specs/004-reingest-dataset/contracts/reingest-contracts.md (Contract 1).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ingest import derive_tipo_arquivo


DATASET = Path("/data/dataset")


@pytest.mark.parametrize(
    "relative, esperado",
    [
        ("teste/2024-05-11/2024-05-11_06.json", "teste"),
        ("testes sem resposta/2024-05-16/2024-05-16_06.json", "testes sem resposta"),
        ("treino/2024-04-25/2024-04-25_00.json", "treino"),
        # nome de arquivo com prefixo enganoso (treino-) dentro da pasta teste → vale a PASTA
        ("teste/2024-05-11/treino-2024-05-11_08.json", "teste"),
    ],
)
def test_deriva_rotulo_pela_subpasta_de_topo(relative: str, esperado: str) -> None:
    assert derive_tipo_arquivo(DATASET / relative, DATASET) == esperado


def test_ignora_profundidade_extra_de_subpastas() -> None:
    # Mesmo com aninhamento mais profundo, vale a subpasta de topo.
    p = DATASET / "treino" / "a" / "b" / "c" / "file.json"
    assert derive_tipo_arquivo(p, DATASET) == "treino"


def test_preserva_espacos_e_acentos_verbatim() -> None:
    p = DATASET / "testes sem resposta" / "2024-05-18" / "2024-05-18_19.json"
    assert derive_tipo_arquivo(p, DATASET) == "testes sem resposta"


def test_pasta_desconhecida_levanta_valueerror() -> None:
    p = DATASET / "validacao" / "2024-05-01" / "x.json"
    with pytest.raises(ValueError):
        derive_tipo_arquivo(p, DATASET)


def test_arquivo_na_raiz_sem_subpasta_levanta_valueerror() -> None:
    # Arquivo diretamente na raiz do dataset (sem subpasta de tipo) é inválido.
    p = DATASET / "solto.json"
    with pytest.raises(ValueError):
        derive_tipo_arquivo(p, DATASET)
