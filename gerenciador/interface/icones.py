"""Ícones de linha desenhados com QPainter (sem arquivos de imagem): aplicativo, automações, navegação e ações.

`pixmap(nome, cor, tamanho)` desenha um ícone; `caixa(estado)`, a caixa de seleção.
Importar este módulo não executa nenhuma operação.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from . import paleta

#: ícone de cada automação na Visão Geral
ICONE_DA_AUTOMACAO = {"CADASTRO": "documento", "DESPESA": "cartao", "FATURAMENTO": "recibo"}
_ESCALA = 2   # desenha em 2x para ficar nítido em escala alta


def _caneta(cor: str, largura: float) -> QPen:
    return QPen(QColor(cor), largura, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def _desenhar(p: QPainter, nome: str, cor: str, t: float) -> None:
    """Desenha o ícone `nome` num quadrado de lado `t` (unidades lógicas)."""
    u = t / 24   # desenho pensado numa grade de 24
    p.setPen(_caneta(cor, 1.7 * u))
    p.setBrush(Qt.BrushStyle.NoBrush)
    r = lambda x, y, w, h: QRectF(x * u, y * u, w * u, h * u)  # noqa: E731
    linha = lambda x1, y1, x2, y2: p.drawLine(QPointF(x1 * u, y1 * u), QPointF(x2 * u, y2 * u))  # noqa: E731
    if nome == "grade":
        for x, y in ((3, 3), (13, 3), (3, 13), (13, 13)):
            p.drawRoundedRect(r(x, y, 8, 8), 2 * u, 2 * u)
    elif nome == "documento":
        c = QPainterPath()
        c.moveTo(14 * u, 3 * u); c.lineTo(6 * u, 3 * u); c.lineTo(6 * u, 21 * u); c.lineTo(18 * u, 21 * u)
        c.lineTo(18 * u, 7 * u); c.closeSubpath()
        p.drawPath(c)
        linha(14, 3, 14, 7); linha(14, 7, 18, 7)
        linha(9, 12, 15, 12); linha(9, 16, 15, 16)
    elif nome == "cartao":
        p.drawRoundedRect(r(3, 6, 18, 13), 2 * u, 2 * u)
        linha(3, 10, 21, 10); linha(7, 15, 11, 15)
    elif nome == "recibo":
        c = QPainterPath()
        c.moveTo(6 * u, 3 * u); c.lineTo(18 * u, 3 * u); c.lineTo(18 * u, 21 * u); c.lineTo(15 * u, 19 * u)
        c.lineTo(12 * u, 21 * u); c.lineTo(9 * u, 19 * u); c.lineTo(6 * u, 21 * u); c.closeSubpath()
        p.drawPath(c)
        linha(9, 8, 15, 8); linha(9, 12, 15, 12)
    elif nome == "engrenagem":
        p.drawEllipse(QPointF(12 * u, 12 * u), 3 * u, 3 * u)
        p.drawEllipse(QPointF(12 * u, 12 * u), 7 * u, 7 * u)
        for k in range(8):
            p.save(); p.translate(12 * u, 12 * u); p.rotate(45 * k)
            p.drawLine(QPointF(0, -7 * u), QPointF(0, -9.5 * u))
            p.restore()
    elif nome == "pasta":
        c = QPainterPath()
        c.moveTo(3 * u, 7 * u); c.lineTo(9 * u, 7 * u); c.lineTo(11 * u, 9 * u); c.lineTo(21 * u, 9 * u)
        c.lineTo(21 * u, 19 * u); c.lineTo(3 * u, 19 * u); c.closeSubpath()
        p.drawPath(c)
    elif nome == "busca":
        p.drawEllipse(QPointF(10.5 * u, 10.5 * u), 6 * u, 6 * u)
        linha(15, 15, 20, 20)
    elif nome == "info":
        p.drawEllipse(QPointF(12 * u, 12 * u), 9 * u, 9 * u)
        linha(12, 11, 12, 16)
        p.setBrush(QColor(cor)); p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(12 * u, 7.8 * u), 1.1 * u, 1.1 * u)
    elif nome == "aba":
        p.drawRoundedRect(r(3, 5, 18, 14), 2 * u, 2 * u)
        linha(3, 9, 21, 9); linha(9, 9, 9, 19)
    elif nome == "lista":
        for y in (7, 12, 17):
            linha(9, y, 20, y)
            p.save(); p.setBrush(QColor(cor)); p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(5 * u, y * u), 1.2 * u, 1.2 * u); p.restore()
    elif nome == "iniciar":
        c = QPainterPath()
        c.moveTo(7 * u, 5 * u); c.lineTo(19 * u, 12 * u); c.lineTo(7 * u, 19 * u); c.closeSubpath()
        p.drawPath(c)
    elif nome == "pausa":
        linha(9, 6, 9, 18); linha(15, 6, 15, 18)
    elif nome == "parar":
        p.drawRoundedRect(r(6, 6, 12, 12), 2 * u, 2 * u)
    elif nome == "abrir":
        linha(13, 4, 20, 4); linha(20, 4, 20, 11); linha(20, 4, 11, 13)
        c = QPainterPath()
        c.moveTo(17 * u, 14 * u); c.lineTo(17 * u, 20 * u); c.lineTo(4 * u, 20 * u); c.lineTo(4 * u, 7 * u)
        c.lineTo(10 * u, 7 * u)
        p.drawPath(c)
    elif nome == "copiar":
        p.drawRoundedRect(r(8, 8, 12, 12), 2 * u, 2 * u)
        linha(5, 16, 4, 15); linha(4, 15, 4, 5); linha(4, 5, 5, 4); linha(5, 4, 15, 4); linha(15, 4, 16, 5)
    elif nome == "certo":
        linha(5, 12, 10, 17); linha(10, 17, 19, 7)
    elif nome == "xis":
        linha(6, 6, 18, 18); linha(18, 6, 6, 18)
    elif nome == "alerta":
        p.drawPolygon([QPointF(12 * u, 3.5 * u), QPointF(21.5 * u, 20 * u), QPointF(2.5 * u, 20 * u)])
        linha(12, 10, 12, 14); linha(12, 17, 12, 17.2)
    elif nome == "repetida":
        linha(3, 12, 7, 16); linha(7, 16, 15, 7); linha(11, 16, 12, 17); linha(12, 17, 21, 7)
    elif nome == "mao":
        linha(4, 20, 8, 19); linha(8, 19, 19, 8); linha(19, 8, 16, 5); linha(16, 5, 5, 16); linha(5, 16, 4, 20)
    elif nome == "relogio":
        p.drawEllipse(QPointF(12 * u, 12 * u), 8.5 * u, 8.5 * u)
        linha(12, 7, 12, 12); linha(12, 12, 15.5, 14)
    elif nome == "argola":
        p.setPen(_caneta(cor, 4.4 * u))
        p.drawEllipse(QPointF(12 * u, 12 * u), 8 * u, 8 * u)
    elif nome == "circulo":
        p.drawEllipse(QPointF(12 * u, 12 * u), 7 * u, 7 * u)
    elif nome == "ajuda":
        p.drawEllipse(QPointF(12 * u, 12 * u), 9 * u, 9 * u)
        c = QPainterPath()
        c.moveTo(9.3 * u, 9.6 * u); c.cubicTo(9.6 * u, 6 * u, 15 * u, 6.4 * u, 14.6 * u, 9.8 * u)
        c.cubicTo(14.4 * u, 11.6 * u, 12 * u, 11.6 * u, 12 * u, 13.8 * u)
        p.drawPath(c); linha(12, 16.8, 12, 17)
    elif nome == "sino":
        c = QPainterPath()
        c.moveTo(5 * u, 17 * u); c.cubicTo(8 * u, 14 * u, 6 * u, 4 * u, 12 * u, 4 * u)
        c.cubicTo(18 * u, 4 * u, 16 * u, 14 * u, 19 * u, 17 * u); c.closeSubpath()
        p.drawPath(c); linha(10.5, 20.3, 13.5, 20.3)
    elif nome == "baixar":
        linha(12, 4, 12, 15); linha(7, 10, 12, 15); linha(17, 10, 12, 15); linha(5, 20, 19, 20)


def pixmap(nome: str, cor: str, tamanho: int = 20) -> QPixmap:
    pm = QPixmap(tamanho * _ESCALA, tamanho * _ESCALA)
    pm.setDevicePixelRatio(_ESCALA)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if nome == "app":
        _desenhar_app(p, tamanho)
    else:
        _desenhar(p, nome, cor, tamanho)
    p.end()
    return pm


def icone(nome: str, cor: str, tamanho: int = 20) -> QIcon:
    return QIcon(pixmap(nome, cor, tamanho))


def caixa(estado: str, tamanho: int = 18) -> QPixmap:
    """Caixa de seleção: "vazia", "marcada" ou "parcial" (cabeçalho com só algumas linhas marcadas)."""
    pm = QPixmap(tamanho * _ESCALA, tamanho * _ESCALA)
    pm.setDevicePixelRatio(_ESCALA)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cheia = estado != "vazia"
    p.setPen(_caneta(paleta.AZUL_CAIXA if cheia else paleta.BORDA_CAMPO, 1.5))
    p.setBrush(QColor(paleta.AZUL_CAIXA) if cheia else Qt.BrushStyle.NoBrush)
    t = float(tamanho)
    p.drawRoundedRect(QRectF(1, 1, t - 2, t - 2), 4, 4)
    p.setPen(_caneta(paleta.TEXTO, 2))
    if estado == "marcada":
        p.drawPolyline([QPointF(t * .26, t * .52), QPointF(t * .43, t * .69), QPointF(t * .75, t * .32)])
    elif estado == "parcial":
        p.drawLine(QPointF(t * .3, t * .5), QPointF(t * .7, t * .5))
    p.end()
    return pm


def _desenhar_app(p: QPainter, t: float) -> None:
    """Ícone do aplicativo: quadrado escuro com três etapas de uma fila e o selo verde de concluído."""
    u = t / 32
    g = QLinearGradient(0, 0, 0, t)
    g.setColorAt(0, QColor("#2B3038")); g.setColorAt(1, QColor(paleta.GRAFITE))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(g)
    p.drawRoundedRect(QRectF(1 * u, 1 * u, 30 * u, 30 * u), 7 * u, 7 * u)
    for x, y, w, cor in ((6, 7, 16, paleta.AZUL), (9, 14, 14, "#8B95A1"), (6, 21, 11, "#8B95A1")):
        p.setBrush(QColor(cor))
        p.drawRoundedRect(QRectF(x * u, y * u, w * u, 4 * u), 2 * u, 2 * u)
    p.setBrush(QColor(paleta.TONS["sucesso"].forte))
    p.drawEllipse(QPointF(24 * u, 24 * u), 5.5 * u, 5.5 * u)
    p.setPen(_caneta("#FFFFFF", 1.8 * u))
    p.drawPolyline([QPointF(21.5 * u, 24 * u), QPointF(23.5 * u, 26 * u), QPointF(26.8 * u, 22 * u)])


def icone_app() -> QIcon:
    ic = QIcon()
    for tamanho in (16, 24, 32, 48, 64, 128):
        ic.addPixmap(pixmap("app", "", tamanho))
    return ic
