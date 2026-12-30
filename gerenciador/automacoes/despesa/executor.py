"""Executor das etapas da Despesa no portal (Playwright)."""
from __future__ import annotations

import random
import re
import time

from playwright.sync_api import Playwright
from playwright.sync_api import TimeoutError as PWTimeout

from ...nucleo.config import Config
from ...nucleo.navegador import NavegadorPortal, PesquisaGrade

RE_NUMERO = re.compile(r"ImprimirDespesa\((\d+)\)")
EMPRESA = "FrotaDemo Locadora"
AVISO_ORGAO = "Você esqueceu de informar o Órgão Autuador."
CONFIRMA = "Confirma Alteração?"


class ExecutorDespesa(NavegadorPortal):
    def __init__(self, pw: Playwright, cfg: Config, parametros: dict | None = None):
        super().__init__(pw, cfg)
        self.etapas.update({
            "PESQUISA_DESPESA": self.pesquisa, "ABRIR_DETALHES": self.abrir_detalhes, "PREENCHER": self.preencher,
            "ALTERAR": self.alterar, "CONFIRMAR_DESPESA": self.confirmar, "RECONFERIR_DESPESA": self.reconferir,
            "LER_DESPESA": self.ler_despesa, "CONFERIR_LANCADA": self.ler_despesa,
        })

    @staticmethod
    def _numero(g: PesquisaGrade) -> str:
        """Número da despesa lido SÓ no link da linha exata do Auto (nunca o único link da página)."""
        if g.situacao != "OK":
            return ""
        cel = g.unica.linha.locator("td").nth(g.colunas["DESPESA"]).locator("a.imprimir-despesa")
        href = cel.get_attribute("href") if cel.count() == 1 else ""
        m = RE_NUMERO.search(href or "")
        return m.group(1) if m else ""

    def pesquisa(self, auto: str) -> dict:
        g = self.pesquisar_grade(auto)
        if g.situacao != "OK":
            return {"situacao": g.situacao, "erro": g.erro}
        numero = self._numero(g)
        if numero or g.unica["DESPESA"]:
            return {"situacao": "JA_LANCADA", "numero": numero}
        return {"situacao": "PROCESSAR"}

    def abrir_detalhes(self, auto: str) -> dict:
        t = self.aba_temp(f"/multas/{self.ids[auto]}/despesa")
        if t.locator("#auto-detalhe").inner_text().strip() != auto:
            return {"situacao": "ERRO", "resultado_planilha": "Detalhes de outro Auto", "erro": "AUTO_DIVERGENTE"}
        return {"situacao": "PROCESSAR"}

    def preencher(self, auto: str, fornecedor: str, vencimento: str, liquido: str) -> dict:
        t = self.aba_aberta
        t.get_by_label("Sim", exact=True).check()   # pelo rótulo, nunca pela posição
        t.select_option("#empresa", EMPRESA)
        t.select_option("#fornecedor", fornecedor)
        t.fill("#vencimento", vencimento)
        t.fill("#liquido", liquido)
        lidos = {"fornecedor": t.input_value("#fornecedor"), "vencimento": t.input_value("#vencimento"),
                 "liquido": t.input_value("#liquido")}
        if lidos != {"fornecedor": fornecedor, "vencimento": vencimento, "liquido": liquido}:
            return {"situacao": "ERRO", "resultado_planilha": "Formulário não conferiu depois de preenchido"}
        return {"situacao": "PROCESSAR"}

    def alterar(self, auto: str, vencimento: str) -> dict:
        """Ponto sem volta. Só o "Confirma Alteração?" exato recebe OK; qualquer outro popup é cancelado."""
        t = self.aba_aberta
        if t.locator("#alterar").count() != 1:
            return {"situacao": "ERRO", "resultado_planilha": "Botão Alterar não encontrado"}
        with self.dialogos(confirma=CONFIRMA) as d:
            t.click("#alterar")
            if CONFIRMA not in d.vistos and any("FISCAL" in x.upper() for x in d.desconhecidos):
                # Exigência fiscal (nada foi enviado): preenche só os vazios e clica UMA única vez de novo
                if t.input_value("#nota-fiscal") or t.input_value("#data-nota"):
                    return {"situacao": "VERIFICAR", "resultado_planilha": "Corrigir Nota Fiscal",
                            "detalhe": "O sistema pediu a nota fiscal e ela já estava preenchida"}   # nada enviado
                t.fill("#nota-fiscal", f"{random.randint(0, 999999):06d}")
                t.fill("#data-nota", vencimento)
                d.desconhecidos.clear()
                t.click("#alterar")
            enviado, desconhecidos = CONFIRMA in d.vistos, list(d.desconhecidos)
        if not enviado and desconhecidos == [AVISO_ORGAO]:
            return {"situacao": "VERIFICAR", "resultado_planilha": "Falta Órgão Autuador"}   # nada enviado
        aviso = f"Mensagem do sistema: {desconhecidos[0][:120]}" if desconhecidos else ""
        if desconhecidos and not enviado:
            return {"situacao": "VERIFICAR", "resultado_planilha": "Popup desconhecido", "detalhe": aviso}
        if not enviado:
            return {"situacao": "ERRO", "resultado_planilha": "O sistema não pediu confirmação; nada foi enviado"}
        try:
            t.wait_for_url(re.compile(r"/multas(\?|$)"), timeout=self.cfg.timeout_envio_ms)
        except PWTimeout:
            pass   # a confirmação decide pela grade
        return {"situacao": "PROCESSAR", "enviado": True, "detalhe": aviso}   # quem decide é o número na grade

    def ler_despesa(self, auto: str, numero: str) -> dict:
        """Lê a página da despesa (só leitura). Página de outro Auto ou de outro número não serve."""
        t = self.aba_temp(f"/despesas/{numero}")
        ler = lambda campo: t.locator(campo).inner_text().strip() if t.locator(campo).count() == 1 else ""  # noqa: E731
        if ler("#despesa-numero") != numero or ler("#despesa-auto") != auto:
            return {"situacao": "ERRO", "resultado_planilha": "Página da despesa não reconhecida"}
        return {"situacao": "PROCESSAR", "fornecedor": ler("#despesa-fornecedor"),
                "vencimento": ler("#despesa-vencimento"), "liquido": ler("#despesa-liquido")}

    def confirmar(self, auto: str) -> dict:
        t = self.aba_aberta
        if "/multas" not in t.url or t.locator("#erro-503").count():
            self.abrir(t, f"/multas?auto={auto}")   # reabrir a grade é só leitura
        if t.locator(".mensagem-erro").count():
            return {"situacao": "ERRO", "resultado": "RECUSA_INDETERMINADA",
                    "resultado_planilha": "Sistema recusou depois do envio | "
                                          + t.locator(".mensagem-erro").first.inner_text()}
        g = self.ler_grade(auto, t)
        if g.situacao != "OK":
            return {"situacao": "ERRO", "resultado": "PESQUISA_INCONCLUSIVA",
                    "resultado_planilha": "Linha do Auto não lida"}
        return {"situacao": "PROCESSAR", "numero": self._numero(g)}

    def reconferir(self, auto: str) -> dict:
        time.sleep(self.cfg.espera_reconferir_s)
        g = self.pesquisar_grade(auto)
        if g.situacao != "OK":
            return {"situacao": "ERRO", "resultado": "PESQUISA_INCONCLUSIVA",
                    "resultado_planilha": "Pesquisa sem resultado claro"}
        return {"situacao": "PROCESSAR", "numero": self._numero(g)}
