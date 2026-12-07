"""Executor das etapas no portal (Playwright). Todo seletor e clique fica aqui.

Cada etapa devolve um dicionário no mesmo formato que o fluxo espera
(`situacao`, `resultado_planilha`, `resultado`, `erro`...). O fluxo nunca toca no
navegador; se a tela do sistema mudar, só este arquivo muda.

Abas: a aba MULTAS fica fixa (pesquisa). Detalhes, contrato, faturamento e
e-mail abrem numa aba temporária, fechada ao fim de cada linha.

A grade de multas é lida pelo cabeçalho (nome da coluna), não pela posição: se o
sistema ganhar ou trocar uma coluna, a leitura continua certa ou falha avisando.

Repetição: só se repete ABRIR UMA PÁGINA (até 3 vezes, com espera crescente),
porque abrir de novo não altera nada. Cliques que salvam, lançam, faturam ou
enviam nunca são repetidos aqui.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright.sync_api import TimeoutError as PWTimeout

from .config import Config
from .regras import classificar_faturamento

ITEM_AVULSO = {"TAXA": "Taxa Administrativa (+)", "DESCONTO": "Desconto Especial (-)"}
MAX_TENTATIVAS_ABRIR = 3


class PaginaIndisponivel(RuntimeError):
    pass


class ExecutorPortal:
    def __init__(self, pw: Playwright, cfg: Config):
        self.cfg, self.pw = cfg, pw
        self.browser: Browser = pw.chromium.launch(headless=cfg.headless, slow_mo=cfg.lentidao_ms)
        self.context: BrowserContext = self.browser.new_context(viewport={"width": 1280, "height": 860})
        self.context.set_default_timeout(cfg.timeout_ms)
        # Popups podem surgir em qualquer tela, inclusive nas abas novas
        self.context.on("page", lambda p: p.add_locator_handler(
            p.locator("#modal-comunicado"), lambda: p.locator("#fechar-comunicado").click()))
        self.multas: Page = self.context.new_page()
        self.temp: Page | None = None
        self.detalhes_id: dict[str, str] = {}   # auto -> id da linha na grade
        self._pdf_browser: Browser | None = None
        self.etapas = {
            "PREPARACAO": self.preparacao, "PESQUISA": self.pesquisa,
            "CLASSIFICACAO": self.classificacao, "CONTRATO": self.contrato, "FATURAMENTO": self.faturamento,
            "GERAR_BOLETO": self.gerar_boleto, "SALVAR_PDF": self.salvar_pdf,
            "FINALIZAR_BOLETO": self.finalizar_boleto, "ANEXO": self.anexo, "EMAIL": self.email,
            "RECUPERAR_AMBIENTE": self.recuperar_ambiente,
        }

    def executar(self, etapa: str, parametros: dict[str, str]) -> dict[str, Any]:
        return self.etapas[etapa](**parametros)

    # ------------------------------------------------------------------ navegação
    def _url(self, caminho: str) -> str:
        return self.cfg.url_portal.rstrip("/") + caminho

    def _abrir(self, page: Page, caminho: str) -> None:
        """Abre uma página com até 3 tentativas e espera progressiva (1s, 2s)."""
        for tentativa in range(1, MAX_TENTATIVAS_ABRIR + 1):
            try:
                page.goto(self._url(caminho), wait_until="domcontentloaded")
                if not page.locator("#erro-503").count():
                    return
            except PWTimeout:
                pass
            if tentativa < MAX_TENTATIVAS_ABRIR:
                time.sleep(self.cfg.espera_base_s * tentativa)
        raise PaginaIndisponivel(f"Página {caminho} indisponível após {MAX_TENTATIVAS_ABRIR} tentativas")

    def _aba_temp(self, caminho: str) -> Page:
        if self.temp is None or self.temp.is_closed():
            self.temp = self.context.new_page()
        self._abrir(self.temp, caminho)
        return self.temp

    def _fechar_temp(self) -> None:
        if self.temp and not self.temp.is_closed():
            self.temp.close()
        self.temp = None

    def _carregou(self, page: Page) -> None:
        page.wait_for_load_state("domcontentloaded")

    # ------------------------------------------------------------------ etapas
    def _sessao_perdida(self) -> bool:
        return "/login" in self.multas.url or self.multas.locator("#usuario").count() > 0

    def preparacao(self) -> dict:
        p = self.multas
        p.goto(self._url("/login"), wait_until="domcontentloaded")
        p.fill("#usuario", self.cfg.usuario)
        p.fill("#senha", self.cfg.senha)
        p.click("#entrar")
        self._carregou(p)
        if p.locator("#erro-login").count():
            return {"situacao": "ERRO", "resultado_planilha": "Login recusado"}
        self._abrir(p, "/")
        p.locator("#painel-pronto").wait_for()
        return {"situacao": "PRONTO", "avisos_verificados": True}

    def pesquisa(self, auto: str) -> dict:
        p = self.multas
        self._abrir(p, "/multas")
        if self._sessao_perdida():
            return {"situacao": "CONEXAO_PERDIDA", "erro": "SESSAO_EXPIRADA"}
        p.fill("#campo-auto", auto)
        p.click("#pesquisar")
        self._carregou(p)
        if p.locator("#erro-503").count():  # a busca é só leitura: abrir pela URL é equivalente
            self._abrir(p, f"/multas?auto={auto}")
        if self._sessao_perdida():
            return {"situacao": "CONEXAO_PERDIDA", "erro": "SESSAO_EXPIRADA"}
        if p.locator("#sem-registro").count():
            return {"situacao": "SEM_REGISTRO"}
        colunas = [th.inner_text().strip().upper() for th in p.locator("#tbresult tr").first.locator("th").all()]
        faltam = {"AUTO", "FILIAL", "CONTRATO", "LCTO", "RECEITA", "MOTORISTA", "FATURADO", "STATUS"} - set(colunas)
        if faltam:
            return {"situacao": "ERRO", "resultado_planilha": "Grade de multas sem as colunas esperadas",
                    "erro": "COLUNAS_AUSENTES"}
        col = {nome: i for i, nome in enumerate(colunas)}
        # Um cadastro refeito deixa o Auto repetido na grade, com a linha antiga cancelada.
        # Só as linhas não canceladas contam; ícone ilegível conta como NÃO cancelada.
        ativas = [ln for ln in p.locator("#tbresult tr.registro").all()
                  if not ln.locator("td").nth(col["STATUS"]).locator('.fa-c[title="Multa Cancelada"]').count()]
        if not ativas:
            return {"situacao": "MULTA_CANCELADA"}
        if len(ativas) > 1:
            return {"situacao": "MULTIPLO", "quantidade": len(ativas)}
        linha = ativas[0]
        celulas = linha.locator("td")
        c = {nome: celulas.nth(i).inner_text().strip() for nome, i in col.items() if nome}
        if c["AUTO"] != auto:
            return {"situacao": "ERRO", "resultado_planilha": "Auto divergente na grade", "erro": "AUTO_DIVERGENTE"}
        if c["RECEITA"].upper().startswith("TÍTULO"):
            return {"situacao": "BOLETO_TITULO"}
        if "FATURA" in c["MOTORISTA"].upper():
            return {"situacao": "JA_FATURADO_LOTE"}
        if c["FATURADO"] == "Sim":
            return {"situacao": "JA_FATURADO"}
        lct = celulas.nth(col["LCTO"])
        check, x = lct.locator(".fa-check").count() > 0, lct.locator(".fa-times").count() > 0
        self.detalhes_id[auto] = linha.get_attribute("data-id")
        return {
            "situacao": "PROCESSAR", "filial": c["FILIAL"],
            "situacao_contrato": "COM_CONTRATO" if c["CONTRATO"] else "SEM_CONTRATO",
            "situacao_lct": "COM_LCT" if check and not x else "SEM_LCT" if x and not check else "LCT_DESCONHECIDO",
            "contrato": c["CONTRATO"],
        }

    def classificacao(self, filial: str, situacao_contrato: str, situacao_lct: str) -> dict:
        return classificar_faturamento(filial, situacao_contrato, situacao_lct)

    def contrato(self, auto: str, acao_lct: str) -> dict:
        if acao_lct == "OK":
            return {"situacao": "PROCESSAR", "resultado": "SEM_ALTERACAO"}
        t = self._aba_temp(f"/multas/{self.detalhes_id[auto]}")
        if not t.locator("#abrir-contrato").count():
            return {"situacao": "ERRO", "resultado_planilha": "Auto sem contrato", "erro": "AUTO_SEM_CONTRATO"}
        url_contrato = t.locator("#abrir-contrato").get_attribute("href")
        self._abrir(t, url_contrato)
        status = t.locator("#lct-status").inner_text().strip()
        if acao_lct == "LANCAR":
            if status == "LANCADO":
                return {"situacao": "PROCESSAR", "resultado": "JA_COM_LCT"}
            t.click("#lancar-lcto")
            esperado, ok = "LANCADO", "LCT_LANCADO"
        else:
            if status == "NAO_LANCADO":
                return {"situacao": "PROCESSAR", "resultado": "JA_SEM_LCT"}
            t.click("#cancelar-lcto")
            esperado, ok = "NAO_LANCADO", "LCT_CANCELADO"
        self._carregou(t)
        if not t.locator("#lct-status").count():
            self._abrir(t, url_contrato)  # a tela não carregou: reabrir para CONFERIR (só leitura)
        confirmado = t.locator("#lct-status").count() and t.locator("#lct-status").inner_text().strip() == esperado
        if not confirmado:
            # Clicou, mas a tela não confirmou o Lcto esperado: o contrato pode ter sido salvo.
            # O fluxo grava Verificar "Contrato não confirmado" e nunca repete o clique.
            return {"situacao": "ERRO", "resultado": "RETORNO_NAO_CONFIRMADO", "interromper_lote": True,
                    "resultado_planilha": f"Lcto esperado: {esperado}"}
        return {"situacao": "PROCESSAR", "resultado": ok}

    def faturamento(self, auto: str, codigo_cliente: str, tipo_faturamento: str, filial_emissao: str,
                    filial_financeira: str, banco_fatura: str, tratamento_avulso: str) -> dict:
        t = self._aba_temp(f"/faturamento?multa={self.detalhes_id[auto]}")
        t.select_option("#tipo", tipo_faturamento)
        if tipo_faturamento == "PADRAO":
            t.fill("#codigo", codigo_cliente)
            t.select_option("#filial-emissao", filial_emissao)
        else:
            t.select_option("#item", ITEM_AVULSO[tratamento_avulso])
        t.select_option("#filial-financeira", filial_financeira)
        t.select_option("#banco", banco_fatura)
        t.click("#gerar-fatura")
        self._carregou(t)
        if t.locator("#nenhum-registro").count():
            # Nada foi faturado; o fluxo manda a linha para Faturamento Manual.
            return {"situacao": "ERRO", "resultado_planilha": "Registro Inexistente", "erro": "CLIENTE_NAO_ENCONTRADO"}
        erros = t.locator(".mensagem-erro").all_inner_texts()
        if erros:  # o sistema recusou antes de gravar: estado conhecido
            return {"situacao": "ERRO", "resultado_planilha": "Falha ao Processar Faturamento | " + " | ".join(erros)}
        if "/faturas/FT-" in t.url:
            # A fatura foi criada. O número vem da URL, mesmo se a tela não terminar de carregar.
            return {"situacao": "PROCESSAR", "fatura": t.url.rsplit("/", 1)[-1].split("?")[0]}
        return {"situacao": "ERRO", "resultado": "FATURAMENTO_INDETERMINADO",
                "resultado_planilha": "Faturamento Pendente de Confirmação | Verificar antes de repetir"}

    def gerar_boleto(self, auto: str, fatura: str) -> dict:
        t = self._aba_temp(f"/faturas/{fatura}")
        t.click("#gerar-boleto")
        self._carregou(t)
        if not t.locator("#linha-digitavel").count():
            self._abrir(t, f"/faturas/{fatura}/previa")  # reabrir a prévia é só leitura
        if not t.locator("#linha-digitavel").count():
            return {"situacao": "ERRO", "resultado": "BOLETO_INDETERMINADO",
                    "resultado_planilha": "Boleto Pendente de Confirmação"}
        return {"situacao": "PROCESSAR"}

    def salvar_pdf(self, auto: str, fatura: str) -> dict:
        t = self.temp
        destino = self.cfg.pasta_boletos / f"boleto_{auto}_{fatura}.pdf"
        existia = destino.exists()
        if self._pdf_browser is None:  # page.pdf() exige headless; funciona mesmo com a demo visível
            self._pdf_browser = self.pw.chromium.launch(headless=True)
        pagina = self._pdf_browser.new_page()
        try:
            pagina.set_content(t.content(), wait_until="domcontentloaded")
            pagina.pdf(path=str(destino), format="A4")
        finally:
            pagina.close()
        conteudo = destino.read_bytes() if destino.exists() else b""
        valido = conteudo.startswith(b"%PDF") and len(conteudo) > 1000
        return {"situacao": "PROCESSAR" if valido else "ERRO", "auto": auto, "caminho_pdf": str(destino),
                "pdf_validado": valido, "arquivo_novo_confirmado": not existia}

    def finalizar_boleto(self, auto: str, fatura: str) -> dict:
        t = self.temp
        t.click("#finalizar-boleto")
        self._carregou(t)
        if not t.locator("#boleto-finalizado").count():
            self._abrir(t, f"/faturas/{fatura}")
        if t.locator("#boleto-finalizado").inner_text().strip() != "sim":
            return {"situacao": "ERRO", "resultado": "FINALIZACAO_INDETERMINADA",
                    "resultado_planilha": "Boleto Pendente de Finalização"}
        return {"situacao": "PROCESSAR"}

    def anexo(self, auto: str, caminho_boleto: str) -> dict:
        t = self._aba_temp(f"/multas/{self.detalhes_id[auto]}/email")
        nome = Path(caminho_boleto).name
        if t.locator("#anexo-atual").inner_text().strip() == nome:
            return {"situacao": "PROCESSAR", "resultado": "JA_ANEXADO", "boleto_encontrado": True}
        t.set_input_files("#arquivo-boleto", caminho_boleto)
        t.click("#incluir-anexo")
        self._carregou(t)
        if not t.locator("#anexo-atual").count():
            self._abrir(t, f"/multas/{self.detalhes_id[auto]}/email")
        if t.locator("#anexo-atual").inner_text().strip() != nome:
            msg = t.locator("#mensagem").inner_text() if t.locator("#mensagem").count() else ""
            return {"situacao": "ERRO", "resultado_planilha": f"Falha ao Anexar Boleto | {msg}".rstrip(" |")}
        return {"situacao": "PROCESSAR", "resultado": "ANEXO_OK", "boleto_encontrado": True}

    def email(self, auto: str) -> dict:
        t = self.temp
        para = t.locator("#EmailPara").input_value()
        if "@" not in para:
            return {"situacao": "ERRO", "resultado_planilha": "Falha no Email | Antes do envio | destinatário inválido"}
        t.click("#enviar-email")
        try:
            t.locator("#email-enviado").wait_for(timeout=self.cfg.timeout_envio_ms)
        except PWTimeout:
            # O clique em Enviar aconteceu e não veio confirmação. Repetir pode mandar
            # o mesmo boleto duas vezes ao cliente: a fila para para conferência.
            return {"situacao": "ERRO", "resultado": "ENVIO_EMAIL_INDETERMINADO",
                    "resultado_planilha": "Email Pendente de Confirmação | Verificar no sistema antes de repetir"}
        self._fechar_temp()
        return {"situacao": "PROCESSAR", "resultado": "EMAIL_OK", "email_enviado": True,
                "resultado_planilha": "Boleto Gerado e Enviado"}

    def recuperar_ambiente(self, auto: str = "") -> dict:
        if auto:  # print da tela como evidência antes de limpar o ambiente
            self.capturar_tela(self.cfg.pasta_evidencias / f"{auto}_{time.strftime('%H%M%S')}.png")
        self._fechar_temp()
        ok = False
        # Sessão expirada ou sistema fora: refaz o login algumas vezes antes de desistir.
        # (Na produção a espera vai até 10 minutos e o operador pode Parar durante ela.)
        for tentativa in range(1, MAX_TENTATIVAS_ABRIR + 1):
            try:
                self._abrir(self.multas, "/multas")
                if self._sessao_perdida():
                    self.preparacao()
                    self._abrir(self.multas, "/multas")
                ok = self.multas.locator("#campo-auto").count() == 1
            except Exception:  # noqa: BLE001
                ok = False
            if ok:
                break
            time.sleep(self.cfg.espera_base_s * tentativa)
        return {"situacao": "PRONTO" if ok else "ERRO", "multas_ok": ok}

    # ------------------------------------------------------------------ evidências
    def capturar_tela(self, destino: Path) -> Path | None:
        alvo = self.temp if self.temp and not self.temp.is_closed() else self.multas
        try:
            alvo.screenshot(path=str(destino), full_page=True)
            return destino
        except Exception:  # noqa: BLE001
            return None

    def fechar(self) -> None:
        for b in (self._pdf_browser, self.browser):
            if b:
                b.close()
