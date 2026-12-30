"""A tabela da tela de uma automação: a linha que a tela guarda e os desenhos próprios de cada coluna (caixa de
seleção, trilho da fila, identificador com o botão de copiar e Situação com ícone)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QStyledItemDelegate

from ..nucleo.planilha import LinhaPlanilha
from . import icones, paleta
from . import situacao as S

#: colunas de identificação: nunca são cortadas, têm o botão de copiar e entram na busca
IDENTIFICADORES = ("auto", "placa", "codigo")
COPIAVEIS = ("auto", "placa")


@dataclass
class LinhaTela:
    """Uma linha da planilha como a tela a mostra. `marcada` vale para a fila; `escolhida`, para as Pendências."""
    origem: LinhaPlanilha
    status: str
    resultado: str = ""
    detalhe: str = ""
    marcada: bool = False
    escolhida: bool = False
    ativa: bool = False
    antes: tuple[str, str, str] | None = None   # como estava antes de entrar na fila (volta se não rodar)

    @property
    def auto(self) -> str:
        return self.origem.auto

    @property
    def apta(self) -> bool:
        return self.status.startswith("Pronta para")

    def entrar_na_fila(self) -> None:
        self.antes = (self.status, self.resultado, self.detalhe)
        self.status, self.resultado, self.detalhe = S.NA_FILA, "", ""

    def sair_da_fila(self) -> None:
        if self.antes:
            self.status, self.resultado, self.detalhe = self.antes
        self.antes, self.ativa, self.marcada, self.escolhida = None, False, False, False


class _Delegate(QStyledItemDelegate):
    def __init__(self, linhas: Callable[[], list[LinhaTela]], ja_feito: str, pai=None) -> None:
        super().__init__(pai)
        self._linhas, self.ja_feito = linhas, ja_feito

    def linha(self, index) -> LinhaTela:
        return self._linhas()[index.row()]

    def cor(self, linha: LinhaTela) -> tuple[str, str]:
        """(grupo, cor) da linha."""
        grupo = S.categoria(linha.status, self.ja_feito) or ""
        return grupo, paleta.tom(S.TOM_DA_CATEGORIA.get(grupo, "neutro")).texto

    def fundo(self, painter: QPainter, option, index) -> None:
        if self.linha(index).ativa:
            painter.fillRect(option.rect, QColor(paleta.LINHA_ATIVA))
        painter.setPen(QColor(paleta.LINHA))
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())


class CaixaDelegate(_Delegate):
    """Caixa de seleção; linha que não pode ser marcada fica sem caixa. A linha em andamento tem uma barra azul."""

    def __init__(self, linhas, ja_feito: str, estado: Callable[[LinhaTela], bool | None], pai=None) -> None:
        super().__init__(linhas, ja_feito, pai)
        self.estado = estado

    def paint(self, painter, option, index) -> None:  # noqa: N802
        self.fundo(painter, option, index)
        linha = self.linha(index)
        marcada = self.estado(linha)
        if marcada is not None:
            pm = icones.caixa("marcada" if marcada else "vazia")
            painter.drawPixmap(option.rect.left() + 8, option.rect.center().y() - 9, pm)
        if linha.ativa:
            painter.fillRect(QRect(option.rect.left(), option.rect.top(), 3, option.rect.height()),
                             QColor(paleta.AZUL))


class TrilhoDelegate(_Delegate):
    """Coluna Fila: argolas ligadas por uma linha; o que saiu do caminho (Erro, Verificar, Já feita) vira um ramo."""

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(62, 48)

    def paint(self, painter, option, index) -> None:  # noqa: N802
        self.fundo(painter, option, index)
        linha = self.linha(index)
        grupo, cor = self.cor(linha)
        r = option.rect
        x, y = r.left() + 16.0, r.center().y() + 0.5
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fio = QPen(QColor(paleta.BORDA_CAMPO), 2)
        painter.setPen(fio)
        desvio = grupo in (*S.PENDENTES, "ja")
        ultimo = index.row() == len(self._linhas()) - 1
        folga = 0 if desvio else 6
        if index.row():
            painter.drawLine(QPointF(x, r.top()), QPointF(x, y - folga))
        if not ultimo:
            painter.drawLine(QPointF(x, y + folga), QPointF(x, r.bottom() + 1))
        centro = QPointF(x, y)
        if desvio:
            centro = QPointF(x + 22, y)
            ramo = QPainterPath(QPointF(x, y - 12))
            ramo.cubicTo(QPointF(x, y), QPointF(x + 6, y), QPointF(x + 16, y))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(ramo)
        painter.setPen(QPen(QColor(paleta.AZUL if linha.ativa else cor), 2.4))
        painter.setBrush(QColor(paleta.AZUL) if linha.ativa else QColor(paleta.PAINEL))
        painter.drawEllipse(centro, 5.5, 5.5)
        painter.restore()


class TextoDelegate(_Delegate):
    """Texto comum, com o fundo da linha em andamento."""

    def paint(self, painter, option, index) -> None:  # noqa: N802
        self.fundo(painter, option, index)
        super().paint(painter, option, index)


class CopiavelDelegate(_Delegate):
    """Placa e AIT: o texto inteiro e o ícone de copiar ao lado."""

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.fontMetrics.horizontalAdvance(index.data() or "") + 56, 48)

    def paint(self, painter, option, index) -> None:  # noqa: N802
        self.fundo(painter, option, index)
        texto = index.data() or ""
        r = option.rect.adjusted(8, 0, 0, 0)
        painter.setPen(QColor(paleta.TEXTO))
        painter.drawText(r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, texto)
        if texto:
            x = r.left() + option.fontMetrics.horizontalAdvance(texto) + 12
            painter.drawPixmap(x, r.center().y() - 7, icones.pixmap("copiar", paleta.TEXTO_TERCIARIO, 15))


class SituacaoDelegate(_Delegate):
    """Ícone e texto na cor do grupo; um "?" avisa que há Detalhe (o balão aparece ao passar o mouse)."""

    @staticmethod
    def _fonte(option):
        fonte = option.font
        fonte.setWeight(fonte.Weight.DemiBold)
        return fonte

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.fontMetrics.horizontalAdvance(index.data() or "") + 78, 48)

    def paint(self, painter, option, index) -> None:  # noqa: N802
        self.fundo(painter, option, index)
        linha = self.linha(index)
        grupo, cor = self.cor(linha)
        r = option.rect.adjusted(8, 0, 0, 0)
        painter.save()
        painter.setFont(self._fonte(option))
        icone = S.ICONE_DA_CATEGORIA.get(grupo, "circulo")
        painter.drawPixmap(r.left(), r.center().y() - 8, icones.pixmap(icone, cor, 17))
        painter.setPen(QColor(cor))
        texto = index.data() or ""
        painter.drawText(r.adjusted(26, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, texto)
        if linha.detalhe:
            x = r.left() + 26 + painter.fontMetrics().horizontalAdvance(texto) + 8
            painter.drawPixmap(x, r.center().y() - 7, icones.pixmap("ajuda", paleta.TEXTO_TERCIARIO, 15))
        painter.restore()
