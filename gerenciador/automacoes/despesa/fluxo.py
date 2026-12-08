"""Sequência da Despesa.

    PESQUISA_DESPESA → ABRIR_DETALHES → PREENCHER → ALTERAR → CONFIRMAR_DESPESA
                                                  [sem número → RECONFERIR_DESPESA]

O ponto sem volta é o Alterar confirmado. Sem número depois dele, a fila pesquisa o Auto de
novo: número encontrado conclui; ainda vazio grava Verificar "Confirmar Lançamento" e a fila
segue (regra da produção para este caso). Pesquisa sem resultado claro para a fila.
"""
from __future__ import annotations

from ...nucleo.fluxo import FimLinha, FluxoBase, ItemFila

PESQUISA_SEM_CONTINUACAO = {
    "SEM_REGISTRO": ("NAO_ENCONTRADO", "Verificar Cadastro"),
    "MULTIPLO": ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado"),
    "MULTA_CANCELADA": ("MULTA_CANCELADA", "Multa Cancelada"),
    "CONEXAO_PERDIDA": ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA_DESPESA"),
}


class FluxoDespesa(FluxoBase):
    nome = "Despesa"
    sem_efeito = frozenset({"PESQUISA_DESPESA", "ABRIR_DETALHES", "PREENCHER", "CONFIRMAR_DESPESA"})

    def mensagem_depois_do_efeito(self, ctx: dict, mensagem: str) -> str:
        return f"{mensagem} | despesa enviada; conferir o lançamento antes de repetir"

    def info(self, ctx: dict) -> dict[str, str]:
        return {"despesa": ctx["numero"]} if ctx.get("numero") else {}

    def sequencia(self, item: ItemFila, ctx: dict, etapas: list[str]) -> str:
        pesquisa = self.passo("PESQUISA_DESPESA", {"auto": item.auto}, etapas)
        if pesquisa["situacao"] in PESQUISA_SEM_CONTINUACAO:
            situacao, resultado = PESQUISA_SEM_CONTINUACAO[pesquisa["situacao"]]
            raise FimLinha(resultado, situacao=situacao)
        if pesquisa["situacao"] == "JA_LANCADA":
            raise FimLinha("Já Lançada", situacao="JA_FEITO")
        self.exigir_processar(pesquisa, mensagem="Erro na Pesquisa")

        self.exigir_processar(self.passo("ABRIR_DETALHES", {"auto": item.auto}, etapas),
                              mensagem="Falha ao abrir os detalhes")
        d = item.dados
        self.exigir_processar(self.passo("PREENCHER", {
            "auto": item.auto, "fornecedor": self.parametros["fornecedor"],
            "vencimento": d["vencimento_txt"], "liquido": d["valor_txt"]}, etapas), mensagem="Falha ao preencher")

        alterar = self.passo("ALTERAR", {"auto": item.auto, "vencimento": d["vencimento_txt"]}, etapas)
        if alterar["situacao"] == "VERIFICAR":   # aviso do sistema antes de qualquer envio
            raise FimLinha(alterar["resultado_planilha"], situacao="VERIFICAR")
        self.exigir_processar(alterar, mensagem="Falha no Alterar")
        ctx["efeito"] = "despesa"

        numero = self.passo("CONFIRMAR_DESPESA", {"auto": item.auto}, etapas).get("numero")
        if not numero:
            numero = self.passo("RECONFERIR_DESPESA", {"auto": item.auto}, etapas).get("numero")
        if not numero:
            raise FimLinha("Confirmar Lançamento | despesa enviada e número não apareceu; conferir no sistema",
                           situacao="VERIFICAR")
        ctx["numero"] = numero
        return numero
