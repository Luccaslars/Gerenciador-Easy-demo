"""Perguntas da interface: um diálogo só, com título, texto, campo de observação opcional e botões nomeados.

O botão padrão (Enter) é sempre o que o chamador indicar; fechar a janela ou Esc vale como "cancelar".
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .componentes import rotulo

CANCELAR = "cancelar"


@dataclass(frozen=True)
class Resposta:
    botao: str
    observacao: str = ""


class Dialogo(QDialog):
    def __init__(self, pai: QWidget | None, titulo: str, texto: str, botoes: tuple[tuple[str, str], ...], *,
                 padrao: str = CANCELAR, primario: str = "", observacao: str = "", obrigatoria: bool = False) -> None:
        super().__init__(pai)
        self.setWindowTitle(titulo)
        self.setMinimumWidth(460)
        self.escolha = CANCELAR
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(rotulo(titulo, "secao", True))
        corpo = rotulo(texto, "suave", True)
        corpo.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(corpo)
        self.campo: QLineEdit | None = None
        if observacao:
            self.campo = QLineEdit()
            self.campo.setPlaceholderText(observacao)
            lay.addWidget(self.campo)
        linha = QHBoxLayout()
        linha.addStretch(1)
        self.botoes: dict[str, QPushButton] = {}
        for chave, nome in botoes:
            b = QPushButton(nome)
            b.setObjectName("primario" if chave == primario else "")
            b.setAutoDefault(chave == padrao)
            b.setDefault(chave == padrao)
            b.clicked.connect(lambda _=False, k=chave: self._escolher(k))
            linha.addWidget(b)
            self.botoes[chave] = b
        lay.addLayout(linha)
        if self.campo is not None and obrigatoria:
            confirmar = self.botoes[primario]
            confirmar.setEnabled(False)
            self.campo.textChanged.connect(lambda t: confirmar.setEnabled(bool(t.strip())))
        (self.campo or self.botoes[padrao]).setFocus()

    def _escolher(self, chave: str) -> None:
        self.escolha = chave
        self.accept()


def perguntar(pai: QWidget | None, titulo: str, texto: str, botoes: tuple[tuple[str, str], ...], **opcoes) -> Resposta:
    d = Dialogo(pai, titulo, texto, botoes, **opcoes)
    d.exec()
    return Resposta(d.escolha, d.campo.text().strip() if d.campo else "")


def avisar(pai: QWidget | None, titulo: str, texto: str) -> None:
    perguntar(pai, titulo, texto, ((CANCELAR, "Entendi"),))
