"""Peças visuais comuns às páginas: cartão, selo de situação, faixa de avisos, número com rótulo e tecla de atalho."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from . import estilo, icones, paleta
from .situacao import rotulo_da_situacao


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
    """Aviso no alto da lista: título, explicação e, quando cabe, um botão de ação (Liberar a fila)."""
    acao = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("faixa")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 13, 20, 13)
        lay.setSpacing(16)
        self.icone = QLabel()
        self.icone.setFixedSize(22, 22)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.titulo, self.sub = rotulo("", quebra=True), rotulo("", quebra=True)
        for r in (self.titulo, self.sub):
            r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            textos.addWidget(r)
        self.botao = QPushButton()
        self.botao.clicked.connect(self.acao)
        lay.addWidget(self.icone, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(textos, 1)
        lay.addWidget(self.botao)
        self.tom = ""
        self.definir("")

    def definir(self, titulo: str, sub: str = "", tom: str = "neutro", acao: str = "") -> None:
        self.titulo.setText(titulo)
        self.sub.setText(sub)
        self.sub.setVisible(bool(sub))
        self.botao.setText(acao)
        self.botao.setVisible(bool(acao))
        if tom != self.tom:
            self.tom = tom
            self.setStyleSheet(estilo.faixa(tom))
            self.titulo.setStyleSheet("font-size:15px;font-weight:800;")
            self.icone.setPixmap(icones.pixmap("sino", paleta.tom(tom).texto, 22))
        self.setVisible(bool(titulo))

    def text(self) -> str:  # noqa: D401 - título e explicação, para leitura nos testes
        return " ".join(x for x in (self.titulo.text(), self.sub.text()) if x)


class Numero(QWidget):
    """Argola, número e rótulo numa linha (Concluídas, Erros, Verificar e Já feitas)."""

    def __init__(self, rotulo_texto: str, tom: str) -> None:
        super().__init__()
        cor = paleta.tom(tom).forte
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        argola = QLabel()
        argola.setPixmap(icones.pixmap("argola", cor, 16))
        self.numero = rotulo("0", "numero")
        self.numero.setStyleSheet(f"color:{cor};")
        self.rotulo = rotulo(rotulo_texto, "rotulo-numero")
        for w in (argola, self.numero, self.rotulo):
            lay.addWidget(w)

    def definir(self, valor: int | str) -> None:
        self.numero.setText(str(valor))


def numeros(ja_feito: str) -> dict[str, Numero]:
    """Os quatro números de uma automação, na ordem da tela."""
    return {"concluidas": Numero("Concluídas", "sucesso"), "erros": Numero("Erros", "erro"),
            "conferir": Numero("Verificar", "atencao"), "ja": Numero(rotulo_da_situacao(ja_feito) + "s", "destaque")}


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
