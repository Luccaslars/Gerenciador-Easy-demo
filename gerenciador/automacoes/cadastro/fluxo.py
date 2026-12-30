"""Sequência do Cadastro de Multas (inclusive a NIC).

    antes do portal:  enquadramento de 4 dígitos → Erro; dois PDFs do mesmo AIT ou um PDF que cita
                      dois AITs da planilha → Verificar
    PESQUISA_AIT → [NIC: PESQUISA_ORIGINARIA → ABRIR_NIC | ABRIR_INCLUSAO] → PREENCHER
                 → ANEXAR (se houver PDF) → INCLUIR → CONFIRMAR_CADASTRO

O ponto sem volta é o Incluir confirmado ("Confirma Inclusão?"). Depois dele, uma recusa do
sistema ou qualquer falha conhecida vira Verificar, nunca Erro repetível; a grade sem a linha
exata (Auto e placa) é estado incerto e a fila para.

A notificação (PDF) é procurada na pasta escolhida pelo AIT no nome, com borda: AUTO-0201
não casa com AUTO-02010. Sem PDF a multa é cadastrada assim mesmo e a linha avisa
"Anexar Notificação".

"Já Cadastrada" só com a placa certa (antiga e Mercosul do mesmo veículo contam como iguais), e a
NIC só com a originária do mesmo veículo.
"""
from __future__ import annotations

import re
from pathlib import Path

from ...nucleo.fluxo import FimLinha, FluxoBase, ItemFila
from ...nucleo.texto import mesma_placa

PESQUISA_SEM_CONTINUACAO = {
    "MULTA_CANCELADA": ("MULTA_CANCELADA", "Multa Cancelada"),
    "CONEXAO_PERDIDA": ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA_AIT"),
}
ORIGINARIA_SEM_CONTINUACAO = {
    "MULTA_CANCELADA": ("MULTA_CANCELADA", "Originária Cancelada"),
    "CONEXAO_PERDIDA": ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA_ORIGINARIA"),
}
ANEXAR_NOTIFICACAO = "Anexar Notificação"


def _cita(nome: str, auto: str) -> bool:
    """O AIT inteiro está no nome? (sem letra ou dígito colado antes ou depois; "_" e outros sinais separam)"""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(auto)}(?![A-Za-z0-9])", nome, re.IGNORECASE) is not None


def procurar_notificacoes(pasta: str | Path | None, auto: str) -> list[Path]:
    """PDFs da pasta cujo nome contém o AIT inteiro (sem letra ou dígito colado antes ou depois)."""
    if not pasta or not Path(pasta).is_dir() or not auto:
        return []
    return sorted(p for p in Path(pasta).iterdir()
                  if p.is_file() and p.suffix.lower() == ".pdf" and _cita(p.stem, auto))


class FluxoCadastro(FluxoBase):
    nome = "Cadastro"
    sem_efeito = frozenset({"PESQUISA_AIT", "PESQUISA_ORIGINARIA", "ABRIR_INCLUSAO", "ABRIR_NIC", "PREENCHER",
                            "ANEXAR", "CONFIRMAR_CADASTRO"})

    def mensagem_depois_do_efeito(self, ctx: dict, mensagem: str) -> str:
        return f"{mensagem} | inclusão confirmada no sistema; conferir a multa antes de repetir"

    def info(self, ctx: dict) -> dict[str, str]:
        return {k: ctx[k] for k in ("tipo", "notificacao") if ctx.get(k)}

    def sequencia(self, item: ItemFila, ctx: dict, etapas: list[str]) -> str:
        d = item.dados
        enquadramento = str(d.get("enquadramento") or "")
        if len(enquadramento) == 4:
            self.falhar("Enquadramento sem desdobramento")
        pdfs = procurar_notificacoes(self.parametros.get("pasta_aits"), item.auto)
        if len(pdfs) > 1:
            raise FimLinha("Notificação Duplicada | " + ", ".join(p.name for p in pdfs), situacao="VERIFICAR")
        outros = [a for a in sorted(self.autos_da_planilha - {item.auto}) if pdfs and _cita(pdfs[0].stem, a)]
        if outros:   # "NIC X ORIG Y.pdf" não serve para nenhum dos dois
            raise FimLinha("Notificação com mais de um AIT no nome", situacao="VERIFICAR", detalhe=pdfs[0].name)

        pesquisa = self.passo("PESQUISA_AIT", {"auto": item.auto}, etapas)
        if pesquisa["situacao"] in PESQUISA_SEM_CONTINUACAO:
            situacao, resultado = PESQUISA_SEM_CONTINUACAO[pesquisa["situacao"]]
            raise FimLinha(resultado, situacao=situacao)
        if pesquisa["situacao"] == "JA_CADASTRADA":
            no_sistema, na_planilha = str(pesquisa.get("placa") or ""), str(d.get("placa") or "")
            if not no_sistema or not na_planilha:
                raise FimLinha("AIT cadastrado, placa não conferida", situacao="VERIFICAR")
            if not mesma_placa(no_sistema, na_planilha):
                raise FimLinha("AIT cadastrado com outra placa", situacao="VERIFICAR",
                               detalhe=f"Placa no sistema: {no_sistema}")
            raise FimLinha("Já Cadastrada", situacao="JA_FEITO")
        self.exigir_processar(pesquisa, mensagem="Erro na Pesquisa")

        originaria = str(d.get("originaria") or "")
        nic = bool(originaria)
        ctx["tipo"] = "NIC" if nic else "Notificação"
        placa = str(d.get("placa") or "")
        if nic:
            orig = self.passo("PESQUISA_ORIGINARIA", {"originaria": originaria}, etapas)
            if orig["situacao"] in ORIGINARIA_SEM_CONTINUACAO:
                situacao, resultado = ORIGINARIA_SEM_CONTINUACAO[orig["situacao"]]
                raise FimLinha(resultado, situacao=situacao)
            if orig["situacao"] == "VERIFICAR":
                raise FimLinha(orig.get("resultado_planilha") or "Conferir Originária", situacao="VERIFICAR")
            self.exigir_processar(orig, mensagem="Erro na Pesquisa da Originária")
            if placa and not mesma_placa(orig.get("placa_origem"), placa):
                raise FimLinha("Conferir Originária", situacao="VERIFICAR",
                               detalhe=f"Placa diferente da planilha. No sistema: {orig.get('placa_origem')}")
            placa = orig.get("placa_origem") or placa
            self.exigir_processar(self.passo("ABRIR_NIC", {"id_origem": orig["id_origem"]}, etapas),
                                  mensagem="Falha ao abrir a NIC")
        else:
            self.exigir_processar(self.passo("ABRIR_INCLUSAO", {}, etapas), mensagem="Falha ao abrir a inclusão")

        self.exigir_processar(self.passo("PREENCHER", {
            "auto": item.auto, "enquadramento": enquadramento, "orgao": str(d.get("orgao") or ""), "nic": nic,
            "data": d.get("data_txt", ""), "hora": d.get("hora_txt", ""), "placa": placa,
            "valor": d.get("valor_txt", "")}, etapas), mensagem="Falha ao preencher")

        anexada = False
        if pdfs:
            anexar = self.passo("ANEXAR", {"caminho": str(pdfs[0])}, etapas)
            anexada = anexar["situacao"] == "PROCESSAR"
            if anexada:
                ctx["notificacao"] = pdfs[0].name

        incluir = self.passo("INCLUIR", {"auto": item.auto}, etapas)
        self.exigir_processar(incluir, mensagem="Falha no Incluir")
        if incluir.get("enviado") is not True:
            self.falhar("Inclusão sem confirmação de envio", parar=True, motivo="RETORNO_INVALIDO")
        ctx["efeito"] = "cadastro"

        self.exigir_processar(self.passo("CONFIRMAR_CADASTRO", {"auto": item.auto, "placa": placa}, etapas),
                              mensagem="Cadastro não confirmado")
        resultado = "NIC Cadastrada" if nic else "Cadastrada"
        return resultado if anexada else f"{resultado} | {ANEXAR_NOTIFICACAO}"
