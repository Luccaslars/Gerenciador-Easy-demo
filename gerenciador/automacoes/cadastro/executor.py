"""Executor das etapas do Cadastro de Multas no portal (Playwright)."""
from __future__ import annotations

import time
from collections.abc import Callable

from playwright.sync_api import Page, Playwright
from playwright.sync_api import TimeoutError as PWTimeout

from ...nucleo.config import Config
from ...nucleo.navegador import NavegadorPortal

CONFIRMA = "Confirma Inclusão?"
AVISO_PLACA = "Placa não encontrada no cadastro da frota."


class ExecutorCadastro(NavegadorPortal):
    def __init__(self, pw: Playwright, cfg: Config, parametros: dict | None = None):
        super().__init__(pw, cfg)
        self.etapas.update({
            "PESQUISA_AIT": self.pesquisa_ait, "PESQUISA_ORIGINARIA": self.pesquisa_originaria,
            "ABRIR_INCLUSAO": self.abrir_inclusao, "ABRIR_NIC": self.abrir_nic, "PREENCHER": self.preencher,
            "ANEXAR": self.anexar, "INCLUIR": self.incluir, "CONFIRMAR_CADASTRO": self.confirmar,
        })

    # ------------------------------------------------------------------ pesquisa
    def pesquisa_ait(self, auto: str) -> dict:
        g = self.pesquisar_grade(auto)
        if g.situacao in ("OK", "MULTIPLO"):
            return {"situacao": "JA_CADASTRADA", "placa": g.unica["PLACA"] if g.situacao == "OK" else ""}
        if g.situacao == "SEM_REGISTRO":
            return {"situacao": "PROCESSAR"}
        return {"situacao": g.situacao, "erro": g.erro}

    def pesquisa_originaria(self, originaria: str) -> dict:
        g = self.pesquisar_grade(originaria)
        if g.situacao == "CONEXAO_PERDIDA":
            return {"situacao": "CONEXAO_PERDIDA", "erro": g.erro}
        if g.situacao == "SEM_REGISTRO":
            return {"situacao": "VERIFICAR", "resultado_planilha": "Cadastrar Originária"}
        if g.situacao == "MULTA_CANCELADA":
            return {"situacao": "MULTA_CANCELADA"}
        if g.situacao != "OK":
            return {"situacao": "VERIFICAR", "resultado_planilha": "Conferir Originária"}
        if g.unica.linha.locator(".nic-gerada").count():
            return {"situacao": "VERIFICAR", "resultado_planilha": "Originária com NIC"}
        if g.unica.linha.locator("a.gerar-nic").count() != 1:
            return {"situacao": "VERIFICAR", "resultado_planilha": "Conferir Originária"}
        return {"situacao": "PROCESSAR", "id_origem": g.unica.id, "placa_origem": g.unica["PLACA"]}

    # ------------------------------------------------------------------ telas
    def abrir_inclusao(self) -> dict:
        t = self.aba_temp("/multas/nova")
        if t.locator("#incluir").count() != 1 or t.input_value("#tipo") != "Notificação":
            return {"situacao": "ERRO", "resultado_planilha": "Tela de inclusão fora do esperado"}
        return {"situacao": "PROCESSAR"}

    def abrir_nic(self, id_origem: str) -> dict:
        t = self.aba_temp(f"/multas/{id_origem}/nic")   # aba nova; a aba de Multas fica onde está
        if t.input_value("#tipo") != "NIC":
            return {"situacao": "ERRO", "resultado_planilha": "Tela não veio como NIC"}
        if t.input_value("#multa-origem") != str(id_origem):
            return {"situacao": "ERRO", "resultado_planilha": "Código da multa de origem diferente"}
        return {"situacao": "PROCESSAR"}

    @staticmethod
    def _escolher_orgao(t: Page, codigo: str) -> bool:
        """Escolhe o órgão pelo código INTEIRO antes do " - " ("100" nunca casa com "100100")."""
        opcoes = [o for o in t.locator("#orgao option").all_inner_texts() if o.split(" - ")[0].strip() == codigo]
        if len(opcoes) != 1:
            return False
        t.select_option("#orgao", opcoes[0])
        return True

    def _campo(self, t: Page, seletor: str, valor: str) -> None:
        t.fill(seletor, valor)
        t.dispatch_event(seletor, "change")

    @staticmethod
    def _aguardar_valor(t: Page, seletor: str, desistir: Callable[[], bool] = lambda: False,
                        limite_s: float = 3.0) -> str:
        """Espera o sistema preencher o campo; para antes se `desistir()` (ex.: alerta de placa já veio)."""
        fim = time.monotonic() + limite_s
        while True:
            valor = t.input_value(seletor)
            if valor or desistir() or time.monotonic() >= fim:
                return valor
            t.wait_for_timeout(100)   # deixa os eventos (inclusive o alerta) serem entregues

    def _consultado(self, t, origem: str, alvo: str, parar) -> str:
        """Valor que o sistema preenche a partir de `origem`. A consulta só lê: se falhou no caminho, é refeita."""
        for tentativa in range(3):
            valor = self._aguardar_valor(t, alvo, parar)
            if valor or parar() or tentativa == 2:
                return valor
            t.dispatch_event(origem, "change")
        return ""

    def preencher(self, auto: str, enquadramento: str, orgao: str, nic: bool = False, data: str = "", hora: str = "",
                  placa: str = "", valor: str = "") -> dict:
        t = self.aba_aberta
        with self.dialogos() as d:   # nenhum popup recebe OK aqui
            if nic:
                self._campo(t, "#auto", auto)   # o sistema traz o AIT da originária: escreve por cima
                if t.input_value("#auto") != auto:
                    return {"situacao": "ERRO", "resultado_planilha": "Auto da NIC não ficou no campo"}
                if not t.input_value("#orgao") and not self._escolher_orgao(t, orgao):   # só se veio vazio
                    return {"situacao": "ERRO", "resultado_planilha": "Falta Órgão Autuador"}
                self._campo(t, "#enquadramento", enquadramento)
                self._campo(t, "#valor", valor)
            else:
                self._campo(t, "#data", data)
                self._campo(t, "#hora", hora)
                if not self._escolher_orgao(t, orgao):
                    return {"situacao": "ERRO", "resultado_planilha": "Falta Órgão Autuador"}
                self._campo(t, "#auto", auto)
                self._campo(t, "#enquadramento", enquadramento)
                self._campo(t, "#placa", placa)
                # Empresa é preenchida pelo sistema: conferida, nunca digitada. O alerta de placa encerra a espera.
                empresa = self._consultado(t, "#placa", "#empresa", lambda: AVISO_PLACA in d.vistos)
                if AVISO_PLACA in d.desconhecidos:
                    return {"situacao": "ERRO", "resultado_planilha": "Verificar Placa"}
                if not empresa:
                    return {"situacao": "ERRO", "resultado_planilha": "Dados da placa incompletos"}
            descricao = self._consultado(t, "#enquadramento", "#descricao", lambda: bool(d.desconhecidos))
            if d.desconhecidos:   # nada foi enviado, mas ninguém confirma o que não conhece
                return {"situacao": "VERIFICAR", "resultado_planilha": "Popup desconhecido",
                        "detalhe": f"Mensagem do sistema: {d.desconhecidos[0][:120]}"}
            if not descricao or t.input_value("#valor").strip() in ("", "0,00"):
                return {"situacao": "VERIFICAR",
                        "resultado_planilha": "Enquadramento sem Descrição ou Valor no sistema"}
        return {"situacao": "PROCESSAR"}

    def anexar(self, caminho: str) -> dict:
        t = self.aba_aberta
        try:
            t.set_input_files("#notificacao", caminho)
            ok = t.evaluate("document.querySelector('#notificacao').files.length") == 1
        except Exception:  # noqa: BLE001 - falha ao anexar não impede o cadastro
            ok = False
        return {"situacao": "PROCESSAR" if ok else "ERRO", "resultado_planilha": "" if ok else "Anexar Notificação"}

    def incluir(self, auto: str) -> dict:
        """ÚNICO passo com efeito. Relê o Auto imediatamente antes; só o "Confirma Inclusão?" exato recebe OK."""
        t = self.aba_aberta
        if t.input_value("#auto") != auto or t.locator("#incluir").count() != 1:
            return {"situacao": "ERRO", "resultado_planilha": "Formulário mudou antes do Incluir"}
        with self.dialogos(confirma=CONFIRMA) as d:
            t.click("#incluir")
            enviado, desconhecidos = CONFIRMA in d.vistos, list(d.desconhecidos)
        if not enviado:
            if desconhecidos:   # nada enviado
                return {"situacao": "VERIFICAR", "resultado_planilha": "Popup desconhecido",
                        "detalhe": f"Mensagem do sistema: {desconhecidos[0][:120]}"}
            return {"situacao": "ERRO", "resultado_planilha": "O sistema não pediu confirmação; nada foi enviado"}
        try:   # volta à grade (sucesso) ou o formulário com a recusa do sistema
            t.locator("#tbresult, #sem-registro, .mensagem-erro").first.wait_for(timeout=self.cfg.timeout_envio_ms)
        except PWTimeout:
            pass   # a confirmação decide pela grade
        return {"situacao": "PROCESSAR", "enviado": True}

    def confirmar(self, auto: str, placa: str) -> dict:
        """Confirma Auto e placa exatos na grade de volta (uma linha cancelada antiga não conta).

        Recusa do sistema depois do Incluir é ERRO conhecido (o fluxo transforma em Verificar,
        porque o ponto sem volta já passou). Grade sem a linha exata é estado incerto.
        """
        t = self.aba_aberta
        if t is None or t.is_closed():
            t = self.aba_temp(f"/multas?auto={auto}")
        erros = t.locator(".mensagem-erro")
        if erros.count():
            return {"situacao": "ERRO", "resultado_planilha": "Sistema recusou | " + erros.first.inner_text().strip()}
        if "/multas?auto=" not in t.url or t.locator("#erro-503").count() or self.sessao_perdida(t):
            self.abrir(t, f"/multas?auto={auto}")   # reabrir a grade é só leitura
            if self.sessao_perdida(t):
                return {"situacao": "ERRO", "resultado": "CADASTRO_INDETERMINADO",
                        "resultado_planilha": "Cadastro não confirmado | sessão perdida; conferir no sistema"}
        g = self.ler_grade(auto, t)
        if g.situacao != "OK" or g.unica["PLACA"] != placa:
            return {"situacao": "ERRO", "resultado": "CADASTRO_INDETERMINADO",
                    "resultado_planilha": "Cadastro não confirmado | conferir no sistema se a multa foi incluída"}
        self.fechar_temp()
        return {"situacao": "PROCESSAR"}
