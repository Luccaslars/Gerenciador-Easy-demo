"""Janela principal: barra lateral escura, Visão Geral e uma página por automação."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..automacoes.base import Ficha
from ..nucleo.config import Config
from ..nucleo.diario import Diario
from . import estilo
from .flutuante import Flutuante
from .pagina import PaginaAutomacao


class VisaoGeral(QWidget):
    def __init__(self, fichas: list[Ficha], cfg: Config, ir_para) -> None:
        super().__init__()
        self.cfg = cfg
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(28, 24, 28, 20)
        raiz.setSpacing(14)
        t = QLabel("Visão geral")
        t.setObjectName("titulo")
        s = QLabel("Todas as automações rodam contra o portal fictício local. Nenhum dado real.")
        s.setObjectName("suave")
        raiz.addWidget(t)
        raiz.addWidget(s)
        grade = QGridLayout()
        grade.setSpacing(14)
        for k, f in enumerate(fichas):
            c = QFrame()
            c.setObjectName("cartao")
            lc = QVBoxLayout(c)
            lc.setContentsMargins(16, 14, 16, 14)
            nome = QLabel(f.nome)
            nome.setStyleSheet("font-size:16px;font-weight:700;")
            desc = QLabel(f.descricao)
            desc.setObjectName("suave")
            desc.setWordWrap(True)
            b = QPushButton("Abrir")
            b.clicked.connect(lambda _=False, i=k + 1: ir_para(i))
            lc.addWidget(nome)
            lc.addWidget(desc, 1)
            lc.addWidget(b)
            grade.addWidget(c, 0, k)
        raiz.addLayout(grade)
        h = QLabel("Histórico recente")
        h.setStyleSheet("font-size:15px;font-weight:700;")
        raiz.addWidget(h)
        self.tabela = QTableWidget(0, 5)
        self.tabela.setHorizontalHeaderLabels(["Quando", "Chave", "Estado", "Situação", "Resultado"])
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        raiz.addWidget(self.tabela, 1)
        self.atualizar()

    def atualizar(self) -> None:
        linhas = []
        if self.cfg.banco.exists():
            d = Diario(self.cfg.banco)
            try:
                linhas = d.historico(30)
            finally:
                d.fechar()
        self.tabela.setRowCount(len(linhas))
        for i, reg in enumerate(linhas):
            for j, v in enumerate(reg):
                self.tabela.setItem(i, j, QTableWidgetItem("" if v is None else str(v)))
        self.tabela.resizeColumnsToContents()


class JanelaPrincipal(QMainWindow):
    def __init__(self, fichas: list[Ficha], cfg: Config) -> None:
        super().__init__()
        self.setWindowTitle(f"{estilo.MARCA} · Demo")
        self.resize(1180, 760)
        self.cfg = cfg
        corpo = QWidget()
        self.setCentralWidget(corpo)
        raiz = QHBoxLayout(corpo)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(210)
        ll = QVBoxLayout(lateral)
        ll.setContentsMargins(0, 18, 0, 14)
        ll.setSpacing(2)
        marca = QLabel(estilo.MARCA)
        marca.setObjectName("marca")
        marca.setContentsMargins(18, 0, 0, 0)
        sub = QLabel(estilo.SUBTITULO)
        sub.setObjectName("submarca")
        sub.setContentsMargins(18, 0, 0, 14)
        ll.addWidget(marca)
        ll.addWidget(sub)
        self.pilha = QStackedWidget()
        self.pilha.setObjectName("conteudo")
        grupo = QButtonGroup(self)
        self.visao = VisaoGeral(fichas, cfg, self.ir_para)
        self.paginas = [PaginaAutomacao(f, cfg, cfg.pasta_saida.parent / "dados") for f in fichas]
        self.pilha.addWidget(self.visao)
        for p in self.paginas:
            self.pilha.addWidget(p)
            p.iniciou.connect(self._ao_iniciar)
            p.terminou.connect(self._ao_terminar)
            p.evento.connect(self._ao_evento)
        for i, nome in enumerate(["Visão geral", *[f.nome for f in fichas]]):
            b = QPushButton(nome)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, i=i: self.ir_para(i))
            grupo.addButton(b)
            ll.addWidget(b)
        self._botoes = grupo.buttons()
        ll.addStretch(1)
        rodape = QLabel("Dados fictícios · example.invalid")
        rodape.setObjectName("submarca")
        rodape.setContentsMargins(18, 0, 0, 0)
        ll.addWidget(rodape)
        raiz.addWidget(lateral)
        raiz.addWidget(self.pilha, 1)

        self.flutuante = Flutuante()
        self.ativa: PaginaAutomacao | None = None
        self.flutuante.pausar.connect(lambda: self.ativa and self.ativa.pausar())
        self.flutuante.continuar.connect(lambda: self.ativa and self.ativa.continuar())
        self.flutuante.parar.connect(lambda: self.ativa and self.ativa.parar())

    def ir_para(self, i: int) -> None:
        self.pilha.setCurrentIndex(i)
        self._botoes[i].setChecked(True)
        if i == 0:
            self.visao.atualizar()

    # ------------------------------------------------------------ fila ativa
    def _ao_iniciar(self, pagina: PaginaAutomacao) -> None:
        self.ativa = pagina
        for p in self.paginas:
            p.bloquear(True)
        self.flutuante.preparar_nova()
        self.flutuante.iniciar(1)

    def _ao_terminar(self, pagina: PaginaAutomacao) -> None:
        for p in self.paginas:
            p.bloquear(False)
        self.flutuante.finalizar(pagina.estado.text())
        self.ativa = None
        self.visao.atualizar()

    def _ao_evento(self, pagina: PaginaAutomacao, e) -> None:
        f, d = self.flutuante, e.dados
        if e.tipo == "inicio":
            f.iniciar(d["total"])
            f.titulo.setText(f"{estilo.MARCA} · {pagina.ficha.nome}")
        elif e.tipo == "linha_inicio":
            f.linha(d["indice"], pagina.total, d["auto"])
        elif e.tipo == "etapa":
            f.passo(d["etapa"])
        elif e.tipo == "linha_fim":
            f.progresso(pagina.feitas, f"{pagina.feitas} de {pagina.total} · "
                        + " · ".join(f"{v} {k}" for k, v in pagina.contagem.items()))
        elif e.tipo == "pausado":
            f.definir_pausado(True)
        elif e.tipo in ("retomado", "retomada_pedida"):
            f.definir_pausado(False)
        elif e.tipo == "pausa_pedida":
            f.definir_pausado(True)

    def closeEvent(self, ev) -> None:  # noqa: N802
        if self.ativa and self.ativa.trabalhador:
            self.ativa.parar()
            self.ativa.trabalhador.wait(15000)
        self.flutuante.close()
        super().closeEvent(ev)
