"""Visão Geral: os quatro números de cada automação, as Pendências das três e as últimas filas. Só lê."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLayout,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..nucleo.config import Config
from . import historico, icones, paleta
from . import situacao as S
from .componentes import RotuloEncurtado, Selo, cartao, item_lista, numeros, rotulo
from .pagina import PaginaAutomacao
from .util import abrir_pasta


def _limpar(lay: QLayout) -> None:
    while lay.count():
        item = lay.takeAt(0)
        if item is None:
            break
        w, sub_layout = item.widget(), item.layout()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif sub_layout is not None:
            _limpar(sub_layout)


class CartaoAutomacao(QFrame):
    """Nome, situação, os quatro números, o andamento e a planilha de uma automação."""

    def __init__(self, pagina: PaginaAutomacao, abrir) -> None:
        super().__init__()
        self.setObjectName("cartao")
        self.pagina = pagina
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(14)
        topo = QHBoxLayout()
        topo.addWidget(rotulo(pagina.ficha.nome, "titulo"), 1)
        self.selo = Selo()
        topo.addWidget(self.selo)
        lay.addLayout(topo)
        grade = QGridLayout()
        grade.setVerticalSpacing(6)
        self.numeros = numeros(pagina.ficha.ja_feito)
        for k, n in enumerate(self.numeros.values()):
            grade.addWidget(n, k // 2, k % 2, Qt.AlignmentFlag.AlignLeft)
        lay.addLayout(grade)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        lay.addWidget(self.barra)
        base = QHBoxLayout()
        self.arquivo = RotuloEncurtado("", "suave")
        self.b_abrir = QPushButton("Abrir")
        self.b_abrir.clicked.connect(abrir)
        base.addWidget(self.arquivo, 1)
        base.addWidget(self.b_abrir)
        lay.addLayout(base)

    def atualizar(self) -> None:
        p = self.pagina
        self.selo.definir(*p.situacao())
        cont = p.contagem_por_grupo()
        for chave, n in self.numeros.items():
            n.definir(cont[chave])
        self.barra.setMaximum(max(p.total, 1))
        self.barra.setValue(p.feitas)
        self.barra.setVisible(p.rodando)
        nome = p.nome_planilha.texto()
        if not p.linhas:
            texto = "Nenhuma planilha"
        elif p.rodando:
            texto = f"{p.feitas} de {p.total}" + (f" · {p.agora}" if p.agora else "")
        elif p.fim_em:
            texto = f"{nome} · às {p.fim_em:%H:%M}"
        else:
            texto = f"{nome} · {S.plural(len(p.linhas), 'linha', 'linhas')}"
        self.arquivo.definir(texto)


class VisaoGeral(QWidget):
    def __init__(self, cfg: Config, paginas: list[PaginaAutomacao], ir_para_pagina) -> None:
        super().__init__()
        self.setObjectName("pagina")
        self.cfg, self.paginas, self._ir = cfg, paginas, ir_para_pagina
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(32, 22, 32, 20)
        raiz.setSpacing(18)
        grade = QHBoxLayout()
        grade.setSpacing(18)
        self.cartoes = [CartaoAutomacao(p, lambda _=False, p=p: self._ir(p)) for p in paginas]
        for c in self.cartoes:
            grade.addWidget(c, 1)
        raiz.addLayout(grade)
        c_pend, self.lista_pendencias, self.titulo_pendencias = self._cartao_lista("Pendências")
        c_filas, self.lista_filas, _ = self._cartao_lista("Últimas filas")
        baixo = QHBoxLayout()
        baixo.setSpacing(18)
        baixo.addWidget(c_pend, 5)
        baixo.addWidget(c_filas, 3)
        raiz.addLayout(baixo, 1)
        self.atualizar()

    @staticmethod
    def _cartao_lista(titulo: str):
        c = cartao()
        lay = QVBoxLayout(c)
        lay.setContentsMargins(22, 16, 12, 12)
        lay.setSpacing(6)
        t = rotulo(titulo, "secao")
        lay.addWidget(t)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.Shape.NoFrame)
        rolagem.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        dentro = QWidget()
        lista = QVBoxLayout(dentro)
        lista.setContentsMargins(0, 0, 10, 0)
        lista.setSpacing(0)
        rolagem.setWidget(dentro)
        lay.addWidget(rolagem, 1)
        return c, lista, t

    def _nome(self, chave: str) -> str:
        return next((p.ficha.nome for p in self.paginas if p.ficha.chave == chave), chave.capitalize())

    def ocorrencias(self) -> list[tuple[str, str, str, str, str, str, PaginaAutomacao | None]]:
        """(situação, tom, automação, Auto, resultado, o que fazer, página), com os bloqueios primeiro."""
        saida: list[tuple[str, str, str, str, str, str, PaginaAutomacao | None]] = []
        pend = self.paginas[0].pendencias if self.paginas else historico.pendencias(self.cfg)
        for automacao, auto, estado, _ in pend:
            pagina = next((p for p in self.paginas if p.ficha.chave == automacao), None)
            saida.append(("Bloqueio", "erro", self._nome(automacao), auto, S.texto_legivel(estado),
                          "Confira no portal e libere a fila.", pagina))
        for p in self.paginas:
            for ln in p.abertas():
                if not p.bloqueia(ln):
                    grupo = p.grupo(ln) or ""
                    saida.append((S.rotulo_da_situacao(ln.status), S.TOM_DA_CATEGORIA[grupo], p.ficha.nome, ln.auto,
                                  S.mensagem_legivel(ln.resultado), p.fazer(ln)[0], p))
        return saida

    def _linha_pendencia(self, dados, primeiro: bool) -> QFrame:
        situacao, tom, automacao, auto, resultado, fazer, pagina = dados
        esquerda = QWidget()
        h = QHBoxLayout(esquerda)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(14)
        nome = QVBoxLayout()
        nome.setSpacing(1)
        nome.addWidget(rotulo(auto, "valor-campo"))
        nome.addWidget(rotulo(automacao, "suave"))
        quadro = QWidget()
        quadro.setLayout(nome)
        nome.setContentsMargins(0, 0, 0, 0)
        quadro.setFixedWidth(118)
        h.addWidget(quadro)
        textos = QVBoxLayout()
        textos.setSpacing(1)
        titulo = RotuloEncurtado(f"{situacao} · {resultado}" if resultado else situacao)
        titulo.setStyleSheet(f"color:{paleta.tom(tom).texto};font-weight:600;")
        textos.addWidget(titulo)
        textos.addWidget(RotuloEncurtado(fazer, "suave"))
        h.addLayout(textos, 1)
        ver = None
        if pagina is not None:
            ver = QPushButton("Ver")
            ver.clicked.connect(lambda _=False: self._ir(pagina, auto))
        return item_lista(esquerda, ver, primeiro=primeiro)

    def atualizar(self) -> None:
        for c in self.cartoes:
            c.atualizar()
        _limpar(self.lista_pendencias)
        ocorrencias = self.ocorrencias()
        self.titulo_pendencias.setText(f"Pendências   {len(ocorrencias)}" if ocorrencias else "Pendências")
        if not ocorrencias:
            self.lista_pendencias.addWidget(rotulo("Nenhuma pendência.", "suave"))
        for k, dados in enumerate(ocorrencias):
            self.lista_pendencias.addWidget(self._linha_pendencia(dados, k == 0))
        self.lista_pendencias.addStretch(1)

        _limpar(self.lista_filas)
        filas = historico.execucoes(self.cfg, 6, {p.ficha.chave: p.ficha.status() for p in self.paginas})
        if not filas:
            self.lista_filas.addWidget(rotulo("Nenhuma fila ainda.", "suave"))
        for k, e in enumerate(filas):
            texto = QWidget()
            v = QVBoxLayout(texto)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(1)
            v.addWidget(rotulo(f"{self._nome(e['automacao'])} · {S.plural(e['linhas'], 'linha', 'linhas')}",
                               "valor-campo"))
            v.addWidget(RotuloEncurtado(historico.quando(e["inicio"], e["fim"]), "suave"))
            v.addWidget(RotuloEncurtado(S.resumo(e["concluidas"], e["erros"], e["conferir"]), "suave"))
            link = QPushButton()
            link.setIcon(icones.icone("abrir", paleta.TEXTO, 16))
            link.setToolTip("Abrir a pasta das cópias de resultado")
            link.clicked.connect(lambda: abrir_pasta(self.cfg.pasta_resultados))
            self.lista_filas.addWidget(item_lista(texto, link, primeiro=k == 0))
        self.lista_filas.addStretch(1)
