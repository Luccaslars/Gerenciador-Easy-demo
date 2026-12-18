"""Widget flutuante: sempre por cima, compacto ou expandido; pausa e para sem abrir a janela.

Topo: ícone do aplicativo, nome da automação, andamento, selo "Demo" e os botões. Rodapé em duas partes: à esquerda
o estado com a cor da situação ("● Executando", "● Pausado", "● Fila concluída"...), à direita "Auto · etapa"
(encurtado com reticências sem cortar o estado). No fim da fila ficam só o ✕ e "N concluídas · M erros".
Pausar e Parar só pedem: o controlador atende entre um registro e outro.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

from . import icones, paleta
from .componentes import RotuloEncurtado, Selo

EXECUTANDO = "Executando"
PAUSANDO = "Pausando após o registro atual…"
PAUSADO = "Pausado"
PARANDO = "Parando após o registro atual…"


class BotaoIcone(QPushButton):
    """Botão sem texto que desenha o próprio ícone (pausa, continuar, parar, setas e fechar)."""

    def __init__(self, forma: str, cor: str = paleta.TEXTO) -> None:
        super().__init__()
        self.forma, self.cor = forma, cor
        self.setFixedSize(30, 30)
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton{background:transparent;border:none;}"
                           f"QPushButton:hover{{background:{paleta.SEPARADOR};border-radius:8px;}}")

    def paintEvent(self, ev) -> None:  # noqa: N802
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cor = QColor(self.cor if self.isEnabled() else paleta.TEXTO_DESATIVADO)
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
            p.setPen(QPen(cor, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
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
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # sem fundo preto nos cantos arredondados
        self.setWindowIcon(icones.icone_app())
        self._arrasto: QPoint | None = None
        self._pausado = False
        self._expandido = False
        self._preferir_expandido = False
        self.terminada = False
        quadro = QFrame(self)
        quadro.setObjectName("flutuante")
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.addWidget(quadro)
        lay = QVBoxLayout(quadro)
        lay.setContentsMargins(16, 12, 12, 14)
        lay.setSpacing(10)

        cab = QHBoxLayout()
        cab.setSpacing(8)
        self.icone = QLabel()
        self.icone.setPixmap(icones.pixmap("app", "", 24))
        self.titulo = QLabel("Automação")
        self.titulo.setStyleSheet("font-size:16px;font-weight:800;")
        self.andamento = QLabel("0/0 · 0%")
        self.andamento.setStyleSheet(f"color:{paleta.TEXTO_SUAVE};font-size:15px;font-weight:600;")
        self.selo = Selo("Demo", "atencao", ponto=False)
        self.i_pausa = BotaoIcone("pausa")
        self.i_parar = BotaoIcone("parar", paleta.TONS["erro"].forte)
        self.i_expandir, self.i_fechar = BotaoIcone("baixo"), BotaoIcone("fechar")
        self.i_pausa.setToolTip("Pausar após o registro atual")
        self.i_parar.setToolTip("Parar após o registro atual")
        for w in (self.icone, self.titulo, self.andamento, self.selo):
            cab.addWidget(w)
        cab.addStretch(1)
        for w in (self.i_pausa, self.i_parar, self.i_expandir, self.i_fechar):
            cab.addWidget(w)
        lay.addLayout(cab)

        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        lay.addWidget(self.barra)
        rodape = QHBoxLayout()
        rodape.setSpacing(12)
        self.estado = QLabel("")
        self.estado.setStyleSheet("font-weight:700;")
        self.detalhe = RotuloEncurtado("", direita=True)
        self.detalhe.setStyleSheet(f"color:{paleta.TEXTO_SUAVE};")
        rodape.addWidget(self.estado, 0)
        rodape.addWidget(self.detalhe, 1)
        lay.addLayout(rodape)
        self.tom_estado = "informacao"

        self.detalhes = QWidget()
        dl = QVBoxLayout(self.detalhes)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(10)
        grade = QHBoxLayout()
        grade.setSpacing(8)
        self._numeros: dict[str, QLabel] = {}
        self._rotulos: dict[str, QLabel] = {}
        for chave, rotulo, tom in (("concluidas", "Concluídas", "sucesso"), ("erros", "Erros", "erro"),
                                   ("conferir", "A conferir", "atencao"), ("ja", "Já feito", "destaque"),
                                   ("restantes", "Restantes", "informacao")):
            mini = QFrame()
            mini.setObjectName("mini")
            ml = QVBoxLayout(mini)
            ml.setContentsMargins(12, 8, 12, 8)
            ml.setSpacing(0)
            r, n = QLabel(rotulo), QLabel("0")
            r.setStyleSheet(f"color:{paleta.TEXTO_SUAVE};font-size:12px;")
            n.setStyleSheet(f"color:{paleta.tom(tom).forte};font-size:22px;font-weight:800;")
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
        self.rotulo_etapa = QLabel("Etapa")
        self.etapa_atual = QLabel("-")
        for w in (self.item, self.etapa_atual):
            w.setStyleSheet("font-weight:700;font-size:14px;")
        for w in (self.rotulo_item, self.rotulo_etapa):
            w.setStyleSheet(f"color:{paleta.TEXTO_SUAVE};font-size:13px;")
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
            b.setMinimumHeight(38)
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
        self.definir_estado(EXECUTANDO, "informacao")
        self.expandir(False)

    # ---------------------------------------------------------------- aparência
    def expandir(self, sim: bool) -> None:
        sim = sim and not self.terminada
        self._expandido = sim
        if not self.terminada:
            self._preferir_expandido = sim
        self.detalhes.setVisible(sim)
        self.i_expandir.forma = "cima" if sim else "baixo"
        self.i_expandir.update()
        self.i_parar.setVisible(not sim and not self.terminada)
        self.setFixedWidth(460)
        self.adjustSize()

    def definir_estado(self, texto: str, tom: str) -> None:
        """Estado à esquerda do rodapé, com a cor do tom da situação."""
        self.tom_estado = tom
        self.estado.setText(f"● {texto}")
        self.estado.setStyleSheet(f"font-weight:700;color:{paleta.tom(tom).texto};")

    def texto_estado(self) -> str:
        return self.estado.text().removeprefix("● ")

    def _alternar(self) -> None:
        (self.continuar if self._pausado else self.pausar).emit()

    def _detalhe_atual(self) -> None:
        partes = [x for x in (self.item.text(), self.etapa_atual.text()) if x and x != "-"]
        self.detalhe.definir(" · ".join(partes))

    # ---------------------------------------------------------------- andamento
    def configurar(self, nome: str, rotulo_item: str, rotulo_ja: str) -> None:
        self.titulo.setText(nome)
        self.rotulo_item.setText(rotulo_item)
        self._rotulos["ja"].setText(rotulo_ja)

    def preparar_nova(self) -> None:
        """Nova fila: volta Pausar, Parar e expandir, e a preferência de painel expandido."""
        self.terminada = False
        for b in (self.botao_pausa, self.botao_parar, self.i_pausa, self.i_parar):
            b.setEnabled(True)
        self.i_pausa.setVisible(True)
        self.i_expandir.setVisible(True)
        self.expandir(self._preferir_expandido)

    def iniciar(self, total: int) -> None:
        self.barra.setMaximum(max(total, 1))
        self.barra.setValue(0)
        self.definir_pausado(False)
        self.definir_estado(EXECUTANDO, "informacao")
        self.item.setText("-")
        self.etapa_atual.setText("-")
        self.detalhe.definir("Preparando…")
        self.andamento.setText(f"0/{total} · 0%")
        if not self.isVisible():
            self.mover_para_canto()
        self.show()

    def linha(self, indice: int, total: int, auto: str) -> None:
        self.item.setText(auto)
        self.etapa_atual.setText("-")
        self._detalhe_atual()

    def passo(self, etapa: str) -> None:
        """`etapa` já vem com o texto da tela da automação."""
        self.etapa_atual.setText(etapa)
        self._detalhe_atual()

    def progresso(self, feitas: int, texto: str = "", total: int | None = None) -> None:
        self.barra.setValue(feitas)
        total = total if total is not None else self.barra.maximum()
        self.andamento.setText(f"{feitas}/{total} · {round(100 * feitas / max(total, 1))}%")

    def contagens(self, concluidas: int, erros: int, conferir: int, ja: int, restantes: int) -> None:
        for chave, valor in (("concluidas", concluidas), ("erros", erros), ("conferir", conferir), ("ja", ja),
                             ("restantes", restantes)):
            self._numeros[chave].setText(str(valor))

    def definir_pausado(self, pausado: bool) -> None:
        self._pausado = pausado
        self.botao_pausa.setText("Continuar" if pausado else "Pausar")
        self.i_pausa.forma = "continuar" if pausado else "pausa"
        self.i_pausa.setToolTip("Continuar" if pausado else "Pausar após o registro atual")
        self.i_pausa.update()

    def pedir_parada(self) -> None:
        self.definir_estado(PARANDO, "atencao")
        for b in (self.botao_pausa, self.botao_parar, self.i_pausa, self.i_parar):
            b.setEnabled(False)

    def finalizar(self, estado: str, tom: str, resumo: str = "") -> None:
        """Fim da fila: some Pausar, Parar e expandir (fica só o ✕); concluída ou parada mostra o resumo, e a
        interrompida mantém o Auto e a etapa do momento."""
        self.definir_estado(estado, tom)
        if resumo:
            self.detalhe.definir(resumo)
        self.terminada = True
        self.expandir(False)
        for b in (self.botao_pausa, self.botao_parar, self.i_pausa, self.i_parar):
            b.setEnabled(False)
        for b in (self.i_pausa, self.i_parar, self.i_expandir):
            b.setVisible(False)
        self.adjustSize()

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
