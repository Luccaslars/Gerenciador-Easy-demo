"""Paleta central da interface: a única fonte das cores da janela, do widget flutuante e das pinturas.

Nenhum outro arquivo da interface escreve cor à mão: o estilo (QSS), os ícones e as páginas leem daqui.
Cada situação (informação, atenção, erro, sucesso, neutro e destaque) tem um `Tom` com cinco cores:
texto/ponto do selo, fundo claro de selo ou faixa, borda da faixa, cor forte dos números e texto de leitura
longa da faixa. Importar este módulo não executa nenhuma operação.
"""
from __future__ import annotations

from collections import namedtuple

# Fundo, superfícies e bordas
FUNDO = "#F4F6F8"
CARTAO = "#FFFFFF"
LINHA = "#E3E7EB"
BORDA_CAMPO = "#D5DBE1"
SEPARADOR = "#EEF1F3"
TRILHO = "#E6EAEE"
HOVER_LINHA = "#F6FAFC"
LINHA_ATIVA = "#F2FAFE"
CAIXA_BORDA = "#B8C1CA"

# Textos
TEXTO = "#1F2328"
TEXTO_SUAVE = "#667079"
TEXTO_TERCIARIO = "#8A939C"
TEXTO_DESATIVADO = "#9CA3AA"
DESATIVADO_FUNDO = "#F1F3F5"
DESATIVADO_BORDA = "#E2E6EA"

# Marca
AZUL = "#08ACE5"
AZUL_ESCURO = "#0479A8"
AZUL_HOVER = "#22BAEF"
AZUL_FUNDO = "#E3F5FC"
TEXTO_SOBRE_AZUL = "#06161D"
GRAFITE = "#16181C"

# Barra lateral (gradiente escuro)
LATERAL_DE = "#1C1F24"
LATERAL_ATE = "#121417"
LATERAL_TEXTO = "#C3C8CE"
LATERAL_HOVER = "#2A2E34"
LATERAL_GRUPO = "#6E767F"
LATERAL_RODAPE = "#7C858E"
LATERAL_PONTO_ERRO = "#EF4444"   # ponto de bloqueio sobre o fundo escuro

# Rolagem
ROLAGEM = "#C7D0D8"
ROLAGEM_HOVER = "#9DAAB5"

Tom = namedtuple("Tom", "texto fundo borda forte faixa")
TONS = {
    "informacao": Tom("#04739F", "#E3F5FC", "#BFE6F5", "#0479A8", "#05587A"),
    "atencao": Tom("#B45309", "#FEF3E2", "#F5C98B", "#B45309", "#8A4B0B"),
    "erro": Tom("#B91C1C", "#FDECEC", "#F7C6C6", "#DC2626", "#991B1B"),
    "sucesso": Tom("#147A3A", "#E5F6EC", "#B7E4C7", "#15803D", "#14653A"),
    "neutro": Tom("#5B646D", "#EDF0F3", "#D9DFE5", "#5B646D", "#39424B"),
    "destaque": Tom("#5B3FA8", "#F0EBFA", "#D9CEF2", "#6B4BBD", "#4F3797"),   # roxo do "Já feito"
}


def tom(nome: str) -> Tom:
    """Cores de uma situação pelo nome; nome desconhecido vira `neutro`."""
    return TONS.get(nome, TONS["neutro"])


def luminancia(cor: str) -> float:
    """Luminância relativa (WCAG) de uma cor `#rrggbb`."""
    def canal(i: int) -> float:
        c = int(cor[1 + 2 * i:3 + 2 * i], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * canal(0) + 0.7152 * canal(1) + 0.0722 * canal(2)


def contraste(a: str, b: str) -> float:
    """Razão de contraste (WCAG) entre duas cores `#rrggbb`."""
    claro, escuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)
