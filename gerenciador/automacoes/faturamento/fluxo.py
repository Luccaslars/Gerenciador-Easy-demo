"""Sequência do Faturamento.

    por linha:  PESQUISA → CLASSIFICACAO → DOCUMENTOS → CONTRATO → FATURAMENTO
                → GERAR_BOLETO → SALVAR_PDF → FINALIZAR_BOLETO → ANEXO → EMAIL

DOCUMENTOS só lê: sem um único documento da infração, ou com um boleto daquele Auto já anexado,
nada é faturado. O ponto sem volta é a fatura incluída: depois dela, uma falha conhecida vira Verificar com
"fatura incluída; conferir e concluir manualmente", nunca Erro repetível.
"""
from __future__ import annotations

from ...nucleo.fluxo import FimLinha, FluxoBase, ItemFila

# Resultados da pesquisa que encerram a linha sem faturar
PESQUISA_SEM_CONTINUACAO = {
    "SEM_REGISTRO": ("NAO_ENCONTRADO", "Verificar Cadastro"),
    "MULTIPLO": ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado"),
    "JA_FATURADO": ("JA_FEITO", "Já Faturado"),
    "JA_FATURADO_LOTE": ("JA_FEITO", "Avulso Faturado em Lote"),
    "BOLETO_TITULO": ("ERRO", "Boleto Titulo"),
    # Todas as linhas do Auto na grade estão canceladas (cadastro refeito): nada a faturar
    "MULTA_CANCELADA": ("MULTA_CANCELADA", "Multa Cancelada"),
    # Sessão expirada ou sistema fora do ar durante a pesquisa (só leitura): a recuperação
    # refaz o login e a fila segue
    "CONEXAO_PERDIDA": ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA"),
}
# Faturamento PADRÃO que não dá para fazer pela automação: nada foi faturado e a linha
# vai para uma pessoa. Antes havia um "plano B" (refazer como AVULSO cancelando o
# lançamento no contrato); ele foi retirado porque mandava para o avulso casos que
# precisavam de análise humana.
FATURAMENTO_MANUAL = {
    "CLIENTE_NAO_ENCONTRADO": "cliente sem registro no faturamento",
    "AUTO_NAO_ENCONTRADO_FATURA": "Auto não aparece na lista de itens do cliente",
}


class FluxoFaturamento(FluxoBase):
    nome = "Faturamento"
    sem_efeito = frozenset({"CLASSIFICACAO", "DOCUMENTOS"})

    def mensagem_interrupcao(self, etapa: str, dados: dict) -> str:
        if etapa == "CONTRATO":
            # O contrato pode ter sido salvo, mas a volta à grade não confirmou o Lcto esperado.
            return "Contrato não confirmado | conferir Lcto e contrato antes de repetir | " + str(
                dados.get("resultado_planilha") or "")
        return super().mensagem_interrupcao(etapa, dados)

    def mensagem_depois_do_efeito(self, ctx: dict, mensagem: str) -> str:
        return f"{mensagem} | fatura {ctx['fatura']} incluída; conferir e concluir manualmente"

    def info(self, ctx: dict) -> dict[str, str]:
        return {k: ctx[k] for k in ("tipo_faturamento", "fatura") if ctx.get(k)}

    # ------------------------------------------------------------------ blocos
    def _contrato(self, ctx: dict, item: ItemFila, etapas: list[str]) -> None:
        dados = self.passo("CONTRATO", {"auto": item.auto, "acao_lct": ctx["acao_lct"]}, etapas)
        self.exigir_processar(dados, mensagem="Falha ao Processar Contrato")
        resultado = dados.get("resultado")
        if resultado == "LCT_LANCADO":
            ctx["lct_lancado_nesta_linha"] = True
        if resultado not in {"LCT_LANCADO", "JA_COM_LCT", "LCT_CANCELADO", "JA_SEM_LCT", "SEM_ALTERACAO"}:
            self.falhar("Retorno do contrato não reconhecido", parar=True, motivo="RETORNO_INVALIDO")

    def _faturar(self, ctx: dict, item: ItemFila, etapas: list[str]) -> None:
        dados = self.passo("FATURAMENTO", {
            "auto": item.auto, "codigo_cliente": item.dados["codigo"], "tipo_faturamento": ctx["tipo_faturamento"],
            "filial_emissao": ctx["filial_emissao"], "filial_financeira": ctx["filial_financeira"],
            "banco_fatura": ctx["banco_fatura"], "tratamento_avulso": ctx["tratamento_avulso"],
        }, etapas)
        motivo_manual = FATURAMENTO_MANUAL.get(str(dados.get("erro", "")))
        if dados["situacao"] == "ERRO" and ctx["tipo_faturamento"] == "PADRAO" and motivo_manual:
            lct = "; Lcto lançado nesta linha" if ctx.get("lct_lancado_nesta_linha") else ""
            raise FimLinha(f"Faturamento Manual | {motivo_manual}; nada faturado{lct}", situacao="VERIFICAR")
        self.exigir_processar(dados, mensagem="Falha ao Processar Faturamento")
        fatura = dados.get("fatura")
        if not isinstance(fatura, str) or not fatura.strip():
            raise FimLinha("Faturamento não confirmado | fatura pode ter sido incluída; conferir antes de repetir",
                           situacao="VERIFICAR")
        ctx["fatura"], ctx["efeito"] = fatura, "fatura"

    def _boleto_anexo_email(self, ctx: dict, item: ItemFila, etapas: list[str]) -> str:
        p = {"auto": item.auto, "fatura": ctx["fatura"]}
        self.exigir_processar(self.passo("GERAR_BOLETO", p, etapas), mensagem="Falha ao Gerar Boleto")

        pdf = self.passo("SALVAR_PDF", p, etapas)
        if (pdf["situacao"] != "PROCESSAR" or pdf.get("auto") != item.auto or pdf.get("pdf_validado") is not True
                or pdf.get("arquivo_novo_confirmado") is not True or not pdf.get("caminho_pdf")):
            self.falhar("Boleto não confirmado | conferir boleto e enviar manualmente")

        self.exigir_processar(self.passo("FINALIZAR_BOLETO", p, etapas), mensagem="Falha ao Finalizar Boleto")

        anexo = self.passo("ANEXO", {"auto": item.auto, "caminho_boleto": pdf["caminho_pdf"]}, etapas)
        self.exigir_processar(anexo, mensagem="Falha ao Anexar Boleto")
        if anexo.get("resultado") not in {"ANEXO_OK", "JA_ANEXADO"} or anexo.get("boleto_encontrado") is not True:
            self.falhar("Anexo do boleto não confirmado")

        email = self.passo("EMAIL", {"auto": item.auto}, etapas)
        self.exigir_processar(email, mensagem="Falha no Email")
        if email.get("resultado") != "EMAIL_OK" or email.get("email_enviado") is not True:
            self.falhar("Envio de e-mail não confirmado", parar=True, motivo="EMAIL_NAO_CONFIRMADO")
        return email.get("resultado_planilha") or "Boleto Gerado e Enviado"

    # ------------------------------------------------------------------ linha
    def sequencia(self, item: ItemFila, ctx: dict, etapas: list[str]) -> str:
        pesquisa = self.passo("PESQUISA", {"auto": item.auto}, etapas)
        if pesquisa["situacao"] in PESQUISA_SEM_CONTINUACAO:
            situacao, resultado = PESQUISA_SEM_CONTINUACAO[pesquisa["situacao"]]
            raise FimLinha(resultado, situacao=situacao)
        self.exigir_processar(pesquisa, mensagem="Erro na Consulta")
        for chave in ("filial", "situacao_contrato", "situacao_lct"):
            if not pesquisa.get(chave):
                self.falhar("Pesquisa sem campos necessários", parar=True, motivo="RETORNO_INVALIDO")

        dados = self.passo("CLASSIFICACAO", {k: pesquisa[k] for k in ("filial", "situacao_contrato", "situacao_lct")},
                           etapas)
        self.exigir_processar(dados, mensagem="Erro ao Classificar Faturamento")
        for chave in ("tipo_faturamento", "acao_lct", "filial_emissao", "filial_financeira",
                      "banco_fatura", "tratamento_avulso"):
            ctx[chave] = dados[chave]

        self.exigir_processar(self.passo("DOCUMENTOS", {"auto": item.auto, "placa": str(item.dados.get("placa") or "")},
                                         etapas), mensagem="Documentos não puderam ser lidos")
        self._contrato(ctx, item, etapas)
        self._faturar(ctx, item, etapas)
        return self._boleto_anexo_email(ctx, item, etapas)
