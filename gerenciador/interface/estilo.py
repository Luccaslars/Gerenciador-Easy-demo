"""Cores e folha de estilo (QSS) da interface. Marca neutra e fictícia: Painel · Automações (demo)."""
from __future__ import annotations

MARCA = "PAINEL"
SUBMARCA = "Automações"
TITULO_JANELA = "Painel de Automações · Demo"

LATERAL = "#16181d"
LATERAL_HOVER = "#23262e"
DESTAQUE = "#06a7e6"
DESTAQUE_ESCURO = "#0590c8"
FUNDO = "#f4f6f8"
TEXTO = "#16181d"
TEXTO_SUAVE = "#5f6b7a"
BORDA = "#e1e6ec"

#: (fundo, texto) da "pílula" de cada Status mostrado na tabela
STATUS_CORES = {
    "Pronta": ("#e3f4fc", "#046a99"),
    "Processando…": ("#e3f4fc", "#046a99"),
    "Concluída": ("#dcf5e3", "#12703a"),
    "Erro": ("#fde3e0", "#b42318"),
    "Verificar": ("#ffeedd", "#a8520a"),
    "Dados insuficientes": ("#eceff3", "#4b5563"),
    "Fazer manualmente": ("#eceff3", "#4b5563"),
    "Não selecionado": ("#f1f3f6", "#6b7280"),
    "Pendente": ("#eceff3", "#4b5563"),
}
COR_JA_FEITO = ("#eceff3", "#4b5563")
COR_VERDE, COR_VERMELHO, COR_ROXO, COR_AZUL = "#14833b", "#c62828", "#6f42c1", "#0073a8"

FOLHA = f"""
QMainWindow, QWidget#conteudo {{ background: {FUNDO}; }}
QWidget {{ color: {TEXTO}; font-family: 'Segoe UI', 'Inter', 'Noto Sans', 'DejaVu Sans', sans-serif; font-size: 13px; }}
QFrame#lateral {{ background: {LATERAL}; }}
QFrame#lateral QLabel {{ background: transparent; }}
QLabel#marca {{ color: white; font-size: 22px; font-weight: 800; }}
QLabel#submarca {{ color: {DESTAQUE}; font-size: 20px; font-weight: 700; }}
QPushButton#nav {{ color: #d5d9e0; background: transparent; border: none; border-radius: 10px; text-align: left;
    padding: 12px 20px; font-size: 14px; }}
QPushButton#nav:hover {{ background: {LATERAL_HOVER}; }}
QPushButton#nav:checked {{ background: {DESTAQUE}; color: #04202c; font-weight: 700; }}
QLabel#titulo {{ font-size: 26px; font-weight: 800; }}
QLabel#suave {{ color: {TEXTO_SUAVE}; }}
QLabel#cartao-titulo {{ font-size: 14px; font-weight: 600; }}
QFrame#cartao {{ background: white; border: 1px solid {BORDA}; border-radius: 12px; }}
QFrame#cartao QLabel {{ background: transparent; }}
QFrame#cartao QLabel#suave {{ color: {TEXTO_SUAVE}; }}
QFrame#cartao QLabel#icone {{ background: #e3f4fc; color: {DESTAQUE_ESCURO}; border-radius: 10px; font-weight: 800; font-size: 14px; }}
QFrame#cartao QLabel#icone-aba {{ background: #e6eefb; color: #1d4ed8; border-radius: 10px; font-weight: 800; font-size: 13px; }}
QLabel#rotulo-tile {{ color: {TEXTO_SUAVE}; font-size: 13px; }}
QLabel#numero {{ font-size: 28px; font-weight: 800; }}
QLabel#pilula {{ border-radius: 12px; padding: 4px 12px; font-weight: 600; }}
QLabel#info {{ background: #eef6fd; border: 1px solid #d4e6f5; border-radius: 8px; padding: 10px 14px; }}
QLabel#alerta {{ background: #fdeceb; border: 1px solid #f3c5c0; color: #b42318; border-radius: 8px; padding: 10px 14px; }}
QLabel#demo {{ background: #fff0dc; border: 1px solid #f3d3a5; color: #8a4b06; border-radius: 8px; padding: 10px 14px; }}
QPushButton {{ background: white; border: 1px solid {BORDA}; border-radius: 10px; padding: 9px 18px; font-weight: 500; }}
QPushButton:hover {{ background: #f0f4f8; }}
QPushButton:disabled {{ color: #a3adba; background: #eef1f4; border-color: #e4e8ed; }}
QPushButton#primario {{ background: {DESTAQUE}; color: white; border: none; font-weight: 700; }}
QPushButton#primario:hover {{ background: {DESTAQUE_ESCURO}; }}
QPushButton#primario:disabled {{ background: #e4e8ed; color: #a3adba; }}
QPushButton#perigo {{ color: #b42318; }}
QPushButton#perigo:disabled {{ color: #a3adba; }}
QLineEdit, QComboBox {{ background: white; border: 1px solid {BORDA}; border-radius: 10px; padding: 8px 12px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QTableWidget {{ background: white; border: none; gridline-color: transparent; outline: 0; }}
QTableWidget::item {{ border-bottom: 1px solid #eef1f4; padding: 2px 6px; }}
QHeaderView {{ background: white; border: none; }}
QHeaderView::section {{ background: white; border: none; border-bottom: 1px solid {BORDA}; padding: 10px 6px;
    color: {TEXTO_SUAVE}; font-weight: 600; }}
QProgressBar {{ background: #e1e5ea; border: none; border-radius: 7px; text-align: center; max-height: 14px; }}
QProgressBar::chunk {{ background: {DESTAQUE}; border-radius: 7px; }}
QProgressBar#fina {{ max-height: 10px; background: #edf0f3; }}
QFrame#flutuante {{ background: white; border: 1px solid {BORDA}; border-radius: 18px; }}
QFrame#flutuante QLabel {{ background: transparent; }}
QFrame#mini {{ background: #f5f7f9; border: none; border-radius: 12px; }}
QFrame#mini QLabel {{ background: transparent; }}
QFrame#flutuante QLabel#selo {{ background: #ffeedd; color: #a8520a; border-radius: 12px; padding: 3px 12px; font-weight: 600; }}
"""
