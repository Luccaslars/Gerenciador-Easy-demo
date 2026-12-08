"""Widget flutuante: sempre por cima, compacto ou expandido; pausa/para sem abrir a janela."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

from . import estilo


class BotaoIcone(QPushButton):
    """Botão sem texto que desenha o próprio ícone (pausa, parar, setas e fechar)."""

    def __init__(self, forma: str) -> None:
        super().__init__()
        self.forma = forma
        self.setFixedSize(30, 30)
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}"
                           "QPushButton:hover{background:#eef1f4;border-radius:8px;}")

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cor = QColor("#4b5563" if self.isEnabled() else "#b6bec9")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cor)
        w, h = self.width(), self.height()
        if self.forma == "pausa":
            p.drawRoundedRect(QRectF(w / 2 - 6, h / 2 - 7, 4, 14), 1.5, 1.5)
            p.drawRoundedRect(QRectF(w / 2 + 2, h / 2 - 7, 4, 14), 1.5, 1.5)
        elif self.forma == "continuar":
            p.drawPolygon([QPoint(int(w / 2 - 5), int(h / 2 - 8)), QPoint(int(w / 2 - 5), int(h / 2 + 8)),
                           QPoint(int(w / 2 + 7), int(h / 2))])
        elif self.forma == "parar":
            p.drawRoundedRect(QRectF(w / 2 - 6, h / 2 - 6, 12, 12), 2, 2)
        else:
            pen = QPen(cor, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            c = QPoint(w // 2, h // 2)
            if self.forma == "fechar":
                p.drawLine(c.x() - 6, c.y() - 6, c.x() + 6, c.y() + 6)
                p.drawLine(c.x() - 6, c.y() + 6, c.x() + 6, c.y() - 6)
            else:  # "baixo" | "cima"
                d = 3 if self.forma == "baixo" else -3
                p.drawLine(c.x() - 6, c.y() - d, c.x(), c.y() + d)
                p.drawLine(c.x(), c.y() + d, c.x() + 6, c.y() - d)


class Flutuante(QWidget):
    pausar = Signal()
    continuar = Signal()
    parar = Signal()
    abrir_app = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._arrasto: QPoint | None = None
        self._pausado = False
        self._expandido = False
        quadro = QFrame(self)
        quadro.setObjectName("flutuante")
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.addWidget(quadro)
        lay = QVBoxLayout(quadro)
        lay.setContentsMargins(18, 14, 14, 16)
        lay.setSpacing(10)

        cab = QHBoxLayout()
        cab.setSpacing(8)
        self.ponto = QLabel()
        self.ponto.setFixedSize(14, 14)
        self.titulo = QLabel("Automação")
        self.titulo.setStyleSheet("font-size:16px;font-weight:800;")
        self.andamento = QLabel("0/0 · 0%")
        self.andamento.setStyleSheet(f"color:{estilo.TEXTO_SUAVE};font-size:15px;font-weight:600;")
        self.selo = QLabel("Demo")
        self.selo.setObjectName("selo")
        self.i_pausa, self.i_parar = BotaoIcone("pausa"), BotaoIcone("parar")
        self.i_expandir, self.i_fechar = BotaoIcone("baixo"), BotaoIcone("fechar")
        for w in (self.ponto, self.titulo, self.andamento, self.selo):
            cab.addWidget(w)
        cab.addStretch(1)
        for w in (self.i_pausa, self.i_parar, self.i_expandir, self.i_fechar):
            cab.addWidget(w)
        lay.addLayout(cab)

        self.barra = QProgressBar()
        self.barra.setObjectName("fina")
        self.barra.setTextVisible(False)
        lay.addWidget(self.barra)
        self.etapa = QLabel("Aguardando")
        self.etapa.setStyleSheet(f"color:{estilo.TEXTO_SUAVE};font-size:14px;")
        lay.addWidget(self.etapa)

        self.detalhes = QWidget()
        dl = QVBoxLayout(self.detalhes)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(10)
        grade = QHBoxLayout()
        grade.setSpacing(8)
        self._numeros: dict[str, QLabel] = {}
        self._rotulos: dict[str, QLabel] = {}
        for chave, rotulo, cor in (("concluidas", "Concluídas", estilo.COR_VERDE), ("erros", "Erros", estilo.COR_VERMELHO),
                                   ("ja", "Já feito", estilo.COR_ROXO), ("restantes", "Restantes", estilo.COR_AZUL)):
            mini = QFrame()
            mini.setObjectName("mini")
            ml = QVBoxLayout(mini)
            ml.setContentsMargins(12, 8, 12, 8)
            ml.setSpacing(0)
            r, n = QLabel(rotulo), QLabel("0")
            r.setStyleSheet(f"color:{estilo.TEXTO_SUAVE};font-size:13px;")
            n.setStyleSheet(f"color:{cor};font-size:22px;font-weight:800;")
            ml.addWidget(r)
            ml.addWidget(n)
            grade.addWidget(mini)
            self._numeros[chave], self._rotulos[chave] = n, r
        dl.addLayout(grade)
        info = QGridLayout()
        info.setHorizontalSpacing(14)
        info.setVerticalSpacing(4)
        self.rotulo_item = QLabel("Auto atual")
        self.item = QLabel("-")
        self.item.setStyleSheet("font-weight:700;font-size:15px;")
        self.rotulo_etapa = QLabel("Etapa")
        self.etapa_atual = QLabel("-")
        self.etapa_atual.setStyleSheet("font-weight:700;font-size:15px;")
        for w in (self.rotulo_item, self.rotulo_etapa):
            w.setStyleSheet(f"color:{estilo.TEXTO_SUAVE};font-size:14px;")
        info.addWidget(self.rotulo_item, 0, 0)
        info.addWidget(self.item, 0, 1)
        info.addWidget(self.rotulo_etapa, 1, 0)
        info.addWidget(self.etapa_atual, 1, 1)
        info.setColumnStretch(1, 1)
        dl.addLayout(info)
        botoes = QHBoxLayout()
        botoes.setSpacing(8)
        self.botao_pausa, self.botao_parar = QPushButton("Pausar"), QPushButton("Parar")
        self.botao_parar.setObjectName("perigo")
        self.botao_app = QPushButton("Abrir app")
        for b in (self.botao_pausa, self.botao_parar, self.botao_app):
            b.setStyleSheet("font-weight:700;padding:11px 0;")
            botoes.addWidget(b, 1)
        dl.addLayout(botoes)
        lay.addWidget(self.detalhes)

        self.i_pausa.clicked.connect(self._alternar)
        self.botao_pausa.clicked.connect(self._alternar)
        self.i_parar.clicked.connect(self.parar)
        self.botao_parar.clicked.connect(self.parar)
        self.i_expandir.clicked.connect(lambda: self.expandir(not self._expandido))
        self.i_fechar.clicked.connect(self.hide)
        self.botao_app.clicked.connect(self.abrir_app)
        self._cor_ponto(estilo.DESTAQUE)
        self.expandir(False)

    # ---------------------------------------------------------------- aparência
    def _cor_ponto(self, cor: str) -> None:
        self.ponto.setStyleSheet(f"background:{cor};border-radius:7px;")

    def expandir(self, sim: bool) -> None:
        self._expandido = sim
        self.detalhes.setVisible(sim)
        self.i_pausa.setVisible(not sim)
        self.i_parar.setVisible(not sim)
        self.selo.setVisible(True)
        self.i_expandir.forma = "cima" if sim else "baixo"
        self.i_expandir.update()
        self.setFixedWidth(400 if sim else 440)
        self.adjustSize()

    def _alternar(self) -> None:
        (self.continuar if self._pausado else self.pausar).emit()

    # ---------------------------------------------------------------- andamento
    def configurar(self, nome: str, rotulo_item: str, rotulo_ja: str) -> None:
        self.titulo.setText(nome)
        self.rotulo_item.setText(rotulo_item)
        self._rotulos["ja"].setText(rotulo_ja)

    def iniciar(self, total: int) -> None:
        self.barra.setMaximum(max(total, 1))
        self.barra.setValue(0)
        self.definir_pausado(False)
        self.botao_parar.setEnabled(True)
        self.i_parar.setEnabled(True)
        self.etapa.setText("Preparando…")
        self.item.setText("-")
        self.etapa_atual.setText("-")
        self.andamento.setText(f"0/{total} · 0%")
        self._cor_ponto(estilo.DESTAQUE)
        self.mover_para_canto()
        self.show()

    def linha(self, indice: int, total: int, auto: str) -> None:
        self.item.setText(auto)
        self.etapa_atual.setText("-")

    def passo(self, etapa: str) -> None:
        legivel = etapa.replace("_", " ").capitalize()
        self.etapa_atual.setText(legivel)
        if not self._pausado:
            self.etapa.setText(f"Executando · {legivel}")

    def progresso(self, feitas: int, texto: str, total: int | None = None) -> None:
        self.barra.setValue(feitas)
        total = total if total is not None else self.barra.maximum()
        self.andamento.setText(f"{feitas}/{total} · {round(100 * feitas / max(total, 1))}%")

    def contagens(self, concluidas: int, erros: int, ja: int, restantes: int) -> None:
        for chave, valor in (("concluidas", concluidas), ("erros", erros), ("ja", ja), ("restantes", restantes)):
            self._numeros[chave].setText(str(valor))

    def definir_pausado(self, pausado: bool) -> None:
        self._pausado = pausado
        self.botao_pausa.setText("Continuar" if pausado else "Pausar")
        self.i_pausa.forma = "continuar" if pausado else "pausa"
        self.i_pausa.update()
        self._cor_ponto("#e08a1e" if pausado else estilo.DESTAQUE)
        if pausado:
            self.etapa.setText("Em pausa (vale após o registro atual)")

    def finalizar(self, texto: str) -> None:
        self.etapa.setText(texto)
        self.botao_pausa.setEnabled(False)
        self.botao_parar.setEnabled(False)
        self.i_pausa.setEnabled(False)
        self.i_parar.setEnabled(False)
        self._cor_ponto(estilo.COR_VERDE)

    def preparar_nova(self) -> None:
        self.botao_pausa.setEnabled(True)
        self.i_pausa.setEnabled(True)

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
