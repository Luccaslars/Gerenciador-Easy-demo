"""Widget flutuante: sempre por cima, mostra o andamento e deixa pausar/parar sem abrir a janela."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget


class Flutuante(QWidget):
    pausar = Signal()
    continuar = Signal()
    parar = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._arrasto: QPoint | None = None
        quadro = QFrame(self)
        quadro.setObjectName("flutuante")
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.addWidget(quadro)
        lay = QVBoxLayout(quadro)
        lay.setContentsMargins(14, 12, 14, 12)
        self.titulo = QLabel("Gerenciador Easy · Demo")
        self.titulo.setStyleSheet("font-weight:700;")
        self.item = QLabel("Aguardando")
        self.etapa = QLabel("")
        self.etapa.setObjectName("suave")
        self.contagem = QLabel("")
        self.contagem.setObjectName("suave")
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.botao_pausa = QPushButton("Pausar")
        self.botao_parar = QPushButton("Parar")
        self.botao_pausa.clicked.connect(self._alternar)
        self.botao_parar.clicked.connect(self.parar)
        botoes = QHBoxLayout()
        botoes.addWidget(self.botao_pausa)
        botoes.addWidget(self.botao_parar)
        for w in (self.titulo, self.item, self.etapa, self.barra, self.contagem):
            lay.addWidget(w)
        lay.addLayout(botoes)
        self.setFixedWidth(280)
        self._pausado = False

    def _alternar(self) -> None:
        (self.continuar if self._pausado else self.pausar).emit()

    def iniciar(self, total: int) -> None:
        self.barra.setMaximum(max(total, 1))
        self.barra.setValue(0)
        self.definir_pausado(False)
        self.botao_parar.setEnabled(True)
        self.item.setText("Preparando…")
        self.etapa.setText("")
        self.contagem.setText(f"0 de {total}")
        self.mover_para_canto()
        self.show()

    def linha(self, indice: int, total: int, auto: str) -> None:
        self.item.setText(auto)
        self.etapa.setText("")
        self.contagem.setText(f"{indice} de {total}")

    def passo(self, etapa: str) -> None:
        self.etapa.setText(etapa)

    def progresso(self, feitas: int, texto: str) -> None:
        self.barra.setValue(feitas)
        self.contagem.setText(texto)

    def definir_pausado(self, pausado: bool) -> None:
        self._pausado = pausado
        self.botao_pausa.setText("Continuar" if pausado else "Pausar")
        if pausado:
            self.etapa.setText("Em pausa (vale após o registro atual)")

    def finalizar(self, texto: str) -> None:
        self.item.setText(texto)
        self.etapa.setText("")
        self.botao_pausa.setEnabled(False)
        self.botao_parar.setEnabled(False)

    def preparar_nova(self) -> None:
        self.botao_pausa.setEnabled(True)

    def mover_para_canto(self) -> None:
        tela = self.screen().availableGeometry() if self.screen() else None
        if tela:
            self.adjustSize()
            self.move(tela.right() - self.width() - 24, tela.bottom() - self.sizeHint().height() - 24)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._arrasto = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._arrasto is not None:
            self.move(e.globalPosition().toPoint() - self._arrasto)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._arrasto = None
