"""Regra de classificação do faturamento — função pura, sem navegador, fácil de testar.

Regra (simplificada a partir da operação real):
- encontra o contrato do veículo vigente na data da infração;
- contrato CORPORATIVO  -> fatura PADRÃO, cobrada do cliente do contrato;
- locação AVULSA        -> fatura AVULSA, cobrada do locatário daquele período;
- nenhum contrato cobre a data, ou mais de um cobre -> pendência para análise humana.
"""
from __future__ import annotations

from .erros import Pendencia
from .modelos import Auto, Classificacao, TipoFaturamento


def classificar(auto: Auto) -> Classificacao:
    if not auto.contratos:
        raise Pendencia(f"Placa {auto.placa} sem contratos cadastrados.")

    vigentes = [c for c in auto.contratos if c.cobre(auto.data)]
    if not vigentes:
        raise Pendencia(f"Nenhum contrato da placa {auto.placa} cobre a data da infração ({auto.data:%d/%m/%Y}).")
    if len(vigentes) > 1:
        numeros = ", ".join(c.numero for c in vigentes)
        raise Pendencia(f"Mais de um contrato vigente na data da infração ({numeros}).")

    contrato = vigentes[0]
    tipo = TipoFaturamento.PADRAO if contrato.modalidade == "CORPORATIVO" else TipoFaturamento.AVULSO
    return Classificacao(tipo=tipo, contrato=contrato)
