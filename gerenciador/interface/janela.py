"""Janela principal: menu no topo (Visão Geral, automações e Configurações), páginas e widget flutuante."""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..automacoes.base import Ficha
from ..nucleo.config import Config
from . import estilo, icones, paleta
from . import situacao as S
from .componentes import Selo, rotulo
from .configuracoes import PaginaConfiguracoes
from .flutuante import EXECUTANDO, PAUSADA, PAUSANDO, Flutuante
from .pagina import PaginaAutomacao
from .visao import VisaoGeral


class BotaoNav(QPushButton):
    """Item do menu: o nome, um traço azul embaixo quando escolhido e um ponto ao lado (azul com a fila rodando,
    vermelho com bloqueio)."""

    def __init__(self, texto: str) -> None:
        super().__init__(texto)
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setFixedHeight(62)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ponto = ""   # "" | "rodando" | "bloqueio"

    def definir_ponto(self, ponto: str) -> None:
        if ponto != self.ponto:
            self.ponto = ponto
            self.setToolTip({"rodando": "Fila rodando", "bloqueio": "Fila bloqueada: confira"}.get(ponto, ""))
            self.update()

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)
        p = QPainter(self)
        if self.isChecked():
            p.fillRect(16, self.height() - 3, self.width() - 32, 3, QColor(paleta.AZUL))
        if self.ponto:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(paleta.PONTO_ERRO if self.ponto == "bloqueio" else paleta.AZUL))
            p.drawEllipse(QPointF(self.width() - 8, self.height() / 2), 4, 4)


class JanelaPrincipal(QMainWindow):
    def __init__(self, fichas: list[Ficha], cfg: Config) -> None:
        super().__init__()
        self.setWindowTitle(estilo.TITULO_JANELA)
        self.setWindowIcon(icones.icone_app())
        self.resize(1280, 820)
        self.cfg = cfg
        corpo = QWidget()
        self.setCentralWidget(corpo)
        raiz = QVBoxLayout(corpo)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        self.paginas = [PaginaAutomacao(f, cfg, cfg.pasta_saida.parent / "dados") for f in fichas]
        self.pilha = QStackedWidget()
        self.pilha.setObjectName("conteudo")
        self.visao = VisaoGeral(cfg, self.paginas, self.abrir_pagina)
        self.configuracoes = PaginaConfiguracoes(cfg, fichas)
        self.pilha.addWidget(self.visao)
        for p in self.paginas:
            self.pilha.addWidget(p)
            p.iniciou.connect(self._ao_iniciar)
            p.terminou.connect(self._ao_terminar)
            p.evento.connect(self._ao_evento)
            p.mudou.connect(self._ao_mudar)
        self.pilha.addWidget(self.configuracoes)
        raiz.addWidget(self._topo(fichas))
        raiz.addWidget(self.pilha, 1)

        self.flutuante = Flutuante()
        self.ativa: PaginaAutomacao | None = None
        self._fim_mostrado = False
        self.flutuante.pausar.connect(lambda: self.ativa and self.ativa.pausar())
        self.flutuante.continuar.connect(lambda: self.ativa and self.ativa.continuar())
        self.flutuante.parar.connect(lambda: self.ativa and self.ativa.parar())
        self.flutuante.abrir_app.connect(self._trazer_janela)

        # atalhos: Ctrl+Alt+P vale em qualquer janela do app (também com o widget em foco)
        self.atalhos = {}
        for tecla, acao, contexto in (
                ("Ctrl+Alt+P", self._alternar_pausa, Qt.ShortcutContext.ApplicationShortcut),
                ("Ctrl+O", lambda: self._na_pagina("trocar_planilha"), Qt.ShortcutContext.WindowShortcut),
                ("Ctrl+F", lambda: self._na_pagina("focar_busca"), Qt.ShortcutContext.WindowShortcut),
                ("F1", lambda: self.ir_para(self.pilha.count() - 1), Qt.ShortcutContext.WindowShortcut)):
            atalho = QShortcut(QKeySequence(tecla), self)
            atalho.setContext(contexto)
            atalho.activated.connect(acao)
            self.atalhos[tecla] = atalho
        self._atualizar_menu()

    # ---------------------------------------------------------------- menu
    def _topo(self, fichas: list[Ficha]) -> QFrame:
        topo = QFrame()
        topo.setObjectName("topo")
        lay = QHBoxLayout(topo)
        lay.setContentsMargins(24, 0, 24, 0)
        lay.setSpacing(4)
        icone = QLabel()
        icone.setPixmap(icones.pixmap("app", "", 34))
        demo = Selo("Demo", "atencao", ponto=False)
        demo.setToolTip("Demonstração: tudo acontece num portal fictício local, com dados fictícios.")
        lay.addWidget(icone)
        lay.addSpacing(8)
        lay.addWidget(rotulo(estilo.MARCA, "marca"))
        lay.addSpacing(6)
        lay.addWidget(demo, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addSpacing(26)
        grupo = QButtonGroup(self)
        self.botoes = [BotaoNav(nome) for nome in ("Visão Geral", *[f.nome for f in fichas], "Configurações")]
        for i, b in enumerate(self.botoes):
            if i == len(self.botoes) - 1:
                lay.addStretch(1)
            grupo.addButton(b)
            b.clicked.connect(lambda _=False, i=i: self.ir_para(i))
            lay.addWidget(b)
        self.botoes[0].setChecked(True)
        return topo

    def _atualizar_menu(self) -> None:
        for p, b in zip(self.paginas, self.botoes[1:], strict=False):  # o último botão é Configurações, sem página
            b.definir_ponto("rodando" if p.rodando else "bloqueio" if p.pendencias_desta() else "")

    def _ao_mudar(self, _pagina: PaginaAutomacao) -> None:
        self._atualizar_menu()
        if self.pilha.currentWidget() is self.visao:
            self.visao.atualizar()

    # ---------------------------------------------------------------- navegação
    def ir_para(self, i: int) -> None:
        self.pilha.setCurrentIndex(i)
        self.botoes[i].setChecked(True)
        atual = self.pilha.currentWidget()
        if isinstance(atual, PaginaAutomacao) and not atual.rodando:
            atual.atualizar_pendencias()   # a conferência pode ter sido feita pela linha de comando
        elif atual is self.visao:
            for p in self.paginas:
                if not p.rodando:
                    p.atualizar_pendencias()
            self.visao.atualizar()
        elif atual is self.configuracoes:
            self.configuracoes.atualizar()

    def abrir_pagina(self, pagina: PaginaAutomacao, busca: str = "") -> None:
        self.ir_para(self.paginas.index(pagina) + 1)
        if busca:
            pagina.buscar(busca)

    def _na_pagina(self, metodo: str) -> None:
        atual = self.pilha.currentWidget()
        if isinstance(atual, PaginaAutomacao):
            getattr(atual, metodo)()

    def _alternar_pausa(self) -> None:
        if self.ativa:
            self.ativa.alternar_pausa()

    def _trazer_janela(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ---------------------------------------------------------------- fila ativa
    def _ao_iniciar(self, pagina: PaginaAutomacao) -> None:
        self.ativa = pagina
        self._fim_mostrado = False
        for p in self.paginas:
            if p is not pagina:
                p.bloquear(True)
        f = self.flutuante
        f.preparar_nova()
        f.configurar(pagina.ficha.nome, S.rotulo_da_situacao(pagina.ficha.ja_feito) + "s")
        f.iniciar(pagina.total)
        f.contagens(pagina.contagem_da_fila())
        self._atualizar_menu()

    def _ao_terminar(self, pagina: PaginaAutomacao) -> None:
        for p in self.paginas:
            p.bloquear(False)
            p.atualizar_pendencias()
        if not self._fim_mostrado:
            if pagina.feitas:   # falha inesperada no meio da fila: confira antes de continuar
                self.flutuante.finalizar(S.INTERROMPIDA, "erro")
            else:               # a fila nem começou (bloqueio): a mensagem fica na tela da automação
                self.flutuante.hide()
        self.ativa = None
        self._atualizar_menu()
        self.visao.atualizar()

    def _ao_evento(self, pagina: PaginaAutomacao, e) -> None:
        f, d = self.flutuante, e.dados
        if e.tipo == "inicio":
            f.iniciar(d["total"])
        elif e.tipo == "linha_inicio":
            f.linha(d["auto"])
        elif e.tipo == "etapa":
            f.passo(S.nome_etapa(d["etapa"]))
        elif e.tipo == "linha_fim":
            f.progresso(pagina.feitas, pagina.total)
            f.contagens(pagina.contagem_da_fila())
        elif e.tipo == "pausa_pedida":
            f.definir_pausado(True)
            f.definir_estado(PAUSANDO, "atencao")
        elif e.tipo == "pausado":
            f.definir_pausado(True)
            f.definir_estado(PAUSADA, "atencao")
        elif e.tipo in ("retomado", "retomada_pedida"):
            f.definir_pausado(False)
            f.definir_estado(EXECUTANDO, "informacao")
        elif e.tipo == "parada_pedida":
            f.pedir_parada()
        elif e.tipo == "fim" and pagina.fim:
            estado, tom = pagina.fim
            f.progresso(pagina.feitas, pagina.total)
            # interrompida: o widget mantém o Auto e a etapa do momento
            f.finalizar(estado, tom, "" if estado == S.INTERROMPIDA else pagina.resumo_fim())
            self._fim_mostrado = True
        self._atualizar_menu()

    def closeEvent(self, ev) -> None:  # noqa: N802
        if self.ativa and self.ativa.trabalhador:
            self.ativa.parar()
            self.ativa.trabalhador.wait(15000)
        self.flutuante.close()
        super().closeEvent(ev)
