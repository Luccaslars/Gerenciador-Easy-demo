"""Orquestra uma execução de qualquer automação: valida, consulta o histórico, roda a fila e resume.

O mesmo controlador serve a linha de comando e a interface. Ele emite eventos (início, etapa,
fim de linha, pausa, fim) que a interface e o widget flutuante mostram.

**Pausar** e **Parar** só agem entre dois registros: uma operação no sistema nunca fica pela
metade por um clique. A pausa não mexe em histórico nem na planilha.
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .automacoes.base import Ficha
from .nucleo import logs
from .nucleo.config import Config
from .nucleo.diario import Diario
from .nucleo.fluxo import ItemFila, ParadaSolicitada, ResultadoLinha, ResultadoLote
from .nucleo.planilha import PlanilhaResultado, ler_planilha


class FilaBloqueada(RuntimeError):
    """Existe pendência de recuperação de uma execução anterior, ou a fila não pode começar."""


@dataclass
class Evento:
    tipo: str            # inicio | linha_inicio | etapa | linha_fim | pausado | retomado | fim
    dados: dict[str, Any] = field(default_factory=dict)


class Controle:
    """Pedidos do operador, atendidos entre dois registros."""

    def __init__(self) -> None:
        self._parar, self._pausado = threading.Event(), threading.Event()

    def pausar(self) -> None:
        self._pausado.set()

    def continuar(self) -> None:
        self._pausado.clear()

    def parar(self) -> None:
        self._parar.set()
        self._pausado.clear()

    @property
    def pausado(self) -> bool:
        return self._pausado.is_set()

    @property
    def parada_pedida(self) -> bool:
        return self._parar.is_set()

    def aguardar(self, ao_pausar: Callable[[], None], ao_retomar: Callable[[], None]) -> None:
        if self._pausado.is_set() and not self._parar.is_set():
            ao_pausar()
            while self._pausado.is_set() and not self._parar.is_set():
                time.sleep(0.1)
            if not self._parar.is_set():
                ao_retomar()
        if self._parar.is_set():
            raise ParadaSolicitada


@dataclass
class Resumo:
    automacao: str
    planilha: str
    log: str
    lote: ResultadoLote | None
    contagem: dict[str, int] = field(default_factory=dict)
    duracao_s: float = 0.0
    minutos_manuais_por_item: float = 6
    minutos_automacao_por_item: float = 0.0

    @property
    def concluidas(self) -> int:
        return self.contagem.get("Concluída", 0)

    @property
    def minutos_economizados(self) -> float:
        """Tempo economizado nas linhas concluídas: (tempo à mão − tempo da automação) por item."""
        return self.concluidas * max(self.minutos_manuais_por_item - self.minutos_automacao_por_item, 0.0)


def pendencias(cfg: Config) -> list[tuple[str, str, str, str]]:
    d = Diario(cfg.banco)
    try:
        return d.pendencias()
    finally:
        d.fechar()


def executar(ficha: Ficha, planilha_entrada: Path, cfg: Config, *, parametros: dict[str, str] | None = None,
             aba: str | None = None, selecionadas: set[int] | None = None, limite: int | None = None,
             controle: Controle | None = None, eventos: Callable[[Evento], None] | None = None,
             console: bool = True, repetir: set[int] | None = None,
             esperadas: dict[int, tuple] | None = None) -> Resumo:
    """`repetir`: linhas já processadas que a pessoa mandou rodar de novo. `esperadas`: assinatura de cada linha
    marcada como a tela mostrou; se o arquivo mudou nessas linhas, a fila inteira não começa."""
    from playwright.sync_api import sync_playwright

    emitir = eventos or (lambda e: None)
    controle = controle or Controle()
    parametros = dict(parametros or {})
    erros = ficha.validar_parametros(parametros)
    if erros:
        raise FilaBloqueada(" ".join(erros))

    cfg.preparar_pastas()
    log, arquivo_log = logs.configurar(cfg.pasta_logs, console=console)
    inicio = time.perf_counter()
    diario = Diario(cfg.banco, automacao=ficha.chave)
    try:
        pend = diario.pendencias()
        if pend:
            lista = ", ".join(f"{a} {auto} ({e})" for a, auto, e, _ in pend)
            raise FilaBloqueada(
                f"Fila bloqueada: há registros aguardando conferência de uma execução anterior: {lista}. "
                "Confira no sistema e rode:  python -m gerenciador conferir <AUTO> \"o que foi verificado\"")

        if esperadas:
            atuais = {ln.linha: ln.assinatura(ficha.perfil.coluna_resultado)
                      for ln in ler_planilha(Path(planilha_entrada), ficha.perfil, aba).linhas}
            mudaram = sorted(n for n, a in esperadas.items() if atuais.get(n) != a)
            if mudaram:
                raise FilaBloqueada("A planilha mudou depois de aberta, nas linhas marcadas: "
                                    f"{', '.join(map(str, mudaram[:10]))}. Nada foi executado; abra o arquivo de novo.")
        planilha = PlanilhaResultado(Path(planilha_entrada), cfg.pasta_resultados, ficha.perfil, ficha.status(),
                                     aba=aba, selecionadas=selecionadas, repetir=repetir)
        diario.registrar_fila(Path(planilha_entrada), planilha.saida)
        fila: list[ItemFila] = []
        for ln in planilha.aptas():
            if diario.pode_repetir(ln.auto):
                fila.append(ln.item())
            else:  # defesa extra: pendências já bloqueiam a fila inteira acima
                planilha.marcar(ln.linha, "Já processado", f"Aguardando conferência ({diario.estado(ln.auto)})")
        if limite:
            fila = fila[:limite]
        log.info(f"{ficha.nome}: {len(fila)} linhas na fila · resultado em {planilha.saida}",
                 extra={"automacao": ficha.chave})
        emitir(Evento("inicio", {"total": len(fila), "saida": str(planilha.saida), "automacao": ficha.nome}))
        indice = {"n": 0}

        def antes(item: ItemFila) -> None:
            controle.aguardar(lambda: emitir(Evento("pausado")), lambda: emitir(Evento("retomado")))
            indice["n"] += 1
            diario.iniciar(item.auto)  # marcado ANTES de começar: se o processo cair, a próxima fila não começa
            emitir(Evento("linha_inicio", {"auto": item.auto, "linha": item.linha, "indice": indice["n"]}))

        def passo(item: ItemFila, etapa: str) -> None:
            emitir(Evento("etapa", {"auto": item.auto, "etapa": etapa}))

        def depois(r: ResultadoLinha) -> None:
            estado = diario.concluir(r)
            status = ficha.status().get(r.situacao, "Erro")
            nivel = logging.INFO if r.situacao in ("PROCESSAR", "JA_FEITO") else logging.WARNING
            tipo = f" [{r.info['tipo_faturamento']}]" if r.info.get("tipo_faturamento") else ""
            log.log(nivel, f"{status}{tipo}: {r.resultado_planilha}",
                    extra={"automacao": ficha.chave, "ait": r.auto, "linha": r.linha, "status": r.situacao,
                           "detalhe": r.detalhe,
                           "etapa": r.etapa_erro, "info": r.info, "estado_diario": estado,
                           "etapas": " > ".join(r.etapas)})
            emitir(Evento("linha_fim", {"auto": r.auto, "linha": r.linha, "status": status,
                                        "resultado": r.resultado_planilha, "situacao": r.situacao,
                                        "detalhe": r.detalhe,
                                        "interromper": r.interromper_lote}))

        lote: ResultadoLote
        if not fila:
            lote = ResultadoLote((), False, "FILA_VAZIA")
        else:
            with sync_playwright() as pw:
                executor = ficha.criar_executor(pw, cfg, parametros)
                try:
                    fluxo = ficha.fluxo(executor, planilha, apos_linha=depois, antes_linha=antes, ao_passo=passo,
                                        parametros=parametros)
                    fluxo.autos_da_planilha = frozenset(
                        a for ln in planilha.linhas for a in (ln.auto, str(ln.dados.get("originaria") or "")) if a)
                    lote = fluxo.executar_lote(tuple(fila))
                finally:
                    executor.fechar()

        if lote.interrompido:
            nivel = logging.INFO if lote.motivo == "PARADA_SOLICITADA" else logging.ERROR
            log.log(nivel, f"Fila interrompida: {lote.motivo}. {lote.detalhe}".strip(),
                    extra={"automacao": ficha.chave})
        try:
            planilha.gravar_resumo(f"Gerenciador Easy (demo) · {ficha.nome}", lote.motivo)
        except Exception:  # noqa: BLE001 - o resumo é um extra: a cópia já está gravada
            log.warning("Não foi possível gravar a aba de resumo.")
        resumo = Resumo(ficha.nome, str(planilha.saida), str(arquivo_log), lote, planilha.contagem(),
                        time.perf_counter() - inicio,
                        ficha.minutos_manuais or cfg.minutos_manuais_por_item, ficha.minutos_automacao)
        emitir(Evento("fim", {"resumo": resumo}))
        return resumo
    finally:
        diario.fechar()
