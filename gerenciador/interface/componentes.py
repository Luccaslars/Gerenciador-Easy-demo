"""Peças visuais comuns às páginas: cartão, selo de situação, faixa de avisos, número com rótulo e tecla de atalho."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import estilo, icones, paleta


def cartao() -> QFrame:
    q = QFrame()
    q.setObjectName("cartao")
    return q


def rotulo(texto: str, nome: str = "", quebra: bool = False) -> QLabel:
    r = QLabel(texto)
    if nome:
        r.setObjectName(nome)
    r.setWordWrap(quebra)
    return r


def icone_cartao(nome: str, tamanho: int = 40) -> QLabel:
    """Ícone azul num quadrado claro (cabeçalho dos cartões de planilha, parâmetro e automação)."""
    ic = QLabel()
    ic.setObjectName("icone-cartao")
    ic.setFixedSize(tamanho, tamanho)
    ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
    ic.setPixmap(icones.pixmap(nome, paleta.AZUL_ESCURO, tamanho // 2))
    return ic


class RotuloEncurtado(QLabel):
    """Texto que encurta com reticências quando falta espaço; a dica mostra o texto inteiro."""

    def __init__(self, texto: str = "", nome: str = "", direita: bool = False) -> None:
        super().__init__()
        self._completo = ""
        if nome:
            self.setObjectName(nome)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setAlignment((Qt.AlignmentFlag.AlignRight if direita else Qt.AlignmentFlag.AlignLeft)
                          | Qt.AlignmentFlag.AlignVCenter)
        self.definir(texto)

    def definir(self, texto: str) -> None:
        self._completo = texto
        self.setToolTip(texto)
        self._encurtar()

    setText = definir  # noqa: N815 - quem chama setText também ganha o encurtamento

    def texto(self) -> str:
        return self._completo

    def _encurtar(self) -> None:
        largura = max(self.width(), 10)
        QLabel.setText(self, self.fontMetrics().elidedText(self._completo, Qt.TextElideMode.ElideRight, largura))

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        self._encurtar()


class Selo(QLabel):
    """Pílula "● texto" no tom da situação (informação, atenção, erro, sucesso, neutro)."""

    def __init__(self, texto: str = "", tom: str = "neutro", ponto: bool = True) -> None:
        super().__init__()
        self.setObjectName("selo")
        self.ponto = ponto
        self.tom = tom
        self.definir(texto, tom)

    def definir(self, texto: str, tom: str = "neutro") -> None:
        self.tom = tom
        self.setText(f"● {texto}" if self.ponto and texto else texto)
        self.setStyleSheet(estilo.selo(tom))
        self.setVisible(bool(texto))

    def texto(self) -> str:
        return self.text().removeprefix("● ")


class Faixa(QFrame):
    """Faixa colorida de avisos: ícone de informação e o texto, no tom da situação."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("faixa")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(10)
        self.icone = QLabel()
        self.icone.setFixedSize(20, 20)
        self.rotulo = QLabel("")
        self.rotulo.setWordWrap(True)
        self.rotulo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.icone, 0, Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.rotulo, 1)
        self.tom = "informacao"
        self.definir("", "informacao")

    def definir(self, texto: str, tom: str = "informacao") -> None:
        self.tom = tom
        self.rotulo.setText(texto)
        self.setStyleSheet(estilo.faixa(tom))
        self.icone.setPixmap(icones.pixmap("info", paleta.tom(tom).texto, 20))
        self.setVisible(bool(texto))

    def text(self) -> str:  # noqa: D401 - mesmo nome do QLabel, para leitura nos testes e na Visão Geral
        return self.rotulo.text()


class Numero(QWidget):
    """Número grande com o rótulo embaixo (Total, Concluídas, Erros, Restantes)."""

    def __init__(self, rotulo_texto: str, cor: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.numero = rotulo("0", "numero")
        self.numero.setStyleSheet(f"color:{cor};")
        self.rotulo = rotulo(rotulo_texto, "rotulo-numero")
        lay.addWidget(self.numero)
        lay.addWidget(self.rotulo)

    def definir(self, valor: int | str) -> None:
        self.numero.setText(str(valor))


def teclas(*nomes: str) -> QWidget:
    """Atalho desenhado como teclas: teclas("Ctrl", "Alt", "P")."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    for k, nome in enumerate(nomes):
        if k:
            lay.addWidget(rotulo("+", "terciario"))
        lay.addWidget(rotulo(nome, "tecla"))
    return w


def item_lista(esquerda: QWidget, direita: QWidget | None = None, primeiro: bool = False) -> QFrame:
    """Linha de lista dentro de um cartão, com separador em cima (menos na primeira)."""
    q = QFrame()
    q.setObjectName("" if primeiro else "item-lista")
    lay = QHBoxLayout(q)
    lay.setContentsMargins(0, 10, 0, 10)
    lay.setSpacing(12)
    lay.addWidget(esquerda, 1)
    if direita is not None:
        lay.addWidget(direita, 0, Qt.AlignmentFlag.AlignVCenter)
    return q


class DoisTextos(QWidget):
    """Título com um texto suave embaixo; `titulo` e `sub` ficam acessíveis para ajustes de estilo."""

    def __init__(self, titulo: str, sub: str, nome_titulo: str = "valor-campo") -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.titulo, self.sub = rotulo(titulo, nome_titulo), rotulo(sub, "suave", True)
        lay.addWidget(self.titulo)
        lay.addWidget(self.sub)


def dois_textos(titulo: str, sub: str, nome_titulo: str = "valor-campo") -> DoisTextos:
    return DoisTextos(titulo, sub, nome_titulo)
