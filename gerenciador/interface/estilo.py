"""Folha de estilo (QSS) da interface, toda com as cores da paleta central. Marca neutra e fictícia: Painel Automações."""
from __future__ import annotations

from . import paleta as P

MARCA = "Painel de Automações"
TITULO_JANELA = "Painel de Automações · Demo"


def selo(nome_tom: str) -> str:
    """Cores inline de um selo (pílula) no tom da situação."""
    t = P.tom(nome_tom)
    return f"background:{t.fundo};color:{t.texto};"


def faixa(nome_tom: str) -> str:
    """Cores inline da faixa de avisos no tom da situação."""
    t = P.tom(nome_tom)
    return (f"QFrame#faixa{{background:{t.fundo};border:none;border-top-left-radius:12px;border-top-right-radius:12px;}}"
            f"QFrame#faixa QLabel{{color:{t.faixa};background:transparent;border:none;}}")


FOLHA = f"""
QMainWindow, QDialog, QWidget#conteudo, QWidget#pagina {{ background: {P.FUNDO}; }}
QWidget {{ color: {P.TEXTO}; font-family: 'Segoe UI', 'Inter', 'Noto Sans', 'DejaVu Sans', sans-serif;
    font-size: 13px; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {P.ELEVADO}; color: {P.TEXTO}; border: 1px solid {P.BORDA_CAMPO}; padding: 6px 8px; }}

QFrame#topo {{ background: {P.TOPO}; border: none; border-bottom: 1px solid {P.LINHA}; }}
QLabel#marca {{ font-size: 18px; font-weight: 800; }}
QPushButton#nav {{ color: {P.TEXTO_SUAVE}; background: transparent; border: none; border-radius: 0; padding: 0 16px;
    font-size: 14px; font-weight: 600; }}
QPushButton#nav:hover {{ color: {P.TEXTO}; }}
QPushButton#nav:checked {{ color: {P.TEXTO}; font-weight: 700; }}

QLabel#titulo {{ font-size: 22px; font-weight: 800; }}
QLabel#suave, QLabel#rotulo-numero {{ color: {P.TEXTO_SUAVE}; }}
QLabel#terciario {{ color: {P.TEXTO_TERCIARIO}; }}
QLabel#secao {{ font-size: 16px; font-weight: 800; }}
QLabel#rotulo-campo {{ color: {P.TEXTO_SUAVE}; font-size: 12px; }}
QLabel#valor-campo {{ font-size: 14px; font-weight: 700; }}
QLabel#numero {{ font-size: 25px; font-weight: 800; }}
QLabel#selo {{ border-radius: 10px; padding: 3px 11px; font-weight: 600; font-size: 12px; }}
QLabel#tecla {{ background: {P.ELEVADO}; border: 1px solid {P.BORDA_CAMPO}; border-bottom-width: 2px; border-radius: 5px;
    padding: 1px 7px; font-size: 12px; }}

QFrame#cartao, QFrame#painel {{ background: {P.PAINEL}; border: none; border-radius: 12px; }}
QFrame#item-lista {{ background: transparent; border: none; border-top: 1px solid {P.SEPARADOR}; }}

QPushButton {{ background: {P.ELEVADO}; border: none; border-radius: 8px; padding: 9px 16px; font-weight: 700; }}
QPushButton:hover {{ background: {P.ELEVADO_HOVER}; }}
QPushButton:focus {{ border: 1px solid {P.AZUL}; }}
QPushButton#nav:focus {{ border: none; }}
QPushButton:disabled {{ color: {P.TEXTO_DESATIVADO}; background: {P.DESATIVADO_FUNDO}; }}
QPushButton#primario {{ background: {P.AZUL}; color: {P.TEXTO_SOBRE_AZUL}; }}
QPushButton#primario:hover {{ background: {P.AZUL_HOVER}; }}
QPushButton#primario:focus {{ border: 1px solid {P.TEXTO}; }}
QPushButton#primario:disabled {{ background: {P.DESATIVADO_FUNDO}; color: {P.TEXTO_DESATIVADO}; }}
QPushButton#perigo {{ color: {P.TONS['erro'].texto}; }}
QPushButton#perigo:disabled {{ color: {P.TEXTO_DESATIVADO}; }}
QPushButton#link {{ background: transparent; padding: 2px 2px; text-decoration: underline; }}
QPushButton#link:hover {{ color: {P.AZUL_CLARO}; }}
QPushButton#filtro {{ background: transparent; color: {P.TEXTO_SUAVE}; border-radius: 15px; padding: 7px 14px; }}
QPushButton#filtro:hover {{ color: {P.TEXTO}; }}
QPushButton#filtro:checked {{ background: {P.ELEVADO}; color: {P.TEXTO}; }}
QPushButton#tipo {{ background: transparent; border: 1px solid {P.BORDA_CAMPO}; font-weight: 500; text-align: left;
    padding: 7px 12px; }}
QPushButton#tipo::menu-indicator {{ subcontrol-position: right center; right: 8px; }}

QLineEdit, QComboBox {{ background: transparent; border: 1px solid {P.BORDA_CAMPO}; border-radius: 8px;
    padding: 6px 10px; selection-background-color: {P.AZUL_CAIXA}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {P.AZUL}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {P.TEXTO_DESATIVADO}; border-color: {P.LINHA}; }}
QLineEdit#busca {{ border-color: transparent; }}
QLineEdit#busca:focus {{ border-color: {P.AZUL}; }}
QComboBox#plano {{ border: none; padding: 0; font-size: 14px; font-weight: 700; }}
QComboBox#aba {{ border: none; padding: 0; color: {P.TEXTO_SUAVE}; font-size: 12px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView, QMenu {{ background: {P.ELEVADO}; color: {P.TEXTO}; border: 1px solid {P.BORDA_CAMPO};
    selection-background-color: {P.AZUL_CAIXA}; outline: 0; }}
QMenu::item {{ padding: 7px 22px 7px 26px; }}
QMenu::item:selected {{ background: {P.AZUL_CAIXA}; }}

QTableWidget {{ background: {P.PAINEL}; border: none; outline: 0; }}
QTableWidget::item {{ border-bottom: 1px solid {P.LINHA}; padding: 2px 8px; }}
QHeaderView, QHeaderView::section {{ background: {P.PAINEL}; border: none; }}
QHeaderView::section {{ border-bottom: 1px solid {P.BORDA_CAMPO}; padding: 9px 8px; color: {P.TEXTO_SUAVE};
    font-weight: 700; }}
QTableCornerButton::section {{ background: {P.PAINEL}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {P.ROLAGEM}; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {P.ROLAGEM_HOVER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ background: none; border: none; width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QProgressBar {{ background: {P.TRILHO}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {P.AZUL}; border-radius: 3px; }}

QFrame#flutuante {{ background: {P.PAINEL}; border: 1px solid {P.BORDA_CAMPO}; border-radius: 14px; }}
QFrame#mini {{ background: {P.FUNDO}; border: none; border-radius: 10px; }}
"""
