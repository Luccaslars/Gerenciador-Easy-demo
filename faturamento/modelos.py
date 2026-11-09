"""Estruturas de dados da automação."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path


class Status(str, Enum):
    CONCLUIDO = "CONCLUIDO"        # faturado, boleto anexado e e-mail enviado
    JA_FATURADO = "JA_FATURADO"    # o portal já mostra o auto como faturado
    PENDENCIA = "PENDENCIA"        # regra de negócio impede faturar (precisa de análise humana)
    ERRO = "ERRO"                  # falha técnica após esgotar as tentativas


class TipoFaturamento(str, Enum):
    PADRAO = "PADRAO"
    AVULSO = "AVULSO"


@dataclass(frozen=True)
class Contrato:
    numero: str
    cliente: str
    documento: str
    email: str
    inicio: date
    fim: date
    modalidade: str  # CORPORATIVO | AVULSO

    def cobre(self, dia: date) -> bool:
        return self.inicio <= dia <= self.fim


@dataclass(frozen=True)
class Auto:
    ait: str
    placa: str
    data: date
    valor: float
    orgao: str
    infracao: str
    status_portal: str
    contratos: tuple[Contrato, ...] = ()


@dataclass(frozen=True)
class Classificacao:
    tipo: TipoFaturamento
    contrato: Contrato


@dataclass
class ItemPlanilha:
    linha: int
    ait: str


@dataclass
class Contexto:
    """Estado de um item enquanto ele atravessa as etapas do pipeline."""
    item: ItemPlanilha
    auto: Auto | None = None
    classificacao: Classificacao | None = None
    fatura: str | None = None
    vencimento: str | None = None
    boleto_pdf: Path | None = None
    email_eml: Path | None = None
    etapa_atual: str = ""
    tentativas: dict[str, int] = field(default_factory=dict)


@dataclass
class Resultado:
    linha: int
    ait: str
    status: Status
    mensagem: str
    tipo: str = ""
    fatura: str = ""
    etapa: str = ""
    duracao_s: float = 0.0
