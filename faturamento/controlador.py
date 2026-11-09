"""Orquestra uma execução: valida a planilha, consulta o diário, roda a fila e resume."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import logs
from .config import Config
from .diario import Diario
from .fluxo import FluxoFaturamento, ItemFila, ResultadoLinha, ResultadoLote
from .planilha import STATUS_DA_SITUACAO, PlanilhaResultado


class FilaBloqueada(RuntimeError):
    """Existe pendência de recuperação de uma execução anterior."""


@dataclass
class Resumo:
    planilha: str
    log: str
    lote: ResultadoLote | None
    contagem: dict[str, int] = field(default_factory=dict)
    duracao_s: float = 0.0
    minutos_manuais_por_item: float = 6

    @property
    def concluidas(self) -> int:
        return self.contagem.get("Concluída", 0)


def executar(planilha_entrada: Path, cfg: Config, limite: int | None = None) -> Resumo:
    from playwright.sync_api import sync_playwright

    from .portal import ExecutorPortal

    cfg.preparar_pastas()
    log, arquivo_log = logs.configurar(cfg.pasta_logs)
    inicio = time.perf_counter()
    diario = Diario(cfg.banco)
    try:
        pendencias = diario.pendencias()
        if pendencias:
            lista = ", ".join(f"{a} ({e})" for a, e, _ in pendencias)
            raise FilaBloqueada(
                f"Fila bloqueada: há Autos aguardando conferência de uma execução anterior: {lista}. "
                "Confira no sistema e rode:  python -m faturamento conferir <AUTO> \"o que foi verificado\"")

        planilha = PlanilhaResultado(Path(planilha_entrada), cfg.pasta_saida)
        fila: list[ItemFila] = []
        for ln in planilha.aptas():
            if diario.pode_repetir(ln.auto):
                fila.append(ln.item())
            else:
                planilha.marcar(ln.linha, "Já processado", f"Auto já passou pela automação ({diario.estado(ln.auto)})")
        nao_aptas = len(planilha.linhas) - len(planilha.aptas())
        log.info(f"{len(fila)} linhas na fila · {nao_aptas} não aptas · resultado em {planilha.saida}")

        def antes(item: ItemFila) -> None:
            diario.iniciar(item.auto)  # marcado ANTES de começar: se o processo cair, o Auto não se repete

        def depois(r: ResultadoLinha) -> None:
            estado = diario.concluir(r)
            nivel = logging.INFO if r.situacao in ("PROCESSAR", "JA_FATURADO") else logging.WARNING
            tipo = f" [{r.tipo_faturamento}]" if r.tipo_faturamento else ""
            if "RECLASSIFICACAO_AVULSO" in r.etapas:
                tipo += " (Registro Inexistente no PADRÃO → refeito como AVULSO)"
            log.log(nivel, f"{STATUS_DA_SITUACAO.get(r.situacao, 'Erro')}{tipo}: {r.resultado_planilha}",
                    extra={"ait": r.auto, "linha": r.linha, "status": r.situacao, "etapa": r.etapa_erro,
                           "fatura": r.fatura, "tipo": r.tipo_faturamento, "estado_diario": estado,
                           "etapas": " > ".join(r.etapas)})

        with sync_playwright() as pw:
            executor = ExecutorPortal(pw, cfg)
            try:
                lote = FluxoFaturamento(executor, planilha, apos_linha=depois, antes_linha=antes) \
                    .executar_lote(tuple(fila), limite_itens=limite)
            finally:
                executor.fechar()

        if lote.interrompido:
            log.error(f"Fila interrompida: {lote.motivo}. {lote.detalhe}".strip())
        contagem: dict[str, int] = {}
        for ln in planilha.ws.iter_rows(min_row=2, min_col=planilha.col_status, max_col=planilha.col_status, values_only=True):
            if ln[0]:
                contagem[ln[0]] = contagem.get(ln[0], 0) + 1
        return Resumo(str(planilha.saida), str(arquivo_log), lote, contagem, time.perf_counter() - inicio,
                      cfg.minutos_manuais_por_item)
    finally:
        diario.fechar()
