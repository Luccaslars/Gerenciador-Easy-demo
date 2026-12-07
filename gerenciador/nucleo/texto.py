"""Textos: comparação sem acento, maiúsculas nem pontuação."""
from __future__ import annotations

import re
import unicodedata
from typing import Any


def normalizar(texto: Any) -> str:
    sem_acento = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())
