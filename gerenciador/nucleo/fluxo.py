"""Fluxo base: o que vale para qualquer automação, independente de navegador e de Excel.

Cada automação escreve só a sua `sequencia` (as etapas de uma linha). Daqui vêm as regras
comuns: como cada etapa é chamada, o que conta como estado incerto, como a linha é gravada,
quando o ambiente é recuperado e quando a fila para.

As operações chegam injetadas: um `Executor` roda cada etapa e devolve um dicionário, e um
`Destino` confere e grava o resultado de cada linha. Assim a mesma sequência roda contra o
sistema real, contra o portal de demonstração ou contra executores falsos nos testes.

Princípio de segurança: a sequência NÃO repete ações. Três desfechos para uma falha:

- Erro: nada foi alterado no sistema. A linha pode rodar de novo; a fila segue.
- Verificar: o que aconteceu é conhecido, mas pede uma pessoa. Nada é repetido sozinho; a
  fila segue se o ambiente voltar a um estado conhecido. Depois do ponto sem volta da
  automação (fatura incluída, cadastro enviado, despesa alterada), um erro nunca é Erro
  repetível: vira Verificar.
- Estado incerto: a ação pode ter acontecido e não há como saber (exceção depois de um
  clique com efeito, envio sem confirmação). A linha é gravada como Verificar e a fila
  inteira para, esperando conferência humana.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, Protocol


@dataclass(frozen=True)
class ItemFila:
    linha: int
    auto: str
    dados: dict[str, Any] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class ConfirmacaoResultado:
    linha: int
    confirmado: bool


class Executor(Protocol):
    def executar(self, etapa: str, parametros: dict[str, Any]) -> dict[str, Any]: ...


class Destino(Protocol):
    def conferir(self, item: ItemFila) -> bool: ...
    def registrar(self, item: ItemFila, resultado: str, situacao: str,
                  etapas: tuple[str, ...], detalhe: str = "", complemento: str = "") -> ConfirmacaoResultado: ...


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
    info: dict[str, str] = field(default_factory=dict, compare=False)
    detalhe: str = ""      # explicação curta: o balão da tela e o começo da coluna Detalhe
    complemento: str = ""  # vai depois do Status na planilha ("Já lançada <fornecedor> <vencimento> <valor>")


@dataclass(frozen=True)
class ResultadoLote:
    linhas: tuple[ResultadoLinha, ...]
    interrompido: bool
    motivo: str
    detalhe: str = ""


class FimLinha(Exception):  # noqa: N818 - não é um erro: é o fim normal de uma linha
    """`conhecido=True` com `parar`: a fila para, mas se sabe o que houve (o Resultado não vira "Estado incerto")."""

    def __init__(self, mensagem: str, *, situacao: str = "ERRO", parar: bool = False, motivo: str = "",
                 detalhe: str = "", complemento: str = "", conhecido: bool = False):
        super().__init__(mensagem)
        self.mensagem, self.situacao, self.parar, self.motivo = mensagem, situacao, parar, motivo
        self.detalhe, self.complemento, self.conhecido = detalhe, complemento, conhecido


class ParadaSolicitada(Exception):  # noqa: N818
    """Levantada por `antes_linha` quando o operador pediu Parar: a fila acaba entre dois registros."""


# Situações que terminam a linha sem nada feito no sistema e sem precisar recuperar o ambiente
SEM_RECUPERACAO = {"PROCESSAR", "JA_FEITO", "NAO_ENCONTRADO", "MAIS_DE_UM_RESULTADO", "MULTA_CANCELADA"}
# Códigos que dizem "não dá para saber o que aconteceu"
MARCAS_INCERTO = ("INDETERMIN", "INCONCLUSIV")


class FluxoBase:
    nome = "base"
    #: etapas que só leem/decidem: uma exceção nelas não deixa nada pela metade
    sem_efeito: frozenset[str] = frozenset()

    def __init__(self, executor: Executor, destino: Destino,
                 apos_linha: Callable[[ResultadoLinha], None] | None = None,
                 antes_linha: Callable[[ItemFila], None] | None = None,
                 ao_passo: Callable[[ItemFila, str], None] | None = None,
                 parametros: dict[str, Any] | None = None):
        self.executor, self.destino = executor, destino
        self.parametros = dict(parametros or {})
        self.apos_linha, self.antes_linha, self.ao_passo = apos_linha, antes_linha, ao_passo
        self._item: ItemFila | None = None
        #: todos os Autos da planilha, e não só os da fila (o Cadastro confere os nomes dos PDFs contra eles)
        self.autos_da_planilha: frozenset[str] = frozenset()

    # ------------------------------------------------------------------ o que cada automação escreve
    def sequencia(self, item: ItemFila, ctx: dict, etapas: list[str]) -> str:
        """Roda as etapas de uma linha e devolve o Resultado de sucesso; termina antes com `FimLinha`."""
        raise NotImplementedError

    def mensagem_interrupcao(self, etapa: str, dados: dict) -> str:
        """Texto da linha quando uma etapa pede conferência sem estado incerto."""
        detalhe = dados.get("resultado_planilha") or ""
        return f"Conferir no sistema antes de repetir | etapa {etapa} | {detalhe}".rstrip(" |")

    def mensagem_depois_do_efeito(self, ctx: dict, mensagem: str) -> str:
        return f"{mensagem} | {ctx.get('efeito', 'ação')} feita; conferir e concluir manualmente"

    def info(self, ctx: dict) -> dict[str, str]:
        """Dados extras da linha para log e interface (ex.: número da fatura)."""
        return {}

    # ------------------------------------------------------------------ passo
    @staticmethod
    def falhar(mensagem: str, *, parar: bool = False, motivo: str = "", situacao: str = "ERRO") -> None:
        raise FimLinha(mensagem, parar=parar, motivo=motivo, situacao=situacao)

    def passo(self, etapa: str, parametros: dict[str, Any], etapas: list[str]) -> dict:
        etapas.append(etapa)
        if self.ao_passo and self._item is not None:
            self.ao_passo(self._item, etapa)
        try:
            dados = self.executor.executar(etapa, dict(parametros))
        except Exception:
            # Uma exceção no meio de uma etapa com efeito não diz se a ação aconteceu.
            self.falhar("Falha de execução | Conferir estado antes de repetir",
                        parar=etapa not in self.sem_efeito, motivo="EXECUCAO_INDETERMINADA")
        if not isinstance(dados, dict) or not isinstance(dados.get("situacao"), str):
            self.falhar("Retorno da etapa inválido", parar=True, motivo="RETORNO_INVALIDO")
        codigos = [str(dados.get("resultado", "")), str(dados.get("erro", ""))]
        incerto = any(marca in c for c in codigos for marca in MARCAS_INCERTO)
        if incerto:
            self.falhar(dados.get("resultado_planilha") or "Etapa sem confirmação",
                        parar=True, motivo="ESTADO_INDETERMINADO")
        if dados.get("interromper_lote") is True:
            # A etapa pede conferência, mas sabe o que aconteceu: Verificar, e a fila segue
            # se o ambiente for recuperado. Nunca vira Erro repetível.
            raise FimLinha(self.mensagem_interrupcao(etapa, dados), situacao="VERIFICAR")
        return dados

    def exigir_processar(self, dados: dict, *, mensagem: str) -> None:
        if dados["situacao"] == "VERIFICAR":   # a etapa sabe que nada foi feito, mas pede uma pessoa
            raise FimLinha(dados.get("resultado_planilha") or mensagem, situacao="VERIFICAR",
                           detalhe=str(dados.get("detalhe") or ""))
        if dados["situacao"] != "PROCESSAR":
            if dados["situacao"] != "ERRO":
                self.falhar("Situação da etapa não reconhecida", parar=True, motivo="RETORNO_INVALIDO")
            self.falhar(dados.get("resultado_planilha") or mensagem)

    # ------------------------------------------------------------------ linha
    def _linha(self, item: ItemFila) -> ResultadoLinha:
        etapas: list[str] = []
        ctx: dict[str, Any] = {}
        situacao, resultado, parar, motivo = "ERRO", "", False, ""
        detalhe = complemento = ""
        self._item = item
        try:
            if self.destino.conferir(item) is not True:
                return ResultadoLinha(item.linha, item.auto, "ERRO", "Linha não corresponde à leitura",
                                      interromper_lote=True, motivo_interrupcao="LINHA_ALTERADA")
            resultado = self.sequencia(item, ctx, etapas)
            situacao = "PROCESSAR"
        except FimLinha as fim:
            situacao, resultado, parar, motivo = fim.situacao, fim.mensagem, fim.parar, fim.motivo
            detalhe, complemento = fim.detalhe, fim.complemento
            if parar and not fim.conhecido:
                # Estado incerto: a linha vira Verificar e a fila para até alguém conferir no sistema.
                situacao = "VERIFICAR"
                resultado = (f"Estado incerto | etapa {etapas[-1] if etapas else '?'}; "
                             f"conferir no sistema antes de repetir | {resultado}")
            elif ctx.get("efeito") and situacao == "ERRO":
                # Depois do ponto sem volta, repetir a linha faria a ação de novo: nunca é Erro repetível.
                situacao, resultado = "VERIFICAR", self.mensagem_depois_do_efeito(ctx, resultado)
        except Exception:
            situacao, resultado, parar, motivo = ("VERIFICAR", "Estado incerto | Falha de controle | "
                                                  "Conferir estado antes de repetir", True, "CONTROLE_INDETERMINADO")

        detalhe = ". ".join(x.rstrip(".") for x in (detalhe, str(ctx.get("detalhe") or "")) if x)
        etapa_erro = etapas[-1] if situacao not in ("PROCESSAR", "JA_FEITO") and etapas else ""
        etapas.append("GRAVAR_RESULTADO")
        try:
            confirmacao = self.destino.registrar(item, resultado, situacao, tuple(etapas), detalhe, complemento)
            registrado = confirmacao.linha == item.linha and confirmacao.confirmado is True
        except Exception:
            registrado = False
        info = self.info(ctx)
        if not registrado:
            return ResultadoLinha(item.linha, item.auto, situacao, resultado, etapa_erro=etapa_erro, info=info,
                                  etapas=tuple(etapas), resultado_registrado=False, detalhe=detalhe,
                                  interromper_lote=True, motivo_interrupcao="RESULTADO_NAO_REGISTRADO")

        recuperado = None
        if situacao not in SEM_RECUPERACAO or parar:
            # Depois de uma falha, o navegador volta a um estado conhecido. Se não der para
            # confirmar isso, a fila para: o próximo item não pode herdar uma tela suja.
            etapas.append("RECUPERAR_AMBIENTE")
            if self.ao_passo:
                self.ao_passo(item, "RECUPERAR_AMBIENTE")
            try:
                retorno = self.executor.executar("RECUPERAR_AMBIENTE", {"auto": item.auto})
                recuperado = retorno.get("situacao") == "PRONTO" and retorno.get("multas_ok") is True
            except Exception:
                recuperado = False
            if not recuperado:
                parar, motivo = True, motivo or "RECUPERACAO_NAO_CONFIRMADA"
        return ResultadoLinha(item.linha, item.auto, situacao, resultado, etapa_erro=etapa_erro, info=info,
                              etapas=tuple(etapas), resultado_registrado=True,
                              interromper_lote=parar, motivo_interrupcao=motivo if parar else "",
                              recuperacao_confirmada=recuperado, detalhe=detalhe, complemento=complemento)

    # ------------------------------------------------------------------ lote
    def executar_lote(self, itens: tuple[ItemFila, ...], *, limite_itens: int | None = None) -> ResultadoLote:
        if len({i.linha for i in itens}) != len(itens) or len({i.auto for i in itens}) != len(itens):
            raise ValueError("Fila com linhas ou Autos repetidos.")
        if not itens:
            return ResultadoLote((), False, "FILA_VAZIA")
        self.autos_da_planilha = self.autos_da_planilha or frozenset(i.auto for i in itens)
        try:
            preparar = self.passo("PREPARACAO", {}, [])
            if preparar["situacao"] != "PRONTO" or preparar.get("avisos_verificados") is not True:
                return ResultadoLote((), True, "PREPARACAO_FALHOU", preparar.get("resultado_planilha", ""))
        except FimLinha as erro:
            return ResultadoLote((), True, "PREPARACAO_FALHOU", erro.mensagem)

        resultados: list[ResultadoLinha] = []
        fila = itens[:limite_itens] if limite_itens else itens
        for item in fila:
            if self.antes_linha:
                try:
                    self.antes_linha(item)  # pausa e parada: só aqui, entre dois registros
                except ParadaSolicitada:
                    return ResultadoLote(tuple(resultados), True, "PARADA_SOLICITADA")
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
