"""Camada de acesso ao portal (Page Object) — toda interação com o navegador fica aqui.

O pipeline não conhece seletores nem cliques: ele chama métodos como
`pesquisar_e_abrir_auto` ou `anexar_boleto`. Se a tela do sistema mudar, só
este arquivo muda.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright.sync_api import TimeoutError as PWTimeout

from .config import Config
from .erros import ErroAutomacao, ErroTransitorio, JaFaturado, Pendencia, PortalIndisponivel
from .modelos import Auto, Contexto, Contrato, TipoFaturamento


def _data(texto: str) -> date:
    return date.fromisoformat(texto.strip())


class Portal:
    def __init__(self, pw: Playwright, cfg: Config):
        self.cfg = cfg
        self.pw = pw
        self.browser: Browser = pw.chromium.launch(headless=cfg.headless, slow_mo=cfg.lentidao_ms)
        self.context: BrowserContext = self.browser.new_context(viewport={"width": 1280, "height": 860})
        self.context.set_default_timeout(cfg.timeout_ms)
        # Popups podem aparecer em qualquer tela, inclusive nas guias novas:
        # o handler registrado no contexto fecha o comunicado sempre que ele bloquear a página.
        self.context.on("page", self._preparar_pagina)
        self.page: Page = self.context.new_page()
        self.aba_auto: Page | None = None
        self._pdf_browser: Browser | None = None

    # ------------------------------------------------------------ utilidades
    def _preparar_pagina(self, page: Page) -> None:
        page.add_locator_handler(page.locator("#modal-comunicado"),
                                 lambda: page.locator("#fechar-comunicado").click())

    def _url(self, caminho: str) -> str:
        return self.cfg.url_portal.rstrip("/") + caminho

    @staticmethod
    def _checar_disponivel(page: Page) -> None:
        if page.locator("#erro-503").count():
            raise PortalIndisponivel("Portal respondeu 'serviço indisponível'.")

    def _ir(self, page: Page, caminho: str) -> None:
        try:
            page.goto(self._url(caminho), wait_until="domcontentloaded")
        except PWTimeout as exc:
            raise ErroTransitorio(f"Tempo esgotado ao abrir {caminho}") from exc
        self._checar_disponivel(page)
        if "/login" in page.url and not caminho.startswith("/login"):
            self.login()  # sessão expirou: entra de novo e volta para onde estava
            self._ir(page, caminho)

    def _posicionar(self, caminho: str) -> Page:
        """Garante que a guia do auto está na tela esperada (essencial para repetir uma etapa)."""
        if self.aba_auto is None or self.aba_auto.is_closed():
            self.aba_auto = self.context.new_page()
        a = self.aba_auto
        if not a.url.endswith(caminho) or a.locator("#erro-503").count():
            self._ir(a, caminho)
        return a

    # ------------------------------------------------------------ preparação
    def login(self) -> None:
        p = self.page
        p.goto(self._url("/login"), wait_until="domcontentloaded")
        p.fill("#usuario", self.cfg.usuario)
        p.fill("#senha", self.cfg.senha)
        p.click("#entrar")
        p.wait_for_load_state("domcontentloaded")
        if p.locator("#erro-login").count():
            raise ErroAutomacao("Login recusado — verifique PORTAL_USUARIO e PORTAL_SENHA.")
        self._checar_disponivel(p)

    def recuperar(self) -> None:
        """Volta a um estado conhecido depois de uma falha: fecha a guia do auto e retorna ao painel."""
        self.fechar_aba_auto()
        try:
            self._ir(self.page, "/")
        except Exception:  # noqa: BLE001 — recuperação é 'melhor esforço'
            pass

    def fechar_aba_auto(self) -> None:
        if self.aba_auto and not self.aba_auto.is_closed():
            self.aba_auto.close()
        self.aba_auto = None

    # ------------------------------------------------------------ etapas
    def pesquisar_e_abrir_auto(self, ait: str) -> None:
        self.fechar_aba_auto()
        p = self.page
        self._ir(p, "/autos")
        p.fill("#campo-ait", ait)
        p.click("#pesquisar")
        p.wait_for_load_state("domcontentloaded")
        self._checar_disponivel(p)
        if p.locator("#sem-resultados").count():
            raise Pendencia(f"Auto {ait} não localizado no portal — conferir o número na planilha.")
        linha = p.locator(f'#resultados tr[data-ait="{ait}"]')
        if not linha.count():
            raise ErroAutomacao(f"Auto {ait} não aparece nos resultados.")
        # O sistema abre o auto em outra guia — esperamos a guia nova nascer.
        with self.context.expect_page() as nova:
            linha.locator("a.abrir-auto").click()
        self.aba_auto = nova.value
        self.aba_auto.wait_for_load_state("domcontentloaded")
        self._checar_disponivel(self.aba_auto)

    def ler_auto(self, ait: str) -> Auto:
        a = self._posicionar(f"/autos/{ait}")
        campo = lambda nome: a.locator(f'#dados-auto td[data-campo="{nome}"]').inner_text()  # noqa: E731
        contratos = []
        for tr in a.locator("#contratos tr.contrato").all():
            c = [td.inner_text() for td in tr.locator("td").all()]
            contratos.append(Contrato(numero=c[0], cliente=c[1], documento=c[2], email=c[3],
                                      inicio=_data(c[4]), fim=_data(c[5]), modalidade=c[6]))
        return Auto(
            ait=a.locator("h2").inner_text().split()[1],
            placa=campo("placa"), data=_data(campo("data")), valor=float(campo("valor")),
            orgao=campo("orgao"), infracao=campo("infracao"),
            status_portal=a.locator("#status-auto").inner_text().strip(),
            contratos=tuple(contratos),
        )

    def iniciar_fatura(self, ait: str) -> None:
        a = self._posicionar(f"/autos/{ait}")
        botao = a.locator("#faturar")
        if not botao.count():
            raise JaFaturado("Portal não oferece a opção de faturar (auto já faturado).")
        botao.click()
        a.wait_for_load_state("domcontentloaded")
        self._checar_disponivel(a)
        if a.locator("#ja-faturado").count():
            raise JaFaturado("Portal informa que o auto já foi faturado.")

    def preencher_formulario(self, ctx: Contexto) -> str:
        """Preenche o formulário PADRÃO ou AVULSO e devolve o número da fatura criada."""
        auto, cls = ctx.auto, ctx.classificacao
        a = self._posicionar(f"/faturas/nova?ait={auto.ait}")
        if a.locator("#ja-faturado").count():
            raise JaFaturado("Portal informa que o auto já foi faturado.")
        a.select_option("#tipo", cls.tipo.value)
        if cls.tipo is TipoFaturamento.PADRAO:
            a.select_option("#contrato", cls.contrato.numero)
        else:
            a.fill("#nome", cls.contrato.cliente)
            a.fill("#documento", cls.contrato.documento)
            a.fill("#email", cls.contrato.email)
        a.fill("#valor", f"{auto.valor:.2f}")
        ctx.vencimento = a.input_value("#vencimento")
        a.fill("#descricao", f"Auto {auto.ait} · {auto.infracao} · {auto.orgao}")
        try:
            a.click("#salvar-fatura")
            a.wait_for_load_state("domcontentloaded")
        except PWTimeout as exc:
            # Sem resposta não dá para saber se a fatura foi criada; repetir poderia duplicar
            # a cobrança. Por isso timeout no envio vira erro definitivo, sem nova tentativa.
            raise ErroAutomacao("Sem resposta ao salvar a fatura — conferir manualmente antes de repetir.") from exc
        # Se o portal já redirecionou para /faturas/FT-xxxx, a fatura FOI criada, mesmo que a
        # tela de confirmação tenha falhado ao carregar. Pegamos o número pela URL em vez de
        # repetir o envio (o que geraria uma fatura duplicada).
        if "/faturas/FT-" in a.url:
            return a.url.rsplit("/", 1)[-1].split("?")[0]
        # Ainda na URL do formulário: o 503 recusou o pedido antes de processar -> seguro repetir.
        self._checar_disponivel(a)
        erros = a.locator(".mensagem-erro").all_inner_texts()
        if erros:
            raise ErroAutomacao("Portal recusou a fatura: " + " | ".join(erros))
        numero = a.locator("#numero-fatura")
        if not numero.count():
            raise ErroAutomacao("Tela de confirmação da fatura não apareceu.")
        return numero.inner_text().strip()

    def gerar_boleto(self, ctx: Contexto) -> Path:
        a = self._posicionar(f"/faturas/{ctx.fatura}")
        a.click("#gerar-boleto")
        a.wait_for_load_state("domcontentloaded")
        self._checar_disponivel(a)
        if not a.locator("#linha-digitavel").count():
            raise ErroAutomacao("Boleto não foi exibido após a geração.")
        destino = self.cfg.pasta_boletos / f"boleto_{ctx.fatura}_{ctx.auto.ait}.pdf"
        self._salvar_pdf(a.content(), destino)
        return destino

    def anexar_boleto(self, ctx: Contexto) -> None:
        a = self._posicionar(f"/faturas/{ctx.fatura}")
        a.set_input_files("#arquivo-boleto", ctx.boleto_pdf)
        a.click("#enviar-anexo")
        a.wait_for_load_state("domcontentloaded")
        self._checar_disponivel(a)
        if a.locator("#boleto-anexado").inner_text().strip() != "sim":
            msg = a.locator("#mensagem").inner_text() if a.locator("#mensagem").count() else "sem mensagem"
            raise ErroAutomacao(f"Anexo não confirmado pelo portal ({msg}).")

    # ------------------------------------------------------------ evidências
    def _salvar_pdf(self, html: str, destino: Path) -> None:
        # page.pdf() só funciona em modo headless; um navegador headless dedicado
        # permite gerar o PDF mesmo quando a demo roda com a janela visível.
        if self._pdf_browser is None:
            self._pdf_browser = self.pw.chromium.launch(headless=True)
        pagina = self._pdf_browser.new_page()
        try:
            pagina.set_content(html, wait_until="domcontentloaded")
            pagina.pdf(path=str(destino), format="A4")
        finally:
            pagina.close()

    def capturar_tela(self, destino: Path) -> Path | None:
        alvo = self.aba_auto if self.aba_auto and not self.aba_auto.is_closed() else self.page
        try:
            alvo.screenshot(path=str(destino), full_page=True)
            return destino
        except Exception:  # noqa: BLE001
            return None

    def fechar(self) -> None:
        for b in (self._pdf_browser, self.browser):
            if b:
                b.close()
