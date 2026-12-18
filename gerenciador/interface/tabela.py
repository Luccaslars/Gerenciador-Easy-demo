"""A tabela da tela de uma automação: papéis dos dados guardados em cada célula e os dois desenhos próprios
(a etiqueta da Situação e a caixa de seleção que some quando a linha não é marcável)."""
from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from ..automacoes.base import Ficha
from . import paleta
from . import situacao as S

#: colunas de identificação: nunca são cortadas e entram na busca
IDENTIFICADORES = ("auto", "placa", "codigo", "originaria")
PAPEL_STATUS = Qt.ItemDataRole.UserRole + 3       # Status real da linha (a tela mostra a etiqueta)
PAPEL_APTA = Qt.ItemDataRole.UserRole + 1         # na caixa de seleção: a linha é apta
PAPEL_ATIVA = Qt.ItemDataRole.UserRole + 2        # a linha em andamento


class SituacaoDelegate(QStyledItemDelegate):
    """Desenha a Situação como etiqueta "● texto" no tom do grupo; a linha em andamento vira pílula azul cheia."""

    def __init__(self, ficha: Ficha, pai=None) -> None:
        super().__init__(pai)
        self.ja_feito = ficha.ja_feito

    @staticmethod
    def _fonte(option):
        fonte = option.font
        fonte.setWeight(fonte.Weight.DemiBold)
        return fonte

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        largura = QFontMetrics(self._fonte(option)).horizontalAdvance("● " + (index.data() or "")) + 44
        return QSize(largura, 40)

    def paint(self, painter, option, index) -> None:  # noqa: N802
        texto = index.data() or ""
        if not texto:
            return super().paint(painter, option, index)
        if index.data(PAPEL_ATIVA):
            painter.fillRect(option.rect, QColor(paleta.LINHA_ATIVA))
        grupo = S.categoria(index.data(PAPEL_STATUS) or texto, self.ja_feito)
        t = paleta.tom(S.TOM_DA_CATEGORIA.get(grupo or "", "neutro"))
        fundo, cor = (paleta.AZUL, paleta.TEXTO_SOBRE_AZUL) if grupo == "andamento" else (t.fundo, t.texto)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fonte = self._fonte(option)
        painter.setFont(fonte)
        etiqueta = "● " + texto
        largura = QFontMetrics(fonte).horizontalAdvance(etiqueta) + 26
        r = QRect(option.rect.left() + 6, option.rect.center().y() - 13, min(largura, option.rect.width() - 10), 26)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(fundo))
        painter.drawRoundedRect(QRectF(r), 13, 13)
        painter.setPen(QColor(cor))
        painter.drawText(r, Qt.AlignmentFlag.AlignCenter, etiqueta)
        painter.restore()


class CaixaDelegate(QStyledItemDelegate):
    """Coluna da caixa de seleção: a linha em andamento ganha uma barra azul à esquerda."""

    def paint(self, painter, option, index) -> None:  # noqa: N802
        if index.data(PAPEL_APTA):
            super().paint(painter, option, index)
        else:   # linha que não pode ser marcada (manual, já rodou): sem caixa vazia que parece clicável
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            opt.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
            estilo = opt.widget.style() if opt.widget else QApplication.style()
            estilo.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        if index.data(PAPEL_ATIVA):
            painter.fillRect(QRect(option.rect.left(), option.rect.top(), 3, option.rect.height()), QColor(paleta.AZUL))
