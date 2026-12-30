"""Sequência da Despesa.

    PESQUISA_DESPESA → ABRIR_DETALHES → PREENCHER → ALTERAR → CONFIRMAR_DESPESA
                                                  [sem número → RECONFERIR_DESPESA]
                                                  [primeira da fila → CONFERIR_LANCADA]

O ponto sem volta é o Alterar confirmado. Sem número depois dele, a fila pesquisa o Auto de
novo: número encontrado conclui; ainda vazio grava o Status "Confirmar Lançamento" e a fila
segue (regra da produção para este caso). Pesquisa sem resultado claro para a fila.

A primeira despesa lançada em cada fila é relida no sistema (só leitura) e comparada com a
planilha: fornecedor, vencimento e valor. Diferente, a fila para, porque o erro se repetiria
nas outras linhas. Sem conseguir ler, a próxima lançada é conferida (no máximo 3 tentativas).
"""
from __future__ import annotations

from ...nucleo.fluxo import FimLinha, FluxoBase, ItemFila

PESQUISA_SEM_CONTINUACAO = {
    "SEM_REGISTRO": ("NAO_ENCONTRADO", "Verificar Cadastro"),
    "MULTIPLO": ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado"),
    "MULTA_CANCELADA": ("MULTA_CANCELADA", "Multa Cancelada"),
    "CONEXAO_PERDIDA": ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA_DESPESA"),
}


MAX_CONFERENCIAS = 3
CAMPOS = (("fornecedor", "fornecedor"), ("vencimento", "vencimento"), ("liquido", "valor"))


class FluxoDespesa(FluxoBase):
    nome = "Despesa"
    sem_efeito = frozenset({"PESQUISA_DESPESA", "ABRIR_DETALHES", "PREENCHER", "CONFIRMAR_DESPESA",
                            "LER_DESPESA", "CONFERIR_LANCADA"})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._conferencias = MAX_CONFERENCIAS   # quantas ainda pode tentar; 0 depois da primeira que conseguir

    def _ja_lancada(self, item: ItemFila, numero: str, etapas: list[str]) -> None:
        """Nada é lançado: a linha volta com o número e o Status traz fornecedor, vencimento e valor."""
        if not numero:
            raise FimLinha("Já Lançada", situacao="JA_FEITO", detalhe="Número da despesa não pôde ser lido")
        d = self.passo("LER_DESPESA", {"auto": item.auto, "numero": numero}, etapas)
        if d["situacao"] != "PROCESSAR" or not all(d.get(k) for k, _ in CAMPOS):
            raise FimLinha(numero, situacao="JA_FEITO", detalhe="Dados da despesa não puderam ser lidos")
        nome = str(d["fornecedor"]).split(" - ", 1)[-1]
        raise FimLinha(numero, situacao="JA_FEITO", complemento=f"{nome} {d['vencimento']} R${d['liquido']}")

    def _conferir_lancada(self, item: ItemFila, ctx: dict, esperado: dict, etapas: list[str]) -> None:
        if self._conferencias <= 0:
            return
        lida = self.passo("CONFERIR_LANCADA", {"auto": item.auto, "numero": ctx["numero"]}, etapas)
        if lida["situacao"] != "PROCESSAR" or not all(lida.get(k) for k, _ in CAMPOS):
            self._conferencias -= 1
            ctx["detalhe"] = "Primeira despesa da fila não conferida: a página não pôde ser lida"
            return
        self._conferencias = 0
        diferentes = [f"{nome}: esperado {esperado[k]}, lido {lida[k]}" for k, nome in CAMPOS if lida[k] != esperado[k]]
        if diferentes:
            raise FimLinha(ctx["numero"], situacao="VERIFICAR", parar=True, motivo="DESPESA_DIFERENTE", conhecido=True,
                           detalhe="A despesa já existe e está diferente da planilha. " + "; ".join(diferentes))
        ctx["detalhe"] = "Primeira despesa da fila conferida no sistema"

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
            self._ja_lancada(item, str(pesquisa.get("numero") or ""), etapas)
        self.exigir_processar(pesquisa, mensagem="Erro na Pesquisa")

        self.exigir_processar(self.passo("ABRIR_DETALHES", {"auto": item.auto}, etapas),
                              mensagem="Falha ao abrir os detalhes")
        d = item.dados
        self.exigir_processar(self.passo("PREENCHER", {
            "auto": item.auto, "fornecedor": self.parametros["fornecedor"],
            "vencimento": d["vencimento_txt"], "liquido": d["valor_txt"]}, etapas), mensagem="Falha ao preencher")

        alterar = self.passo("ALTERAR", {"auto": item.auto, "vencimento": d["vencimento_txt"]}, etapas)
        self.exigir_processar(alterar, mensagem="Falha no Alterar")
        ctx["efeito"] = "despesa"
        ctx["detalhe"] = str(alterar.get("detalhe") or "")

        numero = self.passo("CONFIRMAR_DESPESA", {"auto": item.auto}, etapas).get("numero")
        if not numero:
            numero = self.passo("RECONFERIR_DESPESA", {"auto": item.auto}, etapas).get("numero")
        if not numero:
            raise FimLinha("Despesa enviada e número não apareceu; conferir no sistema",
                           situacao="CONFIRMAR_LANCAMENTO")
        ctx["numero"] = numero
        self._conferir_lancada(item, ctx, {"fornecedor": self.parametros["fornecedor"],
                                           "vencimento": d["vencimento_txt"], "liquido": d["valor_txt"]}, etapas)
        return numero
