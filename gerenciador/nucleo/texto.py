"""Textos: comparação sem acento, maiúsculas nem pontuação."""
from __future__ import annotations

import re
import unicodedata
from typing import Any


def so_letras_e_numeros(texto: Any) -> str:
    """"AB-123 456" -> "AB123456": é assim que um Auto (ou uma placa) é comparado com outro."""
    return re.sub(r"[^A-Z0-9]", "", str(texto or "").upper())


def mesma_placa(a: Any, b: Any) -> bool:
    """A placa antiga e a Mercosul do mesmo veículo contam como iguais (o 5º caractere troca 0-9 por A-J)."""
    def padrao(placa: Any) -> str:
        p = so_letras_e_numeros(placa)
        return p[:4] + "ABCDEFGHIJ"[int(p[4])] + p[5:] if len(p) == 7 and p[4].isdigit() else p
    return bool(padrao(a)) and padrao(a) == padrao(b)


def normalizar(texto: Any) -> str:
    sem_acento = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())
