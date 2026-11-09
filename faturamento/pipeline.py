"""Orquestração: cada item da planilha atravessa uma sequência fixa de etapas.

    Pesquisar Auto → Ler Auto → Classificar → Processar Contrato → Início da Fatura
    → Formulário Padrão/Avulso → Gerar Boleto → Anexar Boleto → Enviar E-mail → Gravar Resultado

Regras de controle de estado:
- se uma etapa falha, as seguintes NÃO rodam para aquele item (nada de anexar boleto
  de uma fatura que não foi criada);
- erro transitório  -> a etapa é repetida com espera crescente (backoff);
- pendência/regra   -> o item vai para análise humana, sem novas tentativas;
- já faturado       -> o item é pulado, sem erro;
- qualquer falha    -> print da tela como evidência + o navegador volta a um estado conhecido
  para o próximo item não herdar o problema;
- o resultado é gravado na planilha e no SQLite logo após cada item.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from . import email_simulado
from .classificacao import classificar
from .config import Config
from .erros import ErroAutomacao, ErroTransitorio, JaFaturado, Pendencia
from .historico import Historico
from .modelos import Contexto, ItemPlanilha, Resultado, Status, TipoFaturamento
from .planilha import PlanilhaResultado
from .portal import Portal

log = logging.getLogger("faturamento")


@dataclass
class Etapa:
    nome: str
    executar: Callable[[Contexto], None]


def montar_etapas(portal: Portal, cfg: Config) -> list[Etapa]:
    def pesquisar(ctx: Contexto) -> None:
        portal.pesquisar_e_abrir_auto(ctx.item.ait)

    def ler(ctx: Contexto) -> None:
        ctx.auto = portal.ler_auto(ctx.item.ait)
        if ctx.auto.status_portal == "FATURADO":
            raise JaFaturado("Auto já consta como FATURADO no portal.")

    def classificar_faturamento(ctx: Contexto) -> None:
        ctx.classificacao = classificar(ctx.auto)

    def processar_contrato(ctx: Contexto) -> None:
        c = ctx.classificacao.contrato
        if not c.email or "@" not in c.email:
            raise Pendencia(f"Contrato {c.numero} sem e-mail válido para envio do boleto.")
        if ctx.classificacao.tipo is TipoFaturamento.AVULSO and not c.documento:
            raise Pendencia(f"Locação {c.numero} sem CPF/CNPJ do responsável.")

    def iniciar_fatura(ctx: Contexto) -> None:
        portal.iniciar_fatura(ctx.item.ait)

    def formulario(ctx: Contexto) -> None:
        ctx.fatura = portal.preencher_formulario(ctx)

    def gerar_boleto(ctx: Contexto) -> None:
        ctx.boleto_pdf = portal.gerar_boleto(ctx)

    def anexar_boleto(ctx: Contexto) -> None:
        portal.anexar_boleto(ctx)

    def enviar_email(ctx: Contexto) -> None:
        ctx.email_eml = email_simulado.enviar(ctx, cfg.pasta_emails)

    return [
        Etapa("Pesquisar Auto", pesquisar),
        Etapa("Ler Auto", ler),
        Etapa("Classificar Faturamento", classificar_faturamento),
        Etapa("Processar Contrato", processar_contrato),
        Etapa("Início da Fatura", iniciar_fatura),
        Etapa("Formulário Padrão/Avulso", formulario),
        Etapa("Gerar Boleto", gerar_boleto),
        Etapa("Anexar Boleto", anexar_boleto),
        Etapa("Enviar E-mail", enviar_email),
    ]


def executar_etapa(etapa: Etapa, ctx: Contexto, cfg: Config) -> None:
    """Executa uma etapa repetindo-a apenas em caso de erro transitório."""
    ctx.etapa_atual = etapa.nome
    for tentativa in range(1, cfg.max_tentativas + 1):
        ctx.tentativas[etapa.nome] = tentativa
        try:
            etapa.executar(ctx)
            return
        except ErroTransitorio as exc:
            if tentativa == cfg.max_tentativas:
                raise ErroAutomacao(f"{exc} (após {tentativa} tentativas)") from exc
            espera = cfg.espera_base_s * 2 ** (tentativa - 1)
            log.warning(f"{exc} — nova tentativa em {espera:.1f}s",
                        extra={"ait": ctx.item.ait, "etapa": etapa.nome, "tentativa": tentativa})
            time.sleep(espera)


def processar_item(item: ItemPlanilha, etapas: list[Etapa], cfg: Config, portal: Portal | None,
                   historico: Historico | None = None) -> Resultado:
    inicio = time.perf_counter()
    ctx = Contexto(item=item)

    def resultado(status: Status, mensagem: str) -> Resultado:
        cls = ctx.classificacao
        return Resultado(linha=item.linha, ait=item.ait, status=status, mensagem=mensagem,
                         tipo=cls.tipo.value if cls else "", fatura=ctx.fatura or "",
                         etapa=ctx.etapa_atual, duracao_s=time.perf_counter() - inicio)

    if historico and (fatura := historico.ja_concluido(item.ait)):
        return Resultado(item.linha, item.ait, Status.JA_FATURADO,
                         f"Já concluído em execução anterior (fatura {fatura}).", fatura=fatura)

    try:
        for etapa in etapas:
            executar_etapa(etapa, ctx, cfg)
        tipo = f" ({ctx.classificacao.tipo.value})" if ctx.classificacao else ""
        return resultado(Status.CONCLUIDO, f"Faturado{tipo}, boleto anexado e e-mail enviado.")
    except JaFaturado as exc:
        return resultado(Status.JA_FATURADO, str(exc))
    except Pendencia as exc:
        return resultado(Status.PENDENCIA, str(exc))
    except Exception as exc:  # noqa: BLE001 — qualquer falha vira ERRO registrado, a fila continua
        msg = str(exc).splitlines()[0][:300]
        if portal:
            evidencia = portal.capturar_tela(cfg.pasta_evidencias / f"{item.ait}_{datetime.now():%H%M%S}.png")
            if evidencia:
                msg += f" [evidência: {evidencia.name}]"
        log.error(msg, extra={"ait": item.ait, "etapa": ctx.etapa_atual})
        return resultado(Status.ERRO, msg)
    finally:
        if portal:
            portal.fechar_aba_auto()


@dataclass
class Resumo:
    resultados: list[Resultado]
    duracao_s: float
    planilha: str
    log: str
    minutos_manuais_por_item: float

    def contar(self, status: Status) -> int:
        return sum(1 for r in self.resultados if r.status is status)

    @property
    def minutos_economizados(self) -> float:
        return self.contar(Status.CONCLUIDO) * self.minutos_manuais_por_item


def executar(planilha_entrada, cfg: Config, limite: int | None = None) -> Resumo:
    from pathlib import Path

    from playwright.sync_api import sync_playwright

    from . import logs

    cfg.preparar_pastas()
    logger, arquivo_log = logs.configurar(cfg.pasta_logs)
    inicio = time.perf_counter()

    # Preparação → Ler Planilha
    planilha = PlanilhaResultado(Path(planilha_entrada), cfg.pasta_saida)
    itens = planilha.itens()[:limite] if limite else planilha.itens()
    historico = Historico(cfg.banco)
    execucao_id = historico.iniciar_execucao(str(planilha_entrada))
    logger.info(f"{len(itens)} itens na fila · resultado em {planilha.saida}")

    resultados: list[Resultado] = []
    with sync_playwright() as pw:
        portal = Portal(pw, cfg)
        try:
            portal.login()
            etapas = montar_etapas(portal, cfg)
            for n, item in enumerate(itens, start=1):
                logger.info(f"Item {n}/{len(itens)}", extra={"ait": item.ait, "linha": item.linha})
                r = processar_item(item, etapas, cfg, portal, historico)
                # Gravar Resultado — linha a linha
                planilha.gravar(r)
                historico.registrar(execucao_id, r)
                resultados.append(r)
                nivel = logging.INFO if r.status in (Status.CONCLUIDO, Status.JA_FATURADO) else logging.WARNING
                logger.log(nivel, f"{r.status.value}: {r.mensagem}",
                           extra={"ait": r.ait, "linha": r.linha, "status": r.status.value,
                                  "duracao_s": round(r.duracao_s, 2), "fatura": r.fatura, "tipo": r.tipo})
                if r.status is Status.ERRO:
                    portal.recuperar()
        finally:
            portal.fechar()
            historico.finalizar_execucao(execucao_id, len(resultados))
            historico.fechar()

    return Resumo(resultados=resultados, duracao_s=time.perf_counter() - inicio, planilha=str(planilha.saida),
                  log=str(arquivo_log), minutos_manuais_por_item=cfg.minutos_manuais_por_item)
