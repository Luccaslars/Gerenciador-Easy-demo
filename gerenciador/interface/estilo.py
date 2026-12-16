"""Folha de estilo (QSS) da interface, toda com as cores da paleta central. Marca neutra e fictícia: Painel · Automações."""
from __future__ import annotations

from . import paleta as P

MARCA = "Painel"
SUBMARCA = "Automações"
TITULO_JANELA = "Painel de Automações · Demo"


def selo(nome_tom: str) -> str:
    """Cores inline de um selo (pílula) no tom da situação."""
    t = P.tom(nome_tom)
    return f"background:{t.fundo};color:{t.texto};"


def faixa(nome_tom: str) -> str:
    """Cores inline da faixa de avisos no tom da situação."""
    t = P.tom(nome_tom)
    return f"QFrame#faixa{{background:{t.fundo};border:1px solid {t.borda};border-radius:10px;}}" \
           f"QFrame#faixa QLabel{{color:{t.faixa};background:transparent;border:none;}}"


FOLHA = f"""
QMainWindow, QWidget#conteudo, QWidget#pagina {{ background: {P.FUNDO}; }}
QWidget {{ color: {P.TEXTO}; font-family: 'Segoe UI', 'Inter', 'Noto Sans', 'DejaVu Sans', sans-serif; font-size: 13px; }}
QToolTip {{ background: {P.GRAFITE}; color: white; border: none; padding: 6px 8px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QFrame#lateral {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {P.LATERAL_DE}, stop:1 {P.LATERAL_ATE}); }}
QFrame#lateral QLabel {{ background: transparent; }}
QLabel#marca {{ color: white; font-size: 19px; font-weight: 800; }}
QLabel#submarca {{ color: {P.AZUL}; font-size: 19px; font-weight: 700; }}
QLabel#grupo-lateral {{ color: {P.LATERAL_GRUPO}; font-size: 11px; font-weight: 700; letter-spacing: 2px; padding: 14px 0 4px 14px; }}
QLabel#rodape-lateral {{ color: {P.LATERAL_RODAPE}; font-size: 12px; }}
QFrame#separador-lateral {{ background: #2A2E34; max-height: 1px; min-height: 1px; border: none; }}
QPushButton#nav {{ color: {P.LATERAL_TEXTO}; background: transparent; border: none; border-radius: 10px; text-align: left;
    padding: 11px 14px; font-size: 14px; }}
QPushButton#nav:hover {{ background: {P.LATERAL_HOVER}; }}
QPushButton#nav:checked {{ background: {P.AZUL}; color: {P.TEXTO_SOBRE_AZUL}; font-weight: 700; }}

QLabel#titulo {{ font-size: 26px; font-weight: 800; }}
QLabel#suave {{ color: {P.TEXTO_SUAVE}; }}
QLabel#terciario {{ color: {P.TEXTO_TERCIARIO}; }}
QLabel#secao {{ font-size: 16px; font-weight: 800; }}
QLabel#rotulo-campo {{ color: {P.TEXTO_SUAVE}; font-size: 12px; font-weight: 600; }}
QLabel#valor-campo {{ font-size: 14px; font-weight: 700; }}
QLabel#numero {{ font-size: 24px; font-weight: 800; }}
QLabel#rotulo-numero {{ color: {P.TEXTO_SUAVE}; font-size: 12px; }}
QLabel#selo {{ border-radius: 11px; padding: 3px 11px; font-weight: 600; font-size: 12px; }}
QLabel#tecla {{ background: white; border: 1px solid {P.BORDA_CAMPO}; border-bottom-width: 2px; border-radius: 5px;
    padding: 1px 7px; color: {P.TEXTO_SUAVE}; font-size: 12px; }}
QLabel#icone-cartao {{ background: {P.AZUL_FUNDO}; border-radius: 9px; }}

QFrame#cartao {{ background: {P.CARTAO}; border: 1px solid {P.LINHA}; border-radius: 12px; }}
QFrame#cartao QLabel {{ background: transparent; border: none; }}
QFrame#item-lista {{ background: transparent; border: none; border-top: 1px solid {P.SEPARADOR}; }}
QFrame#item-lista QLabel {{ border: none; }}

QPushButton {{ background: white; border: 1px solid {P.BORDA_CAMPO}; border-radius: 9px; padding: 8px 16px; font-weight: 600; }}
QPushButton:hover {{ background: {P.HOVER_LINHA}; border-color: {P.CAIXA_BORDA}; }}
QPushButton:disabled {{ color: {P.TEXTO_DESATIVADO}; background: {P.DESATIVADO_FUNDO}; border-color: {P.DESATIVADO_BORDA}; }}
QPushButton#primario {{ background: {P.AZUL}; color: {P.TEXTO_SOBRE_AZUL}; border: none; font-weight: 700; }}
QPushButton#primario:hover {{ background: {P.AZUL_HOVER}; }}
QPushButton#primario:disabled {{ background: {P.DESATIVADO_FUNDO}; color: {P.TEXTO_DESATIVADO}; }}
QPushButton#perigo {{ color: {P.TONS['erro'].texto}; }}
QPushButton#perigo:disabled {{ color: {P.TEXTO_DESATIVADO}; }}
QPushButton#link {{ background: transparent; border: none; color: {P.AZUL_ESCURO}; padding: 4px 6px; font-weight: 700; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#filtro {{ background: white; border: 1px solid {P.BORDA_CAMPO}; border-radius: 16px; padding: 6px 14px; font-weight: 600; }}
QPushButton#filtro:checked {{ background: {P.GRAFITE}; border-color: {P.GRAFITE}; color: white; }}

QLineEdit, QComboBox {{ background: white; border: 1px solid {P.BORDA_CAMPO}; border-radius: 9px; padding: 7px 11px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {P.AZUL}; }}
QComboBox:disabled, QLineEdit:disabled {{ color: {P.TEXTO_DESATIVADO}; background: {P.DESATIVADO_FUNDO}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}

QTableWidget {{ background: white; border: none; gridline-color: transparent; outline: 0; }}
QTableWidget::item {{ border-bottom: 1px solid {P.SEPARADOR}; padding: 2px 8px; }}
QHeaderView {{ background: white; border: none; }}
QHeaderView::section {{ background: white; border: none; border-bottom: 1px solid {P.LINHA}; padding: 10px 8px;
    color: {P.TEXTO_SUAVE}; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {P.ROLAGEM}; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {P.ROLAGEM_HOVER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ background: none; border: none; width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QProgressBar {{ background: {P.TRILHO}; border: none; border-radius: 4px; text-align: center; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {P.AZUL}; border-radius: 4px; }}

QFrame#flutuante {{ background: {P.CARTAO}; border: 1px solid {P.LINHA}; border-radius: 16px; }}
QFrame#flutuante QLabel {{ background: transparent; }}
QFrame#mini {{ background: {P.FUNDO}; border: none; border-radius: 12px; }}
QFrame#mini QLabel {{ background: transparent; }}
"""
