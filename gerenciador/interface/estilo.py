"""Cores e folha de estilo (QSS) da interface. Marca fictícia: Gerenciador Easy · Demo / FrotaDemo."""
from __future__ import annotations

MARCA = "Gerenciador Easy"
SUBTITULO = "Demo · FrotaDemo"

LATERAL = "#14213d"
LATERAL_ATIVO = "#22345f"
DESTAQUE = "#2f6fed"
FUNDO = "#f3f5f9"
TEXTO = "#1c2333"
TEXTO_SUAVE = "#6b7385"

#: cor de fundo / texto por Status mostrado na tabela
STATUS_CORES = {
    "Concluída": ("#d6f5dc", "#14532d"),
    "Erro": ("#ffd8d3", "#7f1d1d"),
    "Verificar": ("#fff1c2", "#713f12"),
    "Dados insuficientes": ("#eeeeee", "#444444"),
    "Fazer manualmente": ("#eeeeee", "#444444"),
    "Não selecionado": ("#f5f5f5", "#777777"),
}
COR_JA_FEITO = ("#ddebff", "#1e3a8a")

FOLHA = f"""
QMainWindow, QWidget#conteudo {{ background: {FUNDO}; }}
QWidget {{ color: {TEXTO}; font-size: 13px; }}
QFrame#lateral {{ background: {LATERAL}; }}
QLabel#marca {{ color: white; font-size: 17px; font-weight: 700; }}
QLabel#submarca {{ color: #9db0d6; font-size: 11px; }}
QPushButton#nav {{ color: #cfd8ee; background: transparent; border: none; text-align: left;
    padding: 10px 18px; font-size: 14px; border-left: 3px solid transparent; }}
QPushButton#nav:hover {{ background: {LATERAL_ATIVO}; }}
QPushButton#nav:checked {{ background: {LATERAL_ATIVO}; color: white; border-left: 3px solid {DESTAQUE}; }}
QLabel#titulo {{ font-size: 22px; font-weight: 700; }}
QLabel#suave {{ color: {TEXTO_SUAVE}; }}
QFrame#cartao {{ background: white; border: 1px solid #dde2ec; border-radius: 10px; }}
QLabel#numero {{ font-size: 26px; font-weight: 700; }}
QPushButton {{ background: white; border: 1px solid #c9d1e0; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ background: #eef2fb; }}
QPushButton:disabled {{ color: #9aa3b5; background: #f0f2f7; }}
QPushButton#primario {{ background: {DESTAQUE}; color: white; border: none; font-weight: 600; }}
QPushButton#primario:hover {{ background: #1f5bd6; }}
QPushButton#primario:disabled {{ background: #a9bff0; color: white; }}
QPushButton#perigo {{ color: #b42318; border-color: #f0b4ae; }}
QLineEdit, QComboBox {{ background: white; border: 1px solid #c9d1e0; border-radius: 6px; padding: 6px 8px; }}
QTableWidget {{ background: white; border: 1px solid #dde2ec; border-radius: 8px; gridline-color: #eef0f5; }}
QHeaderView::section {{ background: #eaeef6; border: none; padding: 7px; font-weight: 600; }}
QProgressBar {{ background: #e3e8f2; border: none; border-radius: 6px; text-align: center; height: 14px; }}
QProgressBar::chunk {{ background: {DESTAQUE}; border-radius: 6px; }}
QFrame#flutuante {{ background: {LATERAL}; border: 1px solid #3b4f80; border-radius: 12px; }}
QFrame#flutuante QLabel {{ color: white; }}
QFrame#flutuante QLabel#suave {{ color: #9db0d6; }}
QFrame#flutuante QPushButton {{ padding: 5px 10px; }}
"""
