"""Base dos executores: tudo o que as três automações fazem igual no portal (Playwright).

- Abas: a aba MULTAS fica fixa (pesquisa). Detalhes e formulários abrem numa aba temporária,
  fechada ao fim de cada linha.
- Repetição: só se repete ABRIR UMA PÁGINA (até 3 vezes, com espera crescente), porque abrir
  de novo não altera nada. Cliques que salvam, lançam, faturam ou enviam nunca são repetidos.
- Grade de multas lida pelo cabeçalho (nome da coluna), não pela posição. Linhas canceladas
  (cadastro refeito) não contam; ícone ilegível conta como NÃO cancelada.
- Popups do navegador (alert/confirm): só um texto exato conhecido recebe OK. Qualquer outro
  é cancelado e fica registrado, para a etapa decidir.
- Sessão expirada ou sistema fora: a pesquisa só lê, então devolve CONEXAO_PERDIDA; a
  recuperação refaz o login.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, BrowserContext, Dialog, Locator, Page, Playwright
from playwright.sync_api import TimeoutError as PWTimeout

from .config import Config
from .texto import normalizar

MAX_TENTATIVAS_ABRIR = 3
COLUNAS_GRADE = {"AUTO", "PLACA", "STATUS"}


class PaginaIndisponivel(RuntimeError):
    pass


@dataclass
class LinhaGrade:
    linha: Locator
    celulas: dict[str, str]
    id: str

    def __getitem__(self, coluna: str) -> str:
        return self.celulas.get(coluna, "")


@dataclass
class PesquisaGrade:
    situacao: str                      # OK | SEM_REGISTRO | MULTIPLO | MULTA_CANCELADA | CONEXAO_PERDIDA | ERRO
    linha: LinhaGrade | None = None
    ativas: int = 0
    total: int = 0
    erro: str = ""
    colunas: dict[str, int] = field(default_factory=dict)

    @property
    def unica(self) -> LinhaGrade:
        """A linha encontrada. Só existe com situação OK: o executor confere a situação antes de ler a linha."""
        if self.linha is None:
            raise RuntimeError(f"Pesquisa sem linha única ({self.situacao})")
        return self.linha


@dataclass
class Dialogos:
    vistos: list[str] = field(default_factory=list)
    desconhecidos: list[str] = field(default_factory=list)


class NavegadorPortal:
    """Navegador dedicado à fila. Cada automação herda e acrescenta as suas etapas."""

    def __init__(self, pw: Playwright, cfg: Config):
        self.cfg, self.pw = cfg, pw
        self.browser: Browser = pw.chromium.launch(headless=cfg.headless, slow_mo=cfg.lentidao_ms)
        self.context: BrowserContext = self.browser.new_context(viewport={"width": 1280, "height": 860})
        self.context.set_default_timeout(cfg.timeout_ms)
        self._respostas: dict[str, str] = {}
        self._dialogos: Dialogos | None = None
        self.context.on("page", self._nova_pagina)
        self.multas: Page = self.context.new_page()
        self.temp: Page | None = None
        self.ids: dict[str, str] = {}   # auto -> id da linha ativa na grade (refeito a cada pesquisa)
        self.etapas: dict[str, Callable[..., dict]] = {
            "PREPARACAO": self.preparacao, "RECUPERAR_AMBIENTE": self.recuperar_ambiente,
        }

    def executar(self, etapa: str, parametros: dict[str, Any]) -> dict[str, Any]:
        return self.etapas[etapa](**parametros)

    # ------------------------------------------------------------------ páginas e popups
    def _nova_pagina(self, p: Page) -> None:
        # Comunicados em HTML podem surgir em qualquer tela, inclusive nas abas novas
        p.add_locator_handler(p.locator("#modal-comunicado"), lambda: p.locator("#fechar-comunicado").click())
        p.on("dialog", self._dialogo)

    def _dialogo(self, d: Dialog) -> None:
        texto = d.message.strip()
        acao = self._respostas.get(normalizar(texto))
        if self._dialogos is not None:
            self._dialogos.vistos.append(texto)
            if acao is None:
                self._dialogos.desconhecidos.append(texto)
        if acao == "aceitar":
            d.accept()
        else:
            d.dismiss()   # desconhecido nunca recebe OK

    @contextmanager
    def dialogos(self, **aceitar: str) -> Iterator[Dialogos]:
        """Durante o bloco, só os textos exatos passados recebem OK; o resto é cancelado e registrado."""
        self._respostas = {normalizar(t): "aceitar" for t in aceitar.values()}
        self._dialogos = Dialogos()
        try:
            yield self._dialogos
        finally:
            self._respostas, self._dialogos = {}, None

    def _url(self, caminho: str) -> str:
        return self.cfg.url_portal.rstrip("/") + caminho

    def abrir(self, page: Page, caminho: str) -> None:
        """Abre uma página com até 3 tentativas e espera progressiva (1s, 2s). Só leitura."""
        for tentativa in range(1, MAX_TENTATIVAS_ABRIR + 1):
            try:
                page.goto(self._url(caminho) if caminho.startswith("/") else caminho, wait_until="domcontentloaded")
                if not page.locator("#erro-503").count():
                    return
            except PWTimeout:
                pass
            if tentativa < MAX_TENTATIVAS_ABRIR:
                time.sleep(self.cfg.espera_base_s * tentativa)
        raise PaginaIndisponivel(f"Página {caminho} indisponível após {MAX_TENTATIVAS_ABRIR} tentativas")

    def aba_temp(self, caminho: str) -> Page:
        if self.temp is None or self.temp.is_closed():
            self.temp = self.context.new_page()
        self.abrir(self.temp, caminho)
        return self.temp

    @property
    def aba_aberta(self) -> Page:
        """A aba de trabalho aberta por `aba_temp`; usar antes de abrir é erro de programação."""
        if self.temp is None or self.temp.is_closed():
            raise RuntimeError("A aba de trabalho não está aberta")
        return self.temp

    def fechar_temp(self) -> None:
        for p in self.context.pages:
            if p is not self.multas and not p.is_closed():
                p.close()
        self.temp = None

    @staticmethod
    def carregou(page: Page) -> None:
        page.wait_for_load_state("domcontentloaded")

    def sessao_perdida(self, page: Page | None = None) -> bool:
        page = page or self.multas
        return "/login" in page.url or page.locator("#usuario").count() > 0

    # ------------------------------------------------------------------ etapas comuns
    def preparacao(self) -> dict:
        p = self.multas
        p.goto(self._url("/login"), wait_until="domcontentloaded")
        p.fill("#usuario", self.cfg.usuario)
        p.fill("#senha", self.cfg.senha)
        p.click("#entrar")
        self.carregou(p)
        if p.locator("#erro-login").count():
            return {"situacao": "ERRO", "resultado_planilha": "Login recusado"}
        self.abrir(p, "/")
        p.locator("#painel-pronto").wait_for()
        return {"situacao": "PRONTO", "avisos_verificados": True}

    def pesquisar_grade(self, auto: str) -> PesquisaGrade:
        """Pesquisa o Auto na aba Multas e escolhe a única linha não cancelada."""
        p = self.multas
        self.abrir(p, "/multas")
        if self.sessao_perdida():
            return PesquisaGrade("CONEXAO_PERDIDA", erro="SESSAO_EXPIRADA")
        p.fill("#campo-auto", auto)
        p.click("#pesquisar")
        self.carregou(p)
        if p.locator("#erro-503").count():  # a busca é só leitura: abrir pela URL é equivalente
            self.abrir(p, f"/multas?auto={auto}")
        if self.sessao_perdida():
            return PesquisaGrade("CONEXAO_PERDIDA", erro="SESSAO_EXPIRADA")
        return self.ler_grade(auto)

    def ler_grade(self, auto: str, page: Page | None = None) -> PesquisaGrade:
        p = page or self.multas
        if p.locator("#sem-registro").count():
            return PesquisaGrade("SEM_REGISTRO")
        colunas_txt = [th.inner_text().strip().upper() for th in p.locator("#tbresult tr").first.locator("th").all()]
        if COLUNAS_GRADE - set(colunas_txt):
            return PesquisaGrade("ERRO", erro="COLUNAS_AUSENTES")
        col = {nome: i for i, nome in enumerate(colunas_txt) if nome}
        linhas = p.locator("#tbresult tr.registro").all()
        exatas = [ln for ln in linhas if ln.locator("td").nth(col["AUTO"]).inner_text().strip() == auto]
        ativas = [ln for ln in exatas
                  if not ln.locator("td").nth(col["STATUS"]).locator('.fa-c[title="Multa Cancelada"]').count()]
        if not exatas:
            return PesquisaGrade("SEM_REGISTRO", total=len(linhas), colunas=col)
        if not ativas:
            return PesquisaGrade("MULTA_CANCELADA", total=len(exatas), colunas=col)
        if len(ativas) > 1:
            return PesquisaGrade("MULTIPLO", ativas=len(ativas), total=len(exatas), colunas=col)
        ln = ativas[0]
        celulas = {nome: ln.locator("td").nth(i).inner_text().strip() for nome, i in col.items()}
        id_ = ln.get_attribute("data-id") or ""
        self.ids[auto] = id_
        return PesquisaGrade("OK", LinhaGrade(ln, celulas, id_), ativas=1, total=len(exatas), colunas=col)

    def recuperar_ambiente(self, auto: str = "") -> dict:
        if auto:  # print da tela como evidência antes de limpar o ambiente
            self.capturar_tela(self.cfg.pasta_evidencias / f"{auto}_{time.strftime('%H%M%S')}.png")
        self.fechar_temp()
        ok = False
        # Sessão expirada ou sistema fora: refaz o login algumas vezes antes de desistir.
        # (Na produção a espera vai até 10 minutos e o operador pode Parar durante ela.)
        for tentativa in range(1, MAX_TENTATIVAS_ABRIR + 1):
            try:
                self.abrir(self.multas, "/multas")
                if self.sessao_perdida():
                    self.preparacao()
                    self.abrir(self.multas, "/multas")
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
            destino.parent.mkdir(parents=True, exist_ok=True)
            alvo.screenshot(path=str(destino), full_page=True)
            return destino
        except Exception:  # noqa: BLE001
            return None

    def fechar(self) -> None:
        self.browser.close()
