"""Registro das automações. A ordem é a do setor: cadastro, despesa, faturamento."""
from __future__ import annotations

from .base import Ficha


def catalogo() -> list[Ficha]:
    from .cadastro.ficha import FICHA as CADASTRO
    from .despesa.ficha import FICHA as DESPESA
    from .faturamento.ficha import FICHA as FATURAMENTO
    return [CADASTRO, DESPESA, FATURAMENTO]


def obter(nome: str) -> Ficha:
    alvo = nome.strip().upper()
    for ficha in catalogo():
        if alvo in (ficha.chave, ficha.nome.upper()):
            return ficha
    raise KeyError(f"Automação desconhecida: {nome}")
