"""Paleta central da interface: a única fonte das cores da janela, do widget flutuante e das pinturas.

Nenhum outro arquivo da interface escreve cor à mão: o estilo (QSS), os ícones e as páginas leem daqui.
Cada situação (informação, atenção, manual, erro, sucesso, neutro e destaque) tem um `Tom` com cinco cores:
texto e ícone, fundo de selo ou faixa, borda da faixa,
cor forte dos números e texto de leitura longa da faixa.
Importar este módulo não executa nenhuma operação.
"""
from __future__ import annotations

from collections import namedtuple

# Fundo, superfícies e bordas (tema escuro)
FUNDO = "#18202A"
TOPO = "#0A0E13"
PAINEL = "#0D1117"
CARTAO = "#0D1117"
ELEVADO = "#25303B"
ELEVADO_HOVER = "#303D4A"
LINHA = "#27313C"
BORDA_CAMPO = "#53616F"
SEPARADOR = "#1D2630"
TRILHO = "#2B3641"
LINHA_ATIVA = "#10283A"

# Textos
TEXTO = "#F2F5F8"
TEXTO_SUAVE = "#A9B4BF"
TEXTO_TERCIARIO = "#8D99A5"
TEXTO_DESATIVADO = "#6B7784"
DESATIVADO_FUNDO = "#1D2630"

# Marca
AZUL = "#08ACE5"
AZUL_CLARO = "#6CCBF2"
AZUL_HOVER = "#22BAEF"
AZUL_FUNDO = "#12303F"
AZUL_CAIXA = "#0B6C93"
TEXTO_SOBRE_AZUL = "#06161D"
GRAFITE = "#16181C"
PONTO_ERRO = "#FF5C5C"   # ponto de bloqueio no menu

# Rolagem
ROLAGEM = "#3A4754"
ROLAGEM_HOVER = "#53616F"

Tom = namedtuple("Tom", "texto fundo borda forte faixa")
TONS = {
    "informacao": Tom("#6CCBF2", "#12303F", "#1F4C62", "#4FC1EE", "#D6EFFA"),
    "atencao": Tom("#FFD84D", "#3A3212", "#5C4F1B", "#FFD84D", "#FFF1BF"),
    "manual": Tom("#FFAE6B", "#3B2614", "#5E3D20", "#FFAE6B", "#FFE1C7"),
    "erro": Tom("#FF8A8A", "#43191D", "#6B2A2F", "#FF8A8A", "#FFDADA"),
    "sucesso": Tom("#5FD39A", "#123225", "#1E513C", "#5FD39A", "#CFF3E1"),
    "neutro": Tom("#C3CCD5", "#25303B", "#354352", "#F2F5F8", "#E6EBF0"),
    "destaque": Tom("#B9A6FF", "#2F3566", "#454D8C", "#B9A6FF", "#E9E6FF"),   # lilás do "Já feita" e dos avisos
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
