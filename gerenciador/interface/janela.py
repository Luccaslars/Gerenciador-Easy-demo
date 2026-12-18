"""Janela principal: barra lateral (Visão Geral, automações e Configurações), páginas e widget flutuante."""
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

from .. import __version__
from ..automacoes.base import Ficha
from ..nucleo.config import Config
from . import estilo, icones, paleta
from . import situacao as S
from .configuracoes import PaginaConfiguracoes
from .flutuante import EXECUTANDO, PAUSADO, PAUSANDO, Flutuante
from .pagina import PaginaAutomacao
from .visao import VisaoGeral


class BotaoNav(QPushButton):
    """Item da barra lateral: ícone, nome e um ponto à direita (azul com a fila rodando, vermelho com bloqueio)."""

    def __init__(self, texto: str, icone: str) -> None:
        super().__init__(texto)
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setIcon(icones.icone_nav(icone))
        self.ponto = ""   # "" | "rodando" | "bloqueio"

    def definir_ponto(self, ponto: str) -> None:
        if ponto != self.ponto:
            self.ponto = ponto
            self.update()

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)
        if not self.ponto:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.ponto == "bloqueio":
            cor = paleta.LATERAL_PONTO_ERRO
        else:
            cor = paleta.TEXTO_SOBRE_AZUL if self.isChecked() else paleta.AZUL
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(cor))
        p.drawEllipse(QPointF(self.width() - 20, self.height() / 2), 4.5, 4.5)


class JanelaPrincipal(QMainWindow):
    def __init__(self, fichas: list[Ficha], cfg: Config) -> None:
        super().__init__()
        self.setWindowTitle(estilo.TITULO_JANELA)
        self.setWindowIcon(icones.icone_app())
        self.resize(1280, 820)
        self.cfg = cfg
        corpo = QWidget()
        self.setCentralWidget(corpo)
        raiz = QHBoxLayout(corpo)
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
        raiz.addWidget(self._lateral(fichas))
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
        self._atualizar_lateral()

    # ---------------------------------------------------------------- barra lateral
    def _lateral(self, fichas: list[Ficha]) -> QFrame:
        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(236)
        ll = QVBoxLayout(lateral)
        ll.setContentsMargins(14, 24, 14, 16)
        ll.setSpacing(4)
        marca = QHBoxLayout()
        marca.setContentsMargins(6, 0, 0, 18)
        marca.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(icones.pixmap("app", "", 40))
        nomes = QVBoxLayout()
        nomes.setSpacing(0)
        m, s = QLabel(estilo.MARCA), QLabel(estilo.SUBMARCA)
        m.setObjectName("marca")
        s.setObjectName("submarca")
        nomes.addWidget(m)
        nomes.addWidget(s)
        marca.addWidget(ic)
        marca.addLayout(nomes, 1)
        ll.addLayout(marca)

        grupo = QButtonGroup(self)
        self.botoes: list[BotaoNav] = []
        b = BotaoNav("Visão Geral", "grade")
        self.botoes.append(b)
        ll.addWidget(b)
        g = QLabel("AUTOMAÇÕES")
        g.setObjectName("grupo-lateral")
        ll.addWidget(g)
        for f in fichas:
            b = BotaoNav(f.nome, icones.ICONE_DA_AUTOMACAO.get(f.chave, "documento"))
            self.botoes.append(b)
            ll.addWidget(b)
        ll.addStretch(1)
        self.b_configuracoes = BotaoNav("Configurações", "engrenagem")
        self.botoes.append(self.b_configuracoes)
        ll.addWidget(self.b_configuracoes)
        for i, b in enumerate(self.botoes):
            grupo.addButton(b)
            b.clicked.connect(lambda _=False, i=i: self.ir_para(i))
        self.botoes[0].setChecked(True)
        sep = QFrame()
        sep.setObjectName("separador-lateral")
        ll.addSpacing(10)
        ll.addWidget(sep)
        # versão e atalho em duas linhas: a versão completa (0.5.0-rc.2-demo) não cabe ao lado do atalho
        rodape = QVBoxLayout()
        rodape.setContentsMargins(8, 10, 8, 0)
        rodape.setSpacing(2)
        self.versao = QLabel(f"Versão {__version__}")
        self.versao.setObjectName("rodape-lateral")
        atalho = QLabel("Ctrl+Alt+P pausa a fila")
        atalho.setObjectName("rodape-lateral")
        atalho.setToolTip("Ctrl+Alt+P pausa ou continua a fila, em qualquer janela do app")
        rodape.addWidget(self.versao)
        rodape.addWidget(atalho)
        ll.addLayout(rodape)
        return lateral

    def _atualizar_lateral(self) -> None:
        for p, b in zip(self.paginas, self.botoes[1:], strict=False):  # o último botão é Configurações, sem página
            b.definir_ponto("rodando" if p.rodando else "bloqueio" if p.pendencias_desta() else "")

    def _ao_mudar(self, _pagina: PaginaAutomacao) -> None:
        self._atualizar_lateral()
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
    def _contagens(self, pagina: PaginaAutomacao) -> None:
        self.flutuante.contagens(pagina.contagem.get("Concluída", 0), pagina.erros_da_fila(), pagina.conferir_da_fila(),
                                 pagina.contagem.get(pagina.ficha.ja_feito, 0), max(pagina.total - pagina.feitas, 0))

    def _ao_iniciar(self, pagina: PaginaAutomacao) -> None:
        self.ativa = pagina
        self._fim_mostrado = False
        for p in self.paginas:
            if p is not pagina:
                p.bloquear(True)
        f = self.flutuante
        f.preparar_nova()
        f.configurar(pagina.ficha.nome, "Auto atual" if pagina.ficha.chave == "FATURAMENTO" else "AIT atual",
                     pagina.ficha.ja_feito)
        f.iniciar(max(pagina.total, 1))
        self._contagens(pagina)
        self._atualizar_lateral()

    def _ao_terminar(self, pagina: PaginaAutomacao) -> None:
        for p in self.paginas:
            p.bloquear(False)
            p.atualizar_pendencias()
        f = self.flutuante
        if not self._fim_mostrado:
            if pagina.feitas:   # falha inesperada no meio da fila: confira antes de continuar
                f.finalizar(S.INTERROMPIDA, "erro")
            else:               # a fila nem começou (bloqueio): a mensagem fica na tela da automação
                f.hide()
        self._contagens(pagina)
        self.ativa = None
        self._atualizar_lateral()
        self.visao.atualizar()

    def _ao_evento(self, pagina: PaginaAutomacao, e) -> None:
        f, d = self.flutuante, e.dados
        if e.tipo == "inicio":
            f.iniciar(max(d["total"], 1))
            f.progresso(0, "", d["total"])
        elif e.tipo == "linha_inicio":
            f.linha(d["indice"], pagina.total, d["auto"])
        elif e.tipo == "etapa":
            f.passo(S.nome_etapa(d["etapa"]))
        elif e.tipo == "linha_fim":
            f.progresso(pagina.feitas, "", pagina.total)
            self._contagens(pagina)
        elif e.tipo == "pausa_pedida":
            f.definir_pausado(True)
            f.definir_estado(PAUSANDO, "atencao")
        elif e.tipo == "pausado":
            f.definir_pausado(True)
            f.definir_estado(PAUSADO, "atencao")
        elif e.tipo in ("retomado", "retomada_pedida"):
            f.definir_pausado(False)
            f.definir_estado(EXECUTANDO, "informacao")
        elif e.tipo == "parada_pedida":
            f.pedir_parada()
        elif e.tipo == "fim" and pagina.fim:
            estado, tom = pagina.fim
            resumo = ""
            if estado != S.INTERROMPIDA:
                resumo = S.resumo(pagina.contagem.get("Concluída", 0), pagina.erros_da_fila(),
                                  pagina.conferir_da_fila())
            f.progresso(pagina.feitas, "", pagina.total)
            f.finalizar(estado, tom, resumo)
            self._fim_mostrado = True
        self._atualizar_lateral()

    def closeEvent(self, ev) -> None:  # noqa: N802
        if self.ativa and self.ativa.trabalhador:
            self.ativa.parar()
            self.ativa.trabalhador.wait(15000)
        self.flutuante.close()
        super().closeEvent(ev)
