"""Sequência do faturamento, independente de navegador e de Excel.

As operações chegam injetadas: um `Executor` roda cada etapa e devolve um dicionário,
e um `Destino` confere e grava o resultado de cada linha. Assim a mesma sequência
roda contra o sistema real, contra o portal de demonstração ou contra executores
falsos nos testes.

    PREPARACAO (uma vez)
    por linha:  PESQUISA → CLASSIFICACAO → CONTRATO → FATURAMENTO
                → GERAR_BOLETO → SALVAR_PDF → FINALIZAR_BOLETO → ANEXO → EMAIL
                → GRAVAR_RESULTADO [→ RECUPERAR_AMBIENTE se houve Erro ou Verificar]

Princípio de segurança: a sequência NÃO repete ações. Três desfechos para uma falha:

- Erro: nada foi alterado no sistema (pesquisa, classificação, contrato recusado
  antes de salvar). A linha pode rodar de novo; a fila segue.
- Verificar: o que aconteceu é conhecido, mas pede uma pessoa (Faturamento Manual,
  Contrato não confirmado, fatura incluída e boleto/anexo sem confirmação). Nada é
  repetido sozinho; a fila segue se o ambiente voltar a um estado conhecido.
- Estado incerto: a ação pode ter acontecido e não há como saber (exceção depois de
  um clique com efeito, e-mail sem confirmação). A linha é gravada e a fila inteira
  para, esperando conferência humana. Repetir às cegas pode lançar em dobro, faturar
  em dobro ou mandar dois e-mails ao cliente.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Callable, Protocol


@dataclass(frozen=True)
class ItemFila:
    linha: int
    auto: str
    placa: str
    codigo: str


@dataclass(frozen=True)
class ConfirmacaoResultado:
    linha: int
    confirmado: bool


class Executor(Protocol):
    def executar(self, etapa: str, parametros: dict[str, str]) -> dict[str, Any]: ...


class Destino(Protocol):
    def conferir(self, item: ItemFila) -> bool: ...
    def registrar(self, item: ItemFila, resultado: str, situacao: str, etapas: tuple[str, ...]) -> ConfirmacaoResultado: ...


@dataclass(frozen=True)
class ResultadoLinha:
    linha: int
    auto: str
    situacao: str
    resultado_planilha: str
    etapas: tuple[str, ...] = ()
    resultado_registrado: bool = False
    interromper_lote: bool = False
    motivo_interrupcao: str = ""
    etapa_erro: str = ""
    recuperacao_confirmada: bool | None = None
    tipo_faturamento: str = ""
    fatura: str = ""


@dataclass(frozen=True)
class ResultadoLote:
    linhas: tuple[ResultadoLinha, ...]
    interrompido: bool
    motivo: str
    detalhe: str = ""


class _FimLinha(Exception):
    def __init__(self, mensagem: str, *, situacao: str = "ERRO", parar: bool = False, motivo: str = ""):
        super().__init__(mensagem)
        self.mensagem, self.situacao, self.parar, self.motivo = mensagem, situacao, parar, motivo


# Resultados da pesquisa que encerram a linha sem faturar
PESQUISA_SEM_CONTINUACAO = {
    "SEM_REGISTRO": ("NAO_ENCONTRADO", "Verificar Cadastro"),
    "MULTIPLO": ("MAIS_DE_UM_RESULTADO", "Mais de um Resultado"),
    "JA_FATURADO": ("JA_FATURADO", "Já Faturado"),
    "JA_FATURADO_LOTE": ("JA_FATURADO", "Avulso Faturado em Lote"),
    "BOLETO_TITULO": ("ERRO", "Boleto Titulo"),
    # Todas as linhas do Auto na grade estão canceladas (cadastro refeito): nada a faturar
    "MULTA_CANCELADA": ("MULTA_CANCELADA", "Multa Cancelada"),
    # Sessão expirada ou sistema fora do ar durante a pesquisa (só leitura): a recuperação
    # refaz o login e a fila segue
    "CONEXAO_PERDIDA": ("CONEXAO_PERDIDA", "Conexão Perdida | etapa PESQUISA"),
}
# Etapas que só leem/decidem: uma falha nelas não deixa nada pela metade no sistema
SEM_EFEITO = {"CLASSIFICACAO"}
# Faturamento PADRÃO que não dá para fazer pela automação: nada foi faturado e a linha
# vai para uma pessoa. Antes havia um "plano B" (refazer como AVULSO cancelando o
# lançamento no contrato); ele foi retirado porque mandava para o avulso casos que
# precisavam de análise humana.
FATURAMENTO_MANUAL = {
    "CLIENTE_NAO_ENCONTRADO": "cliente sem registro no faturamento",
    "AUTO_NAO_ENCONTRADO_FATURA": "Auto não aparece na lista de itens do cliente",
}


class FluxoFaturamento:
    def __init__(self, executor: Executor, destino: Destino,
                 apos_linha: Callable[[ResultadoLinha], None] | None = None,
                 antes_linha: Callable[[ItemFila], None] | None = None):
        self.executor, self.destino = executor, destino
        self.apos_linha, self.antes_linha = apos_linha, antes_linha

    # ------------------------------------------------------------------ passo
    @staticmethod
    def _falhar(mensagem: str, *, parar: bool = False, motivo: str = "") -> None:
        raise _FimLinha(mensagem, parar=parar, motivo=motivo)

    def _passo(self, etapa: str, parametros: dict[str, str], etapas: list[str], *,
               verificar_se_interromper: bool = False) -> dict:
        etapas.append(etapa)
        try:
            dados = self.executor.executar(etapa, dict(parametros))
        except Exception:
            # Uma exceção no meio de uma etapa com efeito não diz se a ação aconteceu.
            self._falhar("Falha de execução | Conferir estado antes de repetir",
                         parar=etapa not in SEM_EFEITO, motivo="EXECUCAO_INDETERMINADA")
        if not isinstance(dados, dict) or not isinstance(dados.get("situacao"), str):
            self._falhar("Retorno da etapa inválido", parar=True, motivo="RETORNO_INVALIDO")
        codigos = [str(dados.get("resultado", "")), str(dados.get("erro", ""))]
        incerto = any("INDETERMIN" in c or "INCONCLUSIV" in c for c in codigos)
        if dados.get("interromper_lote") is True and not incerto and verificar_se_interromper:
            # O contrato pode ter sido salvo, mas a volta à grade não confirmou o Lcto esperado.
            # Não é repetível (lançaria de novo), e também não é incerto o bastante para parar
            # a fila: vira Verificar e segue se o ambiente for recuperado.
            raise _FimLinha("Contrato não confirmado | conferir Lcto e contrato antes de repetir | "
                            + str(dados.get("resultado_planilha") or ""), situacao="VERIFICAR")
        if incerto or dados.get("interromper_lote") is True:
            self._falhar(dados.get("resultado_planilha") or "Etapa exige conferência antes de repetir",
                         parar=True, motivo="ESTADO_INDETERMINADO" if incerto else "INTERRUPCAO_SOLICITADA")
        return dados

    def _exigir_processar(self, dados: dict, *, mensagem: str, parar: bool = False) -> None:
        if dados["situacao"] != "PROCESSAR":
            if dados["situacao"] != "ERRO":
                self._falhar("Situação da etapa não reconhecida", parar=True, motivo="RETORNO_INVALIDO")
            self._falhar(dados.get("resultado_planilha") or mensagem, parar=parar,
                         motivo="ETAPA_REJEITADA" if parar else "")

    # ------------------------------------------------------------------ blocos
    def _classificar(self, ctx: dict, etapas: list[str]) -> None:
        dados = self._passo("CLASSIFICACAO", {
            "filial": ctx["filial"], "situacao_contrato": ctx["situacao_contrato"],
            "situacao_lct": ctx["situacao_lct"],
        }, etapas)
        self._exigir_processar(dados, mensagem="Erro ao Classificar Faturamento")
        for chave in ("tipo_faturamento", "acao_lct", "filial_emissao", "filial_financeira",
                      "banco_fatura", "tratamento_avulso"):
            ctx[chave] = dados[chave]

    def _contrato(self, ctx: dict, item: ItemFila, etapas: list[str]) -> None:
        dados = self._passo("CONTRATO", {"auto": item.auto, "acao_lct": ctx["acao_lct"]}, etapas,
                            verificar_se_interromper=True)
        self._exigir_processar(dados, mensagem="Falha ao Processar Contrato")
        resultado = dados.get("resultado")
        if resultado == "LCT_LANCADO":
            ctx["lct_lancado_nesta_linha"] = "sim"
        if resultado in {"LCT_LANCADO", "JA_COM_LCT"}:
            ctx["situacao_lct"] = "COM_LCT"
        elif resultado in {"LCT_CANCELADO", "JA_SEM_LCT"}:
            ctx["situacao_lct"] = "SEM_LCT"
        elif resultado != "SEM_ALTERACAO":
            self._falhar("Retorno do contrato não reconhecido", parar=True, motivo="RETORNO_INVALIDO")
        ctx["acao_lct"] = "OK"

    def _faturar(self, ctx: dict, item: ItemFila, etapas: list[str]) -> None:
        dados = self._passo("FATURAMENTO", {
            "auto": item.auto, "codigo_cliente": item.codigo, "tipo_faturamento": ctx["tipo_faturamento"],
            "filial_emissao": ctx["filial_emissao"], "filial_financeira": ctx["filial_financeira"],
            "banco_fatura": ctx["banco_fatura"], "tratamento_avulso": ctx["tratamento_avulso"],
        }, etapas)
        motivo_manual = FATURAMENTO_MANUAL.get(str(dados.get("erro", "")))
        if dados["situacao"] == "ERRO" and ctx["tipo_faturamento"] == "PADRAO" and motivo_manual:
            lct = "; Lcto lançado nesta linha" if ctx.get("lct_lancado_nesta_linha") else ""
            raise _FimLinha(f"Faturamento Manual | {motivo_manual}; nada faturado{lct}", situacao="VERIFICAR")
        self._exigir_processar(dados, mensagem="Falha ao Processar Faturamento")
        fatura = dados.get("fatura")
        if not isinstance(fatura, str) or not fatura.strip():
            raise _FimLinha("Faturamento não confirmado | fatura pode ter sido incluída; conferir antes de repetir",
                            situacao="VERIFICAR")
        ctx["fatura"] = fatura

    def _boleto_anexo_email(self, ctx: dict, item: ItemFila, etapas: list[str]) -> str:
        """Daqui em diante a fatura existe: falha conhecida vira Verificar (ver `_linha`)."""
        p = {"auto": item.auto, "fatura": ctx["fatura"]}
        self._exigir_processar(self._passo("GERAR_BOLETO", p, etapas), mensagem="Falha ao Gerar Boleto")

        pdf = self._passo("SALVAR_PDF", p, etapas)
        if (pdf["situacao"] != "PROCESSAR" or pdf.get("auto") != item.auto or pdf.get("pdf_validado") is not True
                or pdf.get("arquivo_novo_confirmado") is not True or not pdf.get("caminho_pdf")):
            self._falhar("Boleto não confirmado | conferir boleto e enviar manualmente")

        self._exigir_processar(self._passo("FINALIZAR_BOLETO", p, etapas), mensagem="Falha ao Finalizar Boleto")

        anexo = self._passo("ANEXO", {"auto": item.auto, "caminho_boleto": pdf["caminho_pdf"]}, etapas)
        self._exigir_processar(anexo, mensagem="Falha ao Anexar Boleto")
        if anexo.get("resultado") not in {"ANEXO_OK", "JA_ANEXADO"} or anexo.get("boleto_encontrado") is not True:
            self._falhar("Anexo do boleto não confirmado")

        email = self._passo("EMAIL", {"auto": item.auto}, etapas)
        self._exigir_processar(email, mensagem="Falha no Email")
        if email.get("resultado") != "EMAIL_OK" or email.get("email_enviado") is not True:
            self._falhar("Envio de e-mail não confirmado", parar=True, motivo="EMAIL_NAO_CONFIRMADO")
        return email.get("resultado_planilha") or "Boleto Gerado e Enviado"

    # ------------------------------------------------------------------ linha
    def _linha(self, item: ItemFila) -> ResultadoLinha:
        etapas: list[str] = []
        ctx: dict[str, str] = {"fatura": "", "tipo_faturamento": ""}
        situacao, resultado, parar, motivo = "ERRO", "", False, ""
        try:
            if self.destino.conferir(item) is not True:
                return ResultadoLinha(item.linha, item.auto, "ERRO", "Linha não corresponde à leitura",
                                      interromper_lote=True, motivo_interrupcao="LINHA_ALTERADA")
            pesquisa = self._passo("PESQUISA", {"auto": item.auto}, etapas)
            if pesquisa["situacao"] in PESQUISA_SEM_CONTINUACAO:
                situacao, resultado = PESQUISA_SEM_CONTINUACAO[pesquisa["situacao"]]
                raise _FimLinha(resultado, situacao=situacao)
            self._exigir_processar(pesquisa, mensagem="Erro na Consulta")
            for chave in ("filial", "situacao_contrato", "situacao_lct"):
                if not pesquisa.get(chave):
                    self._falhar("Pesquisa sem campos necessários", parar=True, motivo="RETORNO_INVALIDO")
                ctx[chave] = pesquisa[chave]

            self._classificar(ctx, etapas)
            self._contrato(ctx, item, etapas)
            self._faturar(ctx, item, etapas)
            resultado = self._boleto_anexo_email(ctx, item, etapas)
            situacao = "PROCESSAR"
        except _FimLinha as fim:
            situacao, resultado, parar, motivo = fim.situacao, fim.mensagem, fim.parar, fim.motivo
            if parar:
                # Estado incerto: a linha vira Verificar e a fila para até alguém conferir no sistema.
                situacao = "VERIFICAR"
                resultado = f"Estado incerto | etapa {etapas[-1] if etapas else '?'}; conferir no sistema antes de repetir | {resultado}"
            elif ctx["fatura"] and situacao == "ERRO":
                # Depois da fatura incluída, repetir a linha faturaria de novo: nunca é Erro repetível.
                situacao = "VERIFICAR"
                resultado = f"{resultado} | fatura {ctx['fatura']} incluída; conferir e concluir manualmente"
        except Exception:
            situacao, resultado, parar, motivo = ("VERIFICAR", "Estado incerto | Falha de controle | Conferir estado antes de repetir",
                                                  True, "CONTROLE_INDETERMINADO")

        etapa_erro = etapas[-1] if situacao in ("ERRO", "VERIFICAR") and etapas else ""
        etapas.append("GRAVAR_RESULTADO")
        try:
            confirmacao = self.destino.registrar(item, resultado, situacao, tuple(etapas))
            registrado = confirmacao.linha == item.linha and confirmacao.confirmado is True
        except Exception:
            registrado = False
        base = dict(linha=item.linha, auto=item.auto, situacao=situacao, resultado_planilha=resultado,
                    etapa_erro=etapa_erro, tipo_faturamento=ctx.get("tipo_faturamento", ""), fatura=ctx.get("fatura", ""))
        if not registrado:
            return ResultadoLinha(**base, etapas=tuple(etapas), resultado_registrado=False,
                                  interromper_lote=True, motivo_interrupcao="RESULTADO_NAO_REGISTRADO")

        recuperado = None
        if situacao in ("ERRO", "VERIFICAR", "CONEXAO_PERDIDA") or parar:
            # Depois de qualquer erro, o navegador volta a um estado conhecido. Se não
            # der para confirmar isso, a fila para: o próximo item não pode herdar lixo.
            etapas.append("RECUPERAR_AMBIENTE")
            try:
                retorno = self.executor.executar("RECUPERAR_AMBIENTE", {"auto": item.auto})
                recuperado = retorno.get("situacao") == "PRONTO" and retorno.get("multas_ok") is True
            except Exception:
                recuperado = False
            if not recuperado:
                parar, motivo = True, motivo or "RECUPERACAO_NAO_CONFIRMADA"
        return ResultadoLinha(**base, etapas=tuple(etapas), resultado_registrado=True,
                              interromper_lote=parar, motivo_interrupcao=motivo if parar else "",
                              recuperacao_confirmada=recuperado)

    # ------------------------------------------------------------------ lote
    def executar_lote(self, itens: tuple[ItemFila, ...], *, limite_itens: int | None = None) -> ResultadoLote:
        if len({i.linha for i in itens}) != len(itens) or len({i.auto for i in itens}) != len(itens):
            raise ValueError("Fila com linhas ou Autos repetidos.")
        if not itens:
            return ResultadoLote((), False, "FILA_VAZIA")
        try:
            preparar = self._passo("PREPARACAO", {}, [])
            if preparar["situacao"] != "PRONTO" or preparar.get("avisos_verificados") is not True:
                return ResultadoLote((), True, "PREPARACAO_FALHOU", preparar.get("resultado_planilha", ""))
        except _FimLinha as erro:
            return ResultadoLote((), True, "PREPARACAO_FALHOU", erro.mensagem)

        resultados: list[ResultadoLinha] = []
        fila = itens[:limite_itens] if limite_itens else itens
        for item in fila:
            if self.antes_linha:
                self.antes_linha(item)
            linha = self._linha(item)
            if self.apos_linha:
                try:
                    self.apos_linha(linha)
                except Exception:
                    linha = replace(linha, interromper_lote=True, motivo_interrupcao="REGISTRO_EXECUCAO_NAO_CONFIRMADO")
            resultados.append(linha)
            if linha.interromper_lote:
                return ResultadoLote(tuple(resultados), True, linha.motivo_interrupcao)
        return ResultadoLote(tuple(resultados), False,
                             "LIMITE_ATINGIDO" if len(itens) > len(fila) else "FILA_CONCLUIDA")
