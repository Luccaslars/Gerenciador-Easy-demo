"""Logs estruturados: JSON Lines em arquivo (para análise) + linha legível no console."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

CAMPOS_EXTRAS = ("automacao", "ait", "linha", "status", "etapa", "info", "estado_diario", "etapas")


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        dados = {
            "ts": datetime.fromtimestamp(record.created).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "msg": record.getMessage(),
        }
        for campo in CAMPOS_EXTRAS:
            if hasattr(record, campo):
                dados[campo] = getattr(record, campo)
        if record.exc_info:
            dados["excecao"] = self.formatException(record.exc_info)
        return json.dumps(dados, ensure_ascii=False)


class FormatoConsole(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        prefixo = f"[{getattr(record, 'ait', '-'):>9}]"
        etapa = getattr(record, "etapa", "")
        etapa = f" {etapa:<22}" if etapa else ""
        hora = datetime.fromtimestamp(record.created)
        return f"{hora:%H:%M:%S} {record.levelname:<7} {prefixo}{etapa} {record.getMessage()}"


def configurar(pasta: Path, console: bool = True) -> tuple[logging.Logger, Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"execucao_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    logger = logging.getLogger("gerenciador")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False

    fh = logging.FileHandler(arquivo, encoding="utf-8")
    fh.setFormatter(FormatoJson())
    logger.addHandler(fh)
    if console:
        ch = logging.StreamHandler()
        ch.setFormatter(FormatoConsole())
        logger.addHandler(ch)
    return logger, arquivo
