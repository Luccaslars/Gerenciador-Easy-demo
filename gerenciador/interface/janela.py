"""Janela principal: barra lateral escura, Visão Geral e uma página por automação."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..automacoes.base import Ficha
from ..nucleo.config import Config
from ..nucleo.diario import Diario
from . import estilo
from .flutuante import Flutuante
from .pagina import Indicador, PaginaAutomacao, cartao


def _pilula(texto: str, fundo: str, cor: str) -> QLabel:
    p = QLabel(texto)
    p.setObjectName("pilula")
    p.setStyleSheet(f"background:{fundo};color:{cor};")
    return p


class VisaoGeral(QWidget):
    def __init__(self, fichas: list[Ficha], cfg: Config, ir_para, nova_execucao) -> None:
        super().__init__()
        self.cfg, self.fichas, self.paginas = cfg, fichas, []
        self.ultima: PaginaAutomacao | None = None
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(32, 28, 32, 20)
        raiz.setSpacing(14)
        cab = QHBoxLayout()
        textos = QVBoxLayout()
        t = QLabel("Visão Geral")
        t.setObjectName("titulo")
        s = QLabel("Acompanhe o lote atual e acesse as automações disponíveis.")
        s.setObjectName("suave")
        textos.addWidget(t)
        textos.addWidget(s)
        b = QPushButton("Nova execução")
        b.setObjectName("primario")
        b.clicked.connect(nova_execucao)
        cab.addLayout(textos, 1)
        cab.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        raiz.addLayout(cab)

        tiles = QHBoxLayout()
        tiles.setSpacing(16)
        self.i_linhas = Indicador("Linhas no lote", estilo.TEXTO)
        self.i_concluidas = Indicador("Concluídas", estilo.COR_VERDE)
        self.i_taxa = Indicador("Taxa de sucesso", estilo.COR_AZUL)
        self.i_erros = Indicador("Erros", estilo.COR_VERMELHO)
        for w in (self.i_linhas, self.i_concluidas, self.i_taxa, self.i_erros):
            tiles.addWidget(w)
        raiz.addLayout(tiles)

        self.c_atual = cartao()
        la = QVBoxLayout(self.c_atual)
        la.setContentsMargins(20, 16, 20, 16)
        topo = QHBoxLayout()
        self.nome_atual = QLabel("")
        self.nome_atual.setStyleSheet("font-size:18px;font-weight:800;")
        self.selo_atual = _pilula("", "#e3f4fc", "#046a99")
        self.b_detalhes = QPushButton("Ver detalhes")
        topo.addWidget(self.nome_atual)
        topo.addWidget(self.selo_atual)
        topo.addStretch(1)
        topo.addWidget(self.b_detalhes)
        self.msg_atual = QLabel("")
        self.msg_atual.setObjectName("suave")
        self.barra_atual = QProgressBar()
        self.barra_atual.setTextVisible(False)
        la.addLayout(topo)
        la.addWidget(self.msg_atual)
        la.addWidget(self.barra_atual)
        raiz.addWidget(self.c_atual)

        c_lista = cartao()
        ll = QVBoxLayout(c_lista)
        ll.setContentsMargins(20, 14, 20, 10)
        ll.setSpacing(0)
        tl = QLabel("Automações")
        tl.setStyleSheet("font-size:16px;font-weight:800;padding-bottom:6px;")
        ll.addWidget(tl)
        for k, f in enumerate(fichas):
            linha = QFrame()
            linha.setStyleSheet("QFrame{border-top:1px solid #eef1f4;}")
            lh = QHBoxLayout(linha)
            lh.setContentsMargins(0, 8, 0, 8)
            nome = QLabel(f.nome)
            nome.setStyleSheet("border:none;font-size:14px;")
            ab = QPushButton("Abrir")
            ab.setStyleSheet("padding:4px 14px;")
            ab.clicked.connect(lambda _=False, i=k + 1: ir_para(i))
            pil = _pilula("Disponível", "#dcf5e3", "#12703a")
            pil.setStyleSheet(pil.styleSheet() + "border:none;")
            lh.addWidget(nome, 1)
            lh.addWidget(pil)
            lh.addWidget(ab)
            ll.addWidget(linha)
        raiz.addWidget(c_lista)

        h = QLabel("Histórico recente")
        h.setStyleSheet("font-size:16px;font-weight:800;")
        raiz.addWidget(h)
        quadro = cartao()
        ql = QVBoxLayout(quadro)
        ql.setContentsMargins(8, 4, 8, 4)
        self.tabela = QTableWidget(0, 5)
        self.tabela.setHorizontalHeaderLabels(["Quando", "Chave", "Estado", "Situação", "Resultado"])
        self.tabela.verticalHeader().setVisible(False)
        self.tabela.verticalHeader().setDefaultSectionSize(32)
        self.tabela.setShowGrid(False)
        self.tabela.horizontalHeader().setStretchLastSection(True)
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        ql.addWidget(self.tabela)
        raiz.addWidget(quadro, 1)
        self._ir_para = ir_para
        self.b_detalhes.clicked.connect(self._detalhes)
        self.atualizar()

    def _detalhes(self) -> None:
        alvo = self.ultima or (self.paginas[0] if self.paginas else None)
        if alvo is not None:
            self._ir_para(self.paginas.index(alvo) + 1)

    def atualizar(self) -> None:
        pgs = self.paginas
        linhas = sum(len(p.linhas_tabela) for p in pgs)
        concl = sum(p.contagem.get("Concluída", 0) for p in pgs)
        erros = sum(p.contagem.get("Erro", 0) for p in pgs)
        feitas = sum(p.feitas for p in pgs)
        self.i_linhas.definir(linhas)
        self.i_concluidas.definir(concl)
        self.i_erros.definir(erros)
        self.i_taxa.definir(f"{round(100 * concl / feitas)}%" if feitas else "-")
        p = self.ultima
        if p is None:
            self.nome_atual.setText(self.fichas[0].nome if self.fichas else "")
            self.selo_atual.setText("Aguardando planilha")
            self.msg_atual.setText("Nenhuma execução iniciada nesta sessão.")
            self.barra_atual.setMaximum(1)
            self.barra_atual.setValue(0)
        else:
            self.nome_atual.setText(p.ficha.nome)
            self.selo_atual.setText("Em execução" if p.trabalhador else "Execução encerrada")
            self.msg_atual.setText(p.estado.text())
            self.barra_atual.setMaximum(max(p.total, 1))
            self.barra_atual.setValue(p.feitas)
        registros = []
        if self.cfg.banco.exists():
            d = Diario(self.cfg.banco)
            try:
                registros = [r for r in d.historico(40) if r[2] != "EM_ANDAMENTO"][:8]
            finally:
                d.fechar()
        self.tabela.setRowCount(len(registros))
        for i, reg in enumerate(registros):
            for j, v in enumerate(reg):
                self.tabela.setItem(i, j, QTableWidgetItem("" if v is None else str(v)))
        self.tabela.resizeColumnsToContents()


class JanelaPrincipal(QMainWindow):
    def __init__(self, fichas: list[Ficha], cfg: Config) -> None:
        super().__init__()
        self.setWindowTitle(estilo.TITULO_JANELA)
        self.resize(1280, 800)
        self.cfg = cfg
        corpo = QWidget()
        self.setCentralWidget(corpo)
        raiz = QHBoxLayout(corpo)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(230)
        ll = QVBoxLayout(lateral)
        ll.setContentsMargins(14, 28, 14, 20)
        ll.setSpacing(6)
        marca = QLabel(estilo.MARCA)
        marca.setObjectName("marca")
        marca.setContentsMargins(6, 0, 0, 0)
        sub = QLabel(estilo.SUBMARCA)
        sub.setObjectName("submarca")
        sub.setContentsMargins(6, 0, 0, 22)
        ll.addWidget(marca)
        ll.addWidget(sub)
        self.pilha = QStackedWidget()
        self.pilha.setObjectName("conteudo")
        grupo = QButtonGroup(self)
        self.visao = VisaoGeral(fichas, cfg, self.ir_para, lambda: self.ir_para(1 if fichas else 0))
        self.paginas = [PaginaAutomacao(f, cfg, cfg.pasta_saida.parent / "dados") for f in fichas]
        self.visao.paginas = self.paginas
        self.pilha.addWidget(self.visao)
        for p in self.paginas:
            self.pilha.addWidget(p)
            p.iniciou.connect(self._ao_iniciar)
            p.terminou.connect(self._ao_terminar)
            p.evento.connect(self._ao_evento)
        for i, nome in enumerate(["Visão Geral", *[f.nome for f in fichas]]):
            b = QPushButton(nome)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, i=i: self.ir_para(i))
            grupo.addButton(b)
            ll.addWidget(b)
        self._botoes = grupo.buttons()
        ll.addStretch(1)
        sobre = QPushButton("Sobre")
        sobre.setObjectName("nav")
        sobre.clicked.connect(self._sobre)
        ll.addWidget(sobre)
        raiz.addWidget(lateral)
        raiz.addWidget(self.pilha, 1)

        self.flutuante = Flutuante()
        self.ativa: PaginaAutomacao | None = None
        self.flutuante.pausar.connect(lambda: self.ativa and self.ativa.pausar())
        self.flutuante.continuar.connect(lambda: self.ativa and self.ativa.continuar())
        self.flutuante.parar.connect(lambda: self.ativa and self.ativa.parar())
        self.flutuante.abrir_app.connect(self._trazer_janela)

    def _sobre(self) -> None:
        QMessageBox.information(self, "Sobre", "Painel de Automações · versão de demonstração.\n"
                                "Todas as ações acontecem num portal fictício local, com dados fictícios.")

    def _trazer_janela(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def ir_para(self, i: int) -> None:
        self.pilha.setCurrentIndex(i)
        self._botoes[i].setChecked(True)
        if i == 0:
            self.visao.atualizar()

    # ------------------------------------------------------------ fila ativa
    def _contagens(self, pagina: PaginaAutomacao) -> None:
        self.flutuante.contagens(pagina.contagem.get("Concluída", 0), pagina.contagem.get("Erro", 0),
                                 pagina.contagem.get(pagina.ficha.ja_feito, 0), max(pagina.total - pagina.feitas, 0))

    def _ao_iniciar(self, pagina: PaginaAutomacao) -> None:
        self.ativa = self.visao.ultima = pagina
        for p in self.paginas:
            p.bloquear(True)
        f = self.flutuante
        f.preparar_nova()
        f.configurar(pagina.ficha.nome, "Auto atual" if pagina.ficha.chave == "FATURAMENTO" else "AIT atual",
                     pagina.ficha.ja_feito.replace("Já ", "Já ").capitalize())
        f.iniciar(max(pagina.total, 1))
        self._contagens(pagina)

    def _ao_terminar(self, pagina: PaginaAutomacao) -> None:
        for p in self.paginas:
            p.bloquear(False)
        self.flutuante.finalizar(pagina.estado.text())
        self._contagens(pagina)
        self.ativa = None
        self.visao.atualizar()

    def _ao_evento(self, pagina: PaginaAutomacao, e) -> None:
        f, d = self.flutuante, e.dados
        if e.tipo == "inicio":
            f.iniciar(d["total"])
        elif e.tipo == "linha_inicio":
            f.linha(d["indice"], pagina.total, d["auto"])
        elif e.tipo == "etapa":
            f.passo(d["etapa"])
        elif e.tipo == "linha_fim":
            f.progresso(pagina.feitas, "", pagina.total)
            self._contagens(pagina)
        elif e.tipo in ("pausado", "pausa_pedida"):
            f.definir_pausado(True)
        elif e.tipo in ("retomado", "retomada_pedida"):
            f.definir_pausado(False)

    def closeEvent(self, ev) -> None:  # noqa: N802
        if self.ativa and self.ativa.trabalhador:
            self.ativa.parar()
            self.ativa.trabalhador.wait(15000)
        self.flutuante.close()
        super().closeEvent(ev)
