"""A ficha de uma automação: tudo o que o controlador e a interface precisam saber dela.

O controlador, a planilha, o histórico e a interface são os mesmos para as três automações.
Cada uma só declara aqui a sua planilha, os parâmetros da tela, como a situação de uma linha
vira Status, a sua sequência de etapas (fluxo) e quem executa as etapas no sistema (executor).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..nucleo.fluxo import FluxoBase
from ..nucleo.planilha import PerfilPlanilha


@dataclass(frozen=True)
class Parametro:
    chave: str
    rotulo: str
    tipo: str                       # "pasta" | "lista"
    opcoes: tuple[str, ...] = ()
    ajuda: str = ""


def status_comuns(ja_feito: str) -> dict[str, str]:
    return {"PROCESSAR": "Concluída", "ERRO": "Erro", "JA_FEITO": ja_feito, "VERIFICAR": "Verificar",
            "NAO_ENCONTRADO": "Verificar", "MAIS_DE_UM_RESULTADO": "Verificar", "MULTA_CANCELADA": "Verificar",
            "CONEXAO_PERDIDA": "Verificar"}


@dataclass(frozen=True)
class Ficha:
    chave: str                       # FATURAMENTO | CADASTRO | DESPESA (prefixo no histórico)
    nome: str
    descricao: str
    verbo: str                       # texto do botão: "Iniciar faturamento"
    ja_feito: str                    # Status de quando o sistema já tinha o trabalho
    perfil: PerfilPlanilha
    colunas_tabela: tuple[tuple[str, str], ...]          # (chave, rótulo) mostradas na tela
    fluxo: type[FluxoBase]
    criar_executor: Callable[..., Any]                    # (playwright, config, parametros) -> executor
    #: gera a planilha (e o que mais a demo precisar, como os PDFs) e devolve (planilha, parâmetros)
    gerar_exemplo: Callable[[Path, bool], tuple[Path, dict[str, str]]]
    parametros: tuple[Parametro, ...] = ()
    status_da_situacao: dict[str, str] = field(default_factory=dict)
    #: tempo de um item feito à mão, medido no setor (cadastro 2 min 30 s, despesa 2 min, fatura 4 min 30 s);
    #: None usa o valor geral da Config
    minutos_manuais: float | None = None
    #: tempo de um item feito pela automação, medido no setor (cadastro e despesa 25 s, fatura 1 min);
    #: o tempo economizado é a diferença entre os dois, como na apresentação do setor
    minutos_automacao: float = 0.0

    def status(self) -> dict[str, str]:
        return {**status_comuns(self.ja_feito), **self.status_da_situacao}

    def validar_parametros(self, valores: dict[str, str]) -> list[str]:
        erros = []
        for p in self.parametros:
            v = (valores or {}).get(p.chave, "")
            if not v:
                erros.append(f"Escolha {p.rotulo}.")
            elif p.tipo == "pasta" and not Path(v).is_dir():
                erros.append(f"{p.rotulo}: pasta não encontrada.")
            elif p.tipo == "lista" and v not in p.opcoes:
                erros.append(f"{p.rotulo}: opção fora da lista.")
        return erros
